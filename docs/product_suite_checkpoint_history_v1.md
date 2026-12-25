# Archived master plan checkpoints through 2026-12-16

These notes retain the earlier measurements and experiments. See the
[coverage matrix and master roadmap](product_suite_master_plan_v1.md)
for the current queue and candidate status.

## Previous work packets

1. **WP3-A0 — Verify terminal trace-tolerance lineage. Complete.** The
   focused exact-field regression passes (`1 passed`): an explicit `1e-8 m`
   forward-trace tolerance survives conversion to an ambient shock strip,
   appears in the result report, and validates the short forward trace. This
   is a tolerance-plumbing repair, not physical closure.
2. **WP3-A0b — Define the zero-strength endpoint limit. Complete locally.**
   Positive interior diagnostic probes now use the exact post-shock trace at
   pinned endpoints, where a zero density jump has the compatible zero-speed
   limit. Interior pseudo-time probes remain research-only. The focused global
   integration test passes and now reaches the fixed-front/no-motion result
   instead of failing at sample 0. The legacy canonical-field fixture still
   stops at `behind_first_ray`; the conservative residual line search also
   stalls. This repairs the endpoint singularity, not the terminal-cell
   residual or physical source admission.
3. **WP3-A1 — Close the exact-Euler terminal-cell residual.** The focused
   9/17/33-sample validation fails its unchanged `1e-7` assertion at
   `1.1445e-7`, `1.5074e-7`, and `1.7421e-7`. The broader local audit uses a
   `1e-2` default, so its local-converged label does not pass this stricter
   diagnostic. The per-equation audit identifies transverse momentum as the
   limiting balance at all three resolutions. At 33 samples it is
   `1.7421161e-7`; mass and energy are each `7.4943950e-8`, and streamwise
   momentum is `5.8362152e-8`. Repeated 2–32 point edge-flux
   integration with states interpolated in flow angle, Prandtl–Meyer angle,
   and log total pressure leaves the maximum near `1.1765e-7`; quadrature
   order is not the correction. Common profile brackets that lower the 9- and
   17-sample residuals do not close the 33-sample field/remesh gate. A new
   geometry probe also shows that subdividing the sampled straight terminal
   shock segments creates characteristic-degenerate, zero-strength tangents;
   polygon subdivision is not a smooth-front reconstruction. Build a
   source-owned smooth terminal shock/characteristic state and solve its
   geometry and conservative cell flux together. Preserve exact shock jumps,
   positive attached compression along the front, characteristic constraints,
   and pressure lineage; permit zero strength only at the physically supported
   terminal endpoint. The diagnostic Hermite path also fails exact shock
   fitting at sample 1 after 2x/4x densification for all three base resolutions,
   so interpolation alone is not a front solver. Do not loosen the strict
   assertion or infer source admission from a broader local status.
   The gate uses bounded, varying cell states and pressures: the same meshes
   yield only `2.2e-16` under a constant-state geometry check, which is not a
   substitute for the physical cell audit. A common envelope-skew sweep also
   found no value that closes 9/17/33 together; keep profile tuning
   diagnostic-only and solve source state, front response, and cell flux
   together.
   The source-trace profile also misses the retained centerline edge by
   `0.164`–`0.167 mm` for positive compression at all three resolutions; exact
   global assembly returns a typed support failure, with promotion blocked.
   A full-coordinate least-squares probe on the same synthetic uniform-shock
   family used exact source resampling, exact shock fitting, and the complete
   per-cell Euler residual vector. It reduced the 9-sample maximum to
   `6.27e-8` and the 17-sample maximum to `5.92e-8`, but these isolated
   geometry fits do not establish a shared source-owned law. At 33 samples,
   the full x/y fit made only a small change (`1.3832e-7` to `1.3808e-7` in
   12 evaluations, with 6 invalid trials) and still failed the unchanged
   `1e-7` gate. Treat all three as diagnostic-only; the next method must
   couple source characteristics, attached-front response, and conservative
   cell flux, then pass the full boundary and pressure-lineage audits across
   resolutions and distinct cases.
4. **WP3-B — Close the exact attachment entropy/pressure handoff.** The first
   forward Euler attachment pair `(1, 0)` fails closed with relative total-
   pressure mismatch `0.00820604585` (about 0.82%). Derive and implement the
   variable-entropy transport across the attachment using source-owned states,
   then independently verify the pressure lineage. Do not average the two
   pressures or tune a shock-angle callback to hide the mismatch.
5. **WP3-C — Build connected global support and responsive shock closure.**
   The legacy `_canonical_field` path still stops at `(1, 0)` with
   `behind_first_ray`; the bounded 45-node/64-cell local refinement does not
   cover the attachment point and cannot be spliced in as a global bridge.
   Construct connected opposite-family support from a declared physical
   source, then couple the reflected boundary, responsive shock/front, and
   downstream field. Keep source admission and production shock-cell fitting
   false until independent Euler, characteristic, Rankine–Hugoniot,
   entropy/total-pressure, boundary, topology, overlap, distinct-case, and
   refinement gates pass together.
6. **WP0 — Candidate control is refreshed; review in parallel.** The
   inventory now has 725 rows: 560 branch paths, 306 full worktree paths, and
   141 shared paths. It preserves all prior dispositions and now has 86
   reviewed dispositions with 639 paths unreviewed. Continue bounded
   contract-aligned review groups. Keep committed branch changes and dirty
   worktree changes distinct; inventory completion is not product acceptance.
7. **WP1 and product evidence — Continue parallel intake.** Recover the exact
   validation and alignment archives and verify rights, hashes, and operators.
   Choose a held-out Visualization geometry/feature comparison; digitize the
   NASA-CR-68540 radial spectral-radiance lead with uncertainty and a matching
   measurement operator; pursue the NASA-TM-110382 APU image/field payload and
   its band/view operator; retrieve the NASA Plug20 BOS/CAD appendices and
   companion PIV CAD/velocity supplements; seek calibrated FPA image/count
   observations.
   These remain candidate-evidence tasks until rights, a compatible provider,
   and held-out measurement-space comparisons are established.
8. **WP4-M0 — Local mission-propagator contract. Complete locally.** The
   bounded vertical RK4 propagator and its timeline handoff pass the focused
   mission selection (`45 passed`); Ruff and Pyright are clean. Regressions
   cover retained throttle knots, exact burnout timing, atmosphere table
   bounds, declared timeline interpolation, numerical step refinement, and
   exact Visualization, Signature, and FPA snapshot lineage from one
   propagated schedule. It always reports
   `physical_validation_verified=false` and
   `production_claim_allowed=false`. The three-product handoff uses synthetic
   flow, radiation, ray-transfer, and detector fixtures and is not physical
   acceptance.
9. **WP4-M1a — Screen mission-evolution evidence. In progress.** The official
   NASA-TM-X-1518 PDF is temporarily staged and hashed; Figures 15 and 17 have
   reproducible solid-flight digitizations. The NTRS record lists only the
   report PDF, not raw radar histories. Complete source-credit review and seek
   raw radar, telemetry, motor, and mass data. The flight was two-stage and
   launched at 77.7 degrees, so it is not a direct comparison for the current
   vertical single-stage propagator. Decide whether to develop a separately
   scoped multi-stage, inclined-flight lane or find compatible single-stage
   evidence. Keep this source candidate-only until operator, radar uncertainty,
   and independent holdout cases are specified.
10. **WP4-M1b — Validate mission evolution against external data. Open after
    WP4-M1a.** Bind eligible trajectory, engine, mass/burn, and atmosphere
    observations to predeclared operators, uncertainty, and holdout cases.
    Compare position/altitude, velocity, propellant, and ambient state. This
    gate is independent of WP3 source admission and does not close Signature
    or FPA acceptance by itself.

After the physical source is admitted, fit production shock-cell chains from
that source and eligible indexed measurements. Independently qualify Signature
and then FPA; FPA requires eligible resolved radiance plus calibrated optics
and detector evidence. Only then integrate reviewed scope, resolve conflicts
against the selected upstream base, build the package, and require a clean
exact-`HEAD` release audit before tagging or pushing.

## Historical baseline — 2026-12-15

- Branch `feature/global-state-feedback` is at `af5e90be`; it is 941 commits
  ahead of `upstream/main` at `f7c8b5ab`. The committed branch delta is 560
  paths. The refreshed inventory has 725 unique paths: 560 in the branch
  delta, 306 in the full worktree, and 141 shared; 86 paths have review
  dispositions and 639 remain unreviewed. Full Git status counts 147 modified
  tracked paths and 159 untracked paths, with nothing staged. The inventory
  was generated with `--untracked-files=all` so untracked directories do not
  hide individual paths.
- No open PRs were found in the 2026-12-15 repository-scoped search. The local
  `main` has diverged from `upstream/main`; use the reviewed upstream base and
  do not carry local-main-only commits wholesale without review.
- Local product-lane validation is reported as passed, but external comparison
  is pending and `release_ready=false`. A dirty-tree wheel/import check is
  packaging evidence only.
- The V8 validation archive and separate alignment archive are not currently
  available for a fresh release-run verification. Eggers and THX5 are staged
  candidates without matched model/operator acceptance. NASA-CR-68540 is a
  Signature evidence lead without digitized points or a provider comparison.
  NASA-TM-110382 is an APU infrared-image lead without its electronic image and
  measured-field payload or a bound band/view operator. NASA Plug20 BOS/CAD
  and its companion PIV report are Visualization candidates only: the official
  appendices/supplements are not staged, and neither source is matched to a
  current provider. No calibrated FPA observations are admitted.
- NASA-TM-X-1518 WASP now has a temporarily staged/hash-verified report and
  plot-digitized candidate trajectories from Figures 15 and 17. The 147
  altitude/range points and 95 velocity/time points are not raw radar samples;
  radar uncertainty and independent holdouts remain unavailable, and the
  two-stage inclined flight is incompatible with the current vertical
  single-stage propagator. No mission comparison is admitted.
- Global physical-source admission remains false. The conforming remesh has
  zero independently audited positive-area triangle overlaps and preserves
  the traced characteristic network at tested side counts 4, 32, and 64. Its
  maximum local Euler residuals (`0.0120653`, `0.0366375`, and `0.0379461`)
  fail the `0.01` gate. The independent source-continuation audit also reports
  `0.0181187`; cycle counts 4/6/8 repeat the same per-cell residual sequence,
  so those extra cycles extend the band without locally refining it. The
  free-boundary attempt then stops at its
  first interior shock geometry check. Connected opposite-family support and a
  closed shock/downstream field are still missing. Unique interpolation,
  same-family mesh crossings, ray-origin estimates, synthetic fixtures, and
  refinement trends are not substitutes for physical states or closure.

The separate bounded four-triangle characteristic-field refinement passes
locally at level 2 (45 nodes, 64 cells, maximum Euler residual `0.00816044`,
characteristic and pressure-lineage residuals below `1e-8`, connected
topology, and no positive-area overlaps); level 1 fails Euler at `0.0131876`.
It does not cover the first forward attachment point. The legacy ambient-
attachment fixture still fails at `behind_first_ray`; the exact-Euler
attachment pair has a `0.82%` relative total-pressure mismatch; and exact-
Euler global-field residuals at 9/17/33 samples are `1.1445e-7`, `1.5074e-7`,
and `1.7421e-7`, exceeding the strict `1e-7` assertion. Keep these as
separate blockers and preserve all gates.

These are snapshots, not permanent facts. Refresh them from live Git state and
the current validation manifests before choosing an integration packet or
making a release decision.
