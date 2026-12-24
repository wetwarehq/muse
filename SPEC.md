# Formalization Specification — `wetwarehq/muse`

This document defines the SPECBASE contract for **`wetwarehq/muse`** (*An agentic creative kanban.*), aligned with [`wetwarehq/machines`](https://github.com/wetwarehq/machines), [`wetwarehq/media`](https://github.com/wetwarehq/media), [`wetwarehq/minds`](https://github.com/wetwarehq/minds), and Linear `WET-197`.

- A **machine** (`wetwarehq/machines`) is *structured constraint*.
- A **medium** (`wetwarehq/media`) is *structured freedom*.
- A **mind** (`wetwarehq/minds`) is an *empirical intelligence surface*.
- A **muse** (`wetwarehq/muse`) is an *agentic creative kanban* compiling raw sparks (*`furor poeticus`*) into executable storyboards.

---

## 1. Core Latent Structure

A muse board encodes creative sparks into structured storyboards through the 4-tuple:

```math
\mathcal{Z} = \langle G_{st},\; L_{\text{FCA}},\; \mathcal{F}_{\text{Cl}},\; \Lambda_q \rangle
```

- **Base poset $`G_{st} = (V, E)`$** — weighted $`st`$-DAG connecting a single source $`s`$ to a single sink $`t`$ across three hierarchical levels (`macro`, `event`, `panel`). Visual reading order (`chrono`) is stored separately from diegetic causality (`causal`), so flashbacks remain acyclic on both views.
- **Concept lattice $`L_{\text{FCA}}`$** — half-space Formal Concept Analysis bitmask (`fca_bits`) implementing exact lattice `meet` (refinement/constraint, bitwise AND), `join` (motif/generalization, bitwise OR), and subsumption.
- **Stalk & edge transport $`\mathcal{F}_{\text{Cl}}`$** — *Tier 1 only*: projective geometric algebra $`\text{Cl}(3,0,1)`$ 16D multivectors (`mv_16`) and 8D even-subalgebra rigid-motion motors (`motor_8`) obeying the Study condition and unit bulk norm. **Scale is intentionally excluded from rotors** and tracked in `log_scale` (Polly 2026 magnitude wall).
- **Spark & obstruction measure** — exterior bivector tension $`\lVert u \wedge v \rVert`$ (`wedge_norm`, zero iff collinear/cliché) plus Dirichlet sheaf coboundary energy $`\lVert \delta^0 x \rVert^2`$ (`h1_energy`, zero when resolved into a global $`H^0`$ section).
- **Discrete codebook index $`\Lambda_q`$** — optional quantized token ID (`code_idx`), reserved for spherical Leech ($`\Lambda_{24}`$-SQ) or hyperbolic RQ-VAE quantizers if they clear kill-gate **F4**.

---

## 2. Minimal 3-Record IR + Kanban Envelope

Canonical JSON Schema Draft 2020-12: [`schemas/muse.ir.schema.json`](schemas/muse.ir.schema.json).

- **`Node`** — `id`, `tier` (`macro` | `event` | `panel`), `fca_bits`, `label`, `log_scale`, `mv_16` (`16 floats` or `null`), `code_idx` (`int` or `null`), `stalk_vec`.
- **`Edge`** — `src`, `dst`, `kind` (`chrono` | `causal` | `subevent` | `refers`), `wedge_norm`, `motor_8` (`8 floats` or `null`).
- **`Gate`** — `tier` (`tier-0` | `tier-1`), `h1_energy`, `h0_resolved`, `scale_in_range`.
- **`Card`** — `id`, `title`, `column` (`spark` → `draft` → `review` → `ready` → `rendered` | `killed`), `node_ids`, `kill_reason`.

### Kanban State Machine & Revision Lock

- **Columns:** `spark` (*`furor poeticus`* intake) → `draft` (`st`-DAG + FCA decomposition) → `review` (automated gate check) → `ready` (cleared for `WET-179` / `WET-182` adapters) → `rendered` (downstream artifact sealed), with `killed` reachable from any active column **only** with a non-empty `kill_reason` (append-only errata).
- **Stale-plan guard:** Every transition carries `based_on_revision`. If `based_on_revision != board.revision`, `apply_card_transition()` raises `StaleRevisionError` before mutating state.
- **Fail-closed readiness gate:** Moving a card to `ready` or `rendered` raises `NonExecutableBoundaryError` unless **both** `gate.scale_in_range == True` and `gate.h0_resolved == True`.

---

## 3. Tiered Activation (`MCHU-91` Idiot Index / Polly 2026)

- **`tier-0` (default):** `mv_16 = null`, `motor_8 = null`. Pure $`st`$-DAG + FCA half-space lattice + scalarized encoder. Required for flat mood boards, single-hop prompt blending, and rotation-free plots (where Polly 2026 finds scalarization matches or beats GA by 24×). `validate_board()` rejects any non-null `mv_16` or `motor_8` on a `tier-0` board.
- **`tier-1` (opt-in):** Enables $`\text{Cl}(3,0,1)`$ motors (`motor_8`) and 16D multivector stalks (`mv_16`) **only** when shots compose $`\ge 3\text{--}4`$ chained rigid transforms (camera rigs, 3D previz, action choreography) or require explicit $`H^1 \to H^0`$ bridge resolution.

### `Cl(3,0,1)` Even-Subalgebra Basis (`Motor3D`)

Basis order (8 floats): `(s, e23, e31, e12, e01, e02, e03, e0123)` with metric $`e_0^2 = 0,\; e_1^2 = e_2^2 = e_3^2 = +1`$.

- Unit bulk norm: $`s^2 + e_{23}^2 + e_{31}^2 + e_{12}^2 = 1`$.
- Study condition: $`s e_{0123} - e_{23} e_{01} - e_{31} e_{02} - e_{12} e_{03} = 0`$ (equivalently, $`\frac{1}{2}(M \tilde{M})_{e_{0123}} = 0`$).
- Rigid composition: $`(M_2 M_1)(p) = M_2(M_1(p))`$ verified to $`\lt 10^{-14}`$ against exact $`4 \times 4`$ $`\text{SE}(3)`$ matrices in `check.py --selftest`.

---

## 4. Explicit Kill-Gates (`F1–F4`)

See the [falsification protocol and append-only kill errata](specs/kill-gates.md) for baselines, metrics, and test regimes.

- **F1 (GA stalk gate):** If Tier 1 fails to beat a scalarized $`st`$-DAG + quaternion MLP on $`k \ge 3`$ chained transforms at $`\le 200`$ sequences → **drop GA stalks**; keep Tier 0 only.
- **F2 (Spark hypothesis gate):** If `wedge_norm` and `h1_energy` fail to correlate with human-rated creative surprise *after* conditioning on coherence (vs isotropic noise) → **drop the sheaf/bivector spark hypothesis**.
- **F3 (Polly magnitude wall):** Out-of-distribution zoom/scale shifts stay strictly in `log_scale` outside rotors (`scale_in_range = false` blocks promotion to `ready`).
- **F4 (Codebook collapse gate):** If $`\Lambda_{24}`$-SQ or hyperbolic RQ-VAE fails to beat simpler discrete VQ on dead-code rate or distortion at matched bits → keep the simpler quantizer.

---

## 5. Sibling Boundaries (`WET-197`)

- **Upstream:** `WET-186` (multiplot sampling) → candidate beats; `WET-183` (physics blueprints) → Tier 1 spatial constraints.
- **Downstream:** `WET-179` (T2I prompt permutations), `WET-182` (T2V execution harness), `WET-128` (agentic film crew).
- **Transport:** `WET-190` stateless HTTP/CLI contract (`llms.txt`, typed JSON/JSONL IR, zero-frontend default) for any future remote endpoints.
- **Wire specifications:** [Downstream export contracts](specs/export-contracts.md) ([ExportBundle schema](schemas/muse.export.schema.json)) and [HTTP/CLI transport](specs/transport-contract.md) ([JSONL record schema](schemas/muse.jsonl.schema.json)).

---

## 6. `%spec.common_language.choice`

Python 3.10+ (standard library only) + JSON Schema Draft 2020-12 + GitHub-safe Markdown:
- Pure prose cannot catch a sign error in a $`\text{Cl}(3,0,1)`$ Study condition, a flashback-induced DAG cycle, or a broken kanban revision lock.
- Zero external dependencies keep `python3 check.py --selftest` sub-second on any environment while allowing future TypeScript/Worker or Rust runtimes to consume `schemas/muse.ir.schema.json` unchanged.

## References

- Bo Xiong (ICLR 2026), *The Lattice Representation Hypothesis of Large Language Models* — https://www.alphaxiv.org/abs/2603.01227
- Fabien Polly (Jul 2026), *When Do Geometric Algebra Layers Beat Scalarization?* — https://www.alphaxiv.org/abs/2607.06634
- Truong Minh Huy & Edward Hirst (Feb 2026), *Versor: A Geometric Sequence Architecture* — https://www.alphaxiv.org/abs/2602.10195
- *CliffordNet: All You Need is Geometric Algebra* (Feb 2026) — https://www.alphaxiv.org/abs/2601.06793
- Brehmer, de Haan, Behrends, Cohen (NeurIPS 2023), *Geometric Algebra Transformer* — https://www.alphaxiv.org/abs/2305.18415
- *Spherical Leech Quantization for Visual Tokenization and Generation* (Dec 2025) — https://www.alphaxiv.org/abs/2512.14697
- *Geometry-Aware Hyperbolic Residual-Quantized VAEs* (Sep 2026) — https://www.alphaxiv.org/abs/2609.26342
- Yi-Chun Chen (Yale, 2025), *Hierarchical Knowledge Graphs for Story Understanding in Visual Narratives* — https://www.alphaxiv.org/abs/2506.10008
- *Narrative Maps* (2021) — https://www.alphaxiv.org/abs/2009.04508
- *Sheaf Cohomology of Linear Predictive Coding Networks* (Nov 2025) — https://www.alphaxiv.org/abs/2511.11092
- *On Brain as a Mathematical Manifold* (Jan 2026) — https://www.alphaxiv.org/abs/2601.15320
- Wikipedia: [Autoencoder](https://en.wikipedia.org/wiki/Autoencoder), [Artistic inspiration](https://en.wikipedia.org/wiki/Artistic_inspiration), [Projective geometric algebra](https://en.wikipedia.org/wiki/Projective_geometric_algebra)
