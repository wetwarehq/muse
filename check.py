#!/usr/bin/env python3
"""Verify the muse specbase, contract schemas, GFM math, and executable witnesses.

Usage:
    python3 check.py --selftest
    python3 check.py --selftest --quiet
    python3 check.py --schema
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import re
import sys
from typing import Any
from urllib.parse import urldefrag, urljoin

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

SCHEMAS_DIR = ROOT / "schemas"
SCHEMA_ID_PREFIX = "https://github.com/wetwarehq/muse/schemas/"
IR_SCHEMA_ID = SCHEMA_ID_PREFIX + "muse.ir.schema.json"
EXPORT_SCHEMA_ID = SCHEMA_ID_PREFIX + "muse.export.schema.json"
JSONL_SCHEMA_ID = SCHEMA_ID_PREFIX + "muse.jsonl.schema.json"
SCHEMA_IDS = (IR_SCHEMA_ID, EXPORT_SCHEMA_ID, JSONL_SCHEMA_ID)
EXAMPLES_DIR = ROOT / "examples"


def verify_gfm_math_rendering(md_path: Path) -> list[str]:
    """Static guard for GitHub GFM math & inline-symbol rendering."""
    text = md_path.read_text(encoding="utf-8")
    errors: list[str] = []
    fence = ""
    is_math = False
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if fence:
            if re.fullmatch(re.escape(fence) + re.escape(fence[0]) + r"*\s*", stripped):
                fence = ""
            elif is_math:
                if "<" in line or ">" in line:
                    errors.append(f"{md_path.name}:{lineno}: use \\lt/\\gt instead of </> in math")
                if re.search(r"(?<!\\)\$", line):
                    errors.append(f"{md_path.name}:{lineno}: no dollar delimiters inside a math fence")
            continue
        opening = re.match(r"(`{3,}|~{3,})(.*)", stripped)
        if opening:
            fence = opening[1]
            is_math = opening[2].strip() == "math"
            continue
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
        if "$$" in cleaned:
            errors.append(f"{md_path.name}:{lineno}: use fenced ```math instead of $$")
        elif re.search(r"(?<!\\)\$", cleaned):
            errors.append(f"{md_path.name}:{lineno}: unprotected '$' outside $`...`$")
    if fence and is_math:
        errors.append(f"{md_path.name}: unclosed math fence")
    return errors


def _resolve_schema_ref(ref: str, base: str, registry: dict[str, Any]) -> tuple[dict[str, Any], str]:
    document, fragment = urldefrag(urljoin(base, ref))
    schema = registry[document]
    if fragment:
        assert fragment.startswith("/$defs/"), f"unsupported schema fragment: {ref}"
        schema = schema["$defs"][fragment.removeprefix("/$defs/")]
    return schema, document


def _validate_against_schema_subset(
    obj: Any, schema: dict[str, Any], base: str, registry: dict[str, Any], path: str = "$",
) -> list[str]:
    """Validate decoded witnesses against the Draft 2020-12 subset used here."""
    def validate(value: Any, sub: dict[str, Any], subpath: str = path) -> list[str]:
        return _validate_against_schema_subset(value, sub, base, registry, subpath)

    if "$ref" in schema:
        sub, document = _resolve_schema_ref(schema["$ref"], base, registry)
        return _validate_against_schema_subset(obj, sub, document, registry, path)

    def equals(value: Any) -> bool:
        return obj == value and isinstance(obj, bool) == isinstance(value, bool)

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
            elif t == "integer" and (
                type(obj) is int or (isinstance(obj, float) and obj.is_integer())
            ):
                matched = True
            elif t == "number" and (type(obj) is int or (isinstance(obj, float) and math.isfinite(obj))):
                matched = True
            elif t == "string" and isinstance(obj, str):
                matched = True
            elif t == "array" and isinstance(obj, list):
                matched = True
            elif t == "object" and isinstance(obj, dict):
                matched = True
        if not matched:
            return [f"{path}: expected type {expected_type}, got {type(obj).__name__}"]

    if "const" in schema and not equals(schema["const"]):
        errors.append(f"{path}: expected {schema['const']!r}, got {obj!r}")
    if "enum" in schema and not any(equals(value) for value in schema["enum"]):
        errors.append(f"{path}: value {obj!r} not in enum {schema['enum']!r}")
    if "oneOf" in schema:
        options = [validate(obj, sub) for sub in schema["oneOf"]]
        if sum(not option for option in options) != 1:
            errors.append(f"{path}: must match exactly one oneOf branch: {options}")
    if "if" in schema:
        branch = "else" if validate(obj, schema["if"]) else "then"
        if branch in schema:
            errors.extend(validate(obj, schema[branch]))
    if isinstance(obj, str) and "minLength" in schema and len(obj) < schema["minLength"]:
        errors.append(f"{path}: string shorter than minLength {schema['minLength']}")
    if isinstance(obj, str) and "pattern" in schema and not re.search(schema["pattern"], obj):
        errors.append(f"{path}: string does not match {schema['pattern']!r}")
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
                    errors.extend(validate(obj[i], sub, f"{path}[{i}]"))
        if "items" in schema:
            for i, item in enumerate(obj):
                errors.extend(validate(item, schema["items"], f"{path}[{i}]"))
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
                errors.extend(validate(v, props[k], f"{path}.{k}"))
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


def check_schema(schemas: dict[str, Any]) -> SelftestReport:
    types = {"array", "boolean", "integer", "null", "number", "object", "string"}
    schema_maps = {"$defs", "properties"}
    schema_lists = {"oneOf", "prefixItems"}
    subschemas = {"else", "if", "items", "then"}
    strings = {"$id", "$schema", "description", "pattern", "title"}
    counts = {"minItems", "maxItems", "minLength"}
    supported = schema_maps | schema_lists | subschemas | strings | counts | {
        "$ref", "additionalProperties", "const", "enum", "minimum", "required", "type",
    }

    def walk(schema: dict[str, Any], base: str) -> None:
        assert isinstance(schema, dict) and schema.keys() <= supported, f"unsupported schema: {schema}"
        for key, value in schema.items():
            if key == "$ref":
                assert isinstance(value, str) and len(schema) == 1
                _resolve_schema_ref(value, base, schemas)
            elif key in schema_maps:
                assert isinstance(value, dict)
                for sub in value.values():
                    walk(sub, base)
            elif key in schema_lists:
                assert isinstance(value, list) and value
                for sub in value:
                    walk(sub, base)
            elif key in subschemas:
                walk(value, base)
            elif key in strings:
                assert isinstance(value, str)
                if key == "pattern":
                    re.compile(value)
            elif key in counts:
                assert type(value) is int and value >= 0
            elif key == "type":
                names = [value] if isinstance(value, str) else value
                assert isinstance(names, list) and names and set(names) <= types
                assert len(names) == len(set(names))
            elif key == "additionalProperties":
                assert value is False
            elif key == "minimum":
                assert type(value) in (int, float) and (type(value) is int or math.isfinite(value))
            elif key == "required":
                assert isinstance(value, list) and all(isinstance(k, str) for k in value)
                assert len(value) == len(set(value)) and set(value) <= schema.get("properties", {}).keys()
            elif key == "enum":
                assert isinstance(value, list) and value

    assert set(schemas) == set(SCHEMA_IDS)
    for base, schema in schemas.items():
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
        assert base == schema["$id"]
        walk(schema, base)
    ir = schemas[IR_SCHEMA_ID]
    assert set(ir["$defs"]) == {"Node", "Edge", "Gate", "Card"}
    assert set(ir["required"]) >= {"board_id", "revision", "tier", "nodes", "edges", "cards", "gate"}
    return SelftestReport("schema", True, 3, "Draft 2020-12 IR, export, and JSONL schema structure validated")


def check_contract_witnesses(
    raw_boards: dict[str, Any], schemas: dict[str, Any],
) -> list[SelftestReport]:
    def validate(value: dict[str, Any], base: str) -> list[str]:
        return _validate_against_schema_subset(value, schemas[base], base, schemas)

    bundles = {}
    for suffix, source, target in (
        ("tier0-t2i", "tier0-storyboard.json", "t2i"),
        ("tier1-t2v", "tier1-camera-chain.json", "t2v"),
    ):
        name = f"export-{suffix}.json"
        bundle = json.loads((EXAMPLES_DIR / name).read_text(encoding="utf-8"))
        errors = validate(bundle, EXPORT_SCHEMA_ID)
        assert not errors, f"{name}: {errors}"
        board = raw_boards[source]
        card = next(c for c in board["cards"] if c["id"] == bundle["source_card_id"])
        assert (bundle["target"], bundle["board_id"], bundle["board_revision"], bundle["tier"],
                bundle["source_card_column"]) == (
            target, board["board_id"], board["revision"], board["tier"], card["column"],
        )
        assert bundle["gate_certificate"] == {
            k: board["gate"][k] for k in ("h0_resolved", "scale_in_range")
        }
        assert [item["node_id"] for item in bundle["items"]] == card["node_ids"]
        nodes = {n["id"]: n for n in board["nodes"]}
        previous = None
        for item in bundle["items"]:
            node = nodes[item["node_id"]]
            assert (item["label"], item["log_scale"]) == (node["label"], node["log_scale"])
            motors = [
                edge["motor_8"] for edge in board["edges"]
                if target == "t2v" and board["tier"] == "tier-1"
                and edge["kind"] == "chrono" and edge["src"] == previous
                and edge["dst"] == node["id"] and edge["motor_8"] is not None
            ]
            assert len(motors) <= 1, f"{name}: ambiguous source motor for {node['id']}"
            assert item["motor_8"] == (motors[0] if motors else None), f"{name}: motor differs at {node['id']}"
            previous = node["id"]
        bundles[target] = bundle

    t2i, t2v = bundles["t2i"], bundles["t2v"]
    motor = t2v["items"][1]["motor_8"]
    assert motor is not None
    leak = deepcopy(t2i)
    leak["items"][0]["motor_8"] = motor
    bad_exports = (
        ({**t2i, "source_card_column": "draft"}, "$.source_card_column"),
        ({**t2i, "gate_certificate": {**t2i["gate_certificate"], "h0_resolved": False}},
         "$.gate_certificate.h0_resolved"),
        ({**t2i, "gate_certificate": {**t2i["gate_certificate"], "scale_in_range": False}},
         "$.gate_certificate.scale_in_range"),
        (leak, "$.items[0].motor_8"),
        ({**t2v, "target": "crew"}, "$.items[1].motor_8"),
        ({**t2i, "items": []}, "$.items"),
    )
    for mutant, field in bad_exports:
        assert any(error.startswith(f"{field}:") for error in validate(mutant, EXPORT_SCHEMA_ID)), field

    board = raw_boards["tier0-storyboard.json"]
    card = board["cards"][0]
    transitioned = apply_card_transition(
        board_from_dict(board), card["id"], CardColumn.RENDERED, based_on_revision=board["revision"],
    )
    snapshot = {"type": "board.snapshot", "board": board}
    transition = {
        "type": "card.transition", "board_id": board["board_id"], "board_revision": transitioned.revision,
        "based_on_revision": board["revision"], "card_id": card["id"], "from_column": card["column"],
        "to_column": transitioned.cards[0].column.value, "kill_reason": None,
    }
    gate = {"type": "gate.evaluated", "board_id": board["board_id"],
            "board_revision": board["revision"], "gate": board["gate"]}
    export = {"type": "export.emitted", "bundle": t2i}
    crew = {**export, "bundle": {**t2i, "target": "crew", "source_card_column": "rendered",
                                 "board_revision": transitioned.revision}}
    kill = {**transition, "board_revision": transitioned.revision + 1,
            "based_on_revision": transitioned.revision, "from_column": "rendered",
            "to_column": "killed", "kill_reason": "F1: see erratum 1"}
    records = (snapshot, transition, gate, export, crew, kill)
    for record in records:
        errors = validate(record, JSONL_SCHEMA_ID)
        assert not errors, f"{record['type']}: {errors}"

    bad_records = (
        {},
        {**snapshot, "board": {**board, "nodes": []}},
        {**transition, "kill_reason": "unexpected"},
        {**kill, "kill_reason": " \t"},
        {**gate, "gate": {**board["gate"], "scale_in_range": 1}},
        {**export, "bundle": leak},
    )
    for record in bad_records:
        assert validate(record, JSONL_SCHEMA_ID), f"invalid record accepted: {record}"
    return [
        SelftestReport("export-witnesses", True, len(bundles), "T2I and T2V bundles match source snapshots"),
        SelftestReport("export-mutants", True, len(bad_exports), "source column, gate, motor tier/target, empty items rejected"),
        SelftestReport("jsonl-witnesses", True, len(records) + len(bad_records), "all four wire records and boundary mutants checked"),
    ]


def run_selftest(schemas: dict[str, Any]) -> list[SelftestReport]:
    reports: list[SelftestReport] = []

    # 1. Schema structure
    reports.append(check_schema(schemas))

    # 2. Markdown GFM math lint & AGENTS.md 16 KiB harness ceiling
    md_checks = 0
    md_paths = [ROOT / name for name in ("README.md", "SPEC.md", "AGENTS.md")]
    md_paths.extend(sorted((ROOT / "specs").glob("*.md")))
    for md_path in md_paths:
        errs = verify_gfm_math_rendering(md_path)
        assert not errs, f"GFM lint failed: {errs}"
        md_checks += 1
    agents_bytes = (ROOT / "AGENTS.md").stat().st_size
    assert agents_bytes < 16384, f"AGENTS.md exceeds 16 KiB cap ({agents_bytes} bytes)"
    md_checks += 1
    reports.append(SelftestReport("docs-and-gfm", True, md_checks, f"{len(md_paths)} docs clean; AGENTS.md={agents_bytes}B"))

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
    raw_boards: dict[str, Any] = {}
    for fpath in sorted(EXAMPLES_DIR.glob("*.json")):
        if fpath.name.startswith("export-"):
            continue
        raw = json.loads(fpath.read_text(encoding="utf-8"))
        serrs = _validate_against_schema_subset(raw, schemas[IR_SCHEMA_ID], IR_SCHEMA_ID, schemas)
        assert not serrs, f"{fpath.name} schema errors: {serrs}"
        b = board_from_dict(raw)
        berrs = validate_board(b)
        assert not berrs, f"{fpath.name} board errors: {berrs}"
        loaded_boards[fpath.name] = b
        raw_boards[fpath.name] = raw
        fixture_checks += 2
    assert len(loaded_boards) == 2
    reports.append(SelftestReport("witness-fixtures", True, fixture_checks, "tier0 flashback & tier1 camera-chain valid"))
    reports.extend(check_contract_witnesses(raw_boards, schemas))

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
    parser.add_argument("--schema", action="store_true", help="Validate JSON schema structure only.")
    parser.add_argument("--quiet", action="store_true", help="Print only final summary.")
    args = parser.parse_args(argv)
    schemas = {
        base: json.loads((SCHEMAS_DIR / base.rsplit("/", 1)[1]).read_text(encoding="utf-8"))
        for base in SCHEMA_IDS
    }

    if args.schema and not args.selftest:
        r = check_schema(schemas)
        print(f"PASS {r.name:<18} ({r.checks:>2} checks) — {r.summary}")
        return 0

    reports = run_selftest(schemas)
    total_checks = sum(r.checks for r in reports)
    if not args.quiet:
        for r in reports:
            print(f"PASS {r.name:<18} ({r.checks:>2} checks) — {r.summary}")
    print("-" * 76)
    print(f"Summary: {len(reports)}/{len(reports)} suites passed ({total_checks} assertions executed, 0 failures).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
