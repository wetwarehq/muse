# muse

**An agentic creative kanban.**

Encodes creative sparks (*`furor poeticus`*) into executable storyboards via $`\mathcal{Z} = \langle G_{st}, L_{\text{FCA}}, \mathcal{F}_{\text{Cl}}, \Lambda_q \rangle`$ — **Tier 0** (`st`-DAG + FCA half-space lattice) by default, enabling **Tier 1** Projective Geometric Algebra (`Cl(3,0,1)`) motors and $`H^1 \to H^0`$ sheaf gates only when shots compose $`\ge 3\text{--}4`$ chained transforms or resolve structural contradictions.

See [`SPEC.md`](SPEC.md) for the full contract and kill-gates (`F1–F4`), [`AGENTS.md`](AGENTS.md) for coding-harness rules, and [`schemas/muse.ir.schema.json`](schemas/muse.ir.schema.json) for the JSON Schema Draft 2020-12 IR.

## Architecture

```text
  SPARK (furor poeticus: u^v, H^1 > 0)
    -> DRAFT (macro -> event -> panel st-DAG; chrono != causal; FCA meet/join)
    -> REVIEW (Gate: ||delta^0 x||^2 <= tol, log_scale in bounds, acyclic)
    -> READY (verified JSON IR -> WET-179 T2I / WET-182 T2V / WET-128 crew)
    -> RENDERED | KILLED (append-only kill_reason errata)
```

Every card mutation requires a matching `based_on_revision` (`StaleRevisionError` on conflict) and passes fail-closed `Gate` checks before entering `ready` or `rendered`.

## Quickstart

```sh
# Zero third-party dependencies — Python 3.10+ stdlib only
python3 check.py --selftest
python3 check.py --selftest --quiet
python3 check.py --schema
```

## Repository Layout

- `SPEC.md` — Formal SPECBASE contract: 3-record IR, kanban state machine, Tier 0/1 rules, `Cl(3,0,1)` conventions, `F1–F4` kill-gates, citations.
- `AGENTS.md` — Compact harness bootstrap & invariants for autonomous coding agents.
- `schemas/muse.ir.schema.json` — Strict JSON Schema Draft 2020-12 for `Board`, `Node`, `Edge`, `Gate`, and `Card`.
- [Export contracts](specs/export-contracts.md) and [ExportBundle schema](schemas/muse.export.schema.json) — Fail-closed T2I, T2V, and crew handoffs.
- [Transport contract](specs/transport-contract.md) and [JSONL record schema](schemas/muse.jsonl.schema.json) — Stateless HTTP/CLI discovery, revision checks, and JSONL.
- [Kill-gate protocol](specs/kill-gates.md) — F1–F4 baselines, falsification criteria, and append-only errata.
- `common/protocol.py` — Typed Python 3 stdlib implementation: `Motor3D` (`Cl(3,0,1)`), `fca_meet`/`fca_join`, `wedge_norm_4d`, `validate_st_dag`, `sheaf_coboundary_energy`, `compute_gate`, `validate_board`, and `apply_card_transition`.
- `examples/tier0-storyboard.json` — Tier 0 flashback storyboard witness (`chrono` ≠ `causal`, zero GA overhead).
- `examples/tier1-camera-chain.json` — Tier 1 4-shot composed `Cl(3,0,1)` camera motor chain witness.
- [Tier 0 T2I export](examples/export-tier0-t2i.json) and [Tier 1 T2V export](examples/export-tier1-t2v.json) — Witness bundles derived from those Boards.
- `check.py` — Zero-dep verifier (schema checks, GFM math lint, algebraic proofs, fixture checks, negative boundary mutants).

## Status

Greenfield specbase (Python 3 stdlib contract + JSON Schema + executable algebraic witnesses). No web server or external API dependencies yet; future HTTP/CLI surfaces follow `WET-190` stateless JSON/JSONL contracts.

## Companion Repositories

- [`wetwarehq/machines`](https://github.com/wetwarehq/machines) — formalizations of theoretical, computational, discovery, and physical machines.
- [`wetwarehq/media`](https://github.com/wetwarehq/media) — formalizations of media (structured substrates of freedom).
- [`wetwarehq/minds`](https://github.com/wetwarehq/minds) — formalizations of artificial minds (pseudotypes, OpenRouter stubs, DSM-VI-AI shards).
