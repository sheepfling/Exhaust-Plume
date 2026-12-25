# Exhaust-Plume product suite master plan v1

See the [2026-12-25 integration record](product_suite_candidate_reconciliation_v1.md)
for the consolidated branch and current verification limits. The queue below
was last reviewed on 2026-12-16.

## Working queue

Use this queue for the next execution cycle. The detailed roadmap owns technical
packets and the completion ledger records results. Owners have not been assigned.
Each packet should record its candidate, scope, checks, outcome, and next gate.

| Order | Work | Done when |
| --- | --- | --- |
| 1 | Review the candidate in contract-sized groups and reconcile the integration base. | Every included path has a recorded decision and the proposed integration has no unresolved conflicts. |
| 2 | Stabilize the local test suite and package checks. | The full offline suite passes on the intended candidate and the installed package passes its smoke checks. |
| 3 | Complete the Visualization contract and evidence review. | Supported views carry units, masks, frames and lineage, and matched held-out comparisons pass. |
| 4 | Review independent Signature and FPA evidence and claim boundaries. | Each product has its own approved evidence and validity domain. Missing or unmatched data remains a blocker. |
| 5 | Prepare the release candidate and run the release audit. | The clean candidate, package, manifest and proposed tag identify the same commit and the audit reports `release_ready=true`. |

Candidate review and evidence intake can proceed in parallel with local contract
checks. Keep research, quick-look and validated lanes separate. Physical-source
admission and production claims remain open until independent review accepts the
required evidence. The pre-integration offline diagnostic recorded 1,759 passes,
336 failures, 10 errors and one skip, so the local suite is still open. External product
acceptance and release readiness are also open. Refresh these figures after the
next full run.

## Delivery checkpoints

Use these checkpoints to decide what can move next. The execution roadmap owns
the detailed queue, and the completion ledger records dated results. Status is
based on the current candidate at `af5e90be` and its uncommitted changes.

| Checkpoint | Next deliverable | Exit evidence | Depends on |
| --- | --- | --- | --- |
| 1. Candidate control | Review branch and worktree changes in contract-sized groups; record include, revise, or exclude decisions. | Every release path has a disposition, the integration base is recorded, and conflicts are resolved. | None |
| 2. Evidence intake | Recover the exact archives and document rights, measurement operators, uncertainty, and held-out splits. | Hash-verified assets and provider-matched comparison plans for each claimed product. | None |
| 3. Visualization | Close the supported result/view matrix and publish examples with units, masks, and lineage. | Local contract checks and matched held-out geometry or feature comparisons pass. | 2 for external acceptance |
| 4. Physical source | Keep solver fidelities separate and resolve the open global closure and refinement gates. | Independent conservation, boundary, entropy, support, and refinement checks pass across distinct cases. Production cell fitting then needs indexed held-out evidence. | None for local research; 2 for measured fitting |
| 5. Signature | Qualify time-varying source, radiation, and ray outputs in their declared domains. | Independent spectral, angular, spatial, and temporal comparisons pass. | 2 and qualified source operators |
| 6. FPA | Qualify the resolved-radiance, optics, exposure, detector, and digitization chain. | Calibrated held-out pixel/count comparisons pass. | 2 and eligible resolved radiance from 5 |
| 7. Release | Decide each product separately, integrate reviewed scope, and verify the package. | All product gates pass and the clean exact-commit audit reports `release_ready=true`; package, manifest, and tag agree. | 1, 3, 4, 5, 6 |

### First execution cycle

1. Refresh the candidate inventory and select one unreviewed contract group.
   Record its paths, decision, and focused checks before moving to the next group.
2. In parallel, verify available evidence and list missing assets and rights by
   provider. Keep unmatched datasets in candidate status.
3. Run the next dependency-ready local packet from the execution roadmap.
   Record commands, results, limitations, and the next dependency in the ledger.
4. Reassess the checkpoint table after each packet. Failed gates stay open.
   Defer integration and release until the evidence supports the exact candidate.

Local contract passes currently support software behavior only. External
acceptance, global physical-source admission, production cell fitting, and
release remain open. No schedule or owner assignments have been established.

This is the program-level plan for finishing the suite. The
[execution roadmap](product_suite_execution_roadmap_v1.md) holds the live
technical queue and next solver packet. The
[completion plan](product_suite_completion_plan_v1.md) holds dated findings,
implementation evidence, and rejected approaches. The
[candidate reconciliation](product_suite_candidate_reconciliation_v1.md)
tracks branch and worktree dispositions. Keep those records aligned with this
plan as work advances.

## Objective

Deliver three complete, independently validated products: standardized
Visualization, physically grounded Signature, and downstream Focal-Plane
Array (FPA). Preserve distinct contracts and solver fidelities. Release only
when the reviewed implementation, validation evidence, package, and release
manifest all identify one clean, exact candidate.

## Product boundaries

| Product | Deliverable | Required evidence for acceptance | Current position |
| --- | --- | --- | --- |
| **Visualization** | Renderer-neutral views for supported plume geometry, fields, regions, slices, projections, paths, time series, and diagnostics. Every result carries units, axes, frame, masks, fidelity, and source lineage where applicable. | Matched, rights-cleared geometry or feature observations; predeclared measurement operators, uncertainty, and held-out cases. | Standard contracts and local galleries have broad coverage. External geometry/feature acceptance remains open. |
| **Signature** | Source-bound spectral outputs queried by wavelength, direction, position, and mission time. Keep spectral radiant intensity, resolved radiance, radial radiance distributions, and band-integrated quantities distinct. | Eligible flow, chemistry, radiation, atmosphere, and ray operators compared with provider-bound spectral/angular/spatial/time observations in the same measurement space. | State replay and a bounded vertical mission propagator pass focused local checks. The propagator has no flight-data validation and is not a qualified vehicle or plume model. No physical Signature comparison is accepted. |
| **FPA** | Compose eligible resolved radiance through camera/optics, exposure, detector, pixels, noise/full-well behavior, and digitization. Preserve separate charge, saturation, and ADC semantics. | Calibrated optics and detector metadata plus held-out measured pixel/count observations; qualify noise, saturation, masks, and digitization. | Synthetic/local operator evidence only. No calibrated FPA provider or measured image/count set is admitted. |

Visualization can display results from multiple fidelity lanes, but a view
does not upgrade the result's physical claim. Signature validation does not
validate FPA, and FPA image formation does not validate its source.

## Fidelity policy

Keep each solver selectable, labeled, and validated on its own evidence. Do
not feed improvements or fitted parameters from a higher-fidelity lane back
into a fast lane unless that change is independently reviewed and validated.

| Lane | Planned role | Promotion ceiling until separately qualified |
| --- | --- | --- |
| Basic shock-cell solver | Fast, optional quick-look/developer visualization utility with simple throat and chemistry controls. Keep it outside the dependable mainline physical-source path. | Engineering geometry and named visual features. No direct ray-transfer or FPA eligibility. |
| Reduced-order shock train and planner | Fast planning, mock, and chain-level exploration. Make reduced status visible. | Reduced-order geometry only; never evidence for a physical shock or production cell chain. |
| Straight or washed integral plume | Separate simple-flow studies with explicit support and assumptions. | Only the products and quantities named by that lane's contract and accepted evidence. |
| Planar/reflected and axisymmetric rotational MOC | Higher-fidelity research lanes with geometry and source limits explicit. | Research until each source, boundary, conservation, entropy, and refinement gate passes. |
| Globally coupled mixed-regime flow | Candidate physical source for production cells and downstream products. | No source admission until the global gates below pass. |

The fast quick-look tool remains useful and easy to run, but it must not
become a hidden dependency for validated Signature or FPA workflows. Public
contracts and result metadata must make lane, assumptions, validity domain,
and claim ceiling discoverable.

## How we will work this goal

Keep this goal active across bounded implementation and evidence packets. At
the start of each packet, refresh the candidate and relevant validation
manifests, then select the next dependency-ready item from the live
[execution roadmap](product_suite_execution_roadmap_v1.md). For that packet,
write down its exact paths, product/API, fidelity lane, expected artifact,
acceptance gate, and dependencies before changing code or evidence.

After the packet:

1. Run its focused checks and inspect the produced artifact or comparison.
2. Record the candidate, changed paths, evidence, outcome, limitations, and
   next dependency in the [completion ledger](product_suite_completion_plan_v1.md).
3. Update the roadmap status and next packet. A failed gate stays failed; keep
   its claim ceiling in place and continue with independent ready work.
4. Keep branch history and worktree changes as separate review scopes. Carry
   only reviewed, dispositioned units toward integration.

Candidate review, eligible data recovery, local Visualization contract work,
and fidelity documentation can proceed while the physical-flow packet is
underway. Production shock-cell fitting waits for physical-source admission;
Signature acceptance waits for its source and operator comparisons; FPA
acceptance waits for eligible resolved radiance and calibrated detector
evidence. Integration and release wait for all three independent product
decisions and a clean exact-candidate audit. This sequence lets the goal make
progress without treating local checks or synthetic data as external product
acceptance.

## Work packages and exit gates

Work one bounded packet at a time. Record its exact candidate, changed paths,
product/API and fidelity scope, acceptance criteria, commands and outcomes,
claim ceiling, and next dependency in the completion ledger.

| ID | Work package | Main deliverables | Exit gate |
| --- | --- | --- | --- |
| **WP0 — Candidate control** | Reconcile committed branch changes and dirty worktree separately; map each path to a product, contract, fidelity lane, and evidence record; settle the integration base and conflict plan. | Reviewed, dispositioned candidate inventory and small integration units. | No unexplained paths; no unmerged index; conflicts resolved in reviewed units; exact source and release scope chosen. |
| **WP1 — Evidence and rights** | Restore exact validation archives; verify archive/member hashes, provenance, source/member rights, units, frames, uncertainty, measurement operators, and disjoint development/validation/holdout splits. Find provider-matched data for every external claim, including FPA. | Reproducible evidence manifest and product-specific comparison plan. | Every observation is admissible and comparable to a named provider in the same measurement space, or the associated claim remains explicitly unaccepted. |
| **WP2 — Visualization** | Finish the standard result/view matrix across supported APIs; provide useful sections, slices, projections, field maps, region/feature views, trajectory/time views, and residual/uncertainty displays. Mark unsupported combinations explicitly. | Stable renderer-neutral API, examples, and provider-specific evaluation bundles. | Contract and rendering checks pass; a rights-cleared, matched, held-out geometry/feature comparison passes for every claimed lane. |
| **WP3 — Global physical flow and production shock cells** | Establish connected, source-owned characteristic support across the fold; solve the responsive shock/front together with its upstream and downstream fields and separate ambient boundary; transport entropy/total pressure; close conservation and boundaries; refine across distinct cases. Then fit production shock-cell chains from admitted sources and eligible indexed measurements. | Admitted physical source, followed by a production cell-chain provider with topology, identity, lengths, uncertainty, termination, and lineage. | Independent boundary, mass/momentum/energy, entropy/total-pressure, support/coverage, distinct-case, and refinement audits pass. Cell fits pass held-out measurements. Until then, keep source admission and production promotion false. |
| **WP4 — Mission evolution and Signature** | Define explicit mission-state advancement and replay. Bind time-varying position, altitude, throttle, propellant/burn state, atmosphere, flow, chemistry, populations, emissivity/absorption, and ray-transfer through versioned operators. Implement or bind a qualified propagator where states must be generated rather than supplied. | Time-indexed, source-bound Signature queries with units, domains, uncertainty, and lineage. | Independent spectral, angular, spatial, and temporal comparisons pass for the declared source and operating domain. Never describe scheduled-state replay as physical evolution. |
| **WP5 — Focal-plane array** | Compose eligible resolved radiance with camera/optics, exposure integration, detector response, pixel mapping, noise, full-well/saturation, and ADC. Add calibrated behavior such as nonlinearity or blooming only when supported by data. | Reproducible image/count outputs and measurement-bound evaluation artifacts. | Calibrated, held-out pixel/count comparisons pass, including required detector and digitization behavior. Synthetic galleries remain software evidence only. |
| **WP6 — Product acceptance, integration, and release** | Make separate accept/reject decisions for VIS, SIG, and FPA. Review and integrate only accepted scope; resolve merge conflicts; update API docs, examples, data policy, manifests, and package metadata. | One clean release candidate, built package, and exact-candidate release audit. | All three product gates pass independently; rights/provenance and package checks pass; manifest says `release_ready=true` for the exact clean `HEAD`; tag and push identify that same commit. |

### Dependency order

```mermaid
flowchart TD
    C[WP0: candidate and contracts] --> R[WP6: integration and release]
    D[WP1: data, rights, operators] --> V[WP2: Visualization acceptance]
    D --> S[WP4: Signature acceptance]
    D --> F[WP5: FPA acceptance]
    P[WP3: admitted physical flow] --> H[Production shock-cell chains]
    P --> S
    S --> F
    V --> R
    H --> R
    S --> R
    F --> R
```

WP0, evidence acquisition, local contract work, and fidelity/utility
documentation can advance in parallel. WP3 is the physical critical path for production cell
fitting and any downstream claim that depends on its flow source. Signature
acceptance needs its own source/operator evidence. FPA acceptance additionally
waits for eligible resolved radiance and calibrated optics/detector data.

The basic shock-cell quick-look solver and reduced-order planner are
cross-cutting utility lanes governed by the fidelity policy above, not separate
promotion stages. Keep their contracts, diagnostics, and claim ceilings
separate from WP3's physical-flow admission and production-cell fitting.

## Execution checkpoints

Use the following checkpoints to decide what can advance. The
[live roadmap](product_suite_execution_roadmap_v1.md) owns current status and
the next packet; the [completion ledger](product_suite_completion_plan_v1.md)
records evidence and failed attempts. A checkpoint closes only when its exit
evidence is recorded for the candidate under review.

| Checkpoint | Work and dependencies | Exit evidence |
| --- | --- | --- |
| 1. Establish the candidate | WP0: review branch and worktree paths in contract groups; reconcile against `upstream/main` and resolve conflicts in reviewed units. WP1: inventory data and rights in parallel. | Every included path has a disposition; exact candidate and integration base are recorded. Data gaps have named owners or remain explicit blockers. |
| 2. Finish local product contracts | WP2: complete the supported view matrix and examples. WP4: verify mission state, time queries and source lineage. WP5: verify detector and digitization contracts using synthetic fixtures. | Focused contract checks and artifacts pass; unsupported combinations and synthetic claim limits are explicit. |
| 3. Admit physical flow | WP3-A/B/C: close terminal conservation, attachment pressure transport, connected support and responsive boundaries. Refine across distinct cases. | Independent conservation, shock jump, entropy, boundary, topology and refinement audits pass together. Otherwise keep the source unadmitted. |
| 4. Qualify products | WP1/2: compare views to matched held-out observations. WP3: fit production cells only from admitted sources and indexed measurements. WP4: qualify evolving flow, chemistry, radiation and ray transfer against matched observations. WP5: follow eligible resolved radiance through calibrated optics and detector measurements. | Separate Visualization, Signature and FPA decisions with units, uncertainty, lineage, holdouts and declared validity domains. |
| 5. Integrate and release | WP6: integrate reviewed scope into `main`, resolve conflicts, reconcile docs and manifests, build and install the package. | Clean exact-commit audit reports `release_ready=true`; package, manifest and tag identify the same commit before push. |

Candidate review, evidence intake and local contract work may proceed while
physical flow is open. At each handoff, record the artifact, commands and
results, claim ceiling, remaining blocker and next dependency. A failed gate
keeps its checkpoint open; it does not stop independent work.

### Immediate next packets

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

## Current baseline — 2026-12-15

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

## Completion criteria

The long-running goal remains active until all of these hold:

1. The current candidate and every path included in the release are reviewed,
   with conflicts resolved against the selected upstream integration base.
2. Product APIs, fidelity metadata, documentation, examples, data rights, and
   package contents agree with their declared support and claim limits.
3. Visualization, Signature, and FPA each pass local contract gates and their
   own held-out external acceptance in the appropriate measurement space.
4. Production flow and shock-cell claims use an admitted physical source;
   approximate, planner, and research lanes retain their separate limits.
5. A clean exact-`HEAD` release audit passes, and the package, manifest, and
   version tag all identify that same commit.

Do not treat a passing local test lane, a candidate dataset, or a successful
package import as product acceptance. Continue the goal in bounded packets,
updating the current status and next dependency after each packet.
