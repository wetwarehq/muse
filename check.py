#!/usr/bin/env python3
"""Verify `wetwarehq/muse` specbase, IR schema, GFM math, and executable witnesses.

Usage:
    python3 check.py --selftest
    python3 check.py --selftest --quiet
    python3 check.py --schema
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sys
from typing import Any

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.protocol import (  # noqa: E402
    Board,
    Card,
    CardColumn,
    Edge,
    EdgeKind,
    Gate,
    Motor3D,
    Node,
    NodeTier,
    NonExecutableBoundaryError,
    SelftestReport,
    StaleRevisionError,
    Tier,
    apply_card_transition,
    compute_gate,
    fca_join,
    fca_meet,
    fca_subsumes,
    sheaf_coboundary_energy,
    validate_board,
    validate_st_dag,
    wedge_norm_4d,
)

SCHEMA_PATH = ROOT / "schemas" / "muse.ir.schema.json"
EXAMPLES_DIR = ROOT / "examples"


def verify_gfm_math_rendering(md_path: Path) -> list[str]:
    """Static guard for GitHub GFM math & inline-symbol rendering."""
    text = md_path.read_text(encoding="utf-8")
    errors: list[str] = []
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if "$$" in line:
            errors.append(f"{md_path.name}:{lineno}: use fenced ```math instead of $$")
        is_table = stripped.startswith("|") and stripped.endswith("|")
        for m in re.finditer(r"\$`([^`\n]+?)`\$", line):
            body = m.group(1)
            if "<" in body or ">" in body:
                errors.append(
                    f"{md_path.name}:{lineno}: use \\lt/\\gt instead of </> in math"
                )
            if is_table and re.search(r"(?<!\\)\|", body):
                errors.append(
                    f"{md_path.name}:{lineno}: raw '|' inside table math; use \\vert or \\mid"
                )
        cleaned = re.sub(r"\$`[^`\n]+?`\$", "", line)
        cleaned = re.sub(r"`[^`\n]+?`", "", cleaned)
        if re.search(r"(?<!\\)\$", cleaned):
            errors.append(f"{md_path.name}:{lineno}: unprotected '$' outside $`...`$")
    return errors


def _validate_against_schema_subset(obj: Any, schema: dict[str, Any], root: dict[str, Any], path: str = "$") -> list[str]:
    """Minimal Draft 2020-12 validator covering the constructs in muse.ir.schema.json."""
    if "$ref" in schema:
        ref = schema["$ref"]
        assert ref.startswith("#/$defs/"), f"unsupported $ref: {ref}"
        return _validate_against_schema_subset(obj, root["$defs"][ref.split("/")[-1]], root, path)

    errors: list[str] = []
    expected_type = schema.get("type")
    if expected_type is not None:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        matched = False
        for t in types:
            if t == "null" and obj is None:
                matched = True
            elif t == "boolean" and isinstance(obj, bool):
                matched = True
            elif t == "integer" and isinstance(obj, int) and not isinstance(obj, bool):
                matched = True
            elif t == "number" and isinstance(obj, (int, float)) and not isinstance(obj, bool):
                matched = True
            elif t == "string" and isinstance(obj, str):
                matched = True
            elif t == "array" and isinstance(obj, list):
                matched = True
            elif t == "object" and isinstance(obj, dict):
                matched = True
        if not matched:
            return [f"{path}: expected type {expected_type}, got {type(obj).__name__}"]

    if obj is None:
        return errors
    if "enum" in schema and obj not in schema["enum"]:
        errors.append(f"{path}: value {obj!r} not in enum {schema['enum']!r}")
    if isinstance(obj, str) and "minLength" in schema and len(obj) < schema["minLength"]:
        errors.append(f"{path}: string shorter than minLength {schema['minLength']}")
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        if "minimum" in schema and obj < schema["minimum"]:
            errors.append(f"{path}: {obj} < minimum {schema['minimum']}")
    if isinstance(obj, list):
        if "minItems" in schema and len(obj) < schema["minItems"]:
            errors.append(f"{path}: len {len(obj)} < minItems {schema['minItems']}")
        if "maxItems" in schema and len(obj) > schema["maxItems"]:
            errors.append(f"{path}: len {len(obj)} > maxItems {schema['maxItems']}")
        if "prefixItems" in schema:
            for i, sub in enumerate(schema["prefixItems"]):
                if i < len(obj):
                    errors.extend(_validate_against_schema_subset(obj[i], sub, root, f"{path}[{i}]"))
        if "items" in schema:
            for i, item in enumerate(obj):
                errors.extend(_validate_against_schema_subset(item, schema["items"], root, f"{path}[{i}]"))
    if isinstance(obj, dict):
        for req in schema.get("required", []):
            if req not in obj:
                errors.append(f"{path}: missing required key {req!r}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extra = set(obj.keys()) - set(props.keys())
            if extra:
                errors.append(f"{path}: unexpected properties {sorted(extra)!r}")
        for k, v in obj.items():
            if k in props:
                errors.extend(_validate_against_schema_subset(v, props[k], root, f"{path}.{k}"))
    return errors


def board_from_dict(raw: dict[str, Any]) -> Board:
    return Board(
        board_id=raw["board_id"],
        title=raw["title"],
        revision=raw["revision"],
        tier=Tier(raw["tier"]),
        source_id=raw["source_id"],
        sink_id=raw["sink_id"],
        log_scale_bounds=(float(raw["log_scale_bounds"][0]), float(raw["log_scale_bounds"][1])),
        nodes=tuple(
            Node(
                id=n["id"],
                tier=NodeTier(n["tier"]),
                fca_bits=n["fca_bits"],
                label=n["label"],
                log_scale=float(n["log_scale"]),
                mv_16=tuple(float(x) for x in n["mv_16"]) if n["mv_16"] is not None else None,
                code_idx=n["code_idx"],
                stalk_vec=tuple(float(x) for x in n["stalk_vec"]),
            )
            for n in raw["nodes"]
        ),
        edges=tuple(
            Edge(
                src=e["src"],
                dst=e["dst"],
                kind=EdgeKind(e["kind"]),
                wedge_norm=float(e["wedge_norm"]),
                motor_8=tuple(float(x) for x in e["motor_8"]) if e["motor_8"] is not None else None,
            )
            for e in raw["edges"]
        ),
        cards=tuple(
            Card(
                id=c["id"],
                title=c["title"],
                column=CardColumn(c["column"]),
                node_ids=tuple(c["node_ids"]),
                kill_reason=c["kill_reason"],
            )
            for c in raw["cards"]
        ),
        gate=Gate(
            tier=Tier(raw["gate"]["tier"]),
            h1_energy=float(raw["gate"]["h1_energy"]),
            h0_resolved=raw["gate"]["h0_resolved"],
            scale_in_range=raw["gate"]["scale_in_range"],
        ),
    )


def _se3_matrix(axis: tuple[float, float, float], angle: float, t: tuple[float, float, float]) -> list[list[float]]:
    ax, ay, az = axis
    n = math.sqrt(ax * ax + ay * ay + az * az)
    ax, ay, az = ax / n, ay / n, az / n
    c, s = math.cos(angle), math.sin(angle)
    C = 1.0 - c
    return [
        [ax * ax * C + c, ax * ay * C - az * s, ax * az * C + ay * s, t[0]],
        [ay * ax * C + az * s, ay * ay * C + c, ay * az * C - ax * s, t[1]],
        [az * ax * C - ay * s, az * ay * C + ax * s, az * az * C + c, t[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _mm4(A: list[list[float]], B: list[list[float]]) -> list[list[float]]:
    return [[sum(A[i][k] * B[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def check_schema() -> SelftestReport:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert set(schema["$defs"].keys()) == {"Node", "Edge", "Gate", "Card"}
    assert set(schema["required"]) >= {"board_id", "revision", "tier", "nodes", "edges", "cards", "gate"}
    return SelftestReport("schema", True, 3, "Draft 2020-12 3-record IR + Card validated")


def run_selftest() -> list[SelftestReport]:
    reports: list[SelftestReport] = []

    # 1. Schema structure
    reports.append(check_schema())
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

    # 2. Markdown GFM math lint & AGENTS.md 16 KiB harness ceiling
    md_checks = 0
    for md_name in ("README.md", "SPEC.md", "AGENTS.md"):
        errs = verify_gfm_math_rendering(ROOT / md_name)
        assert not errs, f"GFM lint failed: {errs}"
        md_checks += 1
    agents_bytes = (ROOT / "AGENTS.md").stat().st_size
    assert agents_bytes < 16384, f"AGENTS.md exceeds 16 KiB cap ({agents_bytes} bytes)"
    md_checks += 1
    reports.append(SelftestReport("docs-and-gfm", True, md_checks, f"3 docs clean; AGENTS.md={agents_bytes}B"))

    # 3. FCA concept lattice axioms (idempotence, commutativity, associativity, absorption)
    vals = (0, 1, 3, 5, 7, 12, 15)
    fca_checks = 0
    for a in vals:
        assert fca_meet(a, a) == a and fca_join(a, a) == a
        fca_checks += 1
        for b in vals:
            assert fca_meet(a, b) == fca_meet(b, a)
            assert fca_join(a, b) == fca_join(b, a)
            assert fca_meet(a, fca_join(a, b)) == a
            assert fca_join(a, fca_meet(a, b)) == a
            assert fca_subsumes(fca_meet(a, b), a) and fca_subsumes(a, fca_join(a, b))
            fca_checks += 1
    reports.append(SelftestReport("fca-lattice", True, fca_checks, "meet/join/absorption/subsumption exact"))

    # 4. Bivector wedge spark (cliche == 0 vs orthogonal == 1)
    assert wedge_norm_4d((1.0, 2.0, 3.0, 4.0), (2.0, 4.0, 6.0, 8.0)) == 0.0
    assert abs(wedge_norm_4d((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0)) - 1.0) < 1e-12
    assert abs(wedge_norm_4d((1.0, 1.0, 0.0, 0.0), (1.0, -1.0, 0.0, 0.0)) - 2.0) < 1e-12
    reports.append(SelftestReport("bivector-spark", True, 3, "collinear=0, orthogonal=1, skew=2"))

    # 5. Exact Cl(3,0,1) 8D motor algebra (4-step SE(3) chain, Study residual, M * ~M = 1)
    steps = [
        ((0.0, 0.0, 1.0), math.pi / 2.0, (1.0, 2.0, 0.0)),
        ((1.0, 0.0, 0.0), math.pi / 3.0, (0.0, -1.5, 3.0)),
        ((0.0, 1.0, 0.0), -math.pi / 4.0, (2.5, 0.5, -1.0)),
        ((1.0, 1.0, 1.0), 0.7, (-0.5, 1.2, 2.2)),
    ]
    M = Motor3D.identity()
    H = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    motor_checks = 0
    for ax, ang, tr in steps:
        ms = Motor3D.from_axis_angle_translation(ax, ang, tr)
        assert abs(ms.bulk_norm_sq() - 1.0) < 1e-12
        assert abs(ms.dual_dot()) < 1e-12
        M = ms.compose(M)
        H = _mm4(_se3_matrix(ax, ang, tr), H)
        motor_checks += 2
    assert abs(M.bulk_norm_sq() - 1.0) < 1e-12
    assert abs(M.dual_dot()) < 1e-12
    inv = M.compose(M.reverse()).to_tuple()
    assert abs(inv[0] - 1.0) < 1e-12 and max(abs(x) for x in inv[1:]) < 1e-12
    motor_checks += 3
    for p in ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 2.0, -1.0), (1.3, -2.7, 4.1)):
        mp = M.transform_point(p)
        hp = tuple(H[i][0] * p[0] + H[i][1] * p[1] + H[i][2] * p[2] + H[i][3] for i in range(3))
        assert max(abs(a - b) for a, b in zip(mp, hp)) < 1e-12
        motor_checks += 1
    reports.append(SelftestReport("cl301-motors", True, motor_checks, "4-step SE(3) chain exact (<1e-12)"))

    # 6. Validate committed witness fixtures (schema + invariants)
    fixture_checks = 0
    loaded_boards: dict[str, Board] = {}
    for fpath in sorted(EXAMPLES_DIR.glob("*.json")):
        raw = json.loads(fpath.read_text(encoding="utf-8"))
        serrs = _validate_against_schema_subset(raw, schema, schema)
        assert not serrs, f"{fpath.name} schema errors: {serrs}"
        b = board_from_dict(raw)
        berrs = validate_board(b)
        assert not berrs, f"{fpath.name} board errors: {berrs}"
        loaded_boards[fpath.name] = b
        fixture_checks += 2
    assert len(loaded_boards) == 2
    reports.append(SelftestReport("witness-fixtures", True, fixture_checks, "tier0 flashback & tier1 camera-chain valid"))

    # 7. Negative mutants: cycle, Tier 0 GA leak, H^1 block, Polly scale block, stale revision, kill_reason
    mut_checks = 0
    base = loaded_boards["tier0-storyboard.json"]

    # 7a. Flashback cycle in causal view rejected
    cyclic = Board(
        **{**base.__dict__, "edges": base.edges + (Edge("p3", "p2", EdgeKind.CAUSAL),)}
    )
    assert any("causal view contains a cycle" in e for e in validate_st_dag(cyclic))
    mut_checks += 1

    # 7b. Tier 0 rejects non-null GA stalk (MCHU-91 gate)
    bad_node = Node("p1", NodeTier.PANEL, 3, "leak", mv_16=tuple([0.0] * 16))
    leaked = Board(**{**base.__dict__, "nodes": (base.nodes[0], bad_node) + base.nodes[2:]})
    assert any("Tier 0 forbids mv_16" in e for e in validate_board(leaked))
    mut_checks += 1

    # 7c. Unresolved H^1 blocks promotion to READY
    conflict_nodes = (
        Node("a", NodeTier.PANEL, 1, "beat A", stalk_vec=(1.0, 0.0, 0.0, 0.0)),
        Node("b", NodeTier.PANEL, 1, "beat B", stalk_vec=(0.0, 1.0, 0.0, 0.0)),
    )
    conflict_edges = (Edge("a", "b", EdgeKind.CHRONO, wedge_norm=1.0),)
    assert sheaf_coboundary_energy(conflict_nodes, conflict_edges) == 2.0
    spark_board = Board(
        board_id="mut-h1",
        title="H1 conflict test",
        revision=0,
        tier=Tier.TIER_0,
        source_id="a",
        sink_id="b",
        log_scale_bounds=(-1.0, 1.0),
        nodes=conflict_nodes,
        edges=conflict_edges,
        cards=(Card("c1", "spark card", CardColumn.REVIEW, ("a", "b")),),
        gate=Gate(Tier.TIER_0, 2.0, False, True),
    )
    try:
        apply_card_transition(spark_board, "c1", CardColumn.READY, based_on_revision=0)
    except NonExecutableBoundaryError:
        mut_checks += 1
    else:
        raise AssertionError("unresolved H^1 must block READY")

    # 7d. Polly magnitude wall (log_scale out of bounds) blocks READY
    ood_board = Board(
        **{
            **spark_board.__dict__,
            "nodes": (
                Node("a", NodeTier.PANEL, 1, "ok", log_scale=0.0, stalk_vec=(1.0, 0.0, 0.0, 0.0)),
                Node("b", NodeTier.PANEL, 1, "ood zoom", log_scale=3.5, stalk_vec=(1.0, 0.0, 0.0, 0.0)),
            ),
        }
    )
    assert compute_gate(ood_board).scale_in_range is False
    try:
        apply_card_transition(ood_board, "c1", CardColumn.READY, based_on_revision=0)
    except NonExecutableBoundaryError:
        mut_checks += 1
    else:
        raise AssertionError("OOD log_scale must block READY")

    # 7e. Resolved H^0 + valid scale allows spark -> draft -> review -> ready with revision bumps
    clean_board = Board(
        **{
            **spark_board.__dict__,
            "nodes": (
                Node("a", NodeTier.PANEL, 1, "a", stalk_vec=(1.0, 0.0, 0.0, 0.0)),
                Node("b", NodeTier.PANEL, 1, "b", stalk_vec=(1.0, 0.0, 0.0, 0.0)),
            ),
            "cards": (Card("c1", "clean", CardColumn.SPARK, ("a", "b")),),
            "gate": Gate(Tier.TIER_0, 0.0, True, True),
        }
    )
    b1 = apply_card_transition(clean_board, "c1", CardColumn.DRAFT, based_on_revision=0)
    assert b1.revision == 1 and b1.cards[0].column == CardColumn.DRAFT
    try:
        apply_card_transition(b1, "c1", CardColumn.REVIEW, based_on_revision=0)
    except StaleRevisionError:
        mut_checks += 1
    else:
        raise AssertionError("stale based_on_revision must raise StaleRevisionError")
    b2 = apply_card_transition(b1, "c1", CardColumn.REVIEW, based_on_revision=1)
    b3 = apply_card_transition(b2, "c1", CardColumn.READY, based_on_revision=2)
    assert b3.revision == 3 and b3.cards[0].column == CardColumn.READY
    mut_checks += 1

    # 7f. Killed card requires kill_reason
    try:
        apply_card_transition(b1, "c1", CardColumn.KILLED, based_on_revision=1, kill_reason="")
    except ValueError:
        mut_checks += 1
    else:
        raise AssertionError("KILLED without kill_reason must raise ValueError")
    b_kill = apply_card_transition(b1, "c1", CardColumn.KILLED, based_on_revision=1, kill_reason="F1: GA lost to scalarization")
    assert b_kill.cards[0].column == CardColumn.KILLED
    mut_checks += 1

    reports.append(SelftestReport("negative-mutants", True, mut_checks, "cycle, Tier0 leak, H1, scale, stale-rev, kill errata caught"))
    return reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify wetwarehq/muse specbase.")
    parser.add_argument("--selftest", action="store_true", help="Run full verification suite.")
    parser.add_argument("--schema", action="store_true", help="Validate JSON schema only.")
    parser.add_argument("--quiet", action="store_true", help="Print only final summary.")
    args = parser.parse_args(argv)

    if args.schema and not args.selftest:
        r = check_schema()
        print(f"PASS {r.name:<18} ({r.checks:>2} checks) — {r.summary}")
        return 0

    reports = run_selftest()
    total_checks = sum(r.checks for r in reports)
    if not args.quiet:
        for r in reports:
            print(f"PASS {r.name:<18} ({r.checks:>2} checks) — {r.summary}")
    print("-" * 76)
    print(f"Summary: {len(reports)}/{len(reports)} suites passed ({total_checks} assertions executed, 0 failures).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
