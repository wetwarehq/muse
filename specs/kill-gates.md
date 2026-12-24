# Falsification protocol (F1–F4)

These are stop rules for future experiments under [SPEC §4](../SPEC.md#4-explicit-kill-gates-f1f4), not results or training code. Freeze the split, seeds, transforms, cost budget, and metrics before seeing test outcomes. Use the same examples for each paired comparison, with no source storyboard or sequence shared across splits. Unless stated otherwise, use 10,000 paired bootstrap replicates (seed 197; resample whole sequences or storyboards, not individual shots), a two-sided 95% percentile interval, and count an improvement only if the interval excludes zero in the favorable direction. A missing or invalid run does not clear a gate.

## F1 — GA stalks versus scalarization

- **Baseline:** Same scalarized `st`-DAG/FCA inputs, graph, train split, optimizer budget, and parameter count (within 5%), replacing the GA stalk/rigid head with a quaternion-and-translation MLP. Normalize its output quaternions to unit length. Neither model receives test transforms as targets or uses rotor coordinates for zoom.
- **Regime:** 200 sequences (120 train, 40 validation, 40 held out), evenly stratified by chain length $`k \in \{3,4,6,8\}`$. Use unit-radius scenes, axis-angle steps with axes uniform on the sphere and angles uniform in $`[-\pi,\pi]`$, translation components uniform in $`[-0.25,0.25]`$ scene radii, and fixed `log_scale = 0`. Compose truth from exact rigid matrices.
- **Metric:** For each sequence, use the root-mean-square Euclidean endpoint error over the six signed unit axis points, in scene radii, after the final composed transform. Compare mean sequence error; report results by chain length too.

  ```math
  E = \sqrt{\frac{1}{6}\sum_{i=1}^{6}\|\widehat{T}p_i - T p_i\|_2^2}
  ```
- **Drop:** If Tier 1 does not clear the paired improvement criterion over the scalarized baseline, drop GA stalks and keep Tier 0 only.

## F2 — Spark beyond coherence

- **Baseline:** For each beat, replace the two spark features with an independent draw from an isotropic two-dimensional Gaussian (zero mean, identity covariance; seed 197). Use the same beats and coherence covariates.
- **Regime:** 100 held-out storyboards with 10 candidate beats each. Three independent, blinded human raters score surprise and coherence separately, each on a 1–5 anchored scale (1: wholly expected / incoherent; 5: very unexpected / fully coherent). Use the mean per beat.
- **Metric:** Compute partial Spearman correlation with surprise for each of `wedge_norm` and `h1_energy` (rank the feature and surprise, regress each rank on ranked coherence plus intercept, then correlate residuals). Compare each correlation to its paired noise counterpart, bootstrapping whole storyboards.
- **Drop:** Drop the sheaf/bivector spark hypothesis unless both correlations are positive and both improvements over noise pass the paired criterion.

## F3 — Polly magnitude wall

- **Control:** Hold the same rigid camera chain and coherent stalks fixed, varying only the destination `log_scale`. The in-bounds control must pass the scale gate; do not fit any model.
- **Regime:** With inclusive `log_scale_bounds = [-1.5, 1.5]`, use all seven values: `-3, -1.500001, -1.5, 0, 1.5, 1.500001, 3`. Compare attempted promotion from `review` and export from a `ready` snapshot for each case.
- **Metric:** Count in-bound false rejects, out-of-bound false accepts, and changes to motor coefficients between scale-only variants. All three counts must be zero. Outside the bounds, the gate must compute `scale_in_range = false`; no executable bundle or promotion may result.
- **Drop:** Reject any variant that encodes scale in rotors or lets an out-of-range scale through. Keep explicit scalar `log_scale` and the fail-closed wall.

## F4 — Matched-bit codebooks

- **Baseline:** Euclidean nearest-centroid discrete VQ (squared-distance assignment), with the same frozen input latents, reconstruction target, and training-example budget as spherical $`\Lambda_{24}`$-SQ and hyperbolic RQ-VAE. Fit each candidate independently; no test-set tuning.
- **Regime:** 100,000 24-dimensional visual latents, split by source storyboard into 80,000 train, 10,000 validation and 10,000 test. Compare at 8 and 12 fixed bits per latent; count all stage indices toward that budget and do not permit side-channel reconstruction information.
- **Metrics:** Dead-code rate is unused assignable entries divided by total assignable entries on the test set (sum both counts across stages for residual codebooks). Distortion is mean squared Euclidean reconstruction error per dimension in the original latent space. Compare rates and distortion at each bit budget; resample held-out storyboards and recompute both metrics in each replicate.
- **Drop:** At each bit budget keep the simpler VQ unless a candidate improves dead-code rate **or** distortion under the paired criterion. Report both outcomes, including tradeoffs; do not generalize a win to an untested bit budget.

## Append-only kill errata

On a stop decision, put a non-blank pointer such as `F1: GA lost to scalarization; erratum <id>` in the Card's `kill_reason` when making a revision-locked transition to `killed`. Append the evidence entry below to the experiment's errata log; keep earlier entries and the original decision intact. Corrections are separate entries linked to the original ID. A blocked promotion or export is not itself a card transition.

```text
Erratum ID:
UTC date:
Gate (F1/F2/F3/F4):
Board ID / based-on revision / card ID:
Protocol revision / dataset or fixture reference / seed:
Baseline / candidate / split and regime:
Metric values / paired difference / interval (or exact failure counts):
Decision and what is retained:
kill_reason:
Evidence link:
Corrects (prior erratum ID, if any):
```
