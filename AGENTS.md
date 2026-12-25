# AGENTS.md — `wetwarehq/muse`

**Mission:** An agentic creative kanban encoding creative sparks (`furor poeticus`) into executable storyboards via `Z = <G_st, L_FCA, F_Cl, Lambda_q>` (tracked in Linear `WET-197`).

## Repo State & Commands

This repository is a **specbase** (Python 3.10+ standard library only, zero external installs, no web server yet).

```sh
python3 check.py --selftest        # Full verification: schema, GFM math lint, algebra, fixtures, mutants
python3 check.py --selftest --quiet
python3 check.py --schema          # Validate schemas/muse.ir.schema.json structure
```

Always `.gitignore` local overrides (`AGENTS.local.md`, `.dev.vars`, `.env`).

## Non-Negotiable Invariants

1. **Tier 0 by default (`MCHU-91` / Polly 2026):** Keep `mv_16 = null` and `motor_8 = null` on `tier-0` boards. Enable `tier-1` `Cl(3,0,1)` GA stalks and motors **only** for `>= 3-4` chained rigid transforms or explicit `H^1 -> H^0` bridge resolution.
2. **Scale stays outside rotors:** Never encode zoom/radius scale inside `motor_8`. Track scale in `Node.log_scale` and fail closed via `Gate.scale_in_range` when outside `log_scale_bounds`.
3. **Separate screen order from causality:** `chrono` and `causal` edges must each stay acyclic (`validate_st_dag`) so flashbacks remain valid DAGs.
4. **Revision-locked kanban mutations:** Every card transition requires `based_on_revision == board.revision` (`StaleRevisionError` on mismatch). `ready` / `rendered` require `h0_resolved == True` and `scale_in_range == True`. `killed` requires a non-empty `kill_reason` (F1-F4 / errata).
5. **Exact `Cl(3,0,1)` motor laws:** 8-float basis `(s, e23, e31, e12, e01, e02, e03, e0123)` must preserve unit bulk norm and Study residual `s*e0123 - e23*e01 - e31*e02 - e12*e03 == 0`. Never alter signs without re-running the 4x4 `SE(3)` matrix cross-check in `check.py --selftest`.
6. **GitHub-safe GFM math:** Use `$`...`$` inline math and fenced ```` ```math ```` display blocks (never double-dollar delimiters), `\lt`/`\gt` instead of raw angle brackets inside math, and zero unprotected dollar signs.
7. **Stay within sibling boundaries:** Upstream multiplot sampling belongs to `WET-186`; physics constraints to `WET-183`; T2I prompts to `WET-179`; T2V execution to `WET-182`; film-crew orchestration to `WET-128`; stateless agent HTTP/CLI transport to `WET-190`.

## Before Pushing

- Run `python3 check.py --selftest` and confirm `0 failures`.
- Do not add third-party Python dependencies to `common/` or `check.py`.
- Keep `AGENTS.md` under 16 KiB.
