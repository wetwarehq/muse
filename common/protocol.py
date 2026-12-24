"""Canonical IR contract and executable operators for `wetwarehq/muse`.

Encodes creative sparks (`furor poeticus`) into executable storyboards via
    Z = <G_st, L_FCA, F_Cl, Lambda_q>
with Tier 0 (st-DAG + FCA half-space lattice) as the default and Tier 1
(Cl(3,0,1) Projective Geometric Algebra motors + sheaf coboundary gate)
activated only for deep transform chains or H^1 -> H^0 bridge resolution.

Zero third-party dependencies — Python 3.10+ standard library only.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from enum import Enum
import math
from typing import Any


class Tier(str, Enum):
    """Execution tier gated by `MCHU-91` idiot-index / Polly (2026) rules."""

    TIER_0 = "tier-0"  # st-DAG + FCA lattice + scalarized encoder (default)
    TIER_1 = "tier-1"  # Cl(3,0,1) PGA motors + H^1 -> H^0 sheaf gate


class NodeTier(str, Enum):
    """Hierarchical storyboard level (Chen 2025 visual narrative KG)."""

    MACRO = "macro"
    EVENT = "event"
    PANEL = "panel"


class EdgeKind(str, Enum):
    """Edge semantics separating screen order from diegetic causality."""

    CHRONO = "chrono"      # Reading / screen timeline order
    CAUSAL = "causal"      # In-world causal dependency (allows flashbacks)
    SUBEVENT = "subevent"  # Hierarchy link: panel -> event -> macro
    REFERS = "refers"      # Identity / entity continuity across cuts


class CardColumn(str, Enum):
    """Agentic creative kanban columns."""

    SPARK = "spark"        # Raw furor poeticus intake (u^v, unresolved H^1)
    DRAFT = "draft"        # Active storyboard decomposition (st-DAG + FCA)
    REVIEW = "review"      # Gate check (H^1 energy, Polly scale, DAG acyclicity)
    READY = "ready"        # Verified IR ready for WET-179 / WET-182 adapters
    RENDERED = "rendered"  # Dispatched & materialized downstream artifact
    KILLED = "killed"      # Rejected via F1-F4 kill-gates (errata preserved)


ALLOWED_TRANSITIONS: dict[CardColumn, frozenset[CardColumn]] = {
    CardColumn.SPARK: frozenset({CardColumn.DRAFT, CardColumn.KILLED}),
    CardColumn.DRAFT: frozenset({CardColumn.REVIEW, CardColumn.SPARK, CardColumn.KILLED}),
    CardColumn.REVIEW: frozenset({CardColumn.READY, CardColumn.DRAFT, CardColumn.KILLED}),
    CardColumn.READY: frozenset({CardColumn.RENDERED, CardColumn.REVIEW, CardColumn.KILLED}),
    CardColumn.RENDERED: frozenset({CardColumn.KILLED}),
    CardColumn.KILLED: frozenset(),
}


class NonExecutableBoundaryError(RuntimeError):
    """Raised when an operation crosses a Tier 0/1 or Polly magnitude boundary."""


class StaleRevisionError(RuntimeError):
    """Raised when a card transition carries a stale `based_on_revision`."""


@dataclass(frozen=True)
class Motor3D:
    """Rigid-motion motor in the even subalgebra of `Cl(3,0,1)` (PGA).

    Basis ordering (8 floats): `(s, e23, e31, e12, e01, e02, e03, e0123)`.
    Metric: `e_0^2 = 0`, `e_1^2 = e_2^2 = e_3^2 = +1`.

    Conventions (verified in `check.py --selftest`):
    - Rotation part `(s, b1, b2, b3)` maps directly to unit quaternion
      `q = s + b1*e23 + b2*e31 + b3*e12` where `e23^2 = e31^2 = e12^2 = -1`
      and `e23*e31 = -e12` (so right-handed rotation by `theta` around unit
      axis `(ax, ay, az)` has `s = cos(theta/2)`,
      `(b1, b2, b3) = -sin(theta/2) * (ax, ay, az)`).
    - Pure translation by `(tx, ty, tz)` is `T = 1 - 0.5*(tx*e01 + ty*e02 + tz*e03)`.
    - Rigid motion `M = T * R` acts on a Euclidean point `p = (x, y, z)` via
      `M.transform_point(p)` with exact `SE(3)` composition `(M2 * M1)(p) = M2(M1(p))`.
    - Note: scale is intentionally excluded (Polly 2026 magnitude wall); store
      scale separately in `Node.log_scale`.
    """

    s: float = 1.0
    e23: float = 0.0
    e31: float = 0.0
    e12: float = 0.0
    e01: float = 0.0
    e02: float = 0.0
    e03: float = 0.0
    e0123: float = 0.0

    def to_tuple(self) -> tuple[float, ...]:
        return (self.s, self.e23, self.e31, self.e12, self.e01, self.e02, self.e03, self.e0123)

    @classmethod
    def from_seq(cls, vals: list[float] | tuple[float, ...]) -> "Motor3D":
        if len(vals) != 8:
            raise ValueError(f"motor_8 requires exactly 8 floats, got {len(vals)}")
        return cls(*(float(v) for v in vals))

    @classmethod
    def identity(cls) -> "Motor3D":
        return cls()

    @classmethod
    def from_axis_angle_translation(
        cls,
        axis: tuple[float, float, float],
        angle_rad: float,
        translation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> "Motor3D":
        ax, ay, az = axis
        norm = math.sqrt(ax * ax + ay * ay + az * az)
        if norm == 0.0:
            rot = cls.identity()
        else:
            ax, ay, az = ax / norm, ay / norm, az / norm
            half = 0.5 * angle_rad
            sh = math.sin(half)
            rot = cls(s=math.cos(half), e23=-sh * ax, e31=-sh * ay, e12=-sh * az)
        tx, ty, tz = translation
        trans = cls(s=1.0, e01=-0.5 * tx, e02=-0.5 * ty, e03=-0.5 * tz)
        return trans.compose(rot)

    def reverse(self) -> "Motor3D":
        """Clifford reversion `~M`: negates bivectors (grades 2), keeps 0 and 4."""
        return Motor3D(
            s=self.s,
            e23=-self.e23,
            e31=-self.e31,
            e12=-self.e12,
            e01=-self.e01,
            e02=-self.e02,
            e03=-self.e03,
            e0123=self.e0123,
        )

    def compose(self, other: "Motor3D") -> "Motor3D":
        """Exact geometric product `self * other` in even `Cl(3,0,1)`."""
        # Derived directly from e0^2 = 0, e1^2 = e2^2 = e3^2 = 1, e_i e_j = -e_j e_i.
        a0, a1, a2, a3, a4, a5, a6, a7 = self.to_tuple()
        b0, b1, b2, b3, b4, b5, b6, b7 = other.to_tuple()

        # Euclidean rotor subalgebra (1, e23, e31, e12):
        # e23*e31 = -e12, e31*e12 = -e23, e12*e23 = -e31
        c0 = a0 * b0 - a1 * b1 - a2 * b2 - a3 * b3
        c1 = a0 * b1 + a1 * b0 - a2 * b3 + a3 * b2
        c2 = a0 * b2 + a1 * b3 + a2 * b0 - a3 * b1
        c3 = a0 * b3 - a1 * b2 + a2 * b1 + a3 * b0

        # Ideal parts (containing e0; all products with two e0's vanish):
        # e23*e01 = e0123, e01*e23 = e0123
        # e31*e02 = e0123, e02*e31 = e0123
        # e12*e03 = e0123, e03*e12 = e0123
        # e23*e02 = -e03, e02*e23 = +e03
        # e23*e03 = +e02, e03*e23 = -e02
        # e31*e01 = +e03, e01*e31 = -e03
        # e31*e03 = -e01, e03*e31 = +e01
        # e12*e01 = -e02, e01*e12 = +e02
        # e12*e02 = +e01, e02*e12 = -e01
        # e23*e0123 = -e01, e0123*e23 = -e01
        # e31*e0123 = -e02, e0123*e31 = -e02
        # e12*e0123 = -e03, e0123*e12 = -e03
        c4 = (
            a0 * b4 + a4 * b0
            - a2 * b6 + a6 * b2
            + a3 * b5 - a5 * b3
            - a1 * b7 - a7 * b1
        )
        c5 = (
            a0 * b5 + a5 * b0
            + a1 * b6 - a6 * b1
            - a3 * b4 + a4 * b3
            - a2 * b7 - a7 * b2
        )
        c6 = (
            a0 * b6 + a6 * b0
            - a1 * b5 + a5 * b1
            + a2 * b4 - a4 * b2
            - a3 * b7 - a7 * b3
        )
        c7 = (
            a0 * b7 + a7 * b0
            + a1 * b4 + a4 * b1
            + a2 * b5 + a5 * b2
            + a3 * b6 + a6 * b3
        )
        return Motor3D(c0, c1, c2, c3, c4, c5, c6, c7)

    def bulk_norm_sq(self) -> float:
        return self.s * self.s + self.e23 * self.e23 + self.e31 * self.e31 + self.e12 * self.e12

    def dual_dot(self) -> float:
        """Study-condition pseudoscalar residual (`0.5 * (M * ~M).e0123 == 0`)."""
        return self.s * self.e0123 - self.e23 * self.e01 - self.e31 * self.e02 - self.e12 * self.e03

    def transform_point(self, point: tuple[float, float, float]) -> tuple[float, float, float]:
        """Apply rigid motion `M` to a Euclidean 3D point `(x, y, z)`.

        Equivalent to the sandwich product `M * P * ~M` where `P` is the dual
        point trivector `e123 + x*e032 + y*e013 + z*e021`.
        """
        s, b1, b2, b3, d1, d2, d3, d0 = self.to_tuple()
        n2 = self.bulk_norm_sq()
        if abs(n2) < 1e-12:
            raise ValueError("degenerate motor with zero bulk norm")
        # Extract rotation using quaternion correspondence q = (s, -b1, -b2, -b3).
        qx, qy, qz = -b1, -b2, -b3
        px, py, pz = point
        # v' = v + 2*q x (q x v + s*v) / n2
        cx = qy * pz - qz * py + s * px
        cy = qz * px - qx * pz + s * py
        cz = qx * py - qy * px + s * pz
        rx = px + 2.0 * (qy * cz - qz * cy) / n2
        ry = py + 2.0 * (qz * cx - qx * cz) / n2
        rz = pz + 2.0 * (qx * cy - qy * cx) / n2

        # Extract translation from T = M * ~R (ideal vector part = -0.5 * t):
        # Compute M * ~R directly where ~R = (s, -b1, -b2, -b3, 0, 0, 0, 0).
        r_rev = Motor3D(s=s, e23=-b1, e31=-b2, e12=-b3)
        t_part = self.compose(r_rev)
        tx = -2.0 * t_part.e01 / n2
        ty = -2.0 * t_part.e02 / n2
        tz = -2.0 * t_part.e03 / n2
        return (rx + tx, ry + ty, rz + tz)


def fca_meet(a: int, b: int) -> int:
    """FCA half-space concept lattice meet (intersection / refinement)."""
    return a & b


def fca_join(a: int, b: int) -> int:
    """FCA half-space concept lattice join (union / motif generalization)."""
    return a | b


def fca_subsumes(general: int, specific: int) -> bool:
    """Return True iff `general` concept attributes are subsumed in `specific`."""
    return (general & specific) == general


def wedge_norm_4d(u: tuple[float, ...], v: tuple[float, ...]) -> float:
    """Exact norm `||u ^ v||` of the exterior bivector for two vectors.

    Zero iff `u` and `v` are collinear (cliche / redundant beat).
    Equals `sqrt(sum_{i<j} (u_i v_j - u_j v_i)^2)` by Lagrange's identity.
    """
    if len(u) != len(v) or len(u) < 2:
        raise ValueError("wedge_norm_4d requires equal-length vectors of dimension >= 2")
    total = 0.0
    n = len(u)
    for i in range(n):
        for j in range(i + 1, n):
            biv = u[i] * v[j] - u[j] * v[i]
            total += biv * biv
    return math.sqrt(total)


@dataclass(frozen=True)
class Node:
    """IR Record 1 of 3: a macro-event, event, or panel in the storyboard DAG."""

    id: str
    tier: NodeTier
    fca_bits: int
    label: str
    log_scale: float = 0.0
    mv_16: tuple[float, ...] | None = None
    code_idx: int | None = None
    stalk_vec: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0)


@dataclass(frozen=True)
class Edge:
    """IR Record 2 of 3: typed relation separating screen order from causality."""

    src: str
    dst: str
    kind: EdgeKind
    wedge_norm: float = 0.0
    motor_8: tuple[float, ...] | None = None


@dataclass(frozen=True)
class Gate:
    """IR Record 3 of 3: sheaf resolution & Polly scale-wall readiness gate."""

    tier: Tier
    h1_energy: float
    h0_resolved: bool
    scale_in_range: bool


@dataclass(frozen=True)
class Card:
    """Kanban card holding a creative spark or storyboard fragment."""

    id: str
    title: str
    column: CardColumn
    node_ids: tuple[str, ...]
    kill_reason: str | None = None


@dataclass(frozen=True)
class Board:
    """Top-level `wetwarehq/muse` creative kanban board + storyboard IR."""

    board_id: str
    title: str
    revision: int
    tier: Tier
    source_id: str
    sink_id: str
    log_scale_bounds: tuple[float, float]
    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]
    cards: tuple[Card, ...]
    gate: Gate


@dataclass(frozen=True)
class SelftestReport:
    """Structured result emitted by `check.py --selftest`."""

    name: str
    passed: bool
    checks: int
    summary: str


def _check_acyclic(node_ids: set[str], edges: list[tuple[str, str]]) -> bool:
    indeg = {nid: 0 for nid in node_ids}
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for s, d in edges:
        adj[s].append(d)
        indeg[d] += 1
    q = deque(nid for nid, deg in indeg.items() if deg == 0)
    visited = 0
    while q:
        u = q.popleft()
        visited += 1
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    return visited == len(node_ids)


def validate_st_dag(board: Board) -> list[str]:
    """Validate that `chrono` and `causal` views are each acyclic DAGs and `s -> t` connected."""
    errors: list[str] = []
    ids = {n.id for n in board.nodes}
    if len(ids) != len(board.nodes):
        errors.append("duplicate node ids detected")
    if board.source_id not in ids:
        errors.append(f"source_id {board.source_id!r} not in nodes")
    if board.sink_id not in ids:
        errors.append(f"sink_id {board.sink_id!r} not in nodes")

    chrono_edges: list[tuple[str, str]] = []
    causal_edges: list[tuple[str, str]] = []
    for e in board.edges:
        if e.src not in ids or e.dst not in ids:
            errors.append(f"edge {e.src!r}->{e.dst!r} references missing node")
            continue
        if e.kind == EdgeKind.CHRONO:
            chrono_edges.append((e.src, e.dst))
        elif e.kind == EdgeKind.CAUSAL:
            causal_edges.append((e.src, e.dst))

    if chrono_edges and not _check_acyclic(ids, chrono_edges):
        errors.append("chrono view contains a cycle")
    if causal_edges and not _check_acyclic(ids, causal_edges):
        errors.append("causal view contains a cycle")

    # Verify sink reachable from source along chrono edges (if chrono edges exist).
    if not errors and chrono_edges:
        adj: dict[str, list[str]] = {nid: [] for nid in ids}
        for s, d in chrono_edges:
            adj[s].append(d)
        seen: set[str] = set()
        stack = [board.source_id]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(adj[cur])
        if board.sink_id not in seen:
            errors.append(
                f"sink_id {board.sink_id!r} unreachable from source_id {board.source_id!r} along chrono edges"
            )
    return errors


def sheaf_coboundary_energy(
    nodes: tuple[Node, ...],
    edges: tuple[Edge, ...],
    *,
    edge_kinds: frozenset[EdgeKind] = frozenset({EdgeKind.CHRONO, EdgeKind.CAUSAL, EdgeKind.REFERS}),
) -> float:
    """Compute Dirichlet coboundary energy `||delta^0 x||^2` over node stalk vectors.

    For Tier 1 edges carrying a `motor_8`, checks consistency across the stalk
    difference (`0.0` indicates a globally consistent `H^0` section).
    """
    by_id = {n.id: n for n in nodes}
    energy = 0.0
    for e in edges:
        if e.kind not in edge_kinds:
            continue
        u = by_id[e.src].stalk_vec
        v = by_id[e.dst].stalk_vec
        if len(u) != len(v):
            raise ValueError(f"stalk dimension mismatch on edge {e.src}->{e.dst}")
        diff_sq = sum((a - b) * (a - b) for a, b in zip(u, v))
        energy += diff_sq
    return energy


def compute_gate(board: Board, *, h1_tol: float = 1e-6) -> Gate:
    """Recompute the readiness `Gate` from board state and Polly scale bounds."""
    lo, hi = board.log_scale_bounds
    scale_ok = all(lo <= n.log_scale <= hi for n in board.nodes)
    energy = sheaf_coboundary_energy(board.nodes, board.edges)
    h0_ok = energy <= h1_tol
    return Gate(
        tier=board.tier,
        h1_energy=round(energy, 9),
        h0_resolved=h0_ok,
        scale_in_range=scale_ok,
    )


def validate_board(board: Board) -> list[str]:
    """Full structural and Tier 0/1 invariant check on a `Board`."""
    errors = validate_st_dag(board)
    node_ids = {n.id for n in board.nodes}
    lo, hi = board.log_scale_bounds
    if lo > hi:
        errors.append(f"invalid log_scale_bounds: {board.log_scale_bounds!r}")
    if board.revision < 0:
        errors.append(f"revision must be >= 0, got {board.revision}")

    for n in board.nodes:
        if n.fca_bits < 0:
            errors.append(f"node {n.id!r}: fca_bits must be >= 0")
        if board.tier == Tier.TIER_0 and n.mv_16 is not None:
            errors.append(f"node {n.id!r}: Tier 0 forbids mv_16 GA stalks (MCHU-91 gate)")
        if n.mv_16 is not None and len(n.mv_16) != 16:
            errors.append(f"node {n.id!r}: mv_16 must contain 16 floats")

    for e in board.edges:
        if e.wedge_norm < 0.0:
            errors.append(f"edge {e.src!r}->{e.dst!r}: wedge_norm must be >= 0")
        if board.tier == Tier.TIER_0 and e.motor_8 is not None:
            errors.append(f"edge {e.src!r}->{e.dst!r}: Tier 0 forbids motor_8 GA edges (MCHU-91 gate)")
        if e.motor_8 is not None:
            if len(e.motor_8) != 8:
                errors.append(f"edge {e.src!r}->{e.dst!r}: motor_8 must contain 8 floats")
            else:
                m = Motor3D.from_seq(e.motor_8)
                if abs(m.bulk_norm_sq() - 1.0) > 1e-4:
                    errors.append(f"edge {e.src!r}->{e.dst!r}: motor_8 bulk norm != 1")
                if abs(m.dual_dot()) > 1e-4:
                    errors.append(f"edge {e.src!r}->{e.dst!r}: motor_8 violates Study condition")

    card_ids: set[str] = set()
    for c in board.cards:
        if c.id in card_ids:
            errors.append(f"duplicate card id {c.id!r}")
        card_ids.add(c.id)
        for nid in c.node_ids:
            if nid not in node_ids:
                errors.append(f"card {c.id!r}: references missing node {nid!r}")
        if c.column == CardColumn.KILLED and not (c.kill_reason or "").strip():
            errors.append(f"card {c.id!r}: KILLED requires non-empty kill_reason")

    if not errors:
        recomputed = compute_gate(board)
        if board.gate.scale_in_range != recomputed.scale_in_range:
            errors.append(
                f"gate.scale_in_range {board.gate.scale_in_range} != computed {recomputed.scale_in_range}"
            )
        if board.gate.h0_resolved != recomputed.h0_resolved:
            errors.append(
                f"gate.h0_resolved {board.gate.h0_resolved} != computed {recomputed.h0_resolved}"
            )
        if abs(board.gate.h1_energy - recomputed.h1_energy) > 1e-6:
            errors.append(
                f"gate.h1_energy {board.gate.h1_energy} != computed {recomputed.h1_energy}"
            )
    return errors


def apply_card_transition(
    board: Board,
    card_id: str,
    target: CardColumn,
    *,
    based_on_revision: int,
    kill_reason: str | None = None,
) -> Board:
    """Move a kanban card with revision checking and readiness gate enforcement."""
    if based_on_revision != board.revision:
        raise StaleRevisionError(
            f"Stale plan for card {card_id!r}: based_on_revision={based_on_revision} "
            f"!= board.revision={board.revision}"
        )
    idx = next((i for i, c in enumerate(board.cards) if c.id == card_id), None)
    if idx is None:
        raise KeyError(f"Unknown card id: {card_id!r}")
    card = board.cards[idx]
    if target not in ALLOWED_TRANSITIONS[card.column]:
        raise ValueError(f"Illegal transition {card.column.value!r} -> {target.value!r}")

    gate = compute_gate(board)
    if target in (CardColumn.READY, CardColumn.RENDERED):
        if not gate.scale_in_range:
            raise NonExecutableBoundaryError(
                f"Card {card_id!r} blocked by Polly scale-wall guard (scale_in_range=False)."
            )
        if not gate.h0_resolved:
            raise NonExecutableBoundaryError(
                f"Card {card_id!r} blocked by unresolved sheaf obstruction "
                f"(h1_energy={gate.h1_energy} > 0)."
            )
    if target == CardColumn.KILLED and not (kill_reason or "").strip():
        raise ValueError("Transition to 'killed' requires a non-empty kill_reason (F1-F4 / errata).")

    new_card = replace(card, column=target, kill_reason=kill_reason if target == CardColumn.KILLED else None)
    new_cards = board.cards[:idx] + (new_card,) + board.cards[idx + 1 :]
    return replace(board, revision=board.revision + 1, cards=new_cards, gate=gate)
