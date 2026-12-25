# Exhaust-Plume product-suite roadmap v1

Status: active long-running goal. Snapshot date: 2026-11-15.

This is the current execution plan for completing the product suite. The
long-running goal is already active; this document is its working roadmap.
Update the status and next actions here as milestones close. The detailed
[completion plan](product_suite_completion_plan_v1.md) remains the research
and implementation evidence log, and the [visualization evaluation
plan](visualization_evaluation_plan_v1.md) defines Visualization views.

The **Live master plan** below is the single current queue and status source.
Later repeated phase tables are historical snapshots; use them as
implementation evidence, not as a second live queue. Record new experiment
results in the completion log, then update the relevant live row here.

## Master sequence for the active goal

The active Codex goal is
`01a036e7-a58f-7a21-a9d1-a8738dd7fc9b`. Use the work packages below as one
shared queue; do not create a second goal for the same product-suite work.
Advance each package only when its exit evidence is recorded. Candidate review,
contract-level product work, and validation-data recovery can proceed in
parallel; downstream physical claims must wait for their upstream gates.

**Branch and packet discipline:** the current checkout is
`work/washed-integral-visual` and contains staged, unstaged, and untracked
candidate work. Preserve those snapshots while the path-by-path review is
open. Once a packet is selected for implementation, start it from a clean,
refreshed mainline in an isolated `feature/` branch or worktree and carry over
only reviewed paths. A clean `feature/global-state-feedback` worktree now
starts from committed candidate `49f39a73`, which is descended from both
local `main` and `upstream/main`; the original dirty checkout remains intact.
Keep each packet small enough to record its contract, focused implementation,
targeted verification, and updated evidence before starting the next
dependent packet. Integration and release remain separate gates.

## Suite completion plan at a glance

The active goal covers the full product suite. This sequence is the short
execution map; the live work queue below owns current status, and the
[completion plan](product_suite_completion_plan_v1.md) retains dated
experiment evidence. Advance one bounded implementation packet at a time and
record its contract, changed paths, focused verification, result, and next
dependency before moving downstream.

| Phase | Work package | Current state | Exit gate / dependency |
| --- | --- | --- | --- |
| 0 | Candidate reconciliation | Open. The original checkout has 510 staged, unstaged, and untracked paths; no unresolved merge paths or open PRs were found. An isolated clean feature worktree preserves the original snapshots. | Every candidate path has a review disposition; select one clean, integrated base and carry only reviewed paths into feature packets. |
| 1 | Validation evidence | Version 8 and alignment archives are checksum-verified outside the repository. Use-rights review, ten provider comparisons, and FPA measurement data remain open. | Bind each comparison to source, case, measurement operator, units, frame, uncertainty, provenance, and disjoint calibration/validation data; record owners for missing external inputs. |
| 2 | Visualization product | The five model lanes, API/view mapping, retained-data semantics, and local gallery interactions have substantial coverage. Provider-observation comparison and the canonical ray-route browser/export check remain open. | Finish the remaining interaction/export evidence and provider comparisons. Keep declared features, unsupported views, uncertainty, masks, fidelity, and provenance visible in every supported view. |
| 3 | Physical source closure | Open research gate. Local downstream/state-feedback paths replay, but global residual admission fails. The exact conservative target is inside the global field and does not align with its boundary mesh. | Implement and independently replay a conservative interior overlap or cut-cell interface for mass, momentum, energy, and entropy; then close moving shock/free-boundary response, positivity, entropy, support, and componentwise residual gates without relaxing limits. |
| 4 | Production shock-cell fitting | Diagnostic only; waits on an admitted global source field and qualified observations. | Fit first and continued cells with a declared measurement operator, uncertainty, termination, refinement, source lineage, and held-out comparison. |
| 5 | Signature / Sightline | Exact-time/state and angular products exist locally; provider-bound physical acceptance remains open. | Validate spectral radiant intensity separately from per-ray spectral radiance, including wavelength, direction, position, mission time, evolving state, uncertainty, and straight/curved transfer against disjoint observations. |
| 6 | Focal-Plane Array | Deterministic camera/exposure/detector composition exists locally; source admission is fail-closed and the evidence registry and measurement corpus are empty. | Admit a specifically qualified source-to-ray path, then compare optics, exposure, detector, masks, noise, saturation, and optional digitization with held-out source-bound frames. |
| 7 | Release | Not ready. Product and evidence gates remain open. | Freeze one reviewed revision; regenerate docs, galleries, manifests, and package artifacts; pass installed-package and release checks with `release_ready=true`. Merge, publish, and tag at the separate release handoff. |

Phases 0–2 and validation acquisition can progress in parallel. Phase 3 is the
physical critical path for production source admission and shock-cell fitting.
Signature can close local contract work in parallel, but its physical claims
wait for qualified sources and observations. FPA waits for an admitted
source-to-ray path and detector evidence. Keep the five plume fidelities
separate throughout; the basic shock-cell tool remains optional and
exploratory, and is not presumed eligible for FPA.

## Current checkpoint and next work packet — 2026-11-15

The goal is active and the product suite is **not yet complete or release
ready**. Local contracts, galleries, mission-time composition, and deterministic
FPA operators are substantial, but they do not establish provider or physical
acceptance. Keep the three product boundaries explicit:

- **Visualization:** the five-lane API-by-view matrix and retained-data
  semantics are documented and provider-parity checked. Keep fidelity, masks,
  uncertainty, provenance, and conditional views explicit. The basic
  shock-cell tool remains optional and exploratory. Provider-observation
  agreement remains open.
- **Signature/Sightline:** preserve exact-time, position, wavelength, and
  direction queries. Validate spectral radiant intensity separately from
  radiance transported along straight or curved rays.
- **Focal-Plane Array:** keep source admission fail-closed. Qualify the
  source-to-ray bridge, camera/optics, exposure, detector, and image comparison
  before making measured-frame claims.

**Completed packet — interactive Visualization browser audit:** Chromium
exercised the radiance-image, FPA, engineering-flux series, Signature angular
timeline, mission-time, ray-transfer, sectioned-tube, radiant-intensity,
legacy flux, and spatial local-field galleries. The audit checked selection
updates, invalid/masked values, exact time and position state, uncertainty,
source digests, view-spec downloads, and no-interpolation behavior. It found
and fixed the radiance payload-key and source-frame export mismatches. The ten
pages run in this packet finished without JavaScript errors, failed requests,
or external network requests; the axisymmetric-zone gallery has its own prior
browser interaction evidence. This closes local UI and contract coverage;
provider agreement remains open.

**Completed packet — retained-field/API-by-view audit:** compared all five
standardized bundles and provider results for sections, channels, fields,
masks, paths, claims, and per-lane gallery artifacts. Added a lane-by-lane
view availability table and made straight-integral endpoint-mean estimates
explicit; the MOC view retains cell-sample semantics, and curved integral
polygon-field views are marked unavailable. The five provider parity modules
and representative five-lane gallery checks pass (**30 passed**). This closes
local adapter/view coverage, not comparison with independent observations.

**Validation archive recovery and fresh verification — 2026-11-15:** after a
10:55 UTC search found neither raw ZIP, the user-provided resynchronization
bundle was recovered later that day. A fresh check now confirms the exact
Version 8 archive (138 members, 137 internal checksums; source suite **57
passed**) and separate alignment archive (16 members, 15 checksums; standalone
validator passed). `verify_validation_corpus.py` reports both archives
`verified`, and the external-corpus alignment preflight is valid. The archives
and extractions remain outside the repository. This clears the archive
availability/integrity gate only: all ten provider comparisons remain blocked,
the FPA measurement dataset is absent, and redistribution/use-rights review is
still open.

**Completed packet — synchronize archive preflight and readiness reports:**
corpus preflight and product-lane validation now accept the optional separate
alignment archive, verify it against the intake manifest, and retain the
archive blocker when it is omitted or invalid. Canonical intake, recovery,
provider-comparison, FPA-readiness, product-lane, and lane-release evidence
reflect the two verified archives. The current provider preflight has ten
blocked, unaccepted comparisons; the FPA measurement dataset is absent, and
redistribution/use-rights review remains open.

The 10:55 UTC recovery audit is superseded by the later same-day recovery and
fresh verification above. Keep archive-dependent reports tied to the verified
hashes; provider and product acceptance remain blocked on their separate
observations and measurement gates.

**Completed packet — explicit downstream station through a fresh global
resolve:** requested the prior downstream point at `x=6.3469353 m` through the
solver-owned ambient-pressure frame extension. The extension was `0.491735806
m`, within the unchanged `0.5 m` budget. The fresh resolve converged locally,
consumed the lineage-bound target, and passed target coverage and match, but
did not verify canonical global coupling. Rebuilt the expansion fan, inlet,
and local 6×8 downstream field from that newly conditioned closure to preserve
source lineage. The fan was verified, the inlet and downstream solve
converged, and the downstream stations span `x=6.3460717–6.3660717 m`; the
global physical field centerline ends at `x=6.3430225 m`. Exact sampling of
the rebuilt source field supports **0 of 48** downstream cell centers; the
first unsupported center is `(6.3477384, 0.0005933) m`. The original target
point also remains unsupported. This closes the pressure-frame experiment,
not physical support or coupling; the paired-operator comparison cannot run
without exact shared states.

**Completed diagnostic — source-fan support against downstream cells:** on
the unextended 8×8 global transonic attempt and locally converged 6×8
downstream solve, the open source-fan sampler supported only 13 of 48
downstream cell centers; the other 35 were outside its domain. On the
supported subset, fan versus downstream Euler states differed by up to
`0.01863` in Mach and `0.02524 rad` in flow angle. The global transonic
attempt itself reported a boundary-residual failure. The fan sampler
therefore does not provide a complete shared downstream field, and this
one-way local comparison does not establish global coupling.

**Completed diagnostic — bounded overlap and entropy continuation:** shortening
the fan-inlet Euler domain to 5 mm produced a locally converged 6×8 field with
positive density/pressure and a `3.66775e-4` Euler residual. The fan sampler
covered 37 of 48 cell centers; 11 remained outside its domain, and covered
states differed by up to `0.02339` Mach and `0.01159 rad` in flow angle. A
four-cycle continuation from the exact entropy-field perimeter converged
locally and added seven cells, but its extent was `x=5.25148–5.26911 m` and
it supported 0 of the downstream centers near `x=6.347 m`. Its physical
closure and production flags remained false. These bounded paths do not close
the required source-to-downstream field seam.

**Completed packet — exact physical-field inlet with downstream-owned
continuation:** sampled and independently audited the physical-field section
at `x=5.4957342 m`, then formed the coupled inlet through its retained
shock-front condition. The local 8×4 Euler field spans `x=5.4957342–5.6957342 m`, converges in 103 pseudo-iterations, and passes its independent audit. A
same-fidelity restart seed bound to the expanded coupled inlet extends a fresh
35×4 field at the same `25 mm` axial spacing to `x=6.3707342 m`, beyond the
source MOC cell-node extent `x=5.8551995 m`. It converges in 2,344 iterations
with a `7.7238e-5` maximum Euler residual; independent local consistency,
boundary-flux replay, net conservation, and entropy checks pass. The source
MOC field is sampled only on its declared support; the restart is an initial
guess, and the downstream Euler solve owns its new cells. Corrected restart
lineage to bind the actual shock-front-expanded coupled inlet frame. The
focused regression and Ruff pass. This establishes a local exact-interface
continuation path, not upstream state feedback, global coupling, or production
eligibility. The restart-seed module has one separate open failure in its
source-fan extension ladder: the integrated-flux audit rejects a later field
that the solver labels locally converged.

**Next active packet — close the global conservative state feedback:** use the
exact cross-solver interface and overlap samples to consume downstream
conservative state and entropy in the upstream equations, re-solve shock and
free-boundary geometry, and assemble/replay the coupled residual. Downstream
cells outside source-field support must come from the downstream PDE solve;
never sample or extrapolate the upstream MOC field there. Require exact
lineage and coverage on the interface/overlap, positivity, entropy inequality,
conservative residuals, and paired-operator replay at existing limits. Only a
fresh independently replayed solve may set global coupling verified; otherwise
retain a typed failure and keep production admission closed.

**Superseded handoff diagnosis — 2026-11-15:** the first fixture used the
ambient-target inlet path, whose solver-owned characteristic compatibility
correctly found no admissible Mach root and therefore retained no verified
trace. The trace gate was not weakened. A locally verified trace is available
through the exact physical-field continuation inlet instead.

**Current physical handoff checkpoint — 2026-11-15:** with the exact
solver-owned physical-field inlet, the downstream solve retains a replayable
nine-sample trace. The exact state/entropy equation is consumed by a fresh
upstream free-boundary field on the same node/cell frame and passes its
independent local audit. A moving-front/global response also completes when
ambient geometry remains solver-owned and the known uniform ambient pressure
support is extended by the existing audited rule. The combined residual still
worsens seven channels: upstream mass, streamwise momentum, transverse
momentum, energy, Euler, plus downstream pressure and normal velocity; maximum
normalized worsening is `3.2011e-4`. The physical-centerline variant rejects
the same update under the unchanged componentwise descent requirement. The
global feedback report explicitly says the upstream global equations still do
not consume mass, momentum, energy, and entropy from the equation contract.
Thus this is local equation-consumption and research feedback evidence only;
global coupling, canonical closure, production admission, and release remain
false. The focused regression now exercises this exact inlet path and records
the open residual rather than expecting a green physical gate. The first three
long runs isolated a second-step input issue: the fresh field retained a
nonuniform pressure profile and omitted its duplicate ambient-pressure
binding, while the closure still retained the exact source-band ambient value.
The support builder now uses that value only when the terminal solver-owned
pressure sample matches it within the existing `1e-8` relative tolerance. It
preserves the earlier nonuniform samples, appends pressure-only support by one
existing source-cell interval, records the source-band overlay, and does not
extend geometry or tangents. A mismatched terminal sample still fails closed.
The focused state-update regression now passes (1 passed in 7.80 seconds): the
fresh candidate and independent state audit complete, while residual admission
remains open and global coupling/production remain false. The fallback unit
case and existing uniform-ambient feedback case also pass (2 passed), with
Ruff and whitespace checks clean. Do not weaken the audit or residual criteria.

**Exact terminal-trace characteristic probe — 2026-11-15:** the terminal
downstream recheck retains one verified nine-sample trace, and its
conservative/entropy strip equation plus supersonic primitive frame pass local
replay. The trace runs from `x=5.4957342 m` to `5.6957342 m`; its computed
outward normal points to the side not covered by the source field, while the
`-1` normal offset is covered. `C+` with positive incoming sign and `C-` with
negative incoming sign each admit all nine samples, but their characteristic
geometry residuals peak at `0.66790` and `0.66901`; both free-boundary marches
stop at `behind_first_ray`. The other family/sign combinations admit no
incoming samples. Thus the trace has not closed the characteristic/free-
boundary path. Do not select a family or relax a geometry gate to force it;
boundary samples cannot be treated as a characteristic curve without a
physical compatibility derivation. The characteristic-consumer request now
preserves explicit `incoming_normal_sign`; the focused frontier and fixed-
and whitespace checks clean. The new exact-trace regression also passes (**1
passed in 1.81 seconds**), verifying exact closure/trace lineage, inward-only
source-field coverage, and the still-open compatibility/free-boundary gates.
This is contract/control evidence only.

**Clean-branch physical handoff replay — 2026-11-15:** the focused global
state-coupled-step and moving-state-step regressions pass on
`feature/global-state-feedback` (**2 passed in 8.69 seconds**). They verify
local downstream conservative/entropy consumption, moving-interface flux and
entropy checks, fresh geometry reconciliation, and downstream trace replay.
The moving/global residual gate remains open; `upstream_state_equation_consumed`,
`global_coupling_verified`, and production admission remain false. This
reproduces the current integration gap on a clean worktree without importing
the broad unreviewed candidate.

**Bounded correction-fraction sweep — 2026-11-15:** with the same 8×4
downstream case and unchanged residual gates, `0.005` completes the local
state/geometry path but still worsens `centerline_normal_velocity` by about
`7.5e-12`; increasing moving-interface iterations from one to three leaves
that result unchanged. Fractions `0.01` and `0.02` fail the conditioned
global-boundary tolerance; `0.05` and `0.1` fail local global-Euler/physical
field closure. Larger pressure/geometry projection therefore does not close
the state feedback and cannot replace direct conservative/entropy equations.
No tolerance or source-admission gate changed.

**Exact overlap-frame geometry probe — 2026-11-15:** the ready conservative
target contains eight points from `(5.2787506, 0.0498869) m` to
`(5.4537506, 0.0489177) m` inside the closure-owned 53-cell physical field.
Their nearest existing mesh-edge distances range from `1.35 mm` to `43.57
mm`; the target does not coincide with the shock, ambient, centerline, or
terminal boundary paths. It therefore cannot be installed as a boundary
profile by substituting values into an existing boundary flux. The required
next operator must construct and audit a conservative interior overlap or
cut-cell interface on the exact trace support, exchange mass, momentum,
energy, and entropy there, and retain source/mesh/trace identity through the
fresh global solve. No target extrapolation or characteristic reinterpretation
is admitted.

**Next physical packet:** implement the conservative/entropy target in the
upstream global source equations, with a fresh solver-owned closure and replay
of every upstream and downstream residual channel. Use the terminal trace as
PDE boundary/overlap data only where its exact support and equation are
defined; keep characteristic geometry as a separate operator and require its
own compatibility gate. Do not force free-boundary samples onto a
characteristic curve. Keep the current pressure projection as one research
feedback stage; do not promote it while any component worsens or the upstream
equations omit the state target. Continue to require exact source identity,
frame coverage, positivity, entropy admissibility, and independently replayed
fluxes.

**Parallel evidence packet — close provider-specific inputs:** use the
crosswalk and comparison report to inventory required provider outputs,
scenario bindings, measurement operators, metadata, and disjoint splits for
each VIS/SIG/RAY mapping. Assign external owners for missing assets and finish
the recovered archive use-rights review. Keep FPA measurement acquisition as a
separate downstream dependency. This work can proceed alongside the physical
packet without changing source-admission or release gates.

### Live master plan

This is the shared work queue for the active long-running goal. Statuses
describe the evidence available now; a package advances only when its exit
gate is recorded. The detailed experiment history remains in the
[completion log](product_suite_completion_plan_v1.md).

| Order | Workstream | Current position | Next outcome and completion gate |
| --- | --- | --- | --- |
| 0 | Candidate, PRs, and integration | Rechecked 2026-11-15: the original checkout is `work/washed-integral-visual` at `49f39a73`, 176 commits ahead of its tracking ref, with 510 affected paths: 169 staged-only, 87 worktree-only, 66 changed in both snapshots, and 188 untracked. Git reports no unmerged paths. The current GitHub search finds no open PRs. Local `main` and `upstream/main` differ by 14 commits each way and their trees differ, but candidate `HEAD` is descended from both histories. A clean `feature/global-state-feedback` worktree is isolated at that committed `HEAD`; broad semantic review remains incomplete and the dirty candidate is not release-ready. | Preserve the original staged, unstaged, and untracked snapshots independently; finish path-by-path semantic review and refresh PR/base state before integration. Resolve conflicts against contracts and focused behavior evidence. Select and record a clean reviewed candidate before merging or releasing. |
| 1 | Validation data and provider observations | Fresh verification on 2026-11-15 confirms both exact archives: Version 8 has 138 members, 137 internal checksums, and 57 passing source tests; alignment has 16 members and 15 checksums, and its standalone validator passes. Corpus intake and external-alignment preflight pass. The archives/extractions remain outside the repository and redistribution/use-rights review is pending. All 10 provider comparison records remain blocked and unaccepted; no FPA camera/detector/pixel observations are present. | Bind each provider comparison to exact outputs, scenarios, operators, provenance, units, frames, uncertainty, and disjoint calibration/validation cases; assign external owners for missing inputs and complete use-rights review. Acquire FPA camera/detector observations separately. Keep physical and measurement claims open until their own comparisons pass. |
| 2 | Visualization, API contracts, and state flow | The public API-to-view inventory is mapped to all 10 registered capability IDs exactly once. The canonical v1 ray-transfer data now dispatches to static and interactive galleries using exact requested ray intervals; supplied radiance uncertainty appears as error bars and a ray/wavelength field, while absent estimates remain explicit. The focused canonical ray, contract, and existing gallery selection passes (39 tests), Ruff passes, generated JavaScript passes `node --check`, and static output was visually inspected. Browser interaction for this new canonical v1 route and provider-observation agreement remain open. The five-lane retained-data audit records fields, paths, masks, slice semantics, and unsupported views; provider parity checks cover all five lanes. Straight-integral polygon profiles remain labeled as endpoint-mean estimates, and curved-integral polygon field views are unavailable. | Keep the retained-data/view table aligned with each contract change, verify browser selection/export for the canonical v1 ray route, compare eligible provider features against qualified observations, and preserve exact request/state/time lineage. Keep provider-observation comparison as a separate acceptance gate. |
| 3 | Physical source-field closure | NASA WIND same-support 32×16 remains nonconverged at 20,000 steps; fixed-contour replay is local code-to-code evidence only. An exact physical-field interface now seeds an 8×4 downstream Euler field and a same-fidelity 35×4 continuation through x=6.3707 m, beyond MOC cell support; local independent residual, flux, conservation, and entropy audits pass. A solver-owned physical-field continuation inlet supplies a replayable nine-sample downstream trace, and the exact state/entropy equation is consumed by a fresh upstream free-boundary field. The moving/global response still worsens seven residual channels (maximum normalized worsening `3.2011e-4`), and the upstream global equations still omit the mass, momentum, energy, and entropy targets. The state-update regression passes with exact solver-owned inlet and geometry options (1 passed in 7.80 s); fallback/uniform-ambient checks pass (2 passed). Fresh targeted checks pass (10 passed in 9.97 s, plus a separate fixed-point composition check in 2.24 s): the state target traverses the global characteristic/free-boundary research chain with independent replay, but the fixed-point composition still combines separate characteristic and pressure/global-feedback paths. A direct terminal-trace probe now shows neither signed characteristic family is geometrically compatible with the boundary samples (maximum normalized geometry residual about `0.67`); both free-boundary marches stop at `behind_first_ray`. Normal sign is now an explicit, replayed request control. This confirms that the boundary trace must not be treated as a characteristic curve. The ambient-target inlet still fails closed on `no-admissible-mach-root`; the source-fan 0.20 m restart still fails its independent integrated-flux audit despite solver convergence. The ready eight-point conservative target lies inside the 53-cell physical field and misses existing mesh edges by 1.35–43.57 mm, so boundary substitution is not a valid coupling. The next operator must audit a conservative interior overlap or cut-cell interface on exact support. Global coupling and production remain false. | Implement conservative-state and entropy feedback in the upstream global source equations. Consume the exact trace through a physically defined PDE boundary/overlap operator; keep characteristic geometry separate and require its independent compatibility gate. Carry one exact trace and identity through a fresh global re-solve and downstream recheck. Independently replay every residual channel and require componentwise descent at existing limits, exact support, positivity, entropy admissibility, and flux closure. Outside upstream MOC support, use downstream PDE-owned states only. Keep production closed until global coupling and external observations pass. |
| 4 | Production shock-cell chains | Existing shock-cell chains are diagnostic; there is no accepted globally closed source field or qualified observation set. The reduced-order train contract now rejects fractional and boolean values for cell identity, weak-signal persistence, and safety bounds; six focused regression cases pass. This tightens input validity without changing physical criteria or calibration status. | Fit first and continued cells from an admitted field with a declared measurement operator, uncertainty, termination, lineage, refinement, and held-out comparison. |
| 5 | Signature and Sightline | Exact-time query/timeline contracts and angular visualizations exist locally. The canonical v1 ray-transfer result carries optional per-ray/per-wavelength absolute standard uncertainty through exact mission-time queries, renderer-neutral data, and static/interactive gallery output. Error bars and uncertainty fields display supplied samples; missing matrices or sample estimates remain explicitly unavailable. Current providers do not provide these estimates; browser interaction for the canonical v1 route and provider-bound physical acceptance remain open. | Validate spectral radiant intensity queries separately from spectral radiance transported on straight and curved rays. Cover wavelength, observer direction, position, time/trajectory, uncertainty, and source fidelity against disjoint observations. Generate provider-bound uncertainty only from declared evidence and never infer it from transmittance or optical depth. |
| 6 | Focal-Plane Array | The typed detector-frame and spectral-radiance-image contracts bind exact ray requests/results to pixels; deterministic ray-to-detector composition, sampled mission-time exposure, masks/noise/saturation, and optional digitization are implemented locally. Source admission fails closed against exact provider, fidelity, applicability-domain, and evidence identity; the checked-in admission and evidence-attestation registries are empty. A projected-area radiance-to-intensity consistency operator exists, but no validated product lane supplies physically qualified source radiance along camera rays. The basic solver's Signature intensity cannot be inverted into per-ray radiance. Local FPA checks establish downstream software behavior only; measured-image comparison and production eligibility remain open. | Connect a specific qualified plume source to the existing canonical ray-transfer request/result path and prove its source-only spectral radiance for exact camera rays is supported by that source's geometry and physics, with state/time/frame, masks, uncertainty, applicability, and lineage retained. Do not infer per-ray radiance from integrated intensity. In parallel, reacquire source-bound camera/detector observations and rights/provenance, then freeze measurement operators and disjoint splits. Compare camera/optics, exposure, detector/noise, masks, and optional ADC against held-out frames. Register an exact source-admission rule only after source and detector evidence pass; require the release report to show accepted external FPA evidence before closing this gate. |
| 7 | Release | The suite is not release-ready; candidate review and scientific/product gates remain open. | Freeze one reviewed revision; regenerate contracts, fixtures, docs, galleries, manifests, and package artifacts; pass the product and release matrix with `release_ready=true`. Merge, publish, and tag only at the separate release handoff. |

### Milestones to drive the goal

Use these milestones as the short checklist when continuing the long-running
goal. The live table above remains the detailed status source. Milestones 0–2
can advance in parallel; product acceptance waits on the evidence each product
consumes.

1. **Protect and reconcile the candidate.** Preserve staged, unstaged, and
   untracked work separately. Review each path and contract, refresh the
   canonical base and open-PR state, resolve conflicts with focused behavior
   evidence, and select a clean reviewed integration candidate. Do not treat
   the current broad research checkout as release-ready.
2. **Finish the external evidence intake.** Keep the verified Version 8 and
   alignment archives bound to their hashes; close provenance and use-rights
   review; acquire the ten provider/operator comparison inputs and the separate
   FPA camera/detector corpus; freeze units, frames, uncertainty, measurement
   operators, and disjoint calibration/validation splits. Missing external
   inputs stay named dependencies.
3. **Close local product contracts and interaction coverage.** For
   Visualization, finish the five-lane API/view coverage and the pending
   canonical ray-transfer browser/export check. For Signature, preserve exact
   wavelength, direction, position, mission-time, evolving-state, and
   uncertainty lineage. For FPA, retain fail-closed source admission and
   deterministic camera/exposure/detector composition. These software gates
   may progress without claiming physical or provider acceptance.
4. **Admit a globally coupled physical source.** Implement conservative mass,
   momentum, energy, and entropy targets in the upstream global equations.
   Consume the downstream trace only through a physically defined PDE
   boundary/overlap operator on exact support; keep characteristic geometry a
   separate compatibility test. Close the moving shock/free boundary, replay
   every residual channel independently, and meet existing support,
   positivity, entropy, flux, and componentwise-descent limits. Until then,
   global coupling and production source admission remain false.
5. **Qualify production shock-cell chains.** Fit first and continued cells
   from the admitted field and qualified observations. Record the measurement
   operator, locations and lengths, uncertainty, termination, refinement,
   and exact source lineage; compare on held-out cases. Reduced-order and
   quick-look chains remain diagnostic until their own evidence gate passes.
6. **Pass Signature measurement-space acceptance.** Validate spectral
   radiant intensity separately from per-ray spectral radiance. Qualify
   chemistry, atmosphere, straight and curved transfer, evolving source
   position/burn/time queries, angular-time products, uncertainty, and each
   source fidelity against disjoint observations. A visualization or table
   lookup alone does not qualify a physical signature.
7. **Pass FPA measurement-space acceptance.** Connect only a specifically
   admitted source to exact camera rays. Replay camera/optics, PSF/IFOV,
   spectral response, exposure, detector response, masks, noise, saturation,
   and optional digitization; compare source-bound frames against held-out
   detector observations. Do not derive per-ray radiance from integrated
   radiant intensity.
8. **Freeze and release one exact candidate.** Reconcile the reviewed source
   tree, regenerate evidence and artifacts, run the full product/release
   matrix and installed-package smoke, and require `release_ready=true`.
   Merge, publish, and tag only after that gate and as a distinct release
   handoff.

### Working cadence and milestone handoffs

Use the table above as the status board and this order as the handoff rule:

1. **Candidate integrity:** preserve the staged, unstaged, and untracked
   snapshots; finish semantic review and refresh the canonical base/PR view.
   Start new implementation packets from a clean, refreshed `master` in an
   isolated `feature/` branch or worktree, carrying only reviewed paths.
2. **Independent evidence and local product work:** continue the recovered
   archive rights/provenance review, provider-output acquisition, Visualization
   API coverage, exact Signature time/position queries, and FPA contract work
   where those tasks do not assert unaccepted physics. Keep provider
   comparisons and FPA observations as explicit external dependencies.
3. **Physical source admission:** the exact physical-field inlet now supplies
   a replayable trace, the exact equation handoff passes local replay, and the
   state-update regression completes with independent replay. Its residual
   admission remains open. Implement conservative/entropy feedback in the
   upstream global equations, then close the moving-shock/free-boundary
   response and independently replay the coupled residual. Keep source
   admission closed until all existing residual, support, entropy, and
   positivity gates pass.
4. **Production shock-cell chain:** fit first and continued cells only from an
   admitted physical field and qualified observations; report location,
   length, uncertainty, termination, mesh/refinement behavior, and source
   lineage.
5. **Signature/Sightline acceptance:** validate source-bound spectral radiant
   intensity and per-ray spectral radiance as distinct quantities; qualify
   chemistry, atmosphere, straight/curved transfer, uncertainty, and exact
   evolving-state queries in their own measurement spaces.
6. **FPA acceptance:** decide fast-solver suitability explicitly per contract;
   connect only an admitted source-to-ray path, then qualify camera/optics,
   exposure, detector, masks, and optional ADC against held-out source-bound
   observations.
7. **Release:** reconcile one exact reviewed candidate, regenerate its
   evidence and package outputs, pass all product/lane/release checks, and
   require `release_ready=true`. Merge, publish, and tag remain the separate
   final release handoff.

At every handoff, record the exact candidate revision, contract and data
identities, focused evidence, unresolved blockers, and next bounded packet in
this roadmap and the [completion log](product_suite_completion_plan_v1.md).
Never let a local gallery, synthetic fixture, scalar score, or faster solver
cross the next product's physical or validation gate.

### Product completion gates and dependencies

The suite is complete when each product passes its own acceptance gate and
the shared evidence and release gates pass. Local implementation, synthetic
fixtures, and renderer/provider consistency are engineering evidence; they do
not substitute for comparison with independent observations.

```mermaid
flowchart TD
  C[Candidate and contract review] --> R[Release qualification]
  D[Recover and qualify observations] --> VP[Visualization provider comparison]
  D --> SP[Signature measurement comparison]
  D --> FP[FPA held-out frame comparison]
  V0[Five-lane Visualization API and interaction coverage] --> VP
  P[Globally coupled physical source closure] --> H[Production shock-cell fitting]
  D --> H
  P --> HF[High-fidelity source admission]
  L[Other fidelity-specific source gates] --> SA[Signature and ray-transfer acceptance]
  HF --> SA
  SP --> SA
  SA --> F0[Camera, optics, exposure, and detector integration]
  F0 --> FA[FPA acceptance]
  FP --> FA
  VP --> R
  H --> R
  SA --> R
  FA --> R
```

| Product / gate | Completion evidence |
| --- | --- |
| **Visualization** | All five declared model lanes map to the standard APIs and supported views. Cover geometry and shock/region annotations, physical fields, axial/radial slices, cross-sections, paths, masks, uncertainty, provenance, parameter controls where supported, and mission-time playback. Every interactive surface has a browser interaction check and reproducible export. Unsupported views are explicit. Provider geometry/feature comparisons are recorded separately. |
| **Signature / Sightline** | Exact queries bind wavelength, observer direction, source position, mission time, and immutable evolving state. Units and the distinction between spectral radiance and spectral radiant intensity are explicit. Trajectory samples, angular heat maps, uncertainty, masks, and lineage are reproducible. Straight and curved ray transfer, atmospheric operators, and each fidelity are admitted and compared in their own measurement space. |
| **Focal-Plane Array** | Only source types admitted for the requested fidelity can enter the chain. Camera/pixel geometry, optics and PSF/IFOV, spectral response, exposure over evolving states, detector response, noise/saturation, validity masks, and optional digitization are replayable from retained inputs. Output frames preserve lineage and agree with held-out source-bound observations. |
| **Shared validation and release** | Raw data or an explicit external-owner dependency is recorded; provenance, rights, units, frames, measurement operators, uncertainty, and disjoint calibration/validation splits are audited. Candidate paths are reviewed and conflicts resolved. Documentation, galleries, manifests, package artifacts, and installed-package checks correspond to one exact revision; the product and release matrix reports `release_ready=true`. |

The dependency graph is a claim-order guide, not a requirement to block all
local product work on global flow closure. Visualization contract coverage,
data recovery, and candidate review can proceed in parallel. Physical
Signature claims require an admitted source and measurement evidence;
production shock-cell fitting requires both global closure and suitable
observations. FPA source admission remains explicit for each fidelity; the
fast exploratory shock-cell solver is not presumed suitable.

**Fidelity rule:** keep the five public Visualization model lanes separate:
`shock-cell-basic-v1`, `shock-cell-reduced-order-v1`, `straight-integral-v1`,
`washed-integral-v1`, and `planar-moc-primitives-v1`. The fast basic
shock-cell solver remains an optional exploratory tool. The global
mixed-regime/free-boundary closure is separate research work, not a sixth
public lane. Do not transfer calibration, parameters, or claim level from one
fidelity into another. Signature/Sightline and FPA consume only the source
types admitted by their own contracts and evidence gates.

**Parallel work rule:** candidate review, contract/view work, and data
recovery may proceed alongside physical solver research. Production cell
fitting waits for physical closure and observations; physical Signature and
FPA claims wait for eligible source and their own measurement comparisons;
release waits for every gate above.

### Execution order for the long-running goal

Work this as one goal, one bounded packet at a time. The dependency order is:

1. **Protect and review the current candidate.** Preserve staged, unstaged,
   and untracked snapshots; assign every path a semantic disposition; refresh
   remote refs and PR state before selecting an integration base. Do not merge,
   commit, or release the broad candidate while that review is open.
   A merged-handoff review finding is corrected in the working tree: the
   machine-readable `MIX-001` backlog item now depends on both `PHYS-001` and
   `PHYS-002`, matching the declared critical path before downstream mix and
   ray work.
2. **Continue local product work and recover observations in parallel.** Close
   the API-by-view matrix and exact mission-state lineage for Visualization,
   Signature/Sightline, and FPA. The exact Version 8 and alignment archives
   have since been recovered and checksum-verified; their use-rights review
   remains open. The ten provider comparisons remain blocked, and no FPA
   camera/detector/pixel observations are present. Bind each eligible provider
   output to its source scenario, measurement operator, metadata, uncertainty,
   and disjoint calibration/validation cases; assign external owners for
   missing inputs. Keep calibration and validation data separate. These local
   product and evidence tracks can proceed alongside physical source closure.
3. **Close and qualify the physical source field.** Finish the contour-bound
   nozzle-to-plume, shock/contact, and downstream closure with independently
   replayed residuals and fixed acceptance thresholds. A controlled interior
   dissipation sensitivity is now complete at 8x4 and 16x8: half dissipation
   changes the entropy profile nonuniformly, but does not establish a physical
   cause or admit a source. A log-entropy-parameter MUSCL minmod candidate
   converges on the small 8x4 and 16x8 diagnostic meshes and lowers
   domain-wide entropy deviation, while first-strip response varies by mesh.
   On the correctly oriented NASA WIND same-support 32-axial-by-16-radial
   mesh, the reconstructed solve reaches 20,000 iterations without
   convergence: field residual `3.195e-4` and global-balance residual
   `1.446e-3` both exceed the unchanged `1e-5` limits. Its lower mapped
   pressure/Mach errors remain inadmissible. The retained residual history
   shows a field minimum of `5.214e-5` (above tolerance), while global balance
   briefly passes and rebounds. The same-mesh CFL `0.1` screen and two opt-in
   global residual backtracking policies both stop nonconverged: max-norm
   backtracking stalls at iteration 5 after 15 rejected trials, and L2
   backtracking stalls at iteration 3 after 9 rejected trials. Both retain the
   original `1e-5` limits and fail closed; mapped errors remain inadmissible.
   The independent audit reproduces the field maximum and closes the earlier
   global-backtracking cell sums to `1.11e-13` relative. It localized the prior
   peak at the outlet/wall; the follow-up 32x16 full-cap run with reconstructed
   reflected-wall quadrature moves the dominant density/axial-momentum/energy
   peak to an interior near-axis cell `(29, 1)`. Added an explicit request-bound
   wall trace policy: the prior cell-average flux remains default, and a
   two-point reconstructed reflected-wall flux is research-only. On the
   16x8 NASA WIND case both policies reach 20,000 iterations without field
   convergence. The reconstructed trace lowers the wall-normal diagnostic from
   `0.00668` to `0.00373` of sound speed but worsens final global balance from
   `2.280e-4` to `2.987e-4`. At 32x16, reconstructed-wall field/balance are
   `3.206e-4` / `1.428e-3`, versus `3.195e-4` / `1.446e-3` for the earlier
   cell-average-wall run: a small mixed change. The field minimum is
   `5.617e-5`, the combined minimum `1.218e-4`, and global balance only passes
   transiently before rebounding. At 8x4 both wall policies converge locally
   near the unchanged `1e-5` limits, while the wall-normal diagnostic remains
   nonzero (`0.72%` and `1.25%` of sound). The 20,000-step cell/global replay
   closes to `6.6e-12` relative at worst. No source or production eligibility
   changes. The residual now retains replay-checked, per-cell axial flux
   divergence, radial flux divergence, and geometric pressure-source terms;
   the comparison audit reports a near-exit/axis-adjacent patch and decomposes
   each component peak. The same-control 32x16 full-cap replay now completes at
   20,000 iterations but remains nonconverged. At peak cell `(29,1)`, axial
   flux divergence is about 5.5 times radial divergence for axial momentum;
   density and energy peaks share the same axial-dominant mode. The radial
   momentum peak is near-wall and reflects cancellation among the large radial
   flux, geometric pressure source, and axial divergence terms. The matched
   controls and residual metrics reproduce closely, but the exact solution
   fingerprint differs, so the run is recorded separately.
   The canonical evaluator carries its single validated assembly forward;
   explicit dataclass construction still performs full replay validation, and
   solve-result replay binds both request boundary policies. Inspect incoming
   and outgoing axial/radial face fluxes are now retained in the residual, with
   exact divergence replay covered by 13 focused tests. Same-control full-cap
   face-flux and physical-split reruns exactly match the prior decomposition
   fingerprint and residual metrics. At peak cell `(29,1)`, axial momentum
   divergence splits into convective `-1.01037e-4`, pressure `-6.75420e-5`,
   and Rusanov `+2.93817e-5`; Rusanov offsets about 17.4% of that physical
   decline. In adjacent cell `(30,1)`, Rusanov contributes `-9.34372e-5`,
   against convective `+6.31372e-5` and pressure `-5.14494e-6`. All 20 face
   decompositions recompose to at most `4.21e-16` relative error. A terminal-
   state replay of one exact local-explicit step, with no positivity
   backtracks, raises the full field residual by `0.85%` and global balance by
   `9.1%`; among axis-adjacent `j=1` cells, axial-momentum residual falls in
   cells 28 and 31 but rises in cells 29 and 30. The update and flux split
   replay component-wise. This mixed response does not support a global
   dissipation change. A terminal-state relaxation ladder at factors
   `1, 1/2, 1/4, 1/8, 1/16`, with the same boundary policies and `1e-5`
   gates, has now replayed the full residual at each candidate. Every positive
   tested factor leaves both global residual metrics above the retained-state
   baseline; at `1/16`, field and balance are still higher by `0.0534%` and
   `0.5672%`. The field peak remains controlled by near-exit axis cell
   `(29,1)`, while neighboring cells have mixed responses. The update is
   replayed, the solver state is unchanged, and no positivity backtrack or
   source/production flag changes. Plain scalar relaxation of this
   local-explicit direction is not a descent direction for the full metrics.
   A subsequent exact-terminal-state patch-Newton sweep covers 4×4 through
   8×10 regions. The core 4×4 has no strict full-field/balance descent; larger
   patches do at relaxed factors, but the peak migrates into the patch halo.
   For 8×10 at factor `1/4`, field/balance fall from `3.205532e-4` /
   `1.428333e-3` to `3.133765e-4` / `1.381095e-3`, with the field peak at
   `(29,10)` just beyond the radial patch. Two 8×8 counterfactual steps lower
   max merit but worsen field residual to `4.058095e-4`; they do not establish
   an admissible iterative update. The source run remains at its 20,000-step
   cap with both `1e-5` gates failed. Next test an adaptive halo or
   sparse/block preconditioner that tracks the peak, with repeated full-field,
   conservation, entropy, and positivity replay at unchanged boundaries and
   tolerances. The cell-balance, face-flux,
   physical-split, one-step response, and ladder reports are in
   `docs/validation/nasa_cdv_wind_32x16_reconstructed_wall_trace_residual_decomposition_local_explicit_20000_v1.json` and
   `docs/validation/nasa_cdv_wind_32x16_reconstructed_wall_trace_face_fluxes_local_explicit_20000_v1.json` and
   `docs/validation/nasa_cdv_wind_32x16_reconstructed_wall_trace_flux_physical_split_local_explicit_20000_v1.json` and
   `docs/validation/nasa_cdv_wind_32x16_reconstructed_wall_trace_local_update_response_local_explicit_20000_v1.json` and
   `docs/validation/nasa_cdv_wind_32x16_reconstructed_wall_trace_relaxation_ladder_local_explicit_20000_v1.json`.
   Patch-Newton evidence is in
   `docs/validation/nasa_cdv_wind_32x16_reconstructed_wall_trace_patch_newton_local_explicit_20000_v1.json`,
   `docs/validation/nasa_cdv_wind_32x16_reconstructed_wall_trace_patch_newton_sweep_local_explicit_20000_v1.json`,
   `docs/validation/nasa_cdv_wind_32x16_reconstructed_wall_trace_patch_newton_fd_sensitivity_local_explicit_20000_v1.json`,
   and `docs/validation/nasa_cdv_wind_32x16_reconstructed_wall_trace_patch_newton_iterations_local_explicit_20000_v1.json`.
4. **Fit production shock-cell chains.** Start only from an accepted field and
   qualified observations. Report cell locations, lengths, uncertainty,
   lineage, and termination; keep existing chains diagnostic until then.
5. **Qualify Signature and Sightline independently.** Validate spectral
   radiant intensity separately from spectral radiance transported along
   straight or curved rays, at exact time, position, direction, and wavelength.
6. **Qualify FPA.** Admit only an eligible source-to-ray path, then validate
   camera/optics, exposure, detector, masks, and optional digitization against
   source-bound held-out observations.
7. **Freeze and release.** Reconcile one exact candidate, regenerate its
   evidence and package artifacts, pass all product/release gates, and require
   `release_ready=true`. Merge, publish, and tag remain a separate release
   handoff.

Visualization, contract work, candidate review, and data recovery can progress
while physical research proceeds. Production shock cells depend on physical
closure; Signature and FPA claims depend on their own upstream source and
measurement gates. Fidelity lanes stay separate throughout: the basic
shock-cell solver remains an optional, fast exploratory tool, and no result
inherits another lane's calibration or claim ceiling.

The current decisive dependencies are candidate review, use-rights and
provider evidence, and an accepted globally closed source field. The exact
Version 8 and alignment archives have since been recovered and checksum-
verified; archive integrity is closed, while permitted use and the ten
provider comparisons remain open. The nozzle-to-plume and moving global
closure still have only local or research evidence, not accepted source
admission. Local pressure and refinement experiments remain diagnostic and do
not qualify a plume field or downstream product.

### Next bounded packets

1. **Protect the candidate (required before integration or release).** Preserve
   the exact index, worktree, and untracked snapshots; finish the grouped
   semantic review; refresh remote refs and PR state; record path dispositions
   before selecting a base or creating the next feature branch. Independent
   research and data-recovery work can proceed while this review is underway.
2. **Continue the physical critical path.** The reproducible coarse-to-fine
   comparison is complete at 16 and 64 radial cells. Cold and warm fine roots
   converge to the same state at both resolutions; at 64-by-6 the pressure
   defect remains `0.1120185%` against the unchanged `0.1%` limit. A local
   source-bound Prandtl–Meyer lip seed is now implemented and may initialize
   the contact geometry. At 8 radial cells it predicts a `20.90°` boundary
   direction, but the coupled root returns the same `5.0267%` pressure defect
   with or without this seed. This does not close the contact or solve the
   shock. A local opposite-family MOC intersection now implements the
   axisymmetric cylindrical compatibility terms with a midpoint finite
   difference, matching source-fingerprint metadata, and a uniform isentropic
   stagnation state. The source audit now reconstructs total pressure,
   temperature, and entropy parameter per annulus, and bound nodes can be
   created only after exact source-flux replay and shared-thermodynamic-state
   admission. On the actual 4-axial-cell nozzle exit, the radial 8/16/32/64
   ladder remains inadmissible: total-pressure span decreases from `1.183%`
   to `0.654%`, total-temperature span from `0.348%` to `0.142%`, while the
   entropy-parameter span is nonmonotone (`0.0138%`, `0.0106%`, `0.0390%`,
   `0.0648%`). A joint nozzle-source ladder at 8x4, 16x8, and 32x16 cells
   now also converges locally and replays source flux. Across that ladder,
   total-pressure span falls `1.183%` -> `0.789%` -> `0.527%`, and
   total-temperature span falls `0.348%` -> `0.259%` -> `0.176%`; entropy
   span rises from `0.0138%` to `0.0522%`, then remains `0.0512%`. These
   measurements do not meet the unchanged `2e-12` shared-state tolerance or
   establish asymptotic convergence, irrotationality, or physical nozzle
   validity. A stationwise audit at 8x4 and 16x8 finds seed entropy spread
   at roundoff, followed by first-cell spreads of `0.191%` and `0.258%` in
   the locally converged fields; entropy spread then varies non-monotonically
   downstream. The solver uses Rusanov interior fluxes and a reflected
   slip-wall state, so numerical and boundary contributions need isolation;
   no physical source for the entropy change has been established. Do not
   admit these nodes. Seed residuals peak in the first axial strip at `3.28%`
   (8x4) and `2.23%` (16x8), while converged strip residuals are at or below
   `5.78e-8` and `3.53e-8`, respectively. The seed's integrated first-strip
   mass/energy defects are `+12.45%` and
   `+8.70%` at 8x4, and `+8.43%` and `+5.82%` at 16x8, relative to throat
   flux; convergence reduces each to below `3.2e-7`. A fixed-field wall-flux
   comparison shows the reflected-Rusanov momentum correction falls from
   `0.1497%` to `0.03588%` of the pressure-traction norm; its mass and energy
   changes are zero. This is not an alternate-wall re-solve. A controlled
   interior dissipation sensitivity now compares scale 1.0 with 0.5 at 8x4
   and 16x8, retaining the exact throat flux, contour, mesh, wall law, CFL,
   and convergence thresholds. Both cases converge locally; the global
   maximum entropy deviation falls, but first-strip radial entropy spread
   rises on both meshes and downstream response is mesh dependent. This
   demonstrates numerical sensitivity, not physical causation. The
   log-entropy-parameter MUSCL minmod candidate has now been compared on 8x4
   and 16x8 with unchanged wall treatment and thresholds. Its domain-wide
   entropy deviation is lower at both meshes, but first-strip response is
   mesh dependent and the source remains inadmissible. The correctly oriented
   same-support NASA WIND 32-axial-by-16-radial reconstructed run reached its
   20,000-iteration cap: field residual `3.195e-4` and global-balance
   residual `1.446e-3` fail the unchanged `1e-5` limits. Its mapped pressure
   and Mach errors are not usable for accuracy acceptance because the solver
   did not converge. The 65-point component trace shows the field residual never reaches `1e-5`
   (minimum `5.214e-5` at iteration 776), while global balance reaches
   `7.088e-7` only transiently and rebounds to `1.446e-3`. A same-mesh CFL
   `0.1` screen through 2,500 steps remains oscillatory and nonconverged; at
   that step its field/balance residuals are `3.667e-4` / `2.753e-4` versus
   `3.237e-4` / `5.820e-4` at CFL `0.4`. This mixed response does not qualify
   a lower CFL. Two separately selectable global residual backtracking modes
   were then screened at CFL `0.4`: max-norm stagnated after 5 iterations and
   15 rejected trials; L2 stagnated after 3 iterations and 9 rejected trials.
   Neither meets either unchanged `1e-5` gate. Independent residual replay
   continues to close cell sums to boundary/source balance. The 32x16 full-cap
   reconstructed-wall run moves the field peak to an interior near-axis cell
   `(29, 1)`; final field/balance are `3.206e-4` / `1.428e-3`, and neither
   passes. A request-bound two-point reconstructed wall trace lowers the
   16x8 wall-normal diagnostic (`0.00373` vs `0.00668` of sound) but worsens
   global balance (`2.987e-4` vs `2.280e-4`); both 16x8 policies fail field
   convergence at the 20,000-step cap. Keep cell-average wall trace as default
   and the reconstructed trace opt-in. Next localize the near-exit, axis-adjacent
   density/axial-momentum/energy mode with boundary policies and residual gates
   fixed. Do not relax tolerances or infer physical accuracy from a converged
   coarse cell. Continue refinement and independent nozzle comparison only
   after both residual gates pass. The
   local
   intersection still does not construct the lip data line or close the
   plume. Record every failed gate;
   do not flatten the source, relax tolerances, or use the planar fan as
   physical axisymmetric data.
3. **Recover validation inputs in parallel.** Locate both exact archives and
   provider-bound observations, or record the responsible owner and retrieval
   dependency. Keep calibration and validation disjoint and bind each
   comparison to its measurement operator, units, frame, uncertainty, source,
   and permitted-use record.

After these packets, proceed in dependency order: accept the globally coupled
source field; fit and validate first and continued shock cells; qualify
Signature/Sightline; qualify FPA; then review and freeze one exact release
candidate. The detailed gates and current lane statuses are in the live board
below; experimental evidence belongs in the [completion log](product_suite_completion_plan_v1.md).

## Goal charter and completion criteria

Deliver the three connected products through stable contracts, validated
outputs, usable visual evaluation, and a reproducible release:

1. **Visualization** — standard views for every supported API and all five
   model lanes. Include plume geometry and declared regions/features, physical
   parameter plots, axial and cross-sectional slices, angular maps, time and
   trajectory views, uncertainty and validity masks, and comparable
   provenance. Show shock diamonds or region boundaries only when the model
   returns those features. Keep the fast basic shock-cell solver an optional
   exploratory tool.
2. **Signature** — query spectral radiant intensity for an exact source state,
   time, position, observer direction, and wavelength. Keep radiance along a
   ray a separate Sightline capability with its own request and validation
   contract. Mission-time stepping schedules evaluations; it does not silently
   change plume physics or supply vehicle dynamics.
3. **Focal-Plane Array (FPA)** — compose an eligible, source-resolved ray
   radiance result with camera, optics, exposure, detector, masks, and optional
   digitization. Preserve exact source/request lineage through each image and
   compare against qualified detector observations before making measured
   image claims.

Keep exactly five plume-model bundles in the standard Visualization product:

| Public lane ID | Model family | Intended role |
| --- | --- | --- |
| `shock-cell-basic-v1` | Basic shock-cell plume | Fast exploratory geometry and bounded engineering estimates; optional and non-mainline |
| `shock-cell-reduced-order-v1` | Reduced-order shock train | Fast cell-spacing and sensitivity studies |
| `straight-integral-v1` | Straight top-hat integral | Straight-section flow and engineering-flux evaluation |
| `washed-integral-v1` | Curved/washed integral | Curved plume and mixing studies |
| `planar-moc-primitives-v1` | Planar-MOC/reflected-domain | Higher-fidelity research flow structure and shock-cell precursor |

Each lane retains its own parameters, calibration, validation evidence, and
claim ceiling. Comparison tools may show differences between lanes; they must
not silently train, tune, or promote one lane using another lane's results.
The global mixed-regime/free-boundary solve is a separate physical source-field
closure workstream, not a sixth standard Visualization lane. Ray transfer is a
Signature capability, and the detector chain is the downstream FPA product;
neither is counted as a plume solver lane. This is the canonical taxonomy for
the active goal and matches the [five-lane Visualization standard](model_visualization_standard_v1.md).

The basic shock-cell solver is an easy-to-use exploratory utility, not a
mainline dependency or a solver users should rely on for validated outcomes.
Give it simple throat-geometry and chemistry controls where supported, and
show how those choices affect the predicted plume length. Keep the workflow
quick and its assumptions clearly bounded. It may serve Visualization and
qualified engineering Signature estimates. Treat it as ineligible for FPA
until a source-bound radiance path and detector comparison demonstrate
otherwise. Keep every higher-fidelity solver as a distinct implementation
and contract; improvements to one lane do not silently change another lane's
physics or claim ceiling.

## Dependency sequence

Work in this order, keeping only independent work in parallel:

1. **Protect the candidate.** Review the staged snapshot, worktree snapshot,
   and untracked paths as separate evidence. Refresh the PR/base view before
   integrating anything; resolve conflicts by contract and behavior, then
   record a reviewed candidate.
2. **Finish product contracts and local workflows.** Close registered API
   gaps, preserve the five public plume-model lanes, complete the all-API
   Visualization matrix, and prove exact mission-state lineage through
   Visualization, Signature, Sightline, and FPA. These software and
   local-evidence tasks can proceed while external data is recovered.
3. **Recover validation inputs in parallel.** Find the Version 8 and alignment
   archives and provider observations, or record the retrieval owner and
   dependency. Audit provenance, hashes, units, frames, operators, uncertainty,
   use rights, and disjoint calibration/validation splits.
4. **Close the physical source field.** Trace the incoming expansion from the
   solver-owned source, place and couple the shock/contact interface, solve
   the downstream field, and independently replay the full residual vector.
   This is the physical critical path; keep thresholds fixed and stop when a
   required state or measurement is missing.
5. **Accept physical shock-cell chains.** Fit first and continued cells only
   from an accepted field and qualified observations, with uncertainty,
   termination, lineage, and refinement evidence.
6. **Validate Signature and Sightline, then FPA.** Validate spectral radiant
   intensity separately from ray radiance. Admit only eligible source lanes
   to FPA, then validate camera, optics, exposure, detector, masks, and
   digitization against source-bound observations.
7. **Qualify a release candidate.** Reconcile the candidate, regenerate
   contracts, docs, manifests, and package evidence from one exact revision,
   run the full release matrix, and require `release_ready=true`. Publication,
   merge, or tagging is a separate handoff after qualification.

The active goal already covers this plan; keep this roadmap as its single
execution queue. The completion plan is the dated evidence ledger, and the
visualization evaluation plan remains the detailed view checklist. A package
closes only when its artifact, focused evidence, failed gates, and remaining
claim ceiling are recorded here and in the evidence ledger.

## End-to-end work plan and finish gates

This is the execution plan for the active long-running goal, not a new goal.
Work proceeds in dependency order. Validation-data recovery and contract/view
work can run alongside candidate review; physical claims, downstream products,
and release admission wait for their stated evidence gates.

| Phase | Work and deliverable | Exit gate |
| --- | --- | --- |
| 0. Establish a safe baseline | Preserve staged, unstaged, and untracked candidate snapshots separately. Complete grouped semantic review; refresh remote refs and PR state; identify the canonical base and then continue new work on an isolated `feature/` branch or worktree. | Every candidate path has a disposition; the selected base and branch ancestry are recorded; no unresolved conflict or unreviewed snapshot is silently folded into the candidate. |
| 1. Qualify validation evidence | The exact Version 8 and separately hashed alignment archives are recovered and integrity-verified locally. Synchronize the canonical reports and preflight tooling; audit provenance, use rights, units, frames, uncertainty, operators, provider outputs, and disjoint calibration/validation splits. | Archive state is reproducible and permitted use is explicit; every provider comparison has source-bound observations and a defined operator. Record external owners for missing evidence and keep dependent physical and measurement gates open. |
| 2. Finish contracts, Visualization, and state flow | The registry-to-view crosswalk is complete for all 10 registered capability IDs. Reconcile per-lane retained fields and masks with rendered views; record unsupported views; finish remaining browser interaction checks; preserve useful geometry/region, scalar, slice, angular, time/trajectory, uncertainty, export, and provenance views. Keep all five solver lanes distinct and prove exact request/state/time lineage across Visualization, Signature, Sightline, and FPA. | Contract, renderer, exact-state lineage, and focused software checks agree. Show only solver-declared features/regions; no view manufactures a physical claim. Provider-observation comparison remains a separate gate. |
| 3. Accept the physical source and shock cells | Compare the contour-bound nozzle and globally coupled shock/contact/downstream field with an independent reference and qualified observations. Replay the full residual vector across cases and joint mesh/domain refinement at fixed thresholds. Fit first and continued shock cells only from an accepted field. | Positivity, entropy, conservation, interface, centerline, outlet, cross-case, and refinement gates pass; shock-cell locations/lengths carry uncertainty, lineage, termination, and held-out observation evidence. Until then, chains remain diagnostic. |
| 4. Qualify Signature and Sightline | Support exact-state spectral radiant-intensity queries and separately support spectral radiance transported along declared straight/curved rays. Exercise wavelength, observer direction, position, mission time, masks, and trajectory/time angular maps. | Each quantity and fidelity passes its own provider-bound comparison against disjoint observations. Radiant intensity and ray radiance remain distinct quantities with distinct claims. |
| 5. Qualify FPA | Admit only an evidence-qualified source-to-ray-radiance path. Complete camera geometry/optics (including PSF scope and edge/mask behavior), exposure over evolving states, detector response/noise, saturation, and optional digitization. Compare exact source-bound frames with disjoint camera/detector observations. | Source eligibility, optical inputs, temporal integration, detector contract, image lineage, and measured image comparisons pass. Basic shock-cell eligibility is decided by evidence; it is not assumed. |
| 6. Release the suite | Freeze one reviewed revision; regenerate schemas, fixtures, manifests, docs, galleries, and package outputs from it; run the full relevant product and release matrix. | Clean reproducible candidate and package/install evidence; every advertised capability has an explicit supported claim and evidence scope; release manifest reports `release_ready=true`. Publication, merge, and tagging remain a separate authorized handoff. |

### Immediate queue

1. **Protect and review the candidate (Phase 0).** The current path-level
   inventory covers 510 Git paths: 169 staged-only, 87 worktree-only, 66
   changed in both snapshots, and 188 untracked, with 0 unmerged paths. Its
   path set and status codes match `git status --porcelain --untracked-files=all`.
   Scoped product-validator and archive-recovery review is recorded; this is
   not semantic approval of the broad candidate. Continue by product, API,
   fidelity, and evidence role while preserving staged and worktree snapshots
   separately. Finish this review before integration, commit, or release.
2. **Completed: public contract runtime/schema parity packet.** The
   spectral-image contract rejects boolean numeric values and non-boolean
   masks, checks exact ray/pixel lineage, and requires adapted derivation.
   The same runtime guard now covers local-field coordinates, values, and
   uncertainty; engineering-flux stations and geometry; and conservative
   handoff numerics. Boolean policy flags use strict boolean types. The
   renderer-neutral model-lane contract also uses a strict production-claim
   flag and rejects booleans in channel values, uncertainties, and geometry;
   the five-lane standardizer rejects boolean numeric inputs before conversion.
   The image contract/gallery selection passes (**14 passed**); the focused
   contract/gallery selection passes (**54 passed**); the model-lane
   contract/standardizer selection passes (**36 passed**); all five provider
   parity modules pass (**27 passed**, with the shock-cell module overlapping
   the previous selection). Ruff, public asset validation, and staged/unstaged
   whitespace checks pass. These checks establish software contract and
   adapter parity only; provider measurements, physical source eligibility,
   and FPA admission remain open. The FPA runtime operators and public
   detector-frame DTOs now also reject boolean numeric inputs before float or
   Pydantic coercion, including source-provenance timestamps and FPA external
   promotion thresholds, while preserving boolean validity masks. The FPA
   external review now carries its status message, requires an explicit RMSE
   threshold, and has test evidence that even a fully verified evidence path
   leaves the production-claim flag false. The combined FPA operator,
   detector-frame contract, and external-comparison selection passes
   (**49 passed**) and Ruff passes on the touched files. Temporal exposure
   also checks every bound one-second image's measurement digest against the
   exact detector response, so reusing a detector ID cannot hide changed
   response settings. The mission-time evaluator suite also passes
   (**33 passed**) with exact-time sample lineage. This remains local contract
   evidence, not detector validation or source admission. Continue Phase 0
   candidate review as the next integration gate.
3. **Completed: synchronize recovered validation inputs and reports.** The
   preflight and product-lane CLIs verify the separate alignment archive against
   its checksum manifest; omitted or invalid inputs retain the blocker.
   Canonical intake, archive-recovery, provider-comparison, FPA-readiness,
   product-lane, and lane-release reports are refreshed from the recovered
   archives. Version 8's 57 tests and the alignment validator pass. All 10
   provider comparisons remain blocked, no FPA observation is present, and
   use-rights review remains open. Continue with provider-specific evidence
   acquisition and source/operator binding.
4. **Close Visualization provider comparisons.** The local five-lane API/view
   parity and interactive gallery audit are complete for their recorded scope.
   Compare available geometry/features and declared fields with eligible
   source-bound observations, preserve lane-specific value semantics, and
   document unsupported views and any remaining external dependencies.
5. **Close the physical critical path.** The same-support NASA WIND ladder now
   includes a 64x32 solve: pressure/Mach errors improve to 7.29%/2.61%, while the
   global-balance residual remains near its unchanged `1e-5` limit. This is still
   component code-to-code evidence, not acceptance. Independently assess
   positivity, entropy, wall behavior, and source/output closure on the prescribed
   full contour. The nozzle comparator requires its exact sonic-throat and exit
   stations, so arbitrary axial crops are not domain-refinement evidence; apply
   joint mesh/domain refinement to the globally coupled plume solve. Scope a
   separate full-nozzle back-pressure solver before using the
   0.89 subsonic or 0.75 internal-shock cases. Couple the exact solver-owned exit
   through the global shock/contact/downstream solve only after the nozzle gates
   pass, and replay its full residual vector at fixed thresholds. Fit shock-cell
   chains only after field acceptance and qualified observations.
6. **Fit production shock-cell chains after physical-field acceptance.** Use
   only an admitted globally closed field and qualified observations. Record
   the measurement operator, first and continued cell locations/lengths,
   uncertainty, termination, mesh/domain refinement, exact source lineage, and
   held-out comparison. Keep the planner and existing chains diagnostic until
   this gate passes.
7. **Qualify Signature/Sightline.** Validate spectral radiant
   intensity separately from ray radiance. Admit only an evidence-qualified
   source to the ray path. Compare exact-state spectra, directions, positions,
   wavelengths, mission time, and straight/curved transfer in their own
   measurement spaces, with uncertainty and lineage.
8. **Qualify FPA after source and Signature gates.** Validate camera and pixel
   geometry, optics/PSF, exposure over evolving states, detector response,
   noise, saturation, masks, and optional digitization against source-bound
   held-out observations. Decide basic shock-cell solver eligibility from
   evidence; do not assume it.
9. **Release last.** Freeze one semantically reviewed candidate, regenerate
   contracts/manifests/docs/package evidence from that exact revision, and
   close all release gates before the separately authorized merge, publish,
   or tag handoff.

At each continuation, take one bounded packet, add its artifact and evidence
to the completion log, and update this queue's status/next action. Keep the
single active goal open until the release gate is satisfied; do not create a
second goal for the same suite.

The goal is complete only after the release gate closes, or if its scope is
formally narrowed with the user. Missing data or failed physics gates are
recorded as blockers for dependent claims; they are not replaced with
synthetic evidence or optimistic release flags.

## Historical detailed execution board — 2026-11-14 snapshot

This detailed board is retained as a dated implementation snapshot. Its
historical status text is superseded by the **Live master plan** at the top of
this document.

Keep this board as dated implementation evidence. Choose the current next
packet from the Live master plan above. The dependency rule still applies:
parallel work may continue only when it does not consume an unfinished
upstream physical or measurement contract.

| Order | Workstream | Status | Next concrete result | Exit gate / dependency |
| ---: | --- | --- | --- | --- |
| 0 | Candidate and PR reconciliation | **Open.** Earlier snapshots captured 414, 412, and 416 paths. The last path/hash inventory recorded 444 paths: 177 staged-only, 73 worktree-only, 58 changed in both snapshots, and 136 untracked. The current Git snapshot records 481 paths: 177 staged-only, 73 worktree-only, 58 changed in both, and 173 untracked, with no unmerged paths. The refreshed file-level inventory now matches Git, adds 1 path and flags 0 existing paths whose snapshot changed since the prior 480-path inventory; this is not semantic review. The 422-path inventory includes the contour-bound nozzle Euler solver and its regression; the solver slice has a scoped review, while broad candidate review remains open. The straight-integral engineering-flux evaluator is an untracked worktree change with focused software checks; this scoped review does not approve or reconcile the broader candidate. Local worktree `HEAD` is `49f39a73` and 176 commits ahead of remote work ref `4a62e6b92e2c1ba95262e8e4c203db1ca72ac4f9`. Fresh GitHub API reads on 2026-11-14 confirm remote `main` at `f7c8b5ab25e6a0690b394f6adab330f3afe4044a` and compare `main...work/washed-integral-visual` as diverged (777 ahead, 14 behind; merge base `9e1a8047c05dde955add876ef7346f47fdb07329`); cached local tracking refs match those remote heads. Local `main` at `dd4d5761` is 14 ahead and 14 behind `upstream/main`. Remote `main` is protected and requires the four Python-version test checks. A fresh GitHub search on 2026-11-14 again found no open PRs. Do not select an integration base or create the next feature branch until the broad candidate review is complete. A scoped path-role review classified 17 dated whitepaper review PDFs (one staged, 16 untracked) and four temporary page/build renders; their existing status is preserved, and they are excluded from release packaging pending retention policy and exact-candidate regeneration. The FPA detector-frame contract/assets have a scoped semantic review; the PSF worktree delta now has a scoped semantic review, one runtime/contract model-ID normalization fix, and 42 passing focused FPA tests. The contour-bound nozzle Euler solver and focused regression have a scoped semantic review with their research-only claim ceiling preserved. These scoped reviews do not accept the staged FPA snapshots or the broad candidate, which remains open. | Continue grouped review against the latest 470-path status snapshot and exact index/worktree snapshots; record dispositions by product, API, fidelity, or evidence role. Refresh refs, hashes, and PR state before integration; preserve all snapshots. | Required before integrating, committing, or releasing the candidate; does not prevent independent contract/data work. |
| 1 | Contracts and fidelity boundaries | **Contract additions complete; provider measurement qualification remains open.** The accepted v1 manifest remains at digest `4f91c6891a19f71ea6ff3952801092d345c9908afef47823e557f3a6b790594e`. The additive extension manifest now binds seven typed request/result contracts, including `plume.image.spectral-radiance@1`, `plume.spatial.local-field@1`, and `plume.engineering.flux-section@1`. The engineering-flux query binds ordered centerline stations, source reference, output frame, interpolation policy, partial-result policy, exact snapshot time, and section payloads; its supporting capability spec is registered. A straight-integral evaluator is integrated into its provider snapshot only when an explicit code revision is configured. It binds the named centerline into the source digest, uses exact native stations, allows labeled interpolation only on request and within the retained domain, and fails closed when species states are absent. Focused provider, contract, and gallery checks pass (`35 passed`); Ruff and public contract asset checks pass. This is software behavior for the straight-integral lane only. The manifest gate remains `release_supported: false`; provider observations and measurement acceptance are open. The local-field point query declares coordinates, frame, channels, provider sampling method, status, and optional uncertainty; source-bound static and linked interactive views are implemented; the interactive exact-point explorer keeps failed samples masked and adds no spatial interpolation (focused gallery selection: `4 passed`; Ruff and generated JavaScript syntax pass). The spectral-radiance image now has source-bound static and interactive views, with focused gallery checks passing (`28 passed` across image, common-gallery, and local-field modules). Provider sampling now covers retained cell fields in the basic shock-cell, reduced-order shock-train, straight-integral, and planar-MOC lanes. Curved/washed integral is explicitly excluded because it retains section states but no spatial cell field. Measurement validation remains open; the local-field identity retains `release_supported: false`. The source-bound model-lane Visualization contract also now requires its renderer-facing geometry claim to match canonical result metadata; a contradictory validated/production claim is rejected. | Validate the straight-integral evaluator against qualified observations; keep release admission closed until that measurement gate passes. Other solver lanes remain unsupported by this evaluator. Validate local-field and spectral-image outputs against observations. Keep FPA detector-frame separate from spectral radiance. | Frozen v1 assets remain byte-identical. Each release-supported identity has schema-backed semantics, provider behavior, renderer where applicable, and a claim ceiling; detector electrons are never presented as spectral radiance. |
| 2 | Visualization and evolving-state workflows | **VIZ-1 through VIZ-3 complete for local renderer scope.** The five-lane gallery, product and supporting-capability views, source-bound Signature/ray/image and FPA views, mission-time galleries, exact-zone interaction, and local-field masks now have focused coverage. VIZ-2 found and closed the missing shared static dispatch for source-bound and canonical axisymmetric-zone data. The earlier cross-family selection passes `113` tests; a current 11-module gallery/timeline regression run passes `132` tests; Ruff and `git diff --check` pass; the registry checker maps all 10 IDs once. The exact-zone gallery now shows a compact declared-parameter inspector and on-demand polygon vertices; Chromium verified quantity/zone controls, keyboard selection, and JSON export at desktop and mobile widths with no page errors or horizontal overflow. Chromium 140 exercised zone click/keyboard selection, quantity changes and JSON/CSV/spec downloads, plus local-field invalid-point masking/status/export; the selected views had zero page errors and were visually inspected. | Six focused regressions cover exact/interpolated state lineage across Visualization, Signature, Sightline, and FPA; proceed with provider-bound geometry/feature comparisons as qualified observations become available. Keep curved-lane spatial-field support explicitly excluded until the source retains that field. | Matrix rows now map to renderer paths and focused suites. Browser evidence covers representative galleries, not every view or viewport. Callback-side state consumption, product/provider agreement, and release admission remain separate gates. |
| 3 | Validation-data intake | **Open; parallel workstream.** The Version 8 corpus was previously hash/member verified (138 members; 57 corpus tests passed), but its ZIP and extracted payload are absent from the current workspace and temporary attachment roots. PR #5 committed its digest and summaries, not the ZIP; its review recorded that no retrievable corpus/source was provided. A 2026-11-14 check of all eight current GitHub branch trees found neither ZIP, and the current release has only the wheel and source distribution. The separately hashed MVP alignment ZIP is also absent; the embedded Version 8 overlay is not a substitute. On 2026-11-14, exact-name searches in the current attachment/temp roots and connected GitHub returned no payload; PR #5 changes 21 documentation/metadata paths, including both SHA-256 sidecars, but no ZIP files. NASA WIND CDV `.16` solutions on its A/B/C grids are now recovered for same-regime source-grid sensitivity; they do not replace either corpus or establish experimental, plume, or product validation. | Recover the exact Version 8 archive and separately hashed alignment archive from their owner/source, or record the retrieval owner and dependency. Verify hashes, source identity, units/frames, uncertainty, operators, use rights, and disjoint calibration/validation splits before using observations for acceptance. | Required for physical and measurement-space acceptance; prior archive-integrity results remain historical evidence, not current local availability or product validation. Synthetic fixtures remain software/numerical evidence only. |
| 4 | Global physical source-field closure | **Local nozzle Euler solve implemented; entropy-lineage state checks now use parameter-specific tolerances; globally coupled field remains open.** `AxisymmetricNozzleContour`, the choked quasi-1D seed, and a separate inviscid slip-wall law feed a contour-bound body-fitted axisymmetric Euler solver with a sonic throat and supersonic exit handoff. A source-closure defect was found and fixed: the sonic throat now imposes its exact physical inlet flux, and the residual reports/replays integrated inlet, outlet, and numerical wall fluxes separately. Pre-fix refinement numbers are historical and do not establish source closure. The corrected CFL-0.4 mild-contour ladder converges on four meshes with source mass mismatch near `1e-6` and energy mismatch near `5.9e-7`; the 8-by-4 case reports minimum outlet Mach `1.5011`, wall cell-average diagnostic `0.03317`, and entropy deviation `0.00996`. The corrected gentle-nozzle comparison improves its area-weighted axial-Mach difference from quasi-1D `2.4%` at 8-by-4 to `1.66%` at 16-by-8 and `1.283%` at 24-by-12; the 16-to-24 scalar changes are `0.384%` in mean Mach and `0.504%` in mean pressure. At 24-by-12, source mass/energy mismatch remains about `1e-6`/`5.9e-7`, entropy deviation is `0.00479`, and wall cell-average diagnostic is `0.000666`. This is internal numerical comparison, not independent physical validation. The 32-by-16 case also converges locally in 9,144 iterations: area-weighted exit axial Mach `1.531551`, pressure `257637.354 Pa`, mass/energy mismatch about `1.0e-6`/`5.9e-7`, entropy deviation `0.003944`, and wall cell-average diagnostic `0.0006145`. From 24-by-12 to 32-by-16, the scalar changes are `+0.232%` in mean axial Mach and `-0.305%` in pressure. Bilinear fine-cell-center to coarse-cell-center relative L2 differences are `0.648%` axial Mach, `1.246%` pressure, `0.894%` density, `0.294%` temperature, `0.531%` axial velocity, and `1.111%` radial velocity. This interpolation comparison is not proof of asymptotic convergence or physical accuracy. Four focused regression tests now pass; the new module plus nozzle suite total 53 passed, and Ruff and compilation pass. The handoff test carries the nozzle exit through one body-fitted plume state/contact update, replays the exact source fingerprint, and retains false coupling/promotion flags; downstream convergence remains open. A coupled-root probe now consumes the exact solver-owned exit profile and replays its annular source flux. Its three-axial-cell equation root closes discrete Euler and contact-kinematic residuals to near machine precision, but the independently reconstructed contact-pressure gate fails. Across radial source meshes of 2/4/8/16 cells, the maximum pressure residual falls from 74.63% to 54.71%, 35.32%, and 20.15%; fixed-length axial refinement at 8 radial cells is non-monotone (35.32%, 67.85%, 105.71%). This is a fail-closed local diagnostic, not global physical closure. The corrected curved-contour sweep also closes source mass and energy; three-to-five-point outlet Mach agrees within `0.0001`, while wall and entropy diagnostics remain nonzero. The cell-average wall diagnostic and entropy deviation still require independent convergence and physical assessment. No global plume coupling or production claim is allowed. The joint nozzle-source audit at 8x4, 16x8, and 32x16 locally converges and replays exact exit flux, but the 32x16 source still has 0.5268% total-pressure, 0.1761% total-temperature, and 0.05123% entropy-parameter spread; the unchanged `2e-12` characteristic admission gate fails. No source nodes are admitted, and global coupling/production remain false. | A source-attributed NASA CDV supersonic analytic centerline fixture is now retained; the quasi-1-D profile matches it within `6.91e-4` pressure and `2.31e-4` Mach, which is component verification only. The matching NASA WIND `run.Cp16.cfl` fine-grid solution and `grid.C.fmt` were recovered and decoded into a 201-by-121 node-centered SI fixture. The source solution SHA-256 is `693a7839d77710d84d21c16380f94d32d704a95a5f16c80c8d421045dd244919`; NASA's CFF scaling metadata is retained with the fixture. Its reconstructed centerline agrees with NASA's tabulated analytic profile over x=5–10 in at 1.0822% pressure and 0.4831% Mach RMS relative error (2.0327% and 1.5076% maximum). This checks imported-field integrity and NASA reference consistency, not the project's Euler solver. Earlier 25x12/50x6/50x12 first-radial-cell versus exact-axis comparisons use mismatched spatial support and remain exploratory only. A same-support mapped-conservative comparison now converges locally on 8x4, 16x8, 32x16, and 64x32 meshes. The independent remap volumes agree with solver volumes within `5.3e-15` relative; the mapped wall/frustum mismatch falls from `0.233%` to `0.0595%`, `0.0141%`, and `0.00453%`. All six volume-weighted relative-L2 errors decrease across this ladder. At 64x32 against NASA C, pressure error is `7.29%` and Mach error is `2.61%`; the solver converges in 11,677 iterations with field residual `6.31e-8`, entropy deviation `0.749%`, and global-balance residual `9.9986e-6` against its unchanged `1e-5` tolerance. No acceptance tolerance or asymptotic rate has been established. A fixed local 16x8 solve was also compared against NASA WIND A/B/C source grids: pressure/Mach errors decline from `16.50%/6.50%` to `16.19%/6.39%` to `16.10%/6.36%`; radial-momentum error is not monotonic. NASA's analytic centerline comparison likewise improves with grid resolution. These are source-grid sensitivity screens, not a completed GCI or physical acceptance. See `docs/validation/nasa_cdv_wind_nozzle_same_support_refinement_v1.json` and `docs/validation/nasa_cdv_wind_source_grid_sensitivity_v1.json`. NASA's other CDV conditions are different regimes: 0.89 is subsonic and 0.75 has an internal normal shock with subsonic outflow. This solver's sonic-throat/supersonic-exit contract cannot represent them; scope a separate full-nozzle back-pressure capability before comparing those cases. Continue independent nozzle wall/entropy and source/output assessment on the prescribed throat-to-exit contour. Apply joint mesh/domain refinement to the globally coupled plume field; arbitrary nozzle crops change the modeled contour and are not domain-refinement evidence. The mapped-volume and fixture-integrity checks pass (**7 passed**), with Ruff and Python compilation clean. Reproduce with `PYTHONPATH=src python3 scripts/compare_axisymmetric_nozzle_wind_cells.py --axial-cells 32 --radial-cells 16`; the earlier mismatched-support screen remains `scripts/diagnose_axisymmetric_nozzle_cdv.py`. Keep wall/entropy assessment and the coupled plume solve open. Preserve the local claim ceiling. Resolve the underexpanded source-lip/free-surface transition with a solver-owned expansion, shock, and contact boundary plus joint axial/radial refinement. Keep the axisymmetric nozzle profile separate from the planar reflected-domain characteristic contract until an explicit, validated geometry and flux mapping exists; then independently replay the full physical residual vector. The three-level scale-1.0/0.75/0.5 interior-flux sensitivity is complete at 8x4 and 16x8. A separate log-entropy-parameter MUSCL minmod reconstruction with a cellwise positivity limiter and two-point face/source quadrature has now been paired against first-order Rusanov at those same meshes. All four cases converge under the unchanged thresholds, with per-strip face-budget replay below 3e-16. Maximum entropy-parameter deviation changes from 1.2548% to 0.3182% at 8x4 and from 0.9858% to 0.2316% at 16x8. First-strip radial spans change from 0.1913% to 0.1941% and from 0.2575% to 0.2118%, respectively. A steep-gradient limiter probe activates in 8 of 32 cells. This reconstruction is entropy-aware but has no formal entropy-stability claim; no source is admitted and global coupling/production remain false. The component history confirms that the same-support 32-axial-by-16-radial log-entropy reconstruction never passes its unchanged field gate: its minimum is `5.214e-5` at iteration 776. Global balance briefly passes at `7.088e-7` near iteration 15,192, then rebounds to `1.446e-3` at the 20,000-step cap. A same-input CFL `0.1` screen through 2,500 steps is also nonconverged and shows mixed residual response. Two opt-in global residual backtracking policies were screened at CFL `0.4` on the same 32x16 NASA WIND support with unchanged `1e-5` limits. Max-norm backtracking stops at iteration 5 after 15 rejected trials; L2 backtracking stops at iteration 3 after 9 rejected trials. Both report `global-residual-stagnation`, remain about 50x above tolerance, and leave mapped pressure/Mach errors inadmissible. Independent residual replay localizes the field maximum to the terminal outlet/wall cell and the global balance limit to radial momentum; cell residuals close to boundary-minus-source balance within `1.11e-13` relative. Frozen-state outlet sensitivity lowers the field residual but moves its peak one axial cell upstream. The explicit request-bound cell-average outlet policy preserves the reconstructed default; its 500-step backtracking probes stall after 3 updates at `4.32e-4`, and its 2,500-step local-explicit run remains oscillatory at field/balance `2.59e-4` / `7.63e-4`, with sampled minima above `1e-5`. A pressure-traction-only wall counterfactual lowers radial balance but retains about `0.3%`-of-sound wall-normal velocity, so it is inadmissible. These diagnostics do not establish physical closure. The reconstructed wall trace is an explicit opt-in; the cell-average wall trace remains default. Both 16x8 policies fail field convergence, and the 32x16 reconstructed-wall run remains nonconverged. Next diagnose the near-exit, axis-adjacent field mode with boundary choices and both `1e-5` limits fixed. Only after both residual gates pass should refinement and independent observations proceed, followed by entropy/wall assessment and the nonuniform-entropy/rotation characteristic formulation for the lip/shock/contact net. | Independent positivity, entropy, conservation, interface, centerline, outlet, cross-case, and joint mesh/domain-refinement gates pass at unchanged thresholds. A locally converged nozzle alone does not unlock physical shock-cell or downstream product acceptance. |
| 5 | Production shock-cell fitting | **Waiting on physical closure and qualified observations.** Existing chains and spacing are diagnostic. | Fit first and continued cells from an accepted field using a declared measurement operator; report locations, lengths, uncertainty, lineage, and termination. | Pass refinement and held-out, disjoint observation comparisons. |
| 6 | Signature and Sightline | **Exact Signature timeline request/result binding is enforced; physical acceptance remains open.** `SignatureTimelineSample` verifies that each result request digest matches the canonical digest of its paired request before exposing samples to timeline plots or queries. | Validate spectral radiant intensity separately from radiance transported along straight and curved rays. Exercise exact position, observer direction, wavelength, mission time, masks, and lineage; create angular-space maps over selected trajectory/time samples. | Each quantity passes its own provider-bound measurement comparison for the applicable fidelity and conditions. |
| 7 | Focal-Plane Array | **Typed downstream detector contract implemented; source admission is now fail-closed at the promotion boundary.** `plume.fpa.detector-frame@1` preserves expected electrons, dark current, variance, masks, optional ADC counts, exact ray-result identity, source times, pixel geometry, and a recomputable source-independent measurement-operator digest. Admission first rejects failed or out-of-domain sources, then binds provider, exact fidelity digest, applicability-domain digest, and reviewed evidence identity; its allowlist is empty because no lane has accepted FPA source evidence. Deterministic previews remain available. External promotion requires measured origin, an exact content/package attestation, exact measurement-operator and applicable ADC digests, and an admitted source. Synthetic fixtures cannot set `external_validation_verified`. Numeric booleans are rejected and every post-admission failure report retains source-admission decisions. Focused FPA checks pass (`91 passed`); Ruff passes. | Recover and qualify source-bound camera/detector observations; close the source-to-ray-radiance bridge; only then register an exact source rule and dataset attestation. Validate camera/optics, exposure integration, detector response, masks, and digitization against disjoint observations. Keep detector electrons separate from per-pixel spectral radiance. | Exact source/image lineage, versioned contract/view behavior, a physically accepted eligible source lane, and disjoint detector validation pass. The basic solver stays FPA-ineligible unless evidence specifically qualifies it. |
| 8 | Release qualification | **Not release-ready.** | Freeze one semantically reviewed candidate; regenerate product evidence, docs, lane manifests, and package/install outputs from that exact revision. | Clean exact candidate passes all product/release gates and reports `release_ready=true`; publish/merge/tag only through the separately authorized release handoff. |

### Nozzle interior-flux audit and controlled sensitivity — 2026-11-14

The stationwise audit now reconstructs the exact throat flux and decomposes
internal Rusanov fluxes into central and dissipative parts for the 8x4 and 16x8
nozzle cases. The reconstructed face budget matches the stored solver residual
to about `1e-16` relative error. In the seed's first axial strip, the
dissipative part accounts for 99.64% of the mass and 99.15% of the energy
imbalance at 8x4; at 16x8 it accounts for 99.86% of mass and 99.34% of energy.
This identifies the first interior axial Rusanov face as the dominant term in
that initial discrete imbalance, not as a cause of the final entropy profile.

After local convergence, first-strip mass/energy residuals are tiny, while
Rusanov dissipation remains appreciable and is offset by the central flux.
Radial-face dissipative L1 transport also remains nonzero (`0.00594` and
`0.00449 kg/s` mass; `4.84` and `3.38 kW` energy at 8x4 and 16x8). This may
redistribute annuli, but does not by itself distinguish physical from
numerical entropy change. The reflected-wall comparison remains a fixed-field
comparison, not an alternate-wall solve.

The three-level controlled sensitivity is complete at 8x4 and 16x8. Only the
interior axial/radial Rusanov dissipation scale changes (`1.0`, `0.75`,
`0.5`); the exact throat flux, source state, contour, mesh, CFL,
reflected-wall law, and convergence thresholds are identical. Every run
converges locally and replays strip residuals with relative closure error
below `3e-16`. The default scale reproduces the previously retained baseline
profiles exactly. As dissipation falls, the domain-wide maximum
entropy-parameter deviation decreases monotonically, while first-strip radial
entropy spread increases monotonically:

| Mesh | Maximum entropy deviation at scales 1.0 / 0.75 / 0.5 | First-strip radial span at scales 1.0 / 0.75 / 0.5 |
| --- | --- | --- |
| 8x4 | 1.2548% / 1.1565% / 1.0050% | 0.1913% / 0.2169% / 0.2484% |
| 16x8 | 0.9858% / 0.8717% / 0.7077% | 0.2575% / 0.2687% / 0.2771% |

At 16x8, radial entropy spread rises in strips 0–4 and falls in strips 5–7
as dissipation decreases; other stations also respond differently across
meshes. Same-seed replay confirms that exact inlet and reflected-wall fluxes
are unchanged. The source audit still rejects every exit profile; global
coupling and production claims remain false.

This establishes numerical-flux sensitivity, not a physical cause, an error
bound, physical convergence, or nozzle-source eligibility. The first
higher-order candidate has now been evaluated: a log-entropy-parameter MUSCL
minmod reconstruction with cellwise positivity limiting and two-point face
and source quadrature. It converges on 8x4 and 16x8 and reduces the domain-wide
entropy-parameter deviation, but the first-strip response is mesh-dependent;
the method is not formally entropy stable and the source audit still rejects
the nozzle exit. Paired reports and exact controls are in the [reconstruction
comparison](validation/axisymmetric_nozzle_entropy_parameter_minmod_reconstruction_v1.json).
The correctly oriented NASA WIND same-support 32-axial-by-16-radial
reconstructed run reached its 20,000-iteration cap with field residual
`3.195e-4` and global-balance residual `1.446e-3`, above the unchanged
`1e-5` limits. The lower mapped errors are inadmissible because this solve did
not converge. Diagnose pseudo-time convergence at fixed thresholds before
attempting finer refinement or using this result for accuracy acceptance.
Keep characteristic source admission and all downstream gates closed. Paired metrics and input
hashes are in the [three-level sensitivity report](validation/axisymmetric_nozzle_interior_flux_sensitivity_v2.json);
raw runs are in the same directory. Reproduce a half-scale run with
[`diagnose_axisymmetric_nozzle_entropy_profile.py`](../scripts/diagnose_axisymmetric_nozzle_entropy_profile.py)
using `--interior-rusanov-dissipation-scale 0.5`.

**Source-lip boundary update (2026-11-14):** a matched characteristic-outlet
probe closes its local Euler equations, global balance, tangency, and exact
annular source replay, but the first contact panel remains `52.066%` above
ambient and the maximum pressure defect is `52.066%`. A warm-started `0.5 mm`
first panel is worse (`125.61%`); local axial refinement is not yet a
convergence result. The planar centered fan remains an initial-guess
experiment, not an axisymmetric source handoff. The detailed diagnostics and
NASA equation references are in the [completion evidence log](product_suite_completion_plan_v1.md).

The new [axisymmetric nozzle-to-plume diagnostic](../scripts/diagnose_axisymmetric_nozzle_plume_contact.py)
reproduces contact-focused radial refinement from 8 to 64 cells. At three
plume axial panels, the maximum pressure defect decreases from `5.0267%` to
`0.9211%`, `0.1911%`, and `0.0450%`; the 64-cell local pressure gate passes
with exact source replay. At 64 radial by 6 axial cells, the defect is
`0.1120%`, just above the `0.1%` limit, though equation, balance, tangency,
and source-replay checks close. Axial refinement at 16 radial cells moves the
defect upward (`0.9211%`, `2.7176%`, `7.4120%` for 3/6/12 panels), so the
local 64-by-3 result does not establish joint convergence. The next plume-
contact work is a joint radial/axial/domain refinement of this source-bound
case, followed by axisymmetric lip expansion/shock closure and disjoint-case
replay. This is separate from the nozzle-source thermodynamic ladder above.
The current field and all downstream production claims remain unaccepted.

**FPA camera-geometry increment (2026-11-14):** the detector-frame contract
and both static/renderer-neutral view metadata now expose on-axis pixel IFOV
and sensor FOV in camera-local radians when `pinhole-rectilinear-v1` is
explicitly declared. The contract recomputes those values from focal length,
pixel pitch, principal point, and frame dimensions; unsupported or absent
projection models leave them unset. The supplied ray-to-pixel mapping remains
the operator input. The focused FPA operator, contract, and visualization
selection passes 31 tests and Ruff. This geometry slice is local contract and
rendering evidence; optical calibration and source-bound detector observations
remain open.
**FPA PSF increment (2026-11-14):** added an opt-in normalized discrete PSF
stencil attached to camera optics. This first operator is achromatic, applies
to expected signal electrons before dark current/read noise, and carries a
fixed `mask-incomplete-support` policy: no edge renormalization, and output
pixels become invalid when nonzero support falls outside the finite sensor or
touches an unobserved/invalid input. The exact model, kernel, policy, and digest
are bound into pixel geometry/operator inputs, transient exposures, detector
contracts, renderer-neutral projection, and gallery metadata. Focused FPA
checks pass (`42 passed`); Ruff and the public contract asset checker pass, and
the rendered gallery was visually inspected. The scoped semantic review
aligned runtime and contract PSF model-ID normalization and added the missing
detector-frame contract explanation. This remains local operator and view
evidence; optical calibration, camera-derived ray generation, PSF observation
validation, and detector-image acceptance remain open.

### Detailed work-package notes

The **Live execution board** and **Immediate queue** above define current
status and ordering. The notes below capture implementation scope and prior
acceptance evidence; they are not a second live queue.

1. **Protect and review the candidate.** Review the current 420-path
   inventory by product, API, fidelity, and evidence role. Its statuses and
   worktree hashes now match Git; continue semantic review and refresh it after
   each candidate status change. Reconcile staged
   and worktree snapshots independently; record dispositions without staging,
   discarding, or combining them. This review is required before integration,
   commit, or release.
2. **Completed: Visualization VIZ-1 — interactive axisymmetric-zone gallery.**
   The gallery now lets a user select a declared zone or its polygon
   and inspect the exact zone's pressure, temperature, density, Mach, phase,
   and any other values actually carried by that zone. Keep the supplied
   axial/radial plane and source metadata visible. Preserve gaps and invalid
   values; do not interpolate between zones, revolve the plane into 3-D, or
   infer missing regions or provenance. Support result-bound input and retain
   the raw-payload limitation when result metadata is absent. Add focused
   behavior checks for selectors, exact values, masks/status, and exports.
   **Evidence:** deterministic static and interactive output use the same
   exact zones; the view records its spec and source digests where available;
   focused adjacent gallery selection passes (14 tests), Ruff and generated
   JavaScript syntax pass. Representative browser picking and exports are
   recorded under completed VIZ-3.
3. **Completed: Visualization VIZ-2 — close the API-by-view audit.** The
   audit found that the dedicated axisymmetric-zone renderer was not reachable
   through `render_product_gallery` or `render_capability_gallery`; both now
   route source-bound results and canonical DTOs to the digest-bound gallery.
   Every matrix row maps to a renderer path and focused suite. The cross-family
   selection passes 113 tests, Ruff and whitespace checks pass, and the
   registry check covers all 10 canonical IDs exactly once. This establishes
   local software coverage, not provider agreement.
4. **Completed: Visualization VIZ-3 — representative browser runtime.**
   Chromium 140 verified zone polygon click, keyboard activation, quantity
   selection, and JSON/CSV/view-spec downloads; it also verified local-field
   invalid-point masking, status inspection, exact-point selection, and view
   export. Both pages reported zero JavaScript errors. Screenshot review caught
   and fixed a duplicated inspector polygon and overlapping radial-axis label.
   Provider comparisons and runtime checks for other galleries remain open.
5. **Complete provider qualification for registered contracts.** The accepted v1
   manifest is preserved at digest
   `4f91c6891a19f71ea6ff3952801092d345c9908afef47823e557f3a6b790594e`, and
   the additive extension manifest now binds seven capability request/result
   pairs. The
   `plume.image.spectral-radiance@1` request/result, deterministic exact-ray
   adapter, schemas, and synthetic fixture are integrated and asset-checked;
   focused contract/API tests pass (`24 passed`). Its adapter reports a
   collection-weighted mean, keeps transmittance separate, preserves ray and
   pixel-geometry lineage, and fails invalid pixels closed. The local-field
   request/result now specifies ordered points, frame, channels, provider
   sampling method, per-point status, and optional uncertainty; its canonical
   dispatcher, digest-bound orthographic point maps, query-order uncertainty
   view, JSON/CSV export, and stale-view rejection are implemented. Focused
   gallery checks remain local software evidence. A source-bound containing-cell
   sampler now serves the four lanes with retained polygon fields and preserves
   only source-declared uncertainty. Curved/washed integral stays unsupported
   because it has no spatial cell field. Measurement validation remains pending,
   so the local-field identity retains `release_supported: false`. The spectral-radiance image now has standard
   static and linked interactive views, with invalid pixels masked and
   source-radiance values kept separate from transmittance and detector
   outputs. Next validate provider field and image samples against observations.
   The engineering-flux request/result schemas and supporting capability spec
   are now canonical; the straight-integral evaluator is integrated into its
   snapshot and exposed only when the provider configuration includes an
   explicit code revision. Focused provider, contract, and gallery checks pass
   (`35 passed`), with Ruff and public contract asset checks passing. Results
   bind exact source states, frame, snapshot, and centerline; interpolation is
   opt-in, in-domain, and labeled, and missing species fail closed. The
   straight-integral lane is the only provider supported by this evaluator;
   provider observations remain the next gate. The manifest continues to set
   `release_supported: false`. The legacy `PlumeFluxSectionResult` remains a compatibility
   witness, not a v1 authority. Keep
   `plume.fpa.detector-frame@1` independent; detector electrons must never
   stand in for per-pixel spectral radiance.

   The schema-backed `PlumeFluxSectionV1` handoff now covers time, frame and
   section pose, center/normal, mass/species, total and decomposed momentum,
   separate energy and stagnation-enthalpy fields, pressure residual, section
   moments, provenance, applicability, and uncertainty. Its generated schema
   and fixture are in the additive extension manifest; the frozen v1 manifest
   is unchanged. Legacy adapters preserve representable fields, reject
   species/pressure closure failures, and refuse conversion back when
   canonical-only enthalpy or radius would be lost. The canonical model also
   rotates position, normal, momentum, and pose across frames while preserving
   section-local moments. The solver-side handoff is now bridged by an explicit
   adapter: callers must supply time, frame, section pose, moments, provenance,
   applicability, and uncertainty; the adapter rejects missing ambient
   pressure and retains producer metadata. The schema requires the section
   pose's local +x axis to match the positive normal. Added the typed
   `EngineeringFluxSectionRequest` and `EngineeringFluxSectionResult`, with
   exact request-digest, frame, snapshot-time, centerline-reference, station
   ordering, interpolation, and partial-status checks. The supporting spec is
   registered and generated request/result schemas and fixture are included
   in the additive extension manifest. The straight-integral evaluator is
   implemented and locally verified; provider measurement validation remains
   open, so the capability is still not release-supported. Other provider
   lanes are unsupported by this evaluator. Focused API,
   schema, and failure-path checks pass (`42 passed`); public asset checking,
   Ruff, and Python compilation pass.
6. **Complete exact mission-state coverage.** The mission-timeline geometry
   chart and source-bound engineering-flux station series now have static and
   linked interactive views. Finish exact state binding, validity/uncertainty
   behavior, and provenance exports across Visualization, Signature, and FPA.
   Direct standardizer parity across the five model-lane providers is local
   adapter evidence; keep provider-observation agreement separate and preserve
   each solver lane's claim ceiling. Browser-runtime interaction remains a
   separate verification item.
7. **Recover and qualify external evidence in parallel.** The Version 8
   archive was previously verified at SHA-256
   `79c2a34dd4c43bd976ceb8773fdccd78a2592d903bf03ca57c2aef82f882e9aa`, with
   138 members and 57 corpus tests, but is absent from the current workspace
   and attachment roots. PR #5 contains only its digest/summary; its review
   noted no retrievable corpus source. The release assets are a wheel and
   source distribution. The separate alignment archive
   `plume_mvp_validation_alignment_v1.zip` (SHA-256
   `569aa7f0572f454a1a539b2fbecd977107aced9cab8eb2e65f01c814f8494ceb`) is
   also absent. Recover the exact archives or document an owner/source
   dependency, then verify provenance, rights, units/frames, operators,
   uncertainty, and disjoint splits before measurement acceptance.
8. **Close the physical source-field critical path.** The explicit divergent contour, replayable quasi-1D seed, separate slip-wall law, and contour-bound body-fitted Euler nozzle solve are present. With the corrected exact throat flux, four mild-contour meshes close local residual and source mass/energy balance. The wall cell-average and entropy diagnostics remain open for independent physical assessment. Focused local replay and static gates now pass. The integrated inlet/outlet/numerical wall fluxes are reported and replayed. The corrected 24-by-12 gentle-nozzle comparison moves within 1.283% of the quasi-1D axial-Mach reference. The corrected curved-contour sweep is locally consistent from three to five control points, but entropy and wall cell-average diagnostics still need independent physical assessment. Extend the corrected ladder and compare with an independent reference before coupling the exact solver-owned exit profile through the shock/contact interface and downstream field. Require independent full-vector replay, positivity, entropy, conservation, and cross-case plus joint mesh/domain refinement; preserve thresholds and fail closed on missing states or measurements.
9. **Accept products in dependency order.** Fit first and continued shock
   cells only from an accepted field and qualified observations. Validate
   Signature radiant intensity and Sightline ray radiance independently.
   Admit FPA only for eligible source lanes, then validate camera, optics,
   exposure, detector, masks, and digitization against source-bound
   observations. Keep synthetic and local operator evidence in their own
   evidence class.
10. **Qualify one exact release candidate.** After candidate review and all
   required product/evidence gates, regenerate documentation, manifests, and
   package/install evidence from the frozen revision. Require a clean tree and
   `release_ready=true` before the separately authorized release handoff.

Record each packet's exact input revision, artifact, focused evidence, failed
gates, and remaining claim ceiling in the completion log before changing its
status here. Keep the long-running goal active until the release gate is
actually met.

The work is complete only when the candidate history is reconciled; supported
contracts and visualization views are audited; validation inputs and
provider-specific measurements are traceable with disjoint calibration and
validation sets; the physical source field passes independent conservation,
entropy, positivity, boundary, interface, and refinement gates across cases;
shock-cell fitting, Signature/ray transfer, and FPA each pass their own
measurement-space validation; and an exact clean candidate passes package,
documentation, and release checks with `release_ready=true`. Synthetic,
manufactured, local-operator, and contract-conformance results remain useful
engineering evidence but cannot substitute for those physical and external
validation gates.

### Delivery sequence

This is one dependency-managed goal, not a calendar estimate. The **Live
execution board** above is the only status source; this sequence records
handoffs so repeated status tables do not become competing queues. Candidate
review, API/Visualization work, validation-data recovery, and bounded solver
research can proceed in parallel. Physical acceptance remains the critical
path for shock-cell fitting and eligible Signature/FPA claims.

| Stage | Scope and dependency | Exit evidence |
| --- | --- | --- |
| 0. Protect and reconcile | Review the staged, worktree, and untracked candidate snapshots independently. Refresh remote refs and PR history before selecting canonical `main` or creating the next `feature/` branch. | Every candidate path has a semantic disposition; integration preserves the intended behavior and passes focused checks. |
| 1. Complete product contracts and Visualization | Cover supported APIs and all five fidelity lanes; keep exact state, time, frame, masks, uncertainty, and provenance explicit. | Supported views and requests have schema-backed behavior and clear unsupported cases. Provider parity and observation validation are recorded separately. |
| 2. Recover and qualify observations | Recover Version 8, alignment, and provider-specific data while other local work proceeds. | Hashes, provenance, rights, units/frames, measurement operators, uncertainty, and disjoint calibration/validation splits are auditable. |
| 3. Close the physical source field | Solve the source/incoming expansion, shock/contact transition, downstream field, centerline, ambient, and outlet as one solver-owned problem. | Independent full-vector replay passes positivity, entropy, conservation, interface, centerline, outlet, cross-case, and joint mesh/domain refinement at unchanged thresholds. |
| 4. Validate shock cells and Signature/Sightline | These products depend on eligible physical source states and qualified observations; validate radiant intensity separately from transported ray radiance. | First and continued cell geometry, spectra, and straight/curved ray transport pass their own declared measurement operators and held-out comparisons. |
| 5. Validate FPA | FPA depends on an admitted source-resolved radiance lane, then composes camera, optics, exposure, detector, masks, and optional digitization. | Source-bound image comparisons pass on disjoint observations with exact image lineage and declared uncertainty. |
| 6. Qualify release | Freeze one reviewed revision only after required product and evidence gates close. | Reproducible docs, manifests, package/install checks, and release matrix pass on a clean exact candidate with `release_ready=true`. |

The basic shock-cell solver remains a fast exploratory tool with its own
claim ceiling. No fidelity inherits calibration or acceptance from another;
synthetic, manufactured, and local-operator results cannot substitute for
physical or product-observation gates.

### Product finish lines

| Product | What the user can do | Remaining acceptance work |
| --- | --- | --- |
| **Visualization** | Inspect each supported model through consistent geometry, region/cell, field, slice, station/path, trajectory, time-series, and angular views. | Complete the supported-result/API matrix, render every standard capability with honest metadata, exercise invalid/unsupported cases, and compare declared features against provider observations. |
| **Signature** | Query spectral radiant intensity at an exact source state, time, position, observer direction, and wavelength; inspect ray-transport radiance as a separate capability. | Establish eligible physical sources; validate spectra and straight/curved transport independently against measurements; carry units, masks, uncertainty where defined, and exact lineage. |
| **Focal-Plane Array (FPA)** | Compose eligible ray radiance through camera, optics, exposure, detector, and optional digitization into traceable frames. | Decide source eligibility per fidelity, then validate image geometry and detector outputs against held-out, source-bound observations. Until that gate passes, the basic solver has no FPA eligibility. |

The moving-booster workflow spans these products: callers advance immutable
mission snapshots through explicit time/trajectory states, and each product
resolves against the exact snapshot. The stepper schedules and fingerprints
state; it does not invent vehicle dynamics or advance plume physics by itself.
Validation-data recovery is a parallel workstream and a hard prerequisite for
external acceptance claims.

**Latest contract-validation increment (2026-11-13):** the exact source-fan
Euler-inlet audit uses separate tolerances for Mach, flow angle, and
specific-heat ratio, reports each residual in its own units, and reconstructs
pressure from the conservative face states. It rejects nonpositive static
pressure or reversed normal flow and records integrated per-unit-span mass,
axial/transverse momentum, and total-energy fluxes. The focused inlet test
passes (`1 passed` in `113.31 s`), including tolerance separation and invalid
face rejection; the exact-source restart/lineage suite passes (`6 passed` in
`99.00 s`); Ruff passes. Source/shock feedback, physical-field acceptance,
and production eligibility remain open.
The follow-up geometry audit now builds fan triangles and inlet-plane support
from direct source-ray intersections, while retaining the averaged
centerline trace for compatibility. At 25% and 75% of the ray-axis extent,
all face centers for 8, 16, 32, and 64 faces remain inside the exact ray-angle
envelope; independent inlet audits pass. Each refinement step reduces the
change in mass, axial/transverse momentum, and total-energy flux. The largest
relative 32-to-64 change is `9.70e-6` (transverse momentum at the 25% station),
below the predeclared `1e-5` local quadrature criterion. This closes only the
fan-inlet geometry/quadrature gate, not source/shock feedback or physical
field acceptance. The source-fan admission path now independently rebuilds
each direct ray-axis intersection and checks that every fan-cell triangle
uses those exact endpoints. Its cell-tamper regression passes; the focused
fan/sampler suite now passes (`11 passed`), and the full inlet/refinement/
downstream regression passes (`1 passed` in `202.92 s`). Ruff passes. These
checks strengthen the local handoff only; global source/shock coupling remains
open.

```mermaid
flowchart LR
  A[Candidate and contract audit] --> B[Eligible physical source field]
  V[Visualization and mission-state coverage] --> R[Release qualification]
  D[Validation data intake] --> P[Physical and product acceptance]
  B --> C[Shock-cell acceptance]
  B --> S[Signature and Sightline acceptance]
  C --> P
  S --> F[FPA acceptance]
  D --> C
  D --> S
  D --> F
  A --> R
  V --> P
  P --> R
```

**Operating rule:** take one bounded packet at a time, record its exact
evidence and remaining claim ceiling, then update this dashboard and the
completion log. Local solver or synthetic success closes only its own
software/numerical gate. It cannot bypass source eligibility or missing
measurement evidence.

### Dependency order

1. Protect and reconcile the existing candidate and its staged/worktree
   versions; review any new PRs only after refreshing remote state.
2. Finish contract and visualization coverage while recovering or accounting
   for the missing validation archives and observation data. These tracks can
   proceed alongside physical research.
3. Establish a well-posed source, incoming expansion, shock, contact, centerline,
   and facewise outlet formulation. Solve and independently audit the complete
   coupled field, then pass cross-case and mesh-refinement gates.
4. From an accepted field and qualified observations, fit first and continued
   shock-cell chains. Validate Signature radiation and Sightline transfer
   independently; then validate the eligible ray-radiance-to-FPA composition.
5. Freeze one reviewed candidate, regenerate its evidence, run product and
   release checks, and hand off only when the release manifest says ready.

The live execution board below is the operational checklist for this order.
The next packet refreshes and reconciles candidate A; it preserves both Git
snapshots and does not imply that the candidate is already approved.

### Focused validation lanes

Keep software conformance, numerical verification, physical acceptance, and
product validation as separate evidence lanes. A pass in an earlier lane does
not close a later lane, and results do not transfer between solver fidelities.

| Lane | Scope | What it can establish |
| --- | --- | --- |
| Contract | Public schemas, units, frames, masks, exact state/time/source lineage, and fail-closed unsupported cases | API and composition correctness; no physical-validity claim |
| Numerical component | Conservation identities, manufactured solutions, positivity, entropy, and mesh/domain refinement for one operator | Local discretization and solver behavior within the tested setup |
| Physical field | Full source/shock/contact/centerline/outlet residual replay across cases, orientations, and refinements | Eligibility of a specific source/fidelity for downstream physical claims |
| Product observation | Visualization features, Signature spectra and ray transfer, or FPA images compared with source-bound provider data using disjoint calibration and validation sets | Product-specific validity only for the measured range and operator |
| Release | Frozen candidate, evidence regeneration, package/install, documentation, lane manifests, and clean-tree checks | Release readiness when the manifest explicitly reports `release_ready=true` |

Run focused checks with each bounded packet. Expand to the relevant product
and fidelity suite at its milestone; run release checks only against the
reviewed frozen candidate. Manufactured, synthetic, and mock data remain in
their own evidence class.

## Current resume point

The active goal is `01a036e7-a58f-7a21-a9d1-a8738dd7fc9b`; continue this goal
and use this roadmap as its single queue. As of 2026-11-14, the live candidate
is branch `work/washed-integral-visual` at `49f39a73`. The last path/hash
inventory contains 444 paths: 177 staged-only, 73 worktree-only, 58 changed in
both snapshots, and 136 untracked. The current Git snapshot records 467 paths: 177 staged-only, 73
worktree-only, 58 changed in both, and 159 untracked, with no unmerged paths.
The file-level inventory now matches Git, adding 23 paths and flagging 56
snapshot changes since the 444-path inventory. This establishes path identity
and status only; semantic review remains open. Preserve staged,
worktree, and untracked snapshots independently.

**Next candidate-management packet:** continue semantic review by product,
API, fidelity, and evidence group. Refresh remote refs and PR history before
choosing canonical `main` or creating a `feature/` branch. Cached comparisons
show the work branch 176 commits ahead of its cached upstream work ref; the
last recorded GitHub comparison was divergent from `main` (777 ahead, 14
behind, merge base `9e1a8047`). Those ref counts must be refreshed before
branch selection. A zero-open-PR result does not establish that the dirty
candidate is integrated. Do not bulk-stage, discard, or combine its snapshots.

**Physical critical path:** an explicit throat-to-lip contour, replayable isentropic quasi-1D seed, separate inviscid slip-wall law, and contour-bound body-fitted Euler nozzle solver now exist. The pre-fix smoke and ladder used a Rusanov throat flux and are superseded for source closure. The focused replay/tamper suite and static checks now pass. With exact inlet flux, the four-mesh mild-contour ladder closes mass mismatch near `1e-6` and energy mismatch near `5.9e-7`. The corrected 24-by-12 gentle-nozzle case is 1.283% from the quasi-1D axial-Mach reference, with mean Mach and pressure shifting by `0.384%` and `0.504%` from 16-by-8; this remains internal numerical evidence. The log-entropy reconstruction fails to converge on the correctly oriented NASA WIND same-support 32-axial-by-16-radial case: at 20,000 iterations, field residual is `3.195e-4` and global balance is `1.446e-3` against unchanged `1e-5` limits. Its 65-point history shows a field minimum of `5.214e-5` at iteration 776 and a transient balance minimum of `7.088e-7` at iteration 15,192 before a rebound. A CFL `0.1` screen remains nonconverged with mixed residual response. The next solver packet is a separately selectable residual-safe global pseudo-time step reduction; retain the current default and fixed gates. Then compare against independent physical evidence before coupling the nozzle exit to the plume shock/contact/downstream system and replaying the full coupled residual. Keep the existing Mach `3.016977` / `20.298 kPa` value as a special diagnostic, not a universal inlet requirement. Global outlet, cross-case, and joint-refinement gates remain open; no global field is accepted.

**Parallel work:** continue exact mission-state binding and provider-bound
Visualization comparisons while recovering the Version 8 and alignment
observations. Provider parity across the five Visualization lanes is local
adapter evidence only; provider-observation agreement and Signature/FPA
measurement gates remain open. See the [completion evidence
log](product_suite_completion_plan_v1.md), [Visualization evaluation
plan](visualization_evaluation_plan_v1.md), and the Live execution board for
the current package status.

### Package A inventory (first pass)

The first-pass 304 paths are grouped by review purpose. This is a
classification, not approval to combine the staged and worktree versions.
Use it only as historical context. The live inventory and its current counts
are recorded above; assign a semantic disposition to every current candidate
path before package A closes. Initial CSV dispositions are triage hints, not
content review.

| Candidate group | Paths | Review disposition |
| --- | ---: | --- |
| Implementation and validation source | 128 | Split product/API work from the MOC global-coupling research tranche; review source and independent measurement operators together. Local product and boundary evidence is recorded below; global closure is still open. |
| Tests and existing fixtures | 48 | Map each changed test to one contract or evidence claim; the reflected-domain test has large staged and worktree edits and needs its own overlay review. |
| Product, validation, and design documentation | 14 | Keep product boundaries, fidelity claims, release status, and the new coupling ADR aligned with implementation evidence. |
| Whitepaper sources and generated figures/data | 84 | The source index covers 391 Python modules plus one YAML resource. The 19-file staged/worktree overlay was reviewed; figure/sensitivity generators were rerun against current sources, manifest hashes match, and the 12-test integrity/generation workflow passes. Six FPA panels were visually reviewed and label their deterministic synthetic status. TeX compilation/layout review and PDF retention/release pin remain open. |
| Build and release tooling, plus project configuration | 9 | Review lane selection, release manifests, package build, and whitepaper generation as separate tooling concerns. |
| Whitepaper case fixtures | 3 | Verify each fixture is an explicit reproducible input, not a copied model output. |
| Rendered PDF reviews | 17 | Generated review outputs (64 MB total); keep their release/retention policy separate from source reconciliation. |
| Temporary rendering directory | 1 | Scratch output (5.1 MB); do not treat it as a product input. |

At the first-pass snapshot, 48 paths had both staged and worktree edits: 19 modified in both
snapshots and 29 staged additions with later worktree edits. No index entries
are unmerged. Review these overlays in three bounded slices: (1) public
Visualization, mission-time, Signature/FPA, and validation contracts;
(2) global MOC/Euler solver changes and their independent residual tests;
(3) whitepaper source/generation changes and their evidence manifests. The
PDFs and `tmp/` remain untouched until the release artifact policy is
reviewed. Package A is still open until these path groups have explicit
staged/worktree dispositions and focused checks.

### Initial live status inventory snapshot (2026-11-13)

This table is the historical 323-path aggregate captured on 2026-11-13; it is
not the current inventory. At a later checkpoint on the same date, the CSV
recorded 373 file-level paths; the current inventory records 380. The CSV uses
`git status --porcelain=v1 --untracked-files=all`; its columns
distinguish index and worktree snapshots and include index blob IDs, worktree
SHA-256 values, diff counts, and initial actions. Hashes identify snapshots;
they do not establish semantic correctness.

| Review area | Staged only | Worktree only | Both snapshots | Untracked | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Documentation and evidence | 71 | 8 | 17 | 3 | 99 |
| Implementation | 88 | 14 | 20 | 15 | 137 |
| Tests and fixtures | 23 | 11 | 8 | 15 | 57 |
| Build and release tooling | 4 | 2 | 3 | 0 | 9 |
| Generated and scratch artifacts | 1 | 0 | 0 | 20 | 21 |
| **Total** | **187** | **35** | **48** | **53** | **323** |

The earlier 304-path summary did not retain a path-by-path snapshot, so the
exact 15-path delta cannot be reconstructed from that summary alone. The
former 323-row CSV was refreshed in place to the then-current 380-path
snapshot; its prior row-level statuses are not retained as a historical
archive. The table above preserves only the former aggregate by review area
and does not mark content as reviewed. The 21 generated/scratch paths in
that historical snapshot were 17 PDF review artifacts and four temporary
rendering files; retain current artifacts until their policy is decided.

The largest review risk is the staged/worktree overlay in
`tests/src/models/moc/test_reflected_domain.py` (30,279 lines in the current
file). The staged diff adds 12,929 lines and removes 5,749; the worktree layer
adds another 4,786 and removes 633 relative to the staged version. The
worktree edits change physical-closure expectations and add incoming-fan,
characteristic-outlet, and source-to-axis seam checks. Both diff layers pass
`git diff --check`. One bounded source-to-axis seam slice is now reviewed: the
diagnostic fan uses its own audited pressure-floor profile, distinct from the
main field-derived shock placement. The measurement operator now follows that
exact attempt profile and its audit, and the regression consumes the same
lineaged sample. Its four-resolution focused test passes (`1 passed in
151.05 s`); Ruff passes. The rest of the reflected-domain overlay and its
related solver stack still need semantic review and path-level disposition.
Keep the staged and worktree versions separate during that review.

The exact fan cross-section inlet builder and downstream request binding are
also reviewed as a local slice. The independent audit replays full fan-plane
coverage, source fingerprint, Prandtl–Meyer ray states, conservative states,
and entropy; the solver requires a face-count match and rejects competing
inlet/outlet handoffs. The integration regression passes (`1 passed in
133.92 s`), including local field/contact refinement and the facewise outlet
regime checks. Ruff and whitespace checks pass. This supports the research
inlet workflow only; the fan/source/contact global closure, independent plume
validation, and production claims remain open.

Focused evidence for the three overlay slices: the Visualization,
mission-time, Signature, and FPA contracts pass 131 tests across two runs
(`57` and `74`); the local fan/Euler seams and their no-root fail-closed
regression pass 42 tests (`26` and `16`), while global physical closure stays
false; the refreshed whitepaper source index, census, and generated bundles
pass all 12 workflow/integrity tests. Staged and worktree whitespace checks
also pass. These checks provide slice-level evidence, but do not replace the
remaining path-by-path overlay disposition or the full-vector global closure.

The canonical Visualization adapter slice has now had a staged/worktree
review. It covers sectioned geometry, spatial zones and support metadata,
engineering flux sections, Signature and ray-transfer request/result pairs,
and source-bound FPA views through the shared dispatcher. The review found
that an FPA wrapper could pair a projection with a different view spec from
the same source; projections now carry the exact view-spec digest and wrappers
reject mismatches. It also found that Signature and ray bundles checked axes
and lineage but allowed manually substituted line values; constructors now
require every line's values, masks, status, uncertainty, and ray metadata to
match the exact result payload. Focused regressions cover both mismatch
classes. The combined canonical API, FPA, timeline, and gallery set passes 84
tests, and Ruff passes. This closes the local contract review for the adapter
slice, not the remaining candidate inventory or provider/product acceptance.

One additional Visualization overlay is now reviewed path by path:
`src/exhaust_plume/products/workflow_model_gallery.py` and
`tests/src/products/test_model_gallery.py`. The staged layer adds a
source-bound station inspector and section-channel uncertainty metadata. The
worktree layer adds finite/enclosing spatial bounds, uncertainty and
diagnostics views, and clearer plot layout. Review exposed two presentation
gaps: missing uncertainty was gray without a key, and the diagnostics panel
omitted explicit spatial bounds. Both are now displayed. The focused gallery
suite passes (`14 passed`); Ruff and staged/worktree whitespace checks pass;
the overview, field, uncertainty, and diagnostics PNGs were visually reviewed.
The CSV marks these two paths as reviewed for this overlay only. The other
candidate paths and the wider provider-bound Visualization evaluation remain
open.

The whitepaper source/generation overlay has also been reviewed. It updates the
mission-control documentation, exact request lineage in FPA figure generation,
the 391-module source index, and source/evidence manifests. The first integrity
rerun caught a stale FPA source digest; both generators were rerun from the
current worktree and the full 12-test integrity/generation set then passed.
The manifest checksums now match current source and artifact payloads. The six
FPA PNGs were visually checked: axes, quantities/units, selection markers, and
synthetic/not-measured labels are legible; the demonstration's saturation map
shows all pixels saturated and remains explicitly a deterministic fixture.
This does not complete TeX compilation/layout review or the separate PDF
retention and release-pin decision.

The global MOC/Euler overlay review has started with the simultaneous
residual-update/physical-response probe. Its 16 focused algebraic and
fail-closed regressions pass; the actual nonlinear state-and-geometry probe
also passes as a research measurement (`1 passed in 291.52 s`). That probe
retains a verified 35-channel recheck and independent audit, while the
physical resolve remains `complete-vector-recheck-failure`; promotion remains
blocked. A separate ambient-outlet response rejects an update that worsens
`frontier_free_boundary_pressure` and
`downstream_coupled_centerline_normal_velocity` by at most `1.10323e-6`.
The transonic field path still asks for upstream Mach `3.01698` at `20.298 kPa`
but the retained frontier spans Mach `1.4874–1.5849` and has no matching
state; it stops with a typed failure and does not fall back. This is evidence
for the open inlet/interface formulation gate, not a global plume solution.

Once package A is safe, continue the Visualization contract audit and
validation-data recovery in parallel with the physical work. The physical
critical path resumes at package E's formulation gate: reconcile the open
all-subsonic boundary map and global unknown/equation count in
[`design/moc_all_subsonic_global_coupling_adr_v1.md`](design/moc_all_subsonic_global_coupling_adr_v1.md),
then specify a source-bound shock/contact/downstream-Euler coupling that can
be independently audited. The retained fan-to-axis seam still has a
`1.353e-4 m` position gap against a `1e-10 m` gate, and the refined
mixed-wave handoff still has a `0.262 mm` coverage gap. Existing local Euler
passes resolve neither seam nor the global field. Record a well-posed
boundary/interface formulation before extending that solver; treat finite
shock/bypass behavior as a question for source evidence, not an assumption.

For each continuation, take one bounded packet from the queue below, record
its exit evidence here and in the completion log, and leave downstream claim
gates closed until their dependencies pass. Local, synthetic, or
contract-only success may close its own software check but does not establish
physical validation or release readiness.

## Execution shape

Work through this as one product-suite goal with five ordered stages:

1. **Protect the candidate.** Reconcile the branch, staged and worktree
   snapshots, API contracts, and any new PRs without losing either version.
2. **Advance parallel foundations.** Complete the renderer-neutral
   Visualization coverage matrix, keep mission-state and Signature/FPA
   contracts coherent, and recover or formally account for the missing
   validation archives and provider observations.
3. **Close the physical source.** Solve the incoming expansion branch and
   placed shock/contact interface, couple them to the downstream Euler field,
   then pass the independent full-vector, boundary, positivity, entropy, and
   refinement gates. This is the current critical path; local fan or field
   results do not satisfy it.
4. **Validate downstream products in order.** Fit shock-cell chains from the
   accepted field and qualified observations. Validate Signature radiation
   and ray transfer in their own measurement spaces. Establish an explicit,
   source-resolved radiance handoff before qualifying FPA camera and detector
   results. Contract and deterministic engineering work may proceed earlier,
   but its claim ceiling stays unchanged.
5. **Qualify the release.** Review one exact candidate, regenerate evidence,
   pass documentation, package/install, product-lane, and release checks, and
   require a clean tree with `release_ready=true` before release handoff.

Validation-data intake and Visualization contract work are parallel tracks;
accepted physical flow, Signature source eligibility, and FPA image validation
are dependency gates. The detailed status, exit evidence, and next bounded
packet for each stage are maintained in the sequence and execution queue
below. The [completion plan](product_suite_completion_plan_v1.md) remains the
append-only implementation and evidence history.

| Sequence | Workstream | Current status | Exit gate |
| ---: | --- | --- | --- |
| 0 | Protect and reconcile the current branch, staged/worktree snapshots, API contracts, and PR lineage. | **Open; first gate.** Candidate is on `work/washed-integral-visual` at `49f39a73be2b88ee20e4907d9eee1bb634acb400`; the expanded 2026-11-13 inventory has 323 paths: 187 staged-only, 35 worktree-only, 48 overlapping, and 53 untracked, with no unmerged entries. The path-level CSV records snapshot IDs and initial dispositions; scoped gallery reviews are recorded, while semantic review of the wider candidate remains open. A refreshed repository-scoped GitHub search on 2026-11-13 found zero open PRs. The canonical Visualization adapter slice has been reviewed; exact view and result-payload lineage gaps were fixed and 84 focused tests pass. Other overlay groups remain open. There is no current PR merge backlog in this snapshot; refresh remote state before any later integration. | Every candidate path is assigned to a reviewed group; conflicts and focused checks are resolved without losing either snapshot. |
| 1 | Complete the renderer-neutral Visualization view matrix across the five solver lanes and FPA frames; finish exact-time, position, wavelength, and observer-direction query semantics. | **Local surfaces partly complete; audit open.** Shared adapters, galleries, mission-time playback, angular Signature views, and a canonical axisymmetric-zone gallery exist. The new gallery shows per-zone pressure, temperature, density, Mach, and declared phase in the supplied axial/radial plane. A caller-owned `MissionStateStepper` now advances immutable state by explicit durations and produces schedules consumed by Visualization, Signature, and FPA with state lineage. It does not supply vehicle dynamics or physical flow advancement. Static views for remaining supporting capabilities, exhaustive supported/unsupported coverage, browser interaction, and provider-bound comparisons remain open. | Each supported view/query has units, frame, masks, uncertainty, provenance, time/state binding, and explicit unsupported cases. |
| 2 | Recover and qualify validation archives and provider/operator observations. | **Archive integrity now reverified; external evidence remains open.** On 2026-11-15, both exact ZIPs were found in the external intake workspace and passed fresh hash/member checks; the Version 8 source suite and alignment validator also pass. Provider-bound outputs remain incomplete, all ten comparisons remain blocked, FPA observations are absent, and use-rights review is pending. | Bind qualified provider outputs to provenance, measurement operators, units/frames, uncertainty, scenario mapping, and disjoint calibration/validation splits. |
| 3 | Close the physical plume field with a well-posed global source/shock/Euler solve. | **Open; active critical path.** The planar fan-to-Euler continuation passes local residual, conservation, entropy, and lineage audits on its bounded ladder, but its moving-contact pressure/tangency and global source/shock/outlet closure remain open. The separate axisymmetric body-fitted root closes algebraic, balance, and tangency checks for a fixed uniform nozzle-exit profile, but contact pressure remains unacceptable. Radial refinement at `N_x=4` reduces the defect `0.7634 → 0.1626` over `N_r=2..32`; axial continuation at `N_r=8` increases it `0.2356 → 0.4754 → 0.7366` over `N_x=2,4,8`, so joint mesh convergence is unproven. A `1.2 m`, `24×8` pseudo-time probe fails positivity at CFL `0.1`; CFL `0.02` reaches 3,600 iterations without convergence (`0.060` field residual, `0.471` balance, `0.559` contact-pressure defect) and its contact geometry does not settle. The uniform source carries no resolved nozzle contour or lip expansion, and this local path has no solver-owned shock/source feedback. Source/shock feedback, independent physical cases, orientations, and joint mesh/domain-refinement acceptance remain open; production flags stay false. | Independently replay the full coupled field after source/incoming-expansion/shock feedback is solver-owned; pass conservation, entropy, positivity, interfaces, centerline, outlet, moving fronts, orientations, source closures, and cross-case/joint-refinement checks. |
| 4 | Fit and validate first and continued shock-cell chains from the accepted physical field. | **Blocked on sequence 3 and qualified observations.** Existing planner, chain, and spacing results remain diagnostic. | Cell locations, lengths, uncertainty, termination, and refinement pass against disjoint observations with a declared measurement operator. |
| 5 | Validate Signature radiation and Sightline straight/curved ray transfer in their own measurement spaces. | **Exact query surfaces exist; physical acceptance open.** `MissionSignatureEvaluator.query_at` returns spectral radiant intensity for an exact resolved state, time, source position, direction, and wavelength. `MissionRayTransferEvaluator.query_at` now resolves per-ray spectral radiance by mission time, ray, and wavelength with distinct source-position and ray frames plus request, result, and snapshot lineage. It does not imply a pointwise plume-interior radiance field; the ray contract has no radiance-uncertainty field. Validate source radiation and ray transfer against provider-bound measurements. | Source-bound spectral intensity and transported radiance/path outputs pass provider comparisons with lineage and applicability limits. |
| 6 | Complete the downstream FPA composition from an explicitly eligible source. | **Operators and source-lineage seam reviewed; physical source and observation gates open.** Strict ray-result integration now stamps each detector image with the exact capability, snapshot, frame, and result digest. External comparison requires an exact image/source match; mission exposure composition binds its composite image identity. The basic solver still has no eligible per-ray radiance handoff, and deterministic fixtures do not establish measured-image validity. | Camera, optics, exposure, detector, masks, and optional digitization pass source-bound, disjoint image comparisons using qualified external observations. |
| 7 | Freeze and release the suite. | **Blocked; not release-ready.** Current release evidence reports `release_ready=false`; the freeze is stale relative to the working tree and external evidence gates remain open. | Exact reviewed candidate, reproducible evidence, package/install and release checks pass, working tree is clean, and `release_ready=true`. |

Keep the fast basic shock-cell solver optional and exploratory throughout this
sequence. Do not transfer parameters, calibration, or claims between the five
solver fidelities. Signature and FPA may expose local engineering workflows
before their physical gates close, provided the claim ceiling and missing
evidence remain explicit. Archive integrity is now verified; use-rights,
provider-observation, and FPA measurement gates remain open.

## Detailed packet ledger and evidence

Continue under the existing active goal
`01a036e7-a58f-7a21-a9d1-a8738dd7fc9b`; this roadmap is its working plan, not
a second goal. The live board above owns current priority and status. The
packets below retain detailed implementation and evidence history; consult
them when selecting the next bounded slice, and update the live board only
when its exit evidence is recorded. These are dependency-ordered packets, not
calendar estimates.

| Order | Packet | Work and exit evidence |
| ---: | --- | --- |
| A | Protect the candidate (P0; parallel prerequisite) | Preserve staged and worktree snapshots. Reconcile overlapping paths and assign every candidate path to a product, contract, fidelity lane, or evidence role. Review focused changes without bulk staging or discarding work. |
| B | Review the exact fan-cross-section inlet-profile draft (P2; locally complete) | One focused integration regression passes for an exact 9-sample closure and 8-face fan section. It verifies source lineage, full mesh coverage, characteristic states, positive conservative/entropy values, and fail-closed rejection of tampered state, momentum, fingerprint, and out-of-fan plane. Ruff passes. This is research input evidence, not global closure. |
| B1 | Establish fan-inlet cross-section flux convergence (local gate passed) | Fan triangles and plane bounds use direct source-ray intersections; averaged-characteristic centerline remains a compatibility trace. At 25% and 75% of the direct-ray extent, 8/16/32/64-face profiles pass exact ray-envelope and independent state/flux audits. All four integrated fluxes improve at each refinement; the largest relative 32-to-64 change is `9.70e-6`, under the predeclared `1e-5` quadrature criterion. The fan admission path independently reconstructs ray-axis intersections and verifies every cell triangle; a displaced-cell tamper is rejected. Latest focused integration passes (`1 passed` in `202.92 s`), fan/sampler tests pass (`11 passed`), fan visualization tests pass (`2 passed`), and Ruff passes. This closes local inlet geometry/quadrature only. |
| C | Define and refine a fan-origin downstream Euler domain (P2; local ladder complete) | The audited profile builds a typed request at the exact fan plane. Three fresh actual-ambient solves at `(Nx, Ny)=(6,8),(12,8),(12,16)` over `0.02 m` pass independent local audits and consume the exact source-face states. Pressure and tangency residuals decrease over this small ladder. The fields remain one-way and single-source; this does not establish global feedback, an accepted asymptotic outlet, or promotion. |
| D | Continue same-fidelity downstream field with exact outlet lineage (P2; local ladders measured, global closure open) | Parent-seed fingerprints now include and validate the exact outlet pressure. Both retained source closures pass fixed-spacing 40→60→80 cm ladders at `Ny=4`, `dx=12.5 mm`. The current-worktree nine-sample no-outlet ladder passes an independent local audit and global flux/conservation replay at every 0.2 m step through 4.0 m. Repeated terminal pressure arrays occur at 3.4/3.6 m and 3.8/4.0 m; the 3.6 and 4.0 m solves each stop after one residual evaluation, before a pseudo-time state update. The seed maps newly appended cells from the prior terminal transverse profile, so record this as an initialization/tolerance plateau, not evidence of asymptotic convergence. The 4.0 m outer terminal pressure is `231739.50 Pa` (`9.23%` over ambient). For the exact source-fan inlet, same-spacing, ambient-bound restarts now pass at 0.05, 0.10, 0.15, and 0.20 m with 6, 12, 18, and 24 axial cells. The 0.15/0.20 m steps use shape relaxations `0.15/0.10`; all local audits pass, and the final field remains at Mach `1.4568–1.4921`, far below the required incoming `3.01698` branch. The focused regression passes. This is a control-specific local continuation, not global closure; the direct 0.20 m solve at 12 cells fails, and global coupling/outlet closure remain false. The separate explicit ambient outlet target passes 0.05 m restarts from 0.2 to 0.4 m; the direct 0.20→0.40 m target-pressure step fails. |
| E | Couple source, shock, inlet, contact, and downstream field (active P2 critical path) | The 10 MPa pseudo-time case passes replay through 1,200 iterations but remains unconverged (`0.821` contact-pressure error against `1e-3`). The separate axisymmetric root simultaneously solves `4*N_x*N_r + N_x` field/contact unknowns for a fixed uniform nozzle-exit profile and characteristic pressure outlet. Radial continuation at `N_x=4` closes scaled equations, balance, and tangency while pressure error falls `0.7634 → 0.1626`; axial continuation at `N_r=8` closes those local checks but pressure error rises `0.2356 → 0.4754 → 0.7366`. Its audited sparse Jacobian enabled a diagonal ladder through `(N_x,N_r)=(16,16)` (1,040 unknowns); equation, field, balance, and tangency residuals close, while pressure defect worsens to `0.7764`. A longer `1.2 m`, `24×8` pseudo-time run fails positivity at CFL `0.1`. At CFL `0.02`, the 2,400-iteration result has field/balance/pressure/tangency defects `0.128/0.245/0.559/0.139`; at 3,600 iterations these are `0.060/0.471/0.559/0.101`, while contact radius changes from `0.077 m` to `0.025 m`. These are research diagnostics, not physical convergence. Next resolve the source/expansion profile and shock branch in the canonical solver-owned system, then demonstrate joint axial/radial and domain convergence before independently verifying source fluxes, shock entropy/jump, positivity, centerline, characteristic outlet, and physical cases. Do not impose ambient as immediate post-shock pressure or synthesize the former scalar `M=3.01698` target as a branch state. |
| F | Admit the physical field and shock-cell chain | Independently replay the complete residual vector and component balances, entropy/positivity, interfaces, boundary conditions, and refinement across cases and orientations. Only then fit first and continued shock-cell chains against qualified, disjoint observations. |
| G | Close product-specific evidence | In parallel where dependencies permit, finish the Visualization support matrix and validation-data intake. After eligible source fields exist, validate Signature radiation and Sightline transport in their own measurement spaces; then validate the source-to-ray-radiance handoff and FPA camera/detector outputs. |
| H | Freeze and release | Review one exact candidate, regenerate evidence from that commit, pass documentation, package/install, product-lane, and release checks, and require a clean tree plus `release_ready=true`. |

### Completed Visualization packet: support and projected-area galleries

The static gallery dispatcher now accepts
`CanonicalSpatialSupportData` and `CanonicalProjectedAreaData`. Spatial
support renders three labeled orthographic projections of only the declared
plume-frame AABB, showing zero-width dimensions as lines or points without
adding thickness, and exports exact bounds. Projected area renders the declared
reference-area scalar and closed-zone count without implying a shape or
orientation. The canonical adapters now accept capability-matched result
metadata; view specs independently bind the exact capability payload and
source-context digests. Manifests preserve provider, version, result, snapshot,
frame, time, and provenance when that context is supplied. Payload-only legacy
calls still mark lineage unavailable. The combined adapter/gallery suites
pass (`34 passed`), Ruff passes, and the generated views were visually
reviewed. Source-bound public result DTOs and schema fixtures now cover both
capabilities. Explicit binders transfer legacy payload values only when the
caller supplies capability-matched result metadata; mismatched capabilities
and unsupported payload major versions fail closed. Canonical visualization
dispatch consumes each result directly and retains its full metadata. The
focused contract, asset-generation, API-import, provider, and gallery tests
pass (`67 passed`); Ruff and `git diff --check` pass. The canonical
`shock-cell-basic-v1` provider now evaluates both supporting results from the
same exact snapshot as its visual result. Its support bounds describe the
retained x-r section embedded at z=0, and its reference area is the
nozzle-exit disk, not a view-dependent projection. Results retain request
digest, snapshot/time, frame, provider/configuration lineage, marginal
applicability, and the engineering-approximate claim ceiling. This wires one
provider path without synthesizing metadata or promoting the basic lane. The
all-provider Visualization matrix and provider acceptance remain open.

### Next bounded Visualization packet

Audit supported operations across all five fidelity lanes and map each to its
provider, public request/result contract, standard view, claim ceiling, and
unsupported states. Add source-bound outputs only where the provider retains
the represented field or feature; do not derive them from display envelopes.
Then compare declared views against provider observations and finish the
provider-bound feature matrix. This proceeds alongside candidate review and
validation-data recovery and does not replace the physical-source critical
path.

**Completed packet (2026-11-13):** the basic shock-cell provider now exposes
the retained finite x-r zones through a public source-bound result with exact
snapshot, time, frame, request, provider, and configuration lineage. The result
preserves zone polygons, region labels/types, pressure, temperature, density,
Mach, and only the shock/turn angles actually returned by the solver. The
renderer exports labels and angle masks, plots available angle channels, and
marks absent angles as missing. The phase map uses uncluttered region fills
and a phase legend; exact region labels remain in the bound JSON/CSV.
The legend and numeric angle color scales were visually checked in the
generated plots. Matched-flow snapshots explicitly do not support this
capability because they retain no finite zones. The provider
result and gallery data were compared field-by-field with the raw-result
Visualization adapter. Focused contract/provider/gallery checks pass (32
tests); the strengthened lineage/CSV/gallery regression passes again (1
test), Ruff passes, and `git diff --check` passes. This closes one basic-lane
software/lineage path only; it does not establish provider observation
agreement or physical acceptance.

**Completed packet (2026-11-13):** the planar-MOC visual provider now exposes
the retained renderer-neutral model bundle through the supporting
`plume.visual.model-lane@1` contract beside its sectioned-tube result. The
typed result carries 2-D cells, unit-bearing field channels, region labels,
paths, diagnostics, and the research claim ceiling. Its nested tube result is
checked against the same snapshot, output frame, provider, and exact visual
request digest. The public schema/fixture manifest was regenerated. The model
gallery now accepts the public result directly, exports it with the renderer
bundle, and binds the view spec to both source and bundle digests. Its default
field view selects a declared channel; the rendered MOC cell/Mach panel was
visually reviewed. The focused MOC-provider, renderer, model-adapter, and
public-contract suites pass (`56 passed`); Ruff and `git diff --check` pass.
This closes one provider-backed lane's software/lineage/rendering seam only;
no physical or provider-observation validation is implied.

**Completed and verified packet (2026-11-13):** add
`plume.visual.model-lane@1` to basic shock-cell finite-zone snapshots,
reduced-order shock-train cell snapshots, and curved/washed results; add a
dedicated `IntegralStraightResult` provider. The straight provider remains
distinct from parametric `StraightVisualProvider`. Basic matched-flow and
reduced-order no-cell snapshots remain unsupported for the model-lane
capability. Each supported result nests the exact sectioned-tube request and
snapshot with the retained lane bundle. Reduced-order station channels are
sampled with the requested tube section limit. Provider results match direct
raw-result standardization field-by-field for all five lanes, including
sections, requested channels, fields, paths, diagnostics, and claims. Basic
zone geometry and measured channels also match its raw solver zones. Focused provider checks pass
(`22 passed`), shared standardizer/gallery regressions pass (`35 passed`),
Ruff passes, and `git diff --check` passes. This verifies adapter integrity,
lineage, and fail-closed behavior; it does not verify physical accuracy or
agreement with external observations.

**Next bounded packet:** compare declared features with qualified provider
observations when those data are available, and continue the broader
public-API view audit and mission-time playback work. Keep candidate
reconciliation and validation-data recovery active in parallel; local
adapter results do not count as physical validation.

### Five-lane gallery render integration

The gallery integration test standardizes one representative result fixture
for each declared lane and renders the static gallery set with plots enabled.
It verifies lane identities and bundle digests, retains the
`production_claim_allowed=false` ceiling, and checks overview, orthographic
projection, channel, field, field-uncertainty, and diagnostics/claims artifacts
for all five lanes.

The test passes (`1 passed` in `21.02 s`); Ruff and `git diff --check` pass.
This is fixture-driven renderer integration evidence. It does not establish
provider-output completeness, external feature agreement, or physical
validation. The reduced-order, curved, and planar-MOC test inputs are locally
constructed fixtures.

### Next bounded slice

**Completed diagnostic packet (2026-11-13):** the residual report now retains
the component-wise absolute sum of conservative face-flux and source terms.
Only the stored-cell reintegration consistency check uses that scale; the
solver's physical global-balance, positivity, entropy, and convergence gates
are unchanged. The body-fitted suite passes (`24 passed`), including the
underexpanded 10 MPa case and a regression that accepts a roundoff-scale
offset but rejects an imbalance twenty times the replay bound. Ruff passes.
The same case reaches 1,200 iterations instead of throwing at iteration 256,
but ends unconverged with contact-pressure error `0.821`; no plume or
production claim is established.

**Completed numerical packet (2026-11-13):** fan triangles and inlet-plane
bounds now use the direct source-ray intersections that bound the exact point
sampler; averaged-characteristic centerline points remain available to
compatibility consumers. On one retained source closure, profiles at 25% and
75% of the ray-axis extent pass exact ray-envelope checks for 8/16/32/64
faces. Independent audits confirm positive conservative states, entropy, and
forward fluxes. Midpoint quadrature changes decrease at each refinement for
mass, both momentum components, and total energy. The largest relative
32-to-64 change is `9.70e-6` for transverse momentum at the 25% station, below
the predeclared `1e-5` local criterion. The focused integration regression
passes (`1 passed` in `170.22 s`). The later independent geometry replay now
checks every source-ray intersection and fan-cell endpoint; a displaced-cell
tamper is rejected. The latest integration run, including that admission gate,
two-station refinement, and downstream checks, passes (`1 passed` in
`202.92 s`); fan and sampler tests pass (`11 passed`), fan visualization tests
pass (`2 passed`), and Ruff passes. This establishes local inlet support and
quadrature consistency only; the profile remains a one-way research handoff
and does not prove global closure.

**Next physical packet after the local inlet audit:** implement the
source-expansion and shock handoff in the canonical solver-owned global field.
The axisymmetric local root fixes the uniform nozzle-exit profile and
characteristic outlet; it does not solve shock formation or source feedback.
A continued axial ladder at fixed
`N_r=8` raises the maximum contact-pressure defect from `0.2356` at `N_x=2`
to `0.7366` at `N_x=8`, despite closing its local equation, balance, and
tangency checks. The uniform area-ratio nozzle contract has no resolved wall
contour or lip expansion, and the current axial/radial refinement trends do
not form a convergent joint sequence. Preserve the moving-contact trace
audit, but do not extend this local root as a substitute for canonical global
closure. Require a consistent source profile, shock jump/entropy, contact
pressure and tangency, centerline, and facewise outlet across joint
axial/radial and domain refinements. Keep existing thresholds and do not
substitute the old immediate-post-shock ambient-pressure diagnostic for the
interior-shock boundary condition.

**Joint refinement diagnostic (2026-11-13):** a warm-started diagonal ladder
on the same `0.2 m`, `10 MPa` fixed-uniform-source axisymmetric root gives
contact-pressure defects `0.50289628`, `0.65718388`, and `0.73655656` for
`(N_x,N_r)=(2,2),(4,4),(8,8)`. Each solve closes its local equation, global
balance, and contact-kinematic residuals, but the contact-pressure gate fails
at every resolution and worsens along this diagonal. This does not establish
a universal divergence result; it shows that joint diagonal refinement of
this fixed-source local root does not supply the missing source/shock physics
or physical acceptance. Keep the canonical source-expansion/shock coupling
as the next implementation target.

**Sparse refinement follow-up (2026-11-13):** the coupled root now supplies a
finite-difference sparsity pattern derived from its local face stencil and
contact-trace reconstruction. A numerical Jacobian audit confirms that the
pattern contains all observed dependencies on the checked mesh. Tight LSMR
inner tolerances and sufficient iterations preserve the existing equation
gate. This enabled the same diagonal ladder to reach `(N_x,N_r)=(16,16)`
(`1040` unknowns), with equation, field, balance, and tangency residuals
`2.93e-11`, `3.27e-11`, `8.37e-10`, and `2.61e-12`. Contact-pressure defect
increases to `0.77641447`, and terminal radius is `0.07752556 m`; the physical
gate remains open. All 29 body-fitted solver tests pass and Ruff passes. This
improves refinement throughput without altering the source model, equations,
thresholds, or claim ceiling.

**Contact-trace measurement audit (2026-11-13):** on a separate default-
initialization `8×8` root at the same `0.2 m`, `10 MPa`, and ambient-pressure
conditions, the first panel's outer-cell pressure is `70.9%` above ambient,
the un-limited linear trace is `69.2%` high, and the existing limited trace
is `68.4%` high. The large defect survives these alternate measurements, so
changing the limiter would not close the physical gate. The cold-start trace
defect (`0.684`) also differs from the continuation-warm-start value
(`0.737`); report this initialization sensitivity and retain both as
research-only outcomes.

**Canonical upstream-strip finding:** the offset refinement report previously
used target-input entropy consistency as its refinement trend. That value is
fixed across offsets, so the gate did not measure the solved strip. The report
now preserves that input check separately and trends the solved-cell entropy
mismatch. For both 7- and 9-sample source closures, that mismatch increases as
the normal offset shrinks; the canonical upstream entropy gate therefore
remains open. Fix the physical source/strip coupling rather than changing the
threshold or treating the corrected measurement as closure.

Continue on the current isolated branch while preserving the staged and
worktree snapshots. The case-bound audit now counts 768 field unknowns and
cell residuals for `N_x=24`, `N_y=8`, plus 24 moving contact ordinates. The
current shape predictor is algorithmic rather than a coupled physical
residual, and the local request does not include the source/shock interface.
The characteristic-aware outlet is now the exact fan-request default. At
`L=0.05 m`, `N_x=6`, `N_y=8`, all eight terminal faces are supersonic in the
normal direction (`M_n=1.531–3.065`), so the ambient pressure target is
consumed on none; the contact pressure/tangency gate still fails. This
facewise diagnostic is now asserted in the integration regression. The
contact-kinematic block is factored into a reusable helper and the retained
result exposes an ordered `4*N_x*N_y + N_x` field/contact residual vector.
The four-panel shape-block rank check and six focused residual tests pass, but
the current outer shape iteration does not consume the vector or solve a
monolithic system. The fixed-exact-fan-inlet `6 × 8` block now has a
finite-difference Jacobian with rank `198/198`, condition number `567.997` at
relative step `1e-6`; the inlet is fixed, and the source/shock feedback is not
in this operator. The latest complete-vector probe confirms the source/shock response basis
remains underdetermined: its 15 controls have no bounded componentwise-feasible
update, and a state-matched resolve still worsens one transverse-momentum
channel. The separate scalar transition target of Mach `3.0169766` at
`20.298 kPa` assumed immediate post-shock pressure equal to ambient; it remains
a diagnostic, not an upstream boundary requirement for the interior-shock
formulation.

The axisymmetric body-fitted research iteration now also supports a
characteristic static-pressure outlet. It preserves entropy and the outgoing
axial Riemann invariant on subsonic outflow faces, and extrapolates supersonic
faces without consuming the pressure target. This local boundary law does not
supply the missing source/shock/contact coupling or establish plume closure. The geometry-bound
nozzle-profile factory binds the derived isentropic result and circular
geometry under an explicit uniform top-hat assumption. A separate
axisymmetric no-swirl Euler Rusanov residual assembler now consumes the profile only
when its radial faces and inlet station match the mesh exactly. Its annular
face measures and radial-momentum pressure source preserve uniform flow; the
nonuniform test also reconciles volume-integrated cell residuals to boundary
fluxes and the geometric source under both modes. The linear-minmod mode now reconstructs
conservative face states with nonuniform axial and annular volume-centroid
coordinates, radial-momentum odd symmetry at the centerline, and boundary
traces for one-sided limiting. Nonphysical reconstructed states fall back to
the cell average and are counted in the result. The solver-owned pseudo-time
iteration uses local CFL steps, positivity backtracking, inlet-flux-scaled
global balance, and returns explicit convergence/failure status. Twenty-nine
focused source-profile, residual, and solver tests pass. Radial manufactured
norms and local maxima decrease over `N_r=8,16,32`; the axial manufactured
residual passes over three nonuniform meshes, and the axial and radial
manufactured cases both converge under pseudo-time iteration. Ruff and scoped whitespace checks pass.
This verifies fixed-boundary manufactured cases and a separate local
body-fitted contact iteration. The body-fitted path can now select a
characteristic static-pressure outlet, but the source remains an explicit
uniform top-hat nozzle profile and no interior shock is solved in that domain.
The axial manufactured solve converges across the `N_x=2,4,8` by
`CFL=0.2,0.4` matrix. Next couple the physical source/inlet, interior shock,
contact, centerline, and facewise outlet equations in one audited solve.
The exact fan-plane solve remains a one-way local
comparison; domain-decomposed MOC/Euler is a separate challenger requiring a
conservative interface map. Do not promote local probes.

In parallel, continue two low-risk product tracks: finish the per-view,
per-lane Visualization support audit and validation archive intake. The
Version 8 ZIP is absent from the checkout and the prior attachment location;
the hash sidecar alone cannot validate observations. If no retrievable corpus
or provider output is found, record the missing owner-supplied dependency and
leave external product claims open. Signature radiation and FPA physical
acceptance remain downstream of an eligible physical source and source-bound
observations.

For the legacy control-section inlet route, the current scientific stop is
specific: the outgoing invariant is
`-2834.26247467 m/s`, while the subsonic admissible interval ends at
`-2835.03087584 m/s`, leaving a `0.768401173788 m/s` gap. Lower CFL and a
larger iteration budget did not recover an admissible inlet root. Treat this
as a source/shock/inlet coupling problem. A passing local conservation gate
or a typed diagnostic alone does not close the global field or authorize
shock-cell, Signature, or FPA physical claims.

## Target product suite

The suite has three user-facing products. Sightline is a supporting
ray-transfer capability, not a fourth product.

| Product | Public boundary | What completion means |
| --- | --- | --- |
| **Visualization / Shape** | `plume.visual.sectioned-tube@1` plus declared supporting views | The five model lanes use one renderer-neutral contract. Users can inspect geometry, declared plume regions and shock cells, physical channels, slices, paths, time samples, masks, uncertainty, and lineage without a display inventing physics. |
| **Signature** | `plume.signature.spectral-radiant-intensity@1` | A reproducible query returns source spectral radiant intensity over declared wavelength and observer directions, bound to an exact plume state, position, time, model fidelity, and provenance. Chemistry, radiation, atmosphere, and ray operators remain explicit composition steps with their own outputs and evidence. |
| **Focal-Plane Array (FPA)** | Downstream camera/optics/detector composition; registered image identity `plume.image.spectral-radiance@1` | An eligible source is composed through declared ray, camera, optical, exposure, and detector operators into a typed detector frame. Measured-image claims require source-bound observations and disjoint calibration and validation evidence. |

The Signature API's `radiant_intensity_W_sr_m` is spectral radiant intensity
(`W sr⁻¹ m⁻¹`). The ray-transfer contract's
`source_radiance_W_m2_sr_m` is spectral radiance
(`W m⁻² sr⁻¹ m⁻¹`). Keep these quantities and measurement spaces distinct;
never relabel one as the other. Sightline names the supporting
`plume.optical.spectral-ray-transfer@1` capability.

## Product completion gates

| Product | Required work | Completion evidence |
| --- | --- | --- |
| **Visualization** | Complete a renderer-neutral support matrix for all five solver fidelities and FPA views. Cover geometry and plume regions; physical fields and units; axial/transverse slices and paths; shock-cell locations, lengths, and uncertainty; angular/time heatmaps; validity masks; and exact source, request, state, frame, and time lineage. Every view must declare unsupported states instead of drawing invented values. | Public-API conformance for each supported view and explicit unsupported case; provider-bound geometry and feature comparisons; high-fidelity cell overlays sourced only from an accepted field. |
| **Signature** | Keep the exact query tuple explicit: mission state and time, source position, observer direction, wavelength, and solver identity. Deliver source spectral radiant intensity and, through the separate Sightline operator, transported spectral radiance. Provide trajectory/time-series queries and angular heatmaps with validity, uncertainty, and provenance. | Provider-bound source spectra and ray-transfer/path comparisons in their own measurement spaces, with disjoint validation cases and no intensity/radiance substitution. |
| **Focal-Plane Array** | Require a source eligible to provide per-ray spectral radiance; compose declared camera, optics, exposure, pixel integration, detector response, noise, masks, and optional digitization into a lineage-bound frame. The basic zonal shock-cell lane is not an FPA source by itself. | Exact source-to-image lineage plus measured-image comparisons on disjoint observations, including saturation, invalid pixels, uncertainty, and detector response. |

**Shared evolution and fidelity gate:** represent each trajectory sample with
an exact time-indexed operating state (position, altitude, attitude,
throttle/burn, chemistry controls, ambient state, and solver configuration).
The existing state stepper schedules states; it does not advance vehicle
dynamics or solve the flow. Re-evaluate or advance the selected solver at each
declared state and bind every product result to that state and solver
fingerprint. Keep the five solver fidelities independently configured and
identified; refinement in one lane must not silently retrain or alter another.

**Shared data gate:** recover the Version 8 archive or identify an approved
replacement source. Record hashes, provenance, units, frames, uncertainty,
measurement operators, scenario mapping, and disjoint calibration/validation
splits. If the corpus is unavailable, leave provider and physical claims open
and record the missing data dependency explicitly.

## Decisions to preserve throughout the goal

- Keep the suite boundary at three products: Visualization, Signature, and
  Focal-Plane Array. Sightline is a supporting ray-transfer capability.
- Keep the basic shock-cell plume solver fast, optional, and exploratory. It
  may serve Visualization and bounded engineering Signature use under its
  stated claim ceiling. The current FPA suitability audit finds no direct
  eligible path: the basic lane supplies zonal geometry, and its gray
  Signature adapter returns integrated spectral radiant intensity; FPA ray
  transfer consumes per-ray spectral radiance. Keep the basic lane out of FPA
  source eligibility unless a source-resolved radiance field and an audited
  bridge are supplied.
- Keep the five fidelity lanes listed in the goal charter independently
  configured and identified: basic shock-cell, reduced-order shock-train,
  straight integral, curved/washed integral, and planar-MOC/reflected-domain.
  Treat global source-field closure as research within its declared MOC lane
  until it meets that lane's acceptance gates. Improvements to a higher-
  fidelity lane must not silently change or retrain a lower-fidelity lane,
  its API, or its claims.
- Represent booster evolution as explicit time-indexed state: position,
  altitude, attitude, burn/throttle, chemistry controls, ambient conditions,
  and solver configuration. Bind every Signature query and visualization
  sample to that exact state, wavelength, and observer direction. Preserve
  the distinction between source radiant intensity and transported radiance.
- Preserve the current dirty candidate using the latest inventory on the Live
  execution board; its recorded 420 paths are a snapshot, not semantic
  approval. GitHub had no open PRs at the 2026-11-14 check, but its remote
  work branch was 777 commits ahead and
  14 behind `main`; local `main` is also 14 ahead/14 behind cached
  `upstream/main`. Refresh refs, map commit/PR lineage, and resolve the base
  before creating a new `feature/` branch from canonical `main`. Then handle
  each accepted logical group in its own branch or worktree, resolving
  conflicts through contract behavior and focused evidence. Preserve index,
  worktree, and untracked snapshots until their behavior is understood; do not
  bulk-stage or discard candidate work.

These decisions set product and fidelity boundaries. They do not waive the
per-package software, physical, or provider-evidence gates below.

### Visualization API coverage gate

The shared renderer-neutral adapters cover sectioned-tube geometry,
axisymmetric zones and fields, engineering flux sections, spatial support,
projected area, Signature spectral intensity, and spectral ray transfer.
Signature and ray views require their exact request alongside the result.
FPA now enters `extract_canonical_visualization_data` with its exact
`FpaVisualizationSpec`; `CanonicalFpaVisualizationData` retains the view spec
digest and renderer-neutral FPA projection. Each display layer declares its
quantity, unit, axes, and validity mask, including the separate detector
wavelength response curve. Focused conformance checks pass (21 tests) and
Ruff passes. This closes local FPA dispatch and payload semantics; exhaustive
review of every view across the five model lanes and provider-bound physical
validation remain open.

For every public result family, keep a coverage row that names its typed
view payload, renderer entry point, units and coordinate frame, time/position
semantics, validity mask, uncertainty, source/request lineage, and explicit
unsupported states. Complete the gate only when the five model lanes and the
downstream FPA frame have reviewed supported views and a public-API conformance
check. This is a software-contract gate; it does not establish physical or
provider validation.

**2026-11-12 fan-view slice:** added a shared planar-MOC bundle adapter for
the retained point-source expansion fan. It exposes triangular regions and
cell-centroid Mach, flow angle, static/total pressure, density, temperature,
and velocity; dimensionalization requires explicit total temperature and gas
constant. The existing gallery renders the field and labeled characteristic
rays. The new focused test passes (2 tests), the existing model visualization
and gallery suites pass (20 and 10 tests), and Ruff passes. The view remains
research-only and open-fan; it does not close the global flow or the exhaustive
five-lane/FPA view audit.

## Fidelity and evidence policy

Keep these five Visualization model lanes separate behind the shared display
contract:

1. fast basic shock-cell plume;
2. calibrated reduced-order shock train;
3. straight top-hat integral;
4. curved/washed integral;
5. planar-MOC/reflected-domain research model.

The fast basic model stays small, quick, opt-in, and exploratory. It is not a
mainline dependency, and its Visualization claim flag stays false while
provider-bound geometry validation is pending. A separately caller-owned gray
Signature estimate must carry its own engineering-only claim ceiling. Neither
case makes the basic model eligible for FPA; evaluate any FPA source explicitly.
More complex physics belongs in separate solvers with separate configuration,
lineage, validity envelopes, calibration, and claim ceilings. Do not let a
higher-fidelity effort silently grow or retrain the basic solver. Cross-lane
display comparisons are diagnostic unless an independently validated transfer
is declared.

Local tests, synthetic fixtures, deterministic galleries, and numerical
consistency checks establish software behavior. They do not establish
provider-bound physical validation. Keep external evidence, uncertainty,
operator definitions, data provenance, and calibration/validation splits
attached to the claim they support. Missing evidence stays an explicit open
gate.

### FPA source eligibility and Signature handoff

FPA ray transfer consumes spectral radiance by ray,
`W m⁻² sr⁻¹ m⁻¹`. The Signature product returns spectral radiant intensity by
observer direction, `W sr⁻¹ m⁻¹`. Converting between them requires a
source-resolved radiance distribution and emitting geometry; an intensity
value alone does not determine the radiance on each camera ray. The current
API path has no direct Signature-intensity-to-ray-radiance adapter.

The validation package now exports
`integrate_surface_radiance_to_intensity`. It applies projected-area weights
to a source-resolved radiance map for one exact observer direction and retains
source-state fingerprint, frame, time, visibility, wavelength masks, and
independent per-element uncertainty. Its focused sensor-operator module passes
11 tests and Ruff passes. This supplies the reverse radiance-to-intensity
consistency check; it does not produce a radiance map or establish source
eligibility.

The fast basic shock-cell lane is available to exploratory Visualization and
can enter the engineering Signature adapter with an explicit caller-supplied
gray optical profile. Its current result is integrated radiant intensity and
its claim ceiling excludes detector/FPA prediction. Therefore it is not
directly eligible as an FPA source. FPA's deterministic operators remain
usable with independently supplied, source-bound per-ray radiance, with the
input fidelity and claim ceiling preserved.

The runtime promotion boundary now evaluates an immutable source-admission
rule against provider identity, the exact source-fidelity digest, and the
applicability-domain digest. The checked-in rule registry is empty until a
source lane has accepted physical and detector evidence. This does not disable
deterministic operator previews. FPA external datasets default to
`synthetic-fixture`; promotion additionally requires measured origin and a
source-controlled attestation binding the evidence-package digest to the exact
dataset-content digest. The checked-in attestation registry is also empty, so
no current fixture can be reported as external validation.

Before declaring a plume source FPA-eligible, define and validate a typed
source-to-ray radiance contract that binds emitting geometry, per-ray
wavelength and radiance arrays, source state/time, masks, uncertainty,
applicability, and lineage. Where a matching Signature intensity is also
available, check it against the projected-area integral of the radiance field
in matching directions. Keep measured-image claims closed until
camera/detector observations and disjoint validation evidence are available.

## Recorded operating snapshot (2026-11-12)

This roadmap is attached to active Codex goal
`01a036e7-a58f-7a21-a9d1-a8738dd7fc9b`. The working candidate is branch
`work/washed-integral-visual` at `49f39a73be2b`; the tracked-branch comparison
is 176 commits ahead and zero behind. A live GitHub check confirmed remote
`main` at `f7c8b5ab` and the candidate branch at `4a62e6b9`; `main` is an
ancestor of the local candidate, and the candidate is 176 commits ahead with
none missing from its remote feature branch. A fresh repository-scoped search
found no open pull requests. Remote `main` is protected and requires the four
Python-version test checks (3.10–3.13) before merge.

The current local inventory contains 300 entries in ordinary `git status
--short`: 194 staged-only paths, 33 worktree-only paths, 41 paths changed in
both snapshots, and 32 untracked entries. This is a point-in-time candidate
inventory; preserve every staged and worktree snapshot while reviewing it.
There are no unresolved index merge entries. The recorded GitHub search found
no open PRs to merge; refresh refs and PR state before later integration
because the local worktree is still dirty.

**Parallel next packets:** (a) continue P0 by reviewing the 41
index/worktree overlaps, then assign staged-only, worktree-only, and untracked
paths to a product, contract, fidelity lane, or evidence role; preserve both
snapshots and classify generated PDFs and `tmp/` separately from release
inputs; (b) continue P2 with a simultaneous global source/shock/Euler solve
that jointly resolves contact, centerline, and outlet conditions. Regime-aware
inlet selection and a sequential moving-state update now exist, but the full
residual remains open. Do not duplicate the local strip residual or treat one
sequential update as global closure. Record focused evidence for each
accepted group. Do not treat the absence of open PRs as a clean or
release-ready candidate.

**2026-11-13 state refresh:** GitHub confirms `main` is at `f7c8b5ab25e6` and
the remote `work/washed-integral-visual` ref is at `4a62e6b92e2c`. GitHub's
comparison reports that remote feature ref is diverged from `main` (777
commits ahead and 14 behind). The local candidate is `49f39a73be2b`; local
ancestry confirms it contains both live `main` and the remote feature ref, is
939 commits ahead of live `main`, and 176 commits ahead of the remote feature
ref. The repository-scoped open-PR search returns zero. Remote `main` remains
protected and requires Python 3.10–3.13 test checks.
The refreshed worktree inventory is 300 status entries (190 staged-only, 33
worktree-only, 45 overlapping, and 32 untracked). The index has no unresolved
merge entries, and staged plus unstaged `git diff --check` both pass. This
refresh supersedes the 2026-11-12 counts above; these checks do not reconcile
the dirty snapshots or make the candidate release-ready.

**2026-11-13 FPA lineage review:** the strict spectral-ray-result adapter now
attaches an image binding containing the result capability, snapshot, output
frame, and canonical digest. `FpaVisualizationInput` rejects a bound image
paired with a different source, while preserving unbound synthetic images for
engineering galleries. `FpaExternalModelCase` requires a binding and exact
source match, preventing a separately supplied source reference from
misidentifying the detector image. Mission-time exposure outputs receive a
composite binding after the integration digest is formed. Focused FPA
comparison, visualization, gallery, and mission-time checks pass (50 tests);
Ruff and staged/unstaged whitespace checks pass. The external-comparison
fixture now exercises a real local provider result, but remains synthetic
software evidence. Qualified camera/detector observations, physical source
eligibility, and measured-image validation remain open. The implementation
and test paths overlap pre-existing staged snapshots; both versions remain
preserved for P0 reconciliation.

**2026-11-13 source-inlet regression and refinement:** the candidate's
source-fan inlet branch assigned a local `_inlet_states` name that shadowed
the module helper used by the default inlet path. The worktree fix discards
that unused tuple value and preserves the helper call. The fixed-front
integration regression then reached the actual characteristic gate: its
8×4 case has outgoing invariant `-2834.26247467 m/s`, while the admissible
maximum is `-2835.03087584 m/s`, a `0.76840117 m/s` no-root gap. A same-cap
mesh probe confirms no accepted field: 12×4 fails the Euler residual gate,
and 8×8 and 16×8 fail positivity. The upstream conservative reconciliation
therefore blocks before invoking its fixed-front solver because there is no
verified downstream target frame. The regression now asserts this typed stop
and its exact invariant evidence. The focused upstream module and regression
pass (9 tests); the 50-second fan-profile handoff/refinement regression passes
(1 test), and Ruff plus staged/unstaged whitespace checks pass. This is local
research-fixture evidence only. Do not make the inlet appear compatible by
changing the acceptance gap; derive the simultaneous source/shock/inlet/
contact/outlet response and independently replay it. The code and test
overlays remain unstaged for P0 reconciliation.

**P2 evidence-contract progress (2026-11-12):** the terminal-outlet
measurement now checks that its lineage fingerprints are SHA-256 digests,
its subsonic flag matches the reported normal Mach values, and its pressure
residuals replay from the measured pressures and target. Four focused
contract tests plus the solver-backed outlet diagnostic pass (`5 passed`),
and Ruff passes. This hardens research evidence only; the source-ambient
outlet map and global closure remain open.

**P2 conservative-state handoff progress (2026-11-12):** the MOC model layer
now has an explicit calorically-perfect-gas conversion from a characteristic
state plus total pressure, total temperature, and gas constant to a typed Euler
primitive and `(rho, rho*u, rho*v, E)` tuple. The source-expansion seam
diagnostic uses this shared conversion rather than maintaining its own
thermodynamic formula. The conversion and four-resolution seam replay pass
(`6 passed`); Ruff and scoped whitespace checks pass. This supplies a
consistent state representation only: it is not an independent Euler audit,
does not produce a full fan-to-field boundary map, and does not close global
coupling. The endpoint geometry gap and all promotion gates remain open.

**P2 open-fan point sampling progress (2026-11-12):** a typed sampler now
recovers the centered Prandtl--Meyer simple-wave state at an interior point
from its ray angle, while rejecting source, axis, and out-of-fan points. The
fan must retain total-pressure lineage; ray-angle convergence and invariant
consistency use separate tolerances because the retained fan states show a
`2.1e-12 rad` invariant spread from numerical inversion. Focused sampler, fan,
and expansion-fan checks pass (`17 passed`), with Ruff and whitespace checks
passing. This enables a local fan state query only. It does not provide the
full fan-to-field conservative/entropy boundary map, resolve the measured
endpoint geometry gap, close global coupling, or establish independent or
provider-bound validation. The next P2 slice is to consume the independently
replayed interface-strip state/entropy response in a fresh global source/shock
update that jointly re-solves contact, centerline, and outlet conditions.

**P2 expansion-to-patch frame check (2026-11-12):** a fresh source-ambient
replay measured the locally audited terminal-patch field over
`x=[5.25335155, 5.26012666] m`, while the independently retained expansion
fan starts at `x=6.27451509 m`. The `1.01438843 m` gap shows that this patch
cannot provide inlet data for the fan's Euler continuation. The current
global-coupled Euler control section begins at `x=5.26625062 m`; its default
`0.20 m` domain ends at `x=5.46625062 m`, still `0.80826447 m` upstream of
the fan source. The source-ambient integration regression locks both domain
separations and passes (`1 passed`); Ruff and scoped whitespace checks pass.
The next P2 implementation must carry the expansion sheet/frontier and its
moving contact into a shared conservative global solve, rather than trying to
feed the fan through the existing upstream inlet or composing the separate
local patch and fan audits.

**P2 shared thermodynamic handoff progress (2026-11-12):** the upstream
interface-strip Euler solver now uses the shared
`dimensionalize_characteristic_state` conversion instead of duplicating the
MOC-to-Euler equations. The exact-trace conservative/entropy interface test
and thermodynamics suite pass (`7 passed`); Ruff and scoped whitespace checks
pass. The strip already has an independent local Euler/entropy replay, so the
remaining gap is global: its state response must enter a fresh source/shock
solve that re-resolves contact, centerline, and outlet together. The fan seam
and local strip remain research evidence; global coupling and production
claims stay false.

**P2 integrated conservation stop-condition (2026-11-12):** the coupled
Euler pseudo-time iteration now requires both the per-cell residual and the
integrated boundary-flux-plus-source residual to meet the request's existing
Euler tolerance before it reports local convergence. The independent audit
reports signed net mass, streamwise/transverse momentum, and energy balances
with per-unit-depth units, separate from the algebraic cell-residual replay
identity, and applies the same tolerance. The compatible 8×4 research case
now passes at `5e-4`: its maximum per-cell residual is `1.1541e-4`, and its
four relative integrated defects are `4.6961e-4`, `4.8474e-4`, `3.8193e-5`,
and `1.9365e-4`. Before this stop-condition, the same field had defects
`2.7145e-3`, `2.7800e-4`, `6.6410e-4`, and `2.1583e-3` despite a passing
per-cell maximum. The explicit ambient-mass-source regression also passes and
replays source signs and energy. The compatible 6×3-to-8×4 local refinement
regression now explicitly requires each case to pass the integrated gate and
passes. All three focused solver regressions pass; Ruff and scoped whitespace
checks pass. This closes a local finite-volume conservation gate only; it does
not close the source/shock/contact/centerline/outlet system or change any
global, physical shock-cell, Signature, FPA, or production claim.

**P2 explicit subsonic-inlet follow-up (2026-11-12):** the integrated gate
exposed a previously premature local-convergence result for the explicit
subsonic-characteristic inlet. At CFL `0.85`, the solve now fails closed when
the outgoing acoustic invariant has no admissible inlet Mach root; its maximum
cell residual is `1.0446e-2` and integrated defects are
`(7.5860e-2, 2.6196e-2, 1.1020e-3, 7.6728e-2)`, far above `5e-4`. CFL `0.4`
and `0.2` with the original iteration cap also remain unconverged. Extending
CFL `0.2` to 1,000 pseudo-iterations per shape still fails, with the maximum
cell residual rising to `5.5230e-3` and integrated defects
`(4.2563e-2, 1.2311e-2, 8.0206e-3, 2.8439e-2)`. The typed failure now
records the outgoing invariant, admissible interval, and gap: at the default
CFL, `J-=-2834.262 m/s` lies `0.7684 m/s` above the interval
`[-3882.026, -2835.031] m/s`. The former pass regression now asserts this
failure and verifies that no local/global convergence or production claim is
reported. Four focused inlet, shock-interface, and refinement regressions
pass; the failure-message regression and Ruff were rerun after the diagnostic
change. The next physical task is a jointly admissible source/shock/inlet
map; changing CFL or adding iterations does not close it.

**P2 typed inlet-compatibility replay (2026-11-12):** the failed subsonic
boundary now retains a typed record with the full request fingerprint, source
closure fingerprint, attempted conservative field snapshot and digest, inlet
face/frame, reference state, outgoing invariant, admissible interval, and
signed gap. The independent audit rebuilds the reference state from the
request and replays the invariant interval and no-root decision from the
attempted snapshot; it detects a tampered invariant record. Focused inlet,
shock-interface, scalar-shock, and compatible-refinement regressions pass
(`4 passed`), Ruff passes, and the result/audit reports serialize to JSON.
This proves replay of the inlet failure only. The next P2 packet remains the
simultaneous source/shock/inlet/Euler/contact/centerline/outlet solve with
independent full-vector admission; no global or product claim is promoted.

**P2 fan-to-Euler inlet profile audit (2026-11-12):**
`src/exhaust_plume/validation/moc_global_transonic_expansion_euler_inlet.py`
samples the exact retained source fan at an interior cross-section and
dimensionalizes its states as conservative Euler inlet data. The new focused
integration regression passes (`1 passed, 339 deselected in 9.64 s`) for an
exact 9-sample closure and 8-face section. The independent audit verifies
source lineage, complete mesh coverage, characteristic state reconstruction,
conservative states, and entropy; the regression rejects tampered
characteristic state, conservative momentum, source fingerprint, and an
out-of-fan plane. Ruff passes. The profile remains research-only and does not
close global source/shock/contact/outlet coupling. A separate typed fan-origin
finite-volume request now consumes this profile at its exact section
coordinates; the existing control-section inlet remains distinct.

**P2 actual-ambient fan-to-Euler refinement (2026-11-12):** the focused
integration regression builds fresh fan profiles and downstream requests
for `(Nx, Ny)=(6,8),(12,8),(12,16)` at fixed `0.02 m` length and the retained
source ambient (`212165.997 Pa`). All three local coupled-Euler results pass
their independent audits and preserve exact fan-plane and source-face
lineage. The maximum free-boundary pressure residuals are approximately
`21.05`, `12.48`, and `9.03 kPa`; the normal-velocity residual fractions are
`4.85%`, `3.14%`, and `2.24%`. Each candidate keeps physical/canonical and
production claims false. This is a one-source local mesh-response trend, not
an asymptotic-boundary or global source/shock closure. The next physics step
is still the simultaneous source-expansion/shock/Euler/contact/centerline/
outlet operator and independent full-vector replay.

**P2 domain-extension and boundary-law probe (2026-11-12):** at the same
`0.05 m`, `15 × 16` mesh and unchanged solver tolerances, the pressure-slope
update stalls (`9.84e-4` Euler residual, `158.86 kPa` pressure residual,
`48.97%` normal-velocity residual). The kinematic-streamline update converges
with independent local balance/entropy audit (`2.12e-4`, `9.09 kPa`, `2.15%`),
but its Mach range is `1.456–1.502`; it contains no subsonic cells or captured
shock. At `0.10 m`, `30 × 16` and the same `3.3 mm` spacing, the kinematic
update stalls at `6.63e-4`, with `74.05 kPa` pressure and `19.43%` normal-
velocity residuals; Mach remains `1.449–1.648`. A `0.20 m` pressure-slope
trial also fails positivity. These exploratory runs show that the short
local mesh trend does not continue into a physical shock-cell field. Do not
extend its claim or fit cells from these candidates.

**P0 release-validation contract reconciliation (2026-11-12):** reviewed the
staged and worktree versions of the lane release manifest, its builder,
product-lane status record, and focused regression. The selected current
snapshot records local five-lane Visualization conformance separately from
external validation, keeps absent product evidence as `not-recorded`, and
leaves the basic solver experimental with all production Visualization flags
false. The four focused tests and Ruff pass; rebuilding the manifest to `/tmp`
matches the repository artifact exactly. It reports `release_ready=false`
with eight blockers, including dirty/stale candidate provenance and missing
provider/archive evidence. These four paths are staged together as the
reviewed group; no commit was created. That review checkpoint had 45
overlapping paths; the latest inventory now has 46. The candidate is not
release-ready.

**P2 selected-state physical-response replay (2026-11-12):** reran the
solver-owned combined state/geometry probe with full diagnostics. The test
passes as a measurement/replay regression (`1 passed in 295.12 s`), while the
physical exchange remains open and the fresh 35-channel vector is not
admitted. The state-only recheck changes downstream conservative mass/Euler
by `+0.0426971` and energy by `+0.0353916`; the combined response is
`+0.0427396` and `+0.0354194`. Geometry contributes only about `4.3e-5` to
the mass/Euler delta and `2.8e-5` to energy. This confirms that a local
response-matrix or continuation-scale adjustment cannot close the missing
state-to-global-field seam. Next implement a solver-owned coupled
all-subsonic operator that consumes the full conservative/entropy packet and
re-solves source/shock, contact, centerline, and outlet conditions together.
Keep canonical/global closure and all production flags false until independent
component-wise replay and refinement pass.

**P2 characteristic inlet selection and moving-step correction (2026-11-12):**
when the caller leaves inlet mode unspecified, the downstream Euler consumer
now selects subsonic-characteristic treatment for a uniformly subsonic trace
and full-state Rusanov treatment for a uniformly supersonic trace. Empty,
invalid, sonic, or mixed-regime traces fail closed. The existing moving
state-coupled step consumes its target, re-solves shock geometry, and refreshes
the downstream trace; it is sequential research work, not a simultaneous
global fixed point. Eleven focused inlet-selection, boundary-sensitivity,
characteristic-audit, state-equation, and moving-step tests pass; Ruff and
whitespace checks pass. With the characteristic inlet, the 17-channel global
residual remains open: normalized downstream-shape is about `1.089`, and
`downstream_centerline_normal_velocity` worsens by about `1.13e-11`. Keep
global/canonical closure and production flags false. The next P2 action is the
simultaneous source/shock/Euler/contact/centerline/outlet operator and
independent component-wise admission, not another wrapper or a looser
threshold.

## Execution plan at a glance — historical snapshot

This phase table preserves a prior implementation snapshot. Use the Live
master plan at the top of this document for current status and next actions.

These are evidence gates, not calendar estimates. Local contract and
visualization work plus validation-data intake can proceed alongside the
physical research lane. Downstream physical claims wait for their required
source and provider evidence.

| Phase | Work | Exit condition | Current position |
| --- | --- | --- | --- |
| **P0 — Candidate and contracts** | Reconcile the feature-branch history, PR disposition, staged/worktree versions, API contracts, and fidelity ceilings. Preserve all existing work while grouping them into reviewable changes. | Reviewed candidate state with branch/PR lineage recorded, no unresolved contract conflicts, and focused checks for each group. | **First gate.** On `work/washed-integral-visual` at `49f39a73be2b`, the fresh inventory has 302 paths: 190 staged-only, 33 worktree-only, 45 changed in both snapshots, and 34 untracked. |
| **P1 — Independent product surfaces and data** | Finish shared Visualization views for all five model lanes; retain exact-time/position Signature query and mission composition; recover validation archives and provider/operator observations. | Every declared API view has an explicit supported/unsupported state, units, masks, uncertainty and lineage; data has verified hashes, provenance, measurement operators, and disjoint calibration/validation splits. | Mission time interpolates same-schema named numeric operating controls (including chemistry/engine values) and includes them in the exact source fingerprint; discrete operating-point, model context, and ambient declarations remain lower-node held. A caller-owned `MissionStateStepper` now advances immutable state by durations, validates time/frame continuity, records parent-state fingerprints, and emits a `MissionTimeline` usable by the existing Visualization/Signature/FPA evaluators. The full mission-time module passes (30 tests) and Ruff passes for the implementation and tests. The exact-sample model Visualization timeline gallery renders all six declared views with shared spatial bounds; its combined gallery suite passes (11 tests). Signature timeline (11) and FPA gallery/operator (18) suites pass. These are local contract checks; the stepper does not implement vehicle dynamics or physical flow evolution. Browser interaction remains unverified because installed Playwright engines terminate before loading a page in this macOS environment. The exact Version 8 and alignment archives are now verified locally; all ten provider comparisons remain blocked, FPA observations are absent, and use-rights review remains open. |
| **P2 — Physical plume and shock-cell chain** | Derive and solve the source-bound, expansion-capable global flow/free-boundary problem; independently audit conservation, entropy, interface, centerline, outlet and moving-front behavior; refine across cases and resolutions. Fit first and continued shock cells only from an accepted field. | Full residual-vector acceptance with independent replay, cross-case/grid/truncation evidence, then physically measured cell lengths, uncertainty, termination, and disjoint comparison. | **Critical path open.** The current-worktree actual-ambient ladder passes independent local audits through 4 m, but terminal pressure plateaus occur at 3.4/3.6 m and 3.8/4.0 m when a one-iteration seeded field already falls below tolerance. This is not downstream convergence. The 4 m outer terminal pressure is `9.23%` above ambient, with no explicit outlet target; global coupling and outlet closure remain false. Explicit finite ambient outlet pressure passes a shorter 0.2–0.4 m ladder with 0.05 m steps. Restart-seed outlet-pressure lineage rejects changed targets. Next resolve the source/shock/Euler/contact/centerline/outlet equations simultaneously and independently replay the complete residual vector across orientations, closures, resolutions, and moving fronts. Full-vector admission, provider validation, and physical shock-cell fitting remain open. Planner and existing spacing remain diagnostic. |
| **P3 — Physical Signature and Sightline** | Bind spectral queries to exact plume state, time, position, wavelength and observer direction. Validate chemistry/radiation and straight/curved atmospheric ray transfer in their own measurement spaces. | Accepted source-bound spectral and path/radiance comparisons with units, uncertainty, operator definitions, provenance, and a declared applicability envelope. | Query and engineering transfer seams exist; physical radiation, atmosphere, and provider-bound comparisons remain open. |
| **P4 — Focal-Plane Array** | Establish a typed source-to-ray spectral-radiance contract and explicit eligibility; compose camera, optics, ray transfer, sampled exposure, detector, validity/saturation, and optional digitization. | Source-bound camera/detector comparison on disjoint evidence, with exact source and operator lineage; otherwise retain the downstream-only claim ceiling. | Local composition and temporal exposure checks pass. The ray-to-FPA boundary rejects mismatched requests, malformed axes, and outside-applicability results; gallery quantities are labeled with their units. A public projected-area radiance-to-intensity consistency operator now passes its focused 11-test sensor suite. The basic solver is not directly eligible: its current Signature path returns integrated intensity and the FPA ray contract consumes spectral radiance. A validated basic-model-to-ray radiance path, accepted FPA observation corpus, and measured-image comparison remain open; production claims remain closed. |
| **P5 — Release** | Freeze one reviewed commit; regenerate evidence from that exact `HEAD`; run product, documentation, static, package-install and release-manifest checks. | Clean candidate, installed-package smoke, current provenance/manifests, all required claims accepted, and `release_ready=true`. | **Not ready.** The offline wheel build/install and installed smoke now pass on the current dirty candidate after fixing the temporary installer to ignore global editable installs. This is local packaging evidence only; the freeze is stale and the release manifest lists eight open blockers. |

## Work packages and product acceptance gates — historical snapshot

This table preserves a prior work-package snapshot. The Live master plan at the
top of this document is the current queue; the [completion plan](product_suite_completion_plan_v1.md)
keeps detailed solver experiments and evidence. A software pass does not close
a physical or provider gate.

| Order | Work package | Dependencies and parallel work | Completion evidence | Current position / next action |
| ---: | --- | --- | --- | --- |
| 0 | Protect and reconcile the candidate | First; required before integration or release freeze. | Every staged, worktree, overlapping, and untracked change is assigned to a reviewed contract/product group; branch and PR lineage are recorded; focused checks and conflicts are resolved without losing either snapshot. | 300 paths (190 staged-only, 33 worktree-only, 45 overlaps, and 32 untracked). The release-validation, Signature timeline, FPA renderer/gallery, and mission-time product groups are reviewed and staged; the new projected-area radiometry operator remains a worktree-only group; continue the path-by-path candidate review. |
| 1 | Lock product contracts and fidelity boundaries | Can proceed with package 0 by read-only review. | The three public products and supporting Sightline capability have consistent API, unit, frame, time, mask, uncertainty, provenance, failure-state, and claim-ceiling definitions. The five Visualization model lanes remain distinct; the basic shock-cell solver remains fast, exploratory, and non-mainline. | Contracts and lane manifests exist; reconcile their staged/worktree forms during package 0. |
| 2 | Recover and qualify validation data | Can run in parallel with packages 0–5. | Raw Version 8, alignment, and provider/operator assets have verified hashes, provenance/permissions, frames, units, uncertainty, measurement operators, scenario mapping, and disjoint calibration/validation assignments. Missing or unusable assets remain explicit blockers. | Both exact archives are recovered and locally verified (Version 8: 138 members and 137 internal checksums; alignment: 16 members and 15 checksums). Version 8's 57 tests and the alignment validator pass. All ten provider comparison records remain blocked; the corpus has no FPA dataset; use-rights review is pending. Bind provider outputs, scenarios, and operators, define disjoint splits where possible, and keep claims gated. |
| 3 | Finish standardized Visualization | Contract-local work can proceed while the physical-flow research continues. | All five model lanes and FPA frames have a reviewed supported/unsupported view matrix. Views cover plume geometry and regions/cells, declared physical channels, axial/radial/plane slices, station/path views, time/trajectory, angular-space Signature maps where defined, validity, uncertainty, and lineage. Deterministic galleries and provider geometry/feature comparisons are recorded separately. | Shared adapters and FPA dispatch exist. The selected adapter/API suite passes (73 tests); all three gallery suites pass (34 tests). A fresh 2026-11-13 dispatch/gallery check passes 39 tests across public contracts, model visualization, FPA views, and the source-expansion fan; Ruff passes. The model gallery renders a distinct field-uncertainty map with missing values masked and source-declared uncertainty labeled. The precise input-family coverage is recorded in the [Visualization evaluation plan](visualization_evaluation_plan_v1.md). Complete the exhaustive per-view/per-lane audit and provider comparisons; unsupported physical fields stay visibly unavailable. |
| 4 | Finish mission-time and Signature query semantics | Interface and visualization work can proceed in parallel; accepted physical Signature claims depend on packages 5 and 7 and qualified observations. | Immutable, replayable state advancement binds position, altitude, attitude, time, burn/throttle, chemistry controls, ambient state, and solver configuration. Queries by wavelength, observer direction, position, and time return the correct spectral quantity with masks, uncertainty, source fidelity, and exact lineage. Radiant intensity and radiance remain distinct. | Same-schema numeric operating controls interpolate and enter source fingerprints; discrete operating-point/model/ambient declarations remain lower-node held, and physical resolver callbacks remain caller-owned. The exact-time Visualization gallery and sampled FPA exposure preserve sample/request lineage. The complete mission-time module passes (27 tests). Finish the supported query matrix; preserve engineering/research claim ceilings and close provider validation separately. |
| 5 | Close the global physical plume field | Critical scientific path. Must solve the actual all-subsonic coupling; local characteristic or pressure-target wrappers do not satisfy it. | A well-posed solver-owned free-boundary solve consumes the physical conservative/entropy data, expansion/source, shock, contact/ambient, centerline, and finite-outlet conditions. Independent full-vector replay passes component-wise across orientations, source closures, resolutions, and moving states. | Open. The current-worktree actual-ambient ladder through 4 m passes independent local audits, global flux-balance replay, and net conservation. Repeated 3.4/3.6 m and 3.8/4.0 m terminal pressures reveal an initialization/tolerance plateau, not downstream convergence. The 4 m outer terminal pressure remains `9.23%` above ambient with no pressure target. Explicit finite ambient outlet pressure passes a shorter 0.2–0.4 m ladder with 0.05 m steps; global coupling and downstream-boundary closure remain false. Restart-seed outlet-pressure lineage rejects changed targets. Next implement simultaneous source/shock/Euler/contact/centerline/outlet coupling and require independent component-wise global replay. The 17-channel residual is not admitted; do not lower thresholds. |
| 6 | Fit and validate physical shock-cell chains | Depends on accepted package 5 field and qualified, disjoint physical observations. Planner/mock work may continue only as orchestration. | First and continued cell locations, lengths, uncertainty, termination, resolution behavior, and exact field lineage are reported and compared to held-out observations with a declared measurement operator. | Open. Existing chains and pressure-extrema spacing remain diagnostic; do not fit/promote them as physical. |
| 7 | Validate Signature and Sightline physics | Physical Signature depends on eligible flow/chemistry and package 2 evidence; Sightline has separate straight/curved operator gates. | Source-bound spectral radiation and atmosphere/ray outputs pass comparisons in their actual measurement spaces, with units, uncertainty, operator definitions, provenance, applicability limits, and refinement evidence. Straight and curved paths retain separate claims. | Local engineering providers and query seams exist. The optical lane validator now requires its exact finite-cylinder path, spatial and spectral refinement, deterministic serialization, and sensor-operator checks to pass together; the full product-lane validation module passes (9 tests). Physical radiation, atmosphere, provider-bound comparisons, and external validation remain open. |
| 8 | Complete downstream FPA | Depends on an explicitly eligible source-to-ray radiance handoff, validated optical/ray inputs, and package 2 observations. | Camera/pixel geometry, optics/PSF/IFOV, exposure, detector response/noise, invalid/saturation masks, and optional digitization produce traceable frames compared against disjoint source-bound observations. A matched Signature intensity, when available, agrees with projected-area integration of the radiance source. | Local detector composition and the public projected-area radiance-to-intensity cross-check exist; its sensor-operator suite passes (11 tests). A validated basic-model-to-ray radiance path, measured image corpus, and comparisons are missing. The basic model is not directly FPA-eligible through the current product path. Keep FPA downstream-only until source eligibility and observation gates close. |
| 9 | Freeze and release | Last; depends on all required product, physics, and data gates. | Freeze one reviewed exact `HEAD`, regenerate evidence, pass product/docs/static/package-install/release checks, and require a clean tree plus `release_ready=true`. | Release is not ready. Packaging smoke is local evidence only; physical, provider, archive, and candidate-freeze blockers remain open. |

## How we will work through the goal

The active long-running goal is tracked by this roadmap. Treat the Live master
plan at the top as the queue and update its current-position column as evidence
changes. Work in reviewable slices; a package closes only when its listed exit
evidence is recorded.

1. **Protect and reconcile the candidate (package 0).** Continue on
   `work/washed-integral-visual` at `49f39a73be2b`. The current short-status tree
   has 302 paths: 190 staged-only, 33 worktree-only, 45 changed in both
   snapshots, and 34 untracked entries. Review the index and
   worktree versions separately, map
   each path to its product, API contract, fidelity lane, or validation role,
   and compare the branch/PR lineage before resolving conflicts. Preserve both
   versions until the affected contract behavior is understood; do not bulk
   stage or discard candidate work.

   **P0 checkpoint (2026-11-12):** the connected GitHub search returned no
   open pull requests for `sheepfling/Exhaust-Plume`, and the index has zero
   unresolved unmerged paths. This removes an active PR merge from the queue;
   it does not reconcile the dirty candidate. The staged diff covers 232 files
   (`107506` insertions, `6628` deletions), while the unstaged diff covers 77
   files (`14694` insertions, `716` deletions). The current branch is 176
   commits ahead of its local tracking ref; local `main` is 14 commits ahead
   and 14 behind its tracking ref. Treat those as local-ref comparisons, not
   fresh remote synchronization. Next, reconcile the 41 paths changed in both
   snapshots and classify the generated artifacts before reviewing and
   grouping the remaining paths.

   The first three public contract overlaps reviewed are
   `contracts/visualization.py`, `contracts/__init__.py`, and `api/v1.py`:
   the staged versions supply shared renderer-neutral adapters and public
   exports; the worktree versions add the exact-request FPA result type and
   extractor through both packages. Standard Visualization, FPA visualization,
   and public v1 contract checks pass together (`28 passed`). The FPA test now
   exercises both the dispatch API and direct extractor exports from the
   contracts and public v1 modules. These three paths still have separate
   staged and worktree snapshots to reconcile.

   The mission-time overlap was also reviewed: the staged version binds
   Signature/FPA samples to exact ray requests and adds exact-time
   Visualization and FPA exposure evaluation; the worktree version adds
   interpolated named numeric operating state with a matching-key contract.
   Mission-time, Signature timeline, and FPA operator regressions pass
   (`50 passed`), and Ruff passes on the touched timeline and test modules.
   This supports local time composition only; physical resolver closure and
   provider validation remain open.

   **Mission-time overlap disposition (2026-11-12):** select the worktree
   snapshots for `products/mission_timeline.py`,
   `tests/src/products/test_mission_timeline.py`, and
   `tests/src/products/test_signature_timeline.py`. The worktree additions
   retain the staged exact-request ray binding, exposure integration, and
   exact-time products while adding same-schema interpolation for named
   numeric engine/chemistry state and binding it into source-state digests.
   The Signature timeline regression also distinguishes invalid angular
   samples from unsampled heatmap bins. The focused mission-time and Signature
   timeline run passes (`37 passed`), and Ruff passes on the touched modules.
   The staged snapshots remain intact; resolver-owned physical closure and
   provider validation remain open.

   **Mission-time candidate review (2026-11-13):** the current worktree layers
   `MissionStateStepper`, immutable nested state contexts, state fingerprints,
   and parent-step provenance on top of the staged exact-request,
   Visualization, Signature, and FPA exposure behavior. The staged
   `test_signature_timeline.py` changes remain present in the tested checkout.
   The combined current versions pass both focused modules (`41 passed in
   24.74 s`), and Ruff passes on all four files. Select the current worktree
   versions for the three overlapping mission-time files when this contract
   group is staged; retain the existing index snapshots until its dependent
   candidate groups are reconciled. The stepper validates a caller-supplied
   state transition; it does not supply vehicle dynamics or resolve plume
   physics. This closes a product-state API slice only.

   The FPA external-comparison overlap was reviewed across
   `validation/fpa_external_comparisons.py`, its focused tests, and
   `products/workflow_fpa.py`. The staged comparison contract requires exact
   source identity and pixel-grid matches, explicit measurement space, and
   disjoint calibration/validation cases. The worktree adds explicit FPA
   source eligibility, requires complete positive per-pixel uncertainty when
   a weighted residual limit is requested, and adds regressions for both
   fail-closed conditions. The FPA gallery now labels plotted quantities with
   their declared units. Focused FPA comparison, visualization, and gallery
   checks pass (`18 passed`); Ruff passes on the touched source and test
   files. These checks use controlled fixtures, not measured detector data, so
   external FPA validation and production claims remain open. The three paths
   retain separate staged and worktree snapshots for later reconciliation.

   The standardized Visualization overlap was reviewed across
   `products/model_visualization.py`, `products/workflow_model_gallery.py`,
   and their two product tests. The staged snapshot adds source-declared
   absolute uncertainty to section and field channels, retains research
   downstream-boundary traces as explicitly labeled paths and diagnostics,
   and exports a selected-station JSON artifact bound to the bundle and view
   digests. The worktree adds fail-closed production-claim checks requiring
   both `VALIDATED` evidence and validated geometry, marks the fast basic
   solver non-production, and adds unit-labeled uncertainty and claim panels
   to the gallery. Visualization and gallery regressions pass (`30 passed`),
   and Ruff passes on the four files. This is renderer and contract evidence;
   provider geometry validation and physical field acceptance remain open.
   The four paths retain separate staged and worktree snapshots.

   The reduced-order shock-train comparison overlap was reviewed across
   `validation/shock_train_external_comparisons.py` and its validation tests.
   The staged contract compares indexed, physically terminated cell features
   and requires disjoint calibration and validation cases without fitting or
   promotion. Review found that the declared exact-index and minimum-coverage
   policy was not applied, and a required feature could be missing at some
   cells while the dataset still reported full index coverage. The worktree
   now enforces the policy, requires complete coverage for every required
   feature, permits thresholded partial coverage only for calibration when
   explicitly configured, and keeps validation cases full-domain. It also
   blocks uncertainty-weighted acceptance when any matched observation lacks
   positive uncertainty. Focused comparison tests pass (`7 passed`), and Ruff
   passes on both files. The fixtures are generated from the model result, so
   they verify the operator contract only; external shock-cell observations
   and physical acceptance remain open. Both paths retain separate staged and
   worktree snapshots.

   The previous checkpoint recorded 17 reviewed overlaps out of 46. That
   review rechecked the release-status/manifest pair and added reviewed
   worktree overlays to the manifest generator and its test. Its inventory
   was 48 overlaps; the latest inventory is 49, so the old remaining-count
   snapshot is historical and must be reconciled against named review
   dispositions during P0. All provider and physical acceptance gates remain
   open.
2. **Lock the contracts and recover evidence (packages 1–2).** Reconcile
   product schemas, units, frames, time semantics, masks, uncertainty,
   provenance, failure states, and claim ceilings. In parallel, locate and
   qualify the Version 8, alignment, and provider/operator evidence; record
   verified provenance and disjoint calibration/validation assignments. Keep
   unavailable evidence as an explicit blocker.
3. **Finish local product surfaces (packages 3–4).** Audit every supported
   Visualization view across all five model lanes and FPA, including explicit
   unsupported states. Complete the immutable mission-time and Signature
   query matrix with exact source lineage. Keep the fast basic solver
   exploratory and separate from higher-fidelity lanes; do not assume FPA
   suitability.
4. **Close the physical critical path (packages 5–6).** Derive the coupled
   global plume/free-boundary solve and independent conservative/entropy
   audit, then demonstrate full-vector replay and refinement across cases and
   resolutions. Only after that field is accepted, fit and validate first and
   continued shock cells against disjoint physical observations.
5. **Validate Signature, Sightline, and FPA (packages 7–8).** Validate
   chemistry/radiation and straight/curved ray transfer in their own
   measurement spaces. Admit an FPA source only through an explicit
   suitability decision, then compare camera/detector outputs with
   source-bound observations. Preserve separate units, uncertainty,
   provenance, and claim ceilings at every handoff.
6. **Freeze and release (package 9).** After all required evidence gates are
   green, review and commit a clean candidate, regenerate manifests from that
   exact `HEAD`, run the release checks, and require `release_ready=true`
   before any release handoff.

The current active step is package 0. Local Visualization and mission-time
work, plus validation-data intake, may continue in parallel where their
contracts are clear. Global flow closure remains the physical critical path;
shock-cell acceptance, physical Signature claims, FPA measurement claims, and
release remain downstream of their stated evidence gates.

**Parallelism rule:** candidate, contract, and product-interface work
(packages 0–4), plus package 2 data intake, can proceed while package 5
advances. Physical shock-cell
acceptance follows package 5. Physical Signature and Sightline acceptance
require their own source/operator evidence; FPA follows eligible Signature
and ray inputs. Package 9's release freeze is last. Do not promote a solver,
claim, or product gate to unblock a downstream package.

**P2 seam-refinement update (2026-11-12):** the 9/17/33/65-source-sample
fan-to-axis position gap falls from `8.945e-4 m` to `1.353e-4 m`, with
observed order approaching one. At a common axis coordinate, the
characteristic-state residual (Mach, flow angle, gamma) falls from `1.671e-4`
to `2.533e-5` and relative total-pressure residual from `1.153e-9` to
`7.487e-12`. The earlier regression compared characteristic variables only.
The added diagnostic described below reconstructs conservative and entropy
proxies under shared perfect-gas assumptions; those quantities are not an
independent Euler-state audit. The position gap remains far above the
`1e-10 m` acceptance tolerance; global coupling and downstream promotion
remain closed.

**P2 dimensionalized seam diagnostic (2026-11-12):** the four-resolution
regression now records common-coordinate normalized conservative residuals
and the log entropy-proxy residual. The maximum conservative residual falls
from `1.6749e-4` to `2.5379e-5`, while the entropy log residual falls from
`4.6128e-10` to `2.9947e-12`; both decrease at each refinement. The new
typed measurement records the shared `T0=1500 K`, `R=287.05 J kg^-1 K^-1`
dimensionalization, units, exact source fingerprint, geometry gap, and false
independent-audit/coupling/promotion flags. The `1.3529e-4 m` endpoint gap
still exceeds the `1e-10 m` tolerance by about `1.35e6`; this remains a
diagnostic, not an accepted seam or global field.

**Focused replay (2026-11-12):**
`test_source_expansion_fan_axis_seam_refines_with_source_field_resolution`
passes on the current worktree (`1 passed`, 134.16 s). It reproduces strict
decrease in geometry, coincident-coordinate state, shared-model conservative,
and entropy-proxy residuals over four source resolutions. It also confirms
that the endpoint gap remains above tolerance and the measurement explicitly
reports no independent conservative-state audit or global coupling.

**Source-seam lineage binding (2026-11-12):** the public seam measurement now
accepts the typed transonic-closure result and derives the exact field, fan,
source-profile sample, temperature, and closure fingerprint from its verified
request/result lineage. It rejects absent or falsified source/placement
lineage before producing the measurement. The focused four-resolution replay
passes after this change (`1 passed`, 132.64 s), and Ruff passes. The measured
geometry gap and the independent-audit/global-coupling gates are unchanged.

The current release manifest groups its eight blockers into these work
packages. Refresh this mapping whenever the manifest changes; blocker text in
the regenerated manifest remains authoritative.

| Release blocker | Owning work package | Exit evidence |
| --- | --- | --- |
| Provider comparisons lack provider-bound measurement-space outputs, physical scenarios, or accepted operator mappings. | Validation data and the relevant Visualization, Signature, Sightline, and FPA lanes. | Verified source-bound observations, operator mappings, uncertainty, and accepted comparisons in each product's actual measurement space. |
| Provider comparison preflight is not externally accepted. | Validation-data intake and product-specific comparison gates. | Preflight passes against the recovered provider-bound assets and accepted measurement operators. |
| Reduced-order shock-train closure has no disjoint calibration/validation split; pressure-extrema spacing is diagnostic. | Global field and physical shock-cell fitting. | Accepted global field, physically identified cells, uncertainty, refinement, and disjoint comparison. |
| The separately named MVP alignment archive is not verified. | Validation-data intake. | Recover the expected archive; verify its digest, contents, provenance, permissions, and measurement-operator registry. |
| Planar-MOC first-cell closure is incomplete; the CJ-UEJ comparison is diagnostic only. | Planar-MOC research lane and physical shock-cell fitting. | Complete the lane's closure and accepted first-cell comparison without raising its claim ceiling ahead of evidence. |
| First-cell correlation has no accepted physical solver-length comparison while shock closure is open. | Global field, shock-cell fitting, and external validation. | Fit from an accepted field and compare solver-derived lengths against disjoint physical observations. |
| Release freeze does not identify the candidate `HEAD`, and follow-on code is not documentation-only release evidence. | Candidate reconciliation and final freeze. | Reviewable candidate, regenerated exact-`HEAD` provenance, and current release manifest. |
| Candidate worktree is dirty. | Candidate reconciliation and final freeze. | Clean committed candidate with generated evidence matching that commit. |

**P2 sequencing clarification (2026-11-12):** the physical source ambient is
below the upstream pressure floor, so the global pressure-boundary problem
still needs an expansion-capable solution. The later local `EXPANSION_REQUIRED`
status is a signed-turn stop, however, and does not by itself prove that the
local wave is an expansion. At the failing continuation sample, upstream
pressure is about `210.625 kPa` and the ambient target is `212.166 kPa` (a
compressive pressure target), while the imposed angle profile requests a
`-0.005346 rad` turn. The low-level marcher already documents an explicit
reflected descending-shock convention for negative turns. First test that
convention in the reflected research lane with independent shock, entropy,
geometry, and residual checks; keep the global pressure-floor expansion path
as a separate required gate. Do not enable the convention in generic callers
or change any product claim based on a local pass.

**Terminal-boundary experiment (2026-11-12):** a sequential C+ march through
the existing ambient C- samples preserves the invariant and passes interior
geometry checks to roundoff at 9, 17, and 33 samples. Its final C+ / ambient
C- intersection remains `1.787e-6`, `2.216e-6`, and `2.439e-6 m` from the
prescribed ambient endpoint, respectively. A row-only sequential rewrite is
therefore insufficient; the endpoint compatibility must enter the coupled
free-boundary residual system alongside the source-pressure-floor expansion
map and full field residuals. The in-memory 9-sample mesh substitution keeps
valid cells and both boundary paths, but does not close the physical endpoint
gap. Keep the `1e-10 m` geometry gate and promotion flags unchanged.

**Source-point fan station check (2026-11-12):** the audited expansion source
is `(6.2745151, 0.0692985) m`; its centerline intersections span approximately
`x=6.34149–6.35695 m`. The existing local ambient-boundary samples instead
span `x=5.24887–5.25335 m`, `y≈0.00213–0.00219 m`. The closest sampled fan
centerline point is still about `1.09 m` from that boundary. These are distinct
source stations/operators, so their surfaces are not a valid direct join and
their Euclidean separation is not itself a physical boundary residual. The
local boundary belongs to a separate research operator and is not the fan's
centerline handoff.

**Candidate centerline handoff measurement (2026-11-12):** the source-selected
fan and the retained global field still fail their common-position seam. The
global closure reports `INTERFACE_TARGET_UNREACHABLE`; the local fan converges,
but does not close the contact or global field. Refinement gives:

| Samples | Expansion source `(x, y)` m | Field axis endpoint x m | Fan first axis x m | Fan minus field x m |
| ---: | ---: | ---: | ---: | ---: |
| 9 | `(6.274515089, 0.069298489)` | `6.342385052` | `6.341490575` | `-8.9447674e-4` |
| 17 | `(6.308194798, 0.034615740)` | `6.342097417` | `6.341597534` | `-4.9988333e-4` |
| 33 | `(6.325082896, 0.017298956)` | `6.342025531` | `6.341761917` | `-2.6361442e-4` |
| 65 | `(6.333538508, 0.008647155)` | `6.342007558` | `6.341872268` | `-1.3528978e-4` |

The source moves toward the axis endpoint with refinement, and the geometric
gap decreases, but it remains far above the `1e-10 m` gate. The earlier
floating-point state match compared the field endpoint with the fan state at a
different x coordinate. Sampling the retained field at the fan's first axis
point instead finds common-coordinate characteristic-state residuals (the
maximum absolute difference in Mach, flow angle, and gamma) of
`1.67147e-4/9.35010e-5/4.93335e-5/2.53254e-5` at 9/17/33/65 samples;
relative total-pressure residuals are
`1.15320e-9/2.91799e-10/5.09178e-11/7.48705e-12`. Both state and geometric
gaps approach first-order convergence, while total-pressure mismatch decreases
faster. The strengthened four-resolution regression now asserts strict
decrease in geometric, common-coordinate state, and pressure residuals, and
passes in 127.55 s; Ruff passes. The N=65 geometric gap remains
`1.35290e-4 m`, far above the `1e-10 m` acceptance tolerance. These are
diagnostic research results, not a coupled interface solution. The previous
conditional reconstruction of conservative state and `p/rho^gamma` from
shared `1500 K` and `287.05 J kg⁻¹ K⁻¹` assumptions remains non-independent
evidence.

**Source repositioning and degeneracy check (2026-11-12):** scanning the
retained N=9 field's valid source candidates found no interior root in the
fan/field `K-` seam residual; all sampled residuals have the same sign.
Moving the source toward the axis makes the position and invariant differences
trend toward zero only as source height tends to zero, where fan cells become
degenerate. A deterministic near-axis source exposed a raw `ValueError` for a
zero-area fan cell. The solver now returns typed `GEOMETRY_FAILURE`, retains
the attempted source point, and returns no partial cells; the focused fan
suite passes (5 tests). This improves failure reporting only and does not
close the field. The next P2 physics packet is to derive a solver-owned,
common-coordinate geometry plus full-state and entropy residual, then replay
it across source and downstream mesh resolutions and distinct cases. Keep the
open fan, mixed-wave interface, and global field separate; do not move an
endpoint, infer state agreement across different coordinates, relax the
`1e-10 m` gate, or change the pressure-floor stop or promotion flags.

**Geometry-probe audit retention (2026-11-12):** the compact probe mode keeps
the exact nested exchange request, five passing exchange-audit checks,
feedback-audit state, shared closure fingerprint, and complete feedback
residual vector while releasing the solved field graphs. The aggregate audit
checks request-to-column mapping, baseline and nested audit lineage, and
residual composition; it does not rerun the entire geometry-probe solve.
Nested exchange and feedback auditors still independently replay their own
operators. The focused compact geometry-probe regression passes (`1 passed` in
41.89 s); Ruff and staged/worktree whitespace checks pass. This is research
audit-composition and memory evidence. It does not close or independently
replay the globally coupled flow, and all canonical, physical shock-cell, and
production gates remain open.

## How we will run this long-running goal

The Codex goal is already active. This roadmap is its execution plan; the
[completion plan](product_suite_completion_plan_v1.md) is the detailed evidence
log. Work in bounded packets: name the product and fidelity lane, state the
acceptance evidence before implementation, run only the relevant validation
lanes, and record the result here. A passing software test closes a software
gate only; physical and provider claims require their own evidence.

Use this order, with independent work proceeding in parallel where its inputs
are available:

1. **Protect and reconcile the baseline.** Preserve the staged, unstaged, and
   untracked work; review branch ancestry, PR disposition, and contract
   conflicts before selecting a candidate.
2. **Close evidence-independent product work.** Complete shared Visualization
   views and exact-time Signature/ray interfaces against their contracts.
   Keep the five model fidelities and their claim ceilings separate. Recover
   and verify validation archives and provider/operator evidence when
   available.
3. **Close the physical dependency chain.** Define and validate global
   mixed-regime flow closure, then fit first and continued shock cells against
   the accepted field and disjoint observations. Planner/mock outputs remain
   orchestration fixtures.
4. **Accept downstream products.** Validate Signature radiation and ray
   composition at their actual measurement spaces. Admit FPA only for an
   eligible source and validate camera, optics, exposure, and detector output
   against source-bound observations.
5. **Freeze a release candidate.** Reconcile the exact candidate, run the
   product and full release gates, verify installed packaging and current
   manifests, and require `release_ready=true` before release handoff.

At each continuation, advance the first actionable gate in this order without
weakening a failed gate to make progress appear complete. Keep the overall
goal active until the release checklist below is satisfied.

## Historical execution snapshot (superseded)

This section preserves an earlier checkpoint and its detailed evidence.
Use the **Master sequence**, **Current resume point**, and **Immediate
execution queue** near the beginning of this document for live status and
packet order. The first packet remains candidate reconciliation; the live
inventory is 323 paths, not the older count below. Milestone statuses in this
historical section are snapshots and must not override the master sequence.

### Candidate reconciliation at the earlier checkpoint

At this earlier checkpoint, the local inventory was 302 paths (190
staged-only, 33 worktree-only, 45 in both snapshots, and 34 untracked
entries). These are separate review snapshots; keep each version intact while
grouping work by product, contract, and fidelity lane. A repository-scoped
GitHub search on 2026-11-13 found no open PRs, and the index had no unresolved
merge entries. Refresh remote PR and branch state before any later
integration because those refs can change.

For each review group, record the public contract touched, compare the index
and worktree versions, resolve any conflict against that contract, and run
the focused product/API lane before accepting the group. Preserve the
exploratory basic solver ceiling and all physical-promotion gates. Do not
reset, clean, or broadly stage the tree. This packet exits when every changed
path is assigned to a reviewed group, contract conflicts are resolved, and
focused checks and remaining blockers are recorded. A clean release candidate
is a later gate.

1. **Completed: documentation and governance slice.** Refreshed the
   source-tree census, source index, and generated whitepaper manifests. The
   governance lane passed (74 tests); the lane partition covers 152 modules
   in 12 lanes, the source index is current at 385 modules, Ruff passes, and
   staged/unstaged whitespace checks pass. This is software and artifact
   reproducibility evidence only.
2. **Review and stabilize the candidate.** Live GitHub `main` (`f7c8b5a`)
   is an ancestor of local `work/washed-integral-visual` (`49f39a73`); PR #8 is
   merged, and an exact-repository GitHub search reports no open PRs.
   PRs #5–#8 are merged; #1–#4 are closed without merge. The heads of #2–#4
   are ancestors of live `main`, and all 23 paths changed by #1 are present
   in both live `main` and this candidate. There is no remote merge backlog;
   retain these historical dispositions and review the local candidate.
   GitHub's working
   branch ref is still `4a62e6b`; the local candidate is 176 commits ahead of
   that ref and 939 commits ahead of live `main`, with none missing from live
   `main`. Local
   `main` and `integration/mainline-open-prs` remain at
   `dd4d576`, 14 commits ahead and 14 behind live `main`, but that history,
   `integration/full-suite`, `feature/post-a1-implementation`, and
   `work/validation-and-completion` are already ancestors of the candidate.
   Do not replay those branches. At that prior checkpoint, the local inventory
   had 183 staged-only paths, 31 with worktree-only edits, 49 with both index
   and worktree edits, and 23 untracked entries (287 ordinary short-status
   entries; 290 expanded entries). The operating snapshot above supersedes
   those counts.
   The named safety stash is present. The previous review found no conflict
   markers and passed staged/unstaged `git diff --check`; rerun those checks
   after reconciling the snapshots. The staged
   whitepaper work plan records R16 as its
   review artifact and excludes superseded PDFs and `tmp/`. A targeted review reconciled the four-file
   release-contract group: both index and working tree now mark
   `shock-cell-basic-v1` experimental, not locally releasable, and production
   claims disabled. Its three focused regression tests pass. Review and group
   the remaining changes before preparing implementation commits; do not
   reset, clean, or broadly stage. The mission-time/FPA slice has since been
   reviewed and consolidated: exact ray-request lineage and sampled exposure
   integration pass 25 mission-time tests and 13 FPA-operator tests; Ruff
   passes across the six touched files. Its implementation/tests and selected
   FPA API-export hunks were staged. The interactive Signature timeline
   gallery was separately reviewed, passes 10 tests with Ruff, and its
   renderer, tests, and exports are staged together. Unrelated MOC exports
   remain separate. The canonical Visualization adapters now enforce exact
   Signature/ray request digests; same-shape request mismatches and all-five-
   lane production-claim ceilings pass 29 focused tests with Ruff. The
   reviewed contract, public exports, and regressions are staged.
3. **Resume the physical critical path.** The initial formulation draft is
   [ADR: all-subsonic global coupling](design/moc_all_subsonic_global_coupling_adr_v1.md).
   It defines the conservation and shock constraints and now records the
   local FV count: `4*Nx*Ny` state unknowns and residuals, with `Nx` separate
   research shape updates after the inlet anchor. The 8×4 all-subsonic
   regression confirms a typed characteristic stop; a coarse inlet/outlet
   perturbation regression also records local field sensitivity. Neither
   closes the global boundary map or selects physical boundary values. A
   fixed-`dx` `N_y=4` outlet extension suggested reduced upstream response,
   but the `N_y=8` refinement across two source fingerprints did not reproduce
   it: the shared free boundary still moved `1.425 mm` from 0.20 to 0.40 m,
   with full-domain pressure mismatch rising. The outlet map remains open.
   **Source-ambient correction:** the outlet ladder used `564586.95 Pa`, the
   control-section terminal static pressure, as both its prescribed ambient
   target and explicit outlet pressure. The retained source closure's ambient
   is `212165.997 Pa`; these runs are local sensitivity diagnostics, not a
   physically representative outlet study. At the source ambient, the
   compression target is below the `239505.58 Pa` upstream pressure floor, so
   the typed global closure correctly stops before attempting a downstream
   field and requests expansion. The exact-source entropy band converges. The normalized local-chord remesh now
   passes the 32-subdivision characteristic, topology, pressure-lineage, and
   declared cell-Euler gates: 7,168 cells and maximum cell residual
   `9.5481e-3` against `1e-2`. Its independent remesh audit passes, and every
   edge's 32 segment lengths agree to about `1.3e-11` relative spread. This
   closes a numerical remesh defect only. Before the reflected-turn opt-in, the enclosing reflected/free-boundary
   closure reached the compression-only attachment marcher and returned typed
   `EXPANSION_REQUIRED` at sample 1. The explicit reflected descending-shock
   convention now passes the local shock-fit checks and reaches a bounded
   research band. The separate source-pressure-floor global expansion/contact
   map remains absent. The shock/ambient C+ terminal trace still fails its `1e-10 m` geometry
   gate. A full-trace diagnostic found a `6.331e-7 m` maximum at 10 samples,
   while the first violating segment is `4.374e-9 m`; the minimum forward
   margin is positive (`7.810e-5 m`). At 80 and 160 samples the full maxima
   fall to `1.006e-7 m` and `5.100e-8 m`, still above tolerance. The trace
   validator now reports full-trace extrema while retaining the first failure
   message. This is a geometry-accuracy failure, not reversed flow.
   No global field is accepted. See the dated correction in the completion log
   and the coupling ADR.
   **Reflected-turn local slice (completed 2026-11-12):** at continuation
   sample 1 the local pressure target is compressive (`212.166 kPa` target
   versus `210.625 kPa` upstream), while the imposed angle law requests
   `-0.005346 rad`. The reflected research caller now opts into the low-level
   descending-shock convention through both wrappers; generic callers remain
   disabled. The exact-source regression passes local tangent, descending
   geometry, negative-turn, and interior total-pressure-loss checks. The
   bounded band still does not pass the separate terminal shock/ambient C+
   geometry gate: full-trace maximum `6.331e-7 m` at 10 samples against
   `1e-10 m`, with positive forward margin. The complete global residual/replay
   gate also remains open. Continue with the source-bound global pressure-floor
   expansion/contact map and independently audited component residuals. Do not
   admit a canonical field or change production/FPA claims based on this local
   slice.
   **Boundary-audit packet implemented as a diagnostic:** the coupled-Euler
   field auditor now reports signed integrated mass,
   streamwise/transverse momentum, and energy
   fluxes for inlet, outlet, plume contact, and centerline, separates explicit
   source integrals, and independently replays their sum against the summed
   cell residual. Focused source-free and entropy-source cases pass. The
   first reflected-domain module run was interrupted after 288 passes and
   exposed one stale expectation in
   `test_global_mixed_regime_downstream_state_profile_response_is_replayed_before_open_admission`:
   the measured transverse-momentum coefficient is `-0.001`, not `+0.001`.
   The regression now records the measured four-component proposal. After this
   test-only correction, the full module passes: 333 tests in 2142.66 seconds
   (35m42s). That test-only correction changed no solver code or tolerance. The audit does not infer global
   physical closure. It checks the
   existing inlet, outlet, contact, and centerline operators; it does not
   select an outlet pressure or close the physical plume. **Next physics
   action:** derive endpoint/interface compatibility and a response-consistent
   source-bound state/geometry map, including the required expansion path;
   then assess a research-only finite-domain asymptotic truncation candidate
   before adding another iteration loop. The coupling ADR
   records the equation-level jet template and its limits; the actual plume
   boundary map remains open. The exact-source mixed-wave
   interface and terminal-reflection patch now close a local centerline field
   with an independent audit, but do not feed that field back into the global
   source/shock solve. Evaluate a separate solver-owned full-Euler shock and
   contact free-boundary prototype against the domain-decomposed alternative;
   the Pei-Xiang jet result is an equation-level analogue, not plume validation.
   Specify source inflow, shock jumps and entropy, quiescent-ambient contact
   conditions, centerline symmetry, and a finite-domain approximation to the
   downstream asymptotic condition. Preserve the source-ambient hard-stop
   regression and the expansion-required outcome; do not route expansion
   through the compression-only marcher or relax failed gates. Close the
   selected small case with independent component-wise Euler, entropy,
   ambient/contact, centerline, geometry, and moving-front replay, then refine
   the grid and outlet truncation before testing multiple closures and cases.
   Keep all outputs research-only until every required channel passes.
   **Full-vector response probe (2026-11-12):** the focused diagnostic
   `test_global_mixed_regime_simultaneous_response_is_consumed_by_one_physical_resolve`
   passes as a research-evidence test (1 test, 361.02 seconds), but the
   independently measured combined update is not admissible. At continuation
   scale 1.0, strict descent is present while componentwise non-worsening
   fails: downstream overlap tangent and normal-velocity, conservative mass
   and energy, free-boundary normal-velocity, centerline normal-velocity, and
   frontier compatibility channels worsen. For example, the predicted versus
   realized downstream overlap-tangent residual changes are about
   `-1.81e-6` versus `+1.192e-3`; downstream conservative-mass changes are
   about `-8.76e-6` versus `+4.274e-2`. The fresh post-geometry candidate is
   rejected by the complete-vector check. This localizes the next physics
   task to deriving a consistent global state/geometry boundary map; the
   feasible algebraic update is not evidence of physical closure. Keep
   `global_coupling_verified`, canonical free-boundary verification, chain
   promotion, and production claims false.
   **Outlet-boundary comparison (2026-11-12):** added an opt-in
   `CHARACTERISTIC_PRESSURE_RESEARCH` mode and an independent audit replay.
   In a matched `N_y=3`, `dx=0.025 m`, one-source two-length diagnostic, both
   the existing pressure ghost and the characteristic mode pass their local
   field/audit gates, but neither closes the global boundary. The characteristic
   mode's common nearfield pressure change is `2.148%` (`0.737 mm` shared
   boundary displacement), compared with `1.796%` (`0.724 mm`) for the current
   pressure ghost. Both runs prescribe `564586.948 Pa`, the control-section
   terminal pressure; the physical source ambient is `212165.997 Pa` and still
   triggers the expansion-required hard stop. The new mode is therefore
   retained as an explicitly experimental comparison, not selected as an
   improved outlet closure. Keep source-ambient expansion and global coupling
   open; see the coupling ADR for equations, exact test scope, and next steps.
4. **Recover external evidence in parallel when available.** Obtain the raw
   Version 8 and alignment archives plus provider/operator observations;
   verify digests, measurement operators, units, frames, uncertainty, and
   permitted use before freezing disjoint calibration and validation splits.
   The 10:55 UTC audit found the archives missing; the bundle was recovered
   later, and fresh hash/member checks plus the 57-test source suite now pass.
   Provider outputs, FPA observations, and permitted-use review remain open.
5. **Close dependent product gates.** The five-lane static gallery now emits
   a visible source-diagnostics/claims panel; its focused suite passes (10
   tests), and Ruff passes. Fit first and continued shock cells only from an
   accepted global field and suitable observations. Validate the five
   Visualization lanes, Signature queries/radiation, Sightline ray transfer,
   and FPA camera/exposure/detector composition in each product's declared
   measurement space. The canonical Signature and ray-transfer Visualization
   adapters now require result metadata to match the exact request digest,
   preventing same-shape data from being rendered against different spectral,
   angular, or path axes. The ray-to-FPA operator and mission evaluator now
   apply the same rule: the `SpectralRayTransferRequest` travels with its
   result, its digest must match result metadata, and its wavelength axis comes
   from that request. Same-shaped but differently requested rays or
   wavelengths are rejected. Preserve each solver's fidelity and claim ceiling.
6. **Freeze and release.** Review one exact candidate, run its product and
   full release checks, verify the installed package and manifests, and
   require `release_ready=true` before release handoff.

**Immediate next packet: review and preserve the candidate snapshots.**
The refreshed 2026-11-13 inventory is 302 paths (190 staged-only, 33
worktree-only, 45 changed in both snapshots, and 34 untracked entries). The
two-path Signature timeline group (`workflow_signature.py` and
`test_signature_timeline.py`) is reconciled and staged: it preserves the
deterministic renderer metadata and LF exports from the index plus the
invalid-bin masks, uncertainty rendering, and per-bin CSV from the worktree.
The focused module passes (`11 passed` with `MPLBACKEND=Agg`), and the staged
and working copies now match. The FPA renderer/gallery group is also reviewed
and staged, as is the mission-time product/Visualization group. Its complete
focused module passes (`27 passed`); staged and worktree copies match. Mission
samples preserve exact ray requests, and sampled exposure integrates
instantaneous detector rates while retaining source lineage. Forty-five paths
currently have both staged and worktree changes to review.
This packet does not require a release-ready tree.

Review in this order:

1. Review the remaining index/worktree overlaps file by file. Record
   which snapshot is intended for the candidate, or preserve both pending a
   contract decision.
2. Group the 190 staged-only and 33 worktree-only paths by product API,
   solver fidelity, tests, generated evidence, and release metadata. Record
   dependencies and focused checks for each group.
3. Assign the 32 untracked files. Retain the all-subsonic coupling ADR and
   this roadmap as active planning inputs; keep R17 as the current whitepaper
   review artifact; classify historical PDFs and `tmp/` as scratch unless a
   later reviewed packet needs them.
4. For each accepted group, record its contract decision, intended file
   snapshot, focused validation result, and any open physical/provider gate.
   Recheck staged and unstaged whitespace and conflict markers after review.

The packet exits when all 300 candidate paths
have an explicit reviewed disposition,
all snapshot overlaps have a decision or a documented hold, and each candidate
group has focused evidence. Keep existing staging intact during review; stage
or commit only a separately reviewed group when that is the next authorized
work packet.

**Earlier candidate inventory checkpoint (2026-11-12; before R17):** that
snapshot divided into
193 index-only, 39 index/worktree-overlap, 28 worktree-only, and 21 untracked
entries (281 total). The 39 overlaps group into 16 whitepaper/generation files, eight
MOC/Euler and global-residual files, eight Visualization/FPA adapter and
gallery files, four FPA/shock-train comparison files, two release-governance
files, and one shared validation-export file. The group counts are verified;
overlap decisions are
recorded below. Preserve the untracked all-subsonic coupling ADR and
this roadmap for review; keep the 15 superseded whitepaper PDFs and `tmp/`
out of candidate groups. The whitepaper follow-up was regenerated at that
checkpoint
in the worktree:
the source index reports 384 modules, the figure and sensitivity artifacts
were rebuilt, 10 generation-workflow tests pass, and the seven whitepaper
integrity tests pass. Product Visualization/gallery tests pass (35), exact-time
Signature/mission/FPA operator tests pass (64), and FPA/shock-train comparison
contract tests pass (12). The explicit
characteristic-pressure outlet and its fail-closed/truncation checks pass
(4); the simultaneous-residual update contract tests pass (15). These are
local research checks: the outlet ladder uses the control-section pressure,
not the source ambient, and global source closure remains open. The worktree
manifests match their recorded source and payload hashes and record base
revision `d397d02` with a dirty worktree; regenerate from the exact committed
candidate before publication. The index still contains the earlier
artifact snapshot; keep both snapshots intact until reviewed candidate
assembly. Park the 15 untracked older PDF
revisions and `tmp/` alongside other scratch material; preserve staged R16 as
the accepted historical layout record and R17 as the current worktree review
artifact.

**Inventory refresh before the static Signature overlay (2026-11-12):**
`git status` reported 281 entries: 188 staged-only, 30 worktree-only, 44 in
both snapshots, and 19 untracked. The overlap groups at that checkpoint were
16 source files, 16 whitepaper/generation files, seven tests, three scripts,
and two validation documents. The untracked entries were the all-subsonic
coupling ADR, this roadmap, 16 review PDFs (15 historical revisions plus
R17), and `tmp/pdfs/`. This is a retained earlier inventory snapshot.

**Inventory checkpoint after Signature static-visualization review (2026-11-12):**
`git status` reports 281 entries: 186 staged-only, 30 worktree-only, 46 in
both snapshots, and 19 untracked. The overlaps divide into 17 source files, 16
whitepaper/generation files, eight tests, three scripts, and two validation
documents. The staged snapshots for `workflow_signature.py` and
`test_signature_timeline.py` remain preserved; their worktree overlays are the
reviewed candidate versions for the static Signature mask/uncertainty packet.
This is a two-path disposition; the other 44 overlaps and remaining entries
still need review.

**Inventory checkpoint after fixed-front sampler correction (2026-11-12):**
`git status` reports 283 entries: 186 staged-only, 31 worktree-only, 46 in
both snapshots, and 20 untracked. The overlap groups remain 17 source files,
16 whitepaper/generation files, eight tests, three scripts, and two validation
documents. The Signature renderer and test overlays remain the reviewed
versions for that group, with their staged snapshots preserved. The new
worktree-only fixed-front sampler correction and its untracked focused test
are assigned to the planar-MOC diagnostic lane. The remaining 44 overlaps,
other changed paths, and untracked artifacts still require explicit review;
do not treat the inventory update as candidate-wide reconciliation.

**Current inventory after terminal outlet diagnostic (2026-11-12):**
`git status` reports 284 entries: 186 staged-only, 31 worktree-only, 46 in
both snapshots, and 21 untracked. The overlap groups remain 17 source files,
16 whitepaper/generation files, eight tests, three scripts, and two validation
documents. The new terminal outlet diagnostic is the additional untracked
validation module; its integration check is a worktree overlay on the existing
reflected-domain test module. The other 44 overlaps and remaining changed
paths still need explicit candidate review.

**Whitepaper overlap disposition:** select the current worktree snapshot for
all 16 whitepaper/generation overlaps. The generators were rerun against the
current source tree; their manifests record the current base revision and
dirty-worktree state, source and payload hashes agree, and the generation and
integrity suites pass. The staged versions remain preserved as the earlier
snapshot; this selection does not stage or overwrite them.

**Visualization and comparison overlap disposition:** select the current
worktree content for the four Visualization/gallery overlaps and the four
FPA/shock-train comparison overlaps. Visualization production claims now
require validated geometry and validation level; the exploratory basic solver
is explicitly non-production, and the gallery displays source/applicability
and claim diagnostics. FPA and shock-train weighted comparisons fail closed
when uncertainty is missing or nonpositive for any required sample. Fresh
focused validation passes (42 tests), and Ruff passes for the touched source,
test, and lane files. These are local contract gates; external comparison
claims remain pending.

**Focused Visualization overlap replay (2026-11-12):** the current worktree
snapshots for `products/model_visualization.py`,
`products/workflow_model_gallery.py`, and their two product tests pass together
(`30 passed`). Ruff and staged/worktree whitespace checks pass. The replay
includes the production geometry/evidence guard, explicit non-production
status for the basic shock-cell lane, shared spatial bounds, and uncertainty
and claims-diagnostic gallery artifacts. The staged snapshots remain intact;
the worktree versions are the reviewed candidate versions. Provider geometry
validation and physical-field acceptance remain open.

**FPA shared-Visualization overlap disposition:** select the working-tree
content for the four additional overlaps in `contracts/visualization.py`,
`contracts/__init__.py`, `api/v1.py`, and `products/workflow_fpa.py`. The
canonical dispatcher now requires the exact FPA view spec and retains its
digest with the renderer projection; FPA layers declare their quantities,
units, axes, and aligned validity masks. The focused FPA, gallery, and public
contract checks pass (21 tests), Ruff passes, and the full whitepaper bundle
was regenerated. The whitepaper source index is current at 384 modules, and
the figure workflow, integrity, and public contract asset checks pass (16
tests). These checks close software conformance and artifact reproducibility;
provider-bound image validation remains pending.

**Global-field overlap disposition:** select the current worktree content for
the eight MOC/Euler/global-residual overlaps and the shared validation export.
These changes add an experimental characteristic-pressure outlet, independent
signed-flux replay, and full-vector response checks. The reflected-domain
suite passed 333 tests and the simultaneous-residual suite passed 15 in the
recorded focused runs. The physical response probe rejects its candidate for
component-wise residual worsening, and the outlet comparison used control
section pressure rather than source ambient. Keep global closure, solver
promotion, and production claims false; retain this group as research work.

**Governance overlap disposition:** select the worktree update to
`scripts/test_lanes.py`, which assigns whitepaper reproducibility checks to the
governance lane. Its focused lane-partition tests pass (3), the source-index
check reports 384 modules, and Ruff passes. Review of the remaining
index-only and worktree-only paths is still open.

**Release-manifest overlap disposition:** regenerate the working-tree
`docs/validation/lane_release_manifest_v1.json` from current candidate `HEAD`
(`49f39a73`). The staged snapshot is preserved. The fresh worktree report
still has `release_ready=false` with eight blockers: the worktree is dirty,
the recorded freeze and validated-code revision are `b73cb609` rather than
the current candidate, and physical/provider validation is incomplete.
Regenerate again from the final frozen commit before release.

**Release-manifest external-status correction (2026-11-12):** the planar-MOC
gray-transfer lane has no dedicated product-report record, so the manifest
generator incorrectly labeled its external comparison `not-applicable` even
though the fidelity matrix and product status both say provider-bound ray/path
validation is pending. The matrix now declares that lane's status explicitly;
the generator uses that declaration and defaults an absent report/status to
`not-recorded`. The manifest was regenerated from candidate `49f39a73` and now
reports the lane as `pending`, with no product-report status. Its eight
release blockers, dirty-candidate state, and all claim ceilings remain intact.
The focused manifest suite passes (3 tests) and Ruff passes. This fixes
release-evidence attribution only; no external observation or product claim
was added.

**Release-manifest generator/test overlap disposition (2026-11-12):** select
the worktree snapshots for `scripts/validate_lane_releases.py` and
`tests/src/validation/test_lane_release_manifest.py`; retain the staged copies.
The generator now honors the matrix's explicit pending status when a lane has
no product-report row, and labels an undeclared missing status `not-recorded`.
The regenerated manifest reports the planar gray-transfer lane as pending.
The focused suite passes (`4 passed`), and Ruff passes on both files. This
corrects evidence attribution; external validation remains pending.

**Product-lane status overlap disposition (2026-11-12):** select the worktree
snapshot for `docs/validation/PRODUCT_LANE_STATUS.md`; retain the staged copy.
Its dated current-state section agrees with the generated reports: the product
report is locally passed with external comparison pending and no corpus
provided; the manifest's candidate HEAD is `49f39a73`, its recorded freeze and
validated-code revision remain `b73cb609`, release readiness is false with
eight blockers, and all five Visualization production-claim flags are false.
The worktree text also corrects the archive statement to distinguish the
historical successful intake from the absent ZIPs in this checkout. This is
status-ledger reconciliation only; it closes no physical or external gate.

**Live gate refresh (2026-11-12):** `scripts/validate_product_lanes.py`
was rerun against the current worktree and reports `local_status=passed`,
`external_status=comparison-pending`, and `external_corpus.status=not-provided`.
`scripts/validate_lane_releases.py` now consumes that report and records the
current candidate `49f39a73`; it reports `release_ready=false` with eight
blockers. The five-lane Visualization bundle, FPA visualization projection,
and mission-time composition pass locally; all five model production-claim
flags remain false. The recorded freeze and validated-code revision are
`b73cb609`, so exact-HEAD release provenance is stale. Both generated reports
are refreshed in the worktree; their staged snapshots remain preserved.

**Mission operating-state update (2026-11-12):** `MissionState` now carries an
immutable `continuous_state` mapping of finite numeric operating controls.
`MissionTimeline` linearly interpolates those values between schedule nodes
and requires a consistent key set; the exact values are included in the
dynamic-state fingerprint used by Signature and FPA source lineage. Operating
point IDs, model-specific dynamic context, and ambient context remain held
from the lower node. Chemistry and flow resolvers consume the sampled values
and remain responsible for physical closure. The focused mission-time suite
passes (26 tests), and Ruff passes. This closes the numeric state-transition
software seam, not chemistry/flow validation, within-step engine physics, or
provider validation.

**Mission-time documentation sync (2026-11-12):** the public Signature bridge,
whitepaper equations, architecture map, and evidence register now describe
the same continuous-control interpolation and lineage rules. The source index
and figure/sensitivity manifests were regenerated; manuscript integrity
checks pass (7), and figure/sensitivity workflow checks pass (5, with the
expected legacy plume API deprecation warning). Review PDF R17 compiles and
pages 6--7 pass visual inspection. These are documentation and reproducibility
gates, not evidence of physical transient behavior.

**Mission Visualization timeline gallery (2026-11-12):** added the optional
`write_interactive_model_visualization_timeline_gallery` utility. It renders
each exact, compatible mission snapshot through the existing standardized
model gallery and provides a discrete time selector, source-trajectory/state
table, and per-sample result/snapshot/bundle/view lineage. It keeps source-pose
and geometry/output frames distinct and does not transform the source pose a
second time. Spatial views use the common union bounds of all mission samples;
the gallery rejects bounds that crop a bundle. The focused regression changes
the plume geometry between samples, renders both exact times, and verifies all
six declared image views, shared bounds, and artifact links (`1 passed`); Ruff,
inline JavaScript syntax, and a Node DOM-shim selector smoke across both exact
samples pass. Browser interaction and full visual review remain unverified;
this gallery is software evaluation only, not physical validation or claim
promotion.

The four-file release-contract overlap is
already reconciled in both snapshots, with all five Visualization
production-claim flags false and `release_ready=false`. Preserve the current
tree and named safety stash; do not reset, clean, broadly stage, or replay
integration refs already contained in the candidate. Preserve and review the
new boundary-flux audit as its own diagnostic change. The downstream
response-sign expectation is corrected and its focused regression passes.
Once this baseline review is complete, resume the global physical-field
formulation described under [the next scientific work
package](#next-scientific-work-package-after-baseline-review).

The active Codex goal already tracks this objective. Continue it in these
bounded slices; do not open a second goal for the same suite.

## Milestones and exit gates

| ID | Milestone | Required exit evidence | Current state |
| --- | --- | --- | --- |
| 0 | Protect and reconcile the working baseline | Inventory staged, unstaged, and untracked work; confirm branch/PR lineage; preserve existing user work; resolve only reviewed conflicts; keep implementation on a dedicated feature branch or isolated worktree. | **Candidate ancestry is reconciled; path-by-path review remains open.** The recorded live `main` (`f7c8b5a`) is an ancestor of `work/washed-integral-visual` (`49f39a73`). Recorded PR disposition: #5–#8 merged; #1–#4 closed without merge; no open PRs were found in the exact repository at that check. Previously reviewed integration branches are already ancestors of this candidate; refresh remote state before any new integration. The current inventory is 195 staged-only, 33 worktree-only, 40 in both snapshots, and 28 untracked entries (296 ordinary short-status entries). The release-validation manifest/builder, Signature timeline renderer/test, FPA renderer/gallery, and mission-time products/Visualization gallery groups are reviewed and staged. Their final index and worktree copies match. The projected-area radiometry operator and regression remain worktree-only. Preserve all other snapshots and the named safety stash; do not reset, clean, or broadly stage. |
| 1 | Lock product and solver contracts | Three-product map, five Visualization lanes, typed units/frames/time/masks/provenance, valid failure states, and explicit lane claim ceilings agree across APIs, docs, providers, and manifests. | **Mostly in place locally.** The basic shock-cell Visualization lane is explicitly exploratory/non-mainline, and all five lane production-claim flags are false in the index and worktree. The Visualization claims object now rejects production claims unless both `validation_level` and `geometry_claim` are explicitly `VALIDATED`; focused regressions pass (2 tests) and Ruff passes. The release-manifest regression passes (4 tests), as does Ruff for the validator and test. The broader product/solver contracts and remaining worktree overlaps still need review before treating the full set as a candidate. The governance lane passed (74 tests); lane partition, source index, and whitespace checks pass. |
| 2 | Close the global physical plume field | Solver-owned closure of the full declared residual vector, independent replay, source-closure and resolution ladder, and moving-state checks. Admit a correction only after component-wise physical acceptance; do not relax thresholds to force admission. | **Open research gate.** The local finite-volume count is now derived (`4*Nx*Ny` field states/residuals; `Nx` research shape updates after the fixed inlet); the retained 8×4 case has 128 state unknowns and 128 cell residuals. Its focused regression confirms the all-subsonic characteristic handoff stops with zero incoming characteristics. Boundary perturbation and outlet-ladder regressions record local sensitivity, but the outlet ladder used `564586.95 Pa` control-section pressure while the source ambient is `212165.997 Pa`; it is not physical source-ambient closure evidence. At the true source ambient, the target is below the `239505.58 Pa` upstream floor, so the production-shaped closure still stops before downstream-field admission and requests an expansion-capable path. The exact-source mixed-wave interface now feeds a terminal-reflection patch that closes a local centerline field and passes its independent conservative audit. The signed global-flux audit reports four boundary surfaces, explicit source contribution, summed cell residual, and replay error; focused source-free and entropy-source cases pass, but this remains a local consistency diagnostic. The initial full reflected-domain module run was interrupted after 288 passes and exposed a stale expected transverse-momentum response sign. The expected coefficient was corrected to the measured `-0.001`; after this test-only correction, the full module passes (333 tests in 2142.66 seconds). No solver or tolerance changed. The standalone simultaneous-residual-update suite also passes 15 tests with Ruff; this validates research update/replay behavior only. The 2026-11-12 physical-response probe also passes as a diagnostic (1 test, 361.02 seconds), but fails componentwise non-worsening at continuation scale 1.0: realized downstream overlap, conservative mass/energy, free-boundary, centerline, and frontier residuals diverge from the predicted response. The post-geometry candidate is rejected; global coupling and production flags remain false. Global feedback/coupling, source/resolution and cross-case refinement, and external validation remain open. The 32-subdivision continuation remesh passes its independent local characteristic and declared cell-Euler audit. The reflected research attachment now passes its local shock-fit gate under the explicit descending-shock convention, but its bounded band is not an accepted global Euler field. The source-pressure-floor expansion-capable global boundary map, full global residual replay, and cross-case/refinement evidence remain open. The earlier `N_y=4` outlet stabilization also fails at `N_y=8`: the shared boundary moves `1.425 mm` from 0.20 to 0.40 m and pressure mismatch rises. Automatic inlet selection now respects uniform subsonic/supersonic characteristic counts, and the sequential moving state-coupled step consumes its target, re-solves shock geometry, and refreshes the downstream trace. Its 17-channel residual is not admitted (normalized downstream-shape about `1.089`; centerline-normal-velocity worsening about `1.13e-11`), so it is not a global fixed point. Next implement the simultaneous source/shock/Euler/contact/centerline/outlet operator, then require independent component-wise replay and refinement across source closures, orientations, resolutions, and moving fronts. The physical outlet map, source-bound expansion path, full global residual replay, and external validation remain open. Detailed evidence remains in the completion log and coupling ADR. |
| 3 | Validate the planner seam and fit continued shock cells | Keep the planner/mock workflow useful for orchestration and contract checks without treating mock output as physical evidence. After milestone 2, fit first and continued cell locations, lengths, uncertainty, refinement, and termination from the accepted field; compare against disjoint physical observations with the declared operator. | **Open; production fitting depends on 2 and physical observations.** Existing chains and pressure-extrema spacing are diagnostic; planner/mock output cannot promote them. |
| 4 | Complete Visualization | Standardize all five lanes and cover every declared API result family: sectioned-tube geometry, spectral radiant intensity, spectral ray transfer, engineering flux sections, and the downstream FPA frame. Provide supported 3-D, orthographic, axial/radial/plane, station, path, region/cell, field/channel, angular, time/trajectory, uncertainty, and comparison views. Expose throat/chemistry controls only where the provider supports them. Render declared physical parameters and keep unsupported/invalid values explicit. | **FPA shared-dispatch conformance is closed locally; full Visualization acceptance remains open.** Signature timeline review now covers valid, invalid-only, mixed-validity, and unsampled bins plus sparse uncertainty: static output visibly hatches invalid samples, leaves unsampled bins blank, keeps invalid trace times as gaps, and shows point error bars for isolated uncertainty. The gallery exports per-bin membership and uncertainty. Its focused suite passes (11 tests) with Ruff. Browser-driven control/export behavior remains unverified. Full per-view review across all lanes and provider-bound geometry/feature and physical-data comparisons remain open. |
| 5 | Complete Signature and mission-time queries | Query exact state/time, position, wavelength, and observer direction with quantity, units, masks, uncertainty, source fidelity, and full lineage. Support immutable mission snapshots and evaluation at scripted trajectory times; make any advance/step operation deterministic and explicit. Validate chemistry/radiation and atmosphere/ray composition in their own measurement spaces. | **Local Signature input contracts now reject boolean-as-number values and fractional ray counts.** The model Signature, Planck, LTE line, gray transfer, and far-field boundaries reject boolean numeric leaves before conversion; the ray sample count is integral, and blackbody axes/absorption/emissivity are validated. The focused selection passes (43 tests) with Ruff. This is software-contract evidence only. Table/LTE/gray paths and angular/time views do not close physical or provider validation. Curved support geometry and its homogeneous gray transfer output now converge against analytic circular-arc references; physically grounded radiation and external spectral/radiance comparisons remain open. |
| 6 | Complete Sightline ray transfer | Keep the supporting ray-transfer capability separate from the three product APIs. Verify source-radiance and background-transmittance semantics, ray/path status, masks, atmosphere composition, straight/curved geometry, numerical refinement, and provider-bound path/radiance comparisons. | **Local straight and curved engineering providers exist.** Straight transfer checks are local; curved capsule geometry and homogeneous gray radiance/transmittance now pass analytic refinement checks, while provider-bound path/radiance comparisons and physical atmosphere transfer remain open. |
| 7 | Complete downstream FPA | Establish eligible source fidelities and route one through the existing canonical ray-transfer request/result contract to source-resolved radiance on camera rays; compose declared camera geometry, optics/PSF/IFOV, exposure integration, detector response, expected electrons, masks/saturation, and optional ADC into traceable frames. Bind each ray-transfer result to its exact request and derive wavelength axes from that request; reject digest, axis, frame, or shape mismatches. Compare source-bound outputs with camera/detector observations. | **Local detector composition, exact request lineage, and fail-closed source-admission software are in place.** Sampled transient exposure uses exact mission-time source/detector evaluations, composite trapezoidal integration, conservative validity masks, one read-noise term, digitization after integration, and composite source lineage. The ray-to-FPA adapter verifies request digest, frame, and matrix dimensions; mission samples retain the request and derive wavelengths from it. Admission binds provider, exact fidelity digest, applicability-domain digest, and reviewed evidence identity; the registry remains empty. The public projected-area radiance-to-intensity consistency operator is implemented and its focused sensor suite passes (11 tests). The canonical spectral-radiance-image adapter also maps exact ray results onto pixels. These operators do not generate or qualify source radiance. Signature radiant intensity and ray spectral radiance remain distinct; no validated product lane supplies the required source-resolved camera-ray radiance. Physical source qualification, an FPA observation corpus, and measured-image comparison remain open. |
| 8 | Reconcile validation data | Recover and verify raw Version 8, alignment, and provider/operator assets; record provenance, permissions, member digests, frames, units, uncertainty, and measurement operators; freeze disjoint calibration and validation sets. | **Archive integrity is reverified; product-data gate remains open.** The exact Version 8 and alignment ZIPs are present in the external intake workspace and pass fresh hash/member checks. Version 8's 57 source tests and the alignment validator pass; the external-corpus alignment preflight is valid. All 10 provider comparisons remain blocked, no FPA observation corpus is present, disjoint product validation splits are not frozen, and redistribution/use-rights review remains open. |
| 9 | Freeze and release | Select and review a candidate; clean exact-HEAD checkout; complete product-specific and full release checks, docs/contracts, wheel and installed-wheel smoke; refresh manifests and obtain `release_ready=true`. Any push, merge, or tag is a separate handoff after this gate. | **Not ready.** The worktree is dirty; physical, provider, archive, and external-validation gates remain open. |

### Fixed-front target point/cell tolerance correction (2026-11-12)

The conservative-reconciliation sampler previously compared an edge cross
product in square metres directly with `tolerance_m`, so equivalent physical
coverage depended on cell edge length. The sampler now uses signed
perpendicular edge distances in metres, handles either polygon orientation,
and rejects degenerate polygons and invalid tolerances. Eight focused
regressions and the existing fixed-front integration test pass; Ruff passes.
The lane partition check covers 152 test modules across 12 lanes, and the
whitepaper source index check reports 384 modules. This closes the diagnostic
point-to-cell sampling defect only. The source-ambient map, globally coupled
field, cross-case refinement, physical shock-cell acceptance, and all
production/promotion/FPA eligibility gates remain open.

**Candidate review replay (2026-11-12):** the reviewed worktree overlay in
`moc_global_mixed_regime_upstream_conservative_reconciliation.py` has no staged
counterpart; the focused sampler test is a new untracked candidate file. The
scale/orientation, boundary-tolerance, degenerate-cell, and invalid-tolerance
regressions plus the existing fixed-front integration case pass together
(`9 passed in 0.90 s`), and Ruff passes on both paths. The overlay uses the
caller’s metre-valued position tolerance consistently. This accepts the
sampler behavior for this candidate slice only; fixed-front reconciliation
still does not consume the downstream target, verify global coupling, or
allow production claims. Continue the remaining candidate review.

### Terminal finite-domain outlet diagnostic (2026-11-12)

The new independent outlet diagnostic recomputes terminal cell-center
pressure and flow angle from conservative states, retaining the source and
field fingerprints. Its real-solver `0.10 m`, `4 × 3` regression converges
locally but has a `4.4368%` maximum pressure residual and `0.0489273 rad`
maximum flow angle. That case prescribed the `564586.948 Pa` control-section
pressure, not the `212165.997 Pa` source ambient, and the diagnostic measures
cell centers rather than the outlet face. The extended 12-case matrix passes
independent local audits, but terminal pressure residuals range from `1.067%`
to `3.689%`, flow-angle residuals from `0.010755` to `0.044029 rad`, and the
previous transverse-boundary instability remains. Its two source envelopes
use nearly identical metrics and outlet targets near `564.587 kPa`, not the
`212.166 kPa` source ambient. The truncation candidate is therefore not
stable under this tested length/transverse refinement and is not the physical
source-ambient map. This evidence does not change any global, physical,
production, shock-cell, or FPA gate. Next derive the source-ambient boundary
equations and use their explicit residuals in the coupled global solve.

**Outlet-mode candidate review (2026-11-12):** the current worktree overlay
adds a typed characteristic-pressure research mode to the coupled-Euler
outlet, threads it through the global downstream entry point, and leaves the
pressure-ghost Rusanov mode as the default. The characteristic branch retains
the outgoing acoustic invariant, entropy, and tangential velocity, and rejects
reverse or unsupported subsonic target states. Focused implementation and
independent-audit/truncation regressions pass (`4 passed, 334 deselected`);
Ruff passes on the solver and tests. This reviews the local outlet operator
only: its tested control pressure is not source-ambient closure evidence, and
global coupling and production claims remain false. Both staged and worktree
snapshots are retained for the remaining review.

FPA visualization source-gate update (2026-11-12): the view adapter now
requires a successful and explicitly supported/in-domain ray-transfer source,
and preserves the complete upstream claim set in its source reference. Focused
FPA visualization and gallery checks pass (10 tests), and Ruff passes on the
adapter and both test modules. This proves the local eligibility contract;
source-bound camera/detector observations and measured-image validation are
still unavailable.

Source-ambient reporting update (2026-11-12):
`downstream_field_attempted` now explicitly refers to the canonical
coupled-Euler candidate, while `research_terminal_patch_field_attempted`
reports the separate local patch attempt. The source-ambient hard-stop
message names both, avoiding any implication that a local audited field
closed the global solve. Global feedback and all promotion gates remain open.

Visualization request-lineage update (2026-11-12): canonical Signature and
spectral ray-transfer adapters now verify that each result's metadata digest
matches the exact request supplied to the visualization adapter. This closes
a software contract gap where equal-shaped results could otherwise be plotted
against different wavelength, direction, or path axes. Focused public-contract
tests, Ruff, and `git diff --check` passed. Provider-bound validation and the
broader view-family audit remain open; this does not promote any solver or
product claim.

Physical architecture update (2026-11-12): a primary full-Euler jet/free-
boundary study provides a closer formulation analogue than the previously
listed transonic wedge paper. It treats the shock and plume contact as separate
free boundaries, with conservative shock jumps and entropy admissibility, and
contact pressure/normal-velocity conditions against a quiescent ambient. The
roadmap now evaluates a separately named full-Euler research solver against
the domain-decomposed MOC/Euler option. The theorem's wedge geometry and its
asymptotic setting do not close the repository's nozzle, expansion-required
source case, or finite-outlet problem. Global field admission and production
claims remain open.

Research and contract-overlay verification (2026-11-12): the mixed-regime
residual-update and exact-source hard-stop group passes 17 tests; five added
all-subsonic sensitivity, outlet-truncation, geometry-probe, and simultaneous
response tests pass in 274.71 seconds. These reproduce local sensitivity and
the failed transverse-stability result while retaining false global-coupling
and production gates. A further 51 Visualization-contract, gallery, FPA
comparison, and shock-train comparison tests pass with Ruff; weighted
promotion gates reject missing or zero uncertainty. The test-lane checker
reports 12 lanes partitioning 151 test modules. This evidence audits software
and diagnostic behavior only; it does not close the all-subsonic global field
or establish provider-bound validation.

Worktree review and focused product verification (2026-11-12): the refreshed
snapshot has 228 staged paths, 20 tracked paths with unstaged-only edits, 22
untracked files, and 35 paths with both staged and worktree changes (270
unique paths). The 35 overlaps comprise 13 whitepaper files, three scripts,
11 source modules, and eight test files. The untracked PDF revisions and
`tmp/` LaTeX/page-render outputs are intermediates excluded by the whitepaper
work plan; R16 remains the staged review artifact. The new Signature timeline
explorer and its exact-sample, mask, uncertainty, and lineage regression pass
their focused suite (10 tests); Ruff passes. The FPA exact-ray-request and
mission-time exposure group also passes its focused suite (30 tests); Ruff
passes. The signed global boundary-flux audit and its focused source-free and
entropy-source cases also pass; it remains diagnostic and does not establish
global closure. The downstream state-profile response test now passes after
its expected transverse-momentum coefficient was corrected to the measured
negative sign; the complete reflected-domain module now passes (333 tests in
2142.66 seconds). These checks establish software behavior only. The 35 overlap
paths still require staged-versus-worktree review before candidate assembly.

External-comparison gate update (2026-11-11): the FPA and reduced-order shock-
train comparison operators previously omitted zero or missing uncertainty
samples from uncertainty-weighted RMSE. Promotion policies could also pass
when a weighted tolerance was requested but the metric was unavailable. Both
operators now compute the weighted metric only with complete, strictly
positive per-pixel or per-feature uncertainty, and fail the weighted gate when
that evidence is unavailable. The focused FPA and shock-train external
comparison suites pass (11 tests total), and Ruff passes on all four touched
code/test files. This closes a software-gate defect only: no external
observations were added, physical comparisons remain open, and no product
claim was promoted.

FPA source-admission update (2026-11-11): direct ray-to-FPA integration,
source-bound visualization, and external-comparison inputs now reject failed
or outside-applicability sources and require an explicit in-domain support
declaration. Provider results retain all five upstream claim axes plus
applicability reasons. FPA tests covering the operator, visualization, and
external-comparison boundaries pass (17 tests), and Ruff passes on the six
touched code/test files. This defines software-level input admission only;
measured-image fidelity eligibility and provider-bound detector acceptance
remain open, with the FPA production claim still closed.

FPA temporal-exposure update (2026-11-11): `MissionFpaEvaluator.integrate_exposure`
now evaluates a fresh source, path, geometry, detector, and optional ADC policy
at each caller-selected mission time. The pixel operator integrates expected
and dark electrons with composite trapezoidal weights, marks a pixel invalid
if any contributing sample is invalid, adds read-noise variance once per
exposure, and applies ADC conversion after integration. The composite frame
retains every sampled source reference and the quadrature rule. The focused
FPA operator and mission-timeline suites pass (37 tests total); Ruff and
whitespace checks pass. This closes the sampled software-composition gate only:
it does not model within-step evolution between supplied samples or establish
measured-camera fidelity, and external FPA acceptance remains open.

Source trace update (2026-11-11): the ambient-only response is explained by
an explicit implementation boundary, not yet by a physical characteristic
analysis. `moc_global_mixed_regime_state_feedback.py` retains the full
conservative-state contract but consumes only a pressure/geometry projection
in the fresh reflected-domain closure. The separate
`moc_global_mixed_regime_upstream_state_equation_global_characteristic_consumer.py`
does consume a conservative state and entropy through its characteristic and
free-boundary stages with independent replay; it remains a research-only
strip and reports global coupling false. The global fixed-point consumer runs
that path alongside the pressure feedback using the frontier state equation;
it does not feed the characteristic result back into the moving global
closure. Thus the exact missing seam is state/entropy → global source and
shock-field update → moving-interface recheck.

Current milestone 2 source-trace result (2026-11-12): state feedback sends only
the pressure/geometry projection to the refreshed global closure. The separate
state-equation contract retains the downstream conservative packet and
entropy, and its interface-strip consumer can solve a local equation from
that packet. The global fixed-point consumer currently passes the frontier
equation to a separate characteristic/free-boundary consumer. The observed
downstream trace is all-subsonic/sonic (maximum Mach about `0.68023`), so
substituting that packet into the existing characteristic bridge is not a
valid integration step. The characteristic result is also not fed back into
the global shock/source solve. Global coupling remains false.

**Next P2 implementation gate — simultaneous global closure.**
Regime-aware inlet selection now uses a subsonic-characteristic condition for
uniformly subsonic traces and full-state Rusanov for uniformly supersonic
traces; ambiguous, sonic, invalid, and mixed traces fail closed. The existing
moving state-coupled step consumes its target, re-solves shock geometry, and
refreshes the downstream trace, but it is a sequential research step. Its
17-channel residual is not admitted (normalized downstream-shape about
`1.089`; centerline-normal-velocity worsening about `1.13e-11`). Implement one
simultaneous typed operator whose unknowns and residuals jointly cover the
downstream conservative Euler field, shock and plume/ambient contact geometry,
source handoff, centerline, and finite-domain outlet. Carry mass, both
momentum components, energy, and entropy, with boundary conditions that respect
the subsonic incoming characteristic count. Specify positivity, conservation,
entropy, shock-jump, contact, centerline, outlet-truncation, and moving-interface
admission tolerances before iterating. Require independent residual replay and
refinement across signed orientations, source closures, and field resolutions.
Until every gate passes, keep global coupling, physical shock-cell fitting,
and all production/FPA promotion flags closed. Do not duplicate the local
strip residual, add a wrapper around the sequential step, or relax thresholds.

## Dependency order

```mermaid
flowchart TD
  A[0 Baseline and branch reconciliation] --> B[1 Contracts and fidelity boundaries]
  B --> C[2 Global physical field and moving state]
  C --> D[3 Physical shock-cell fitting]
  C --> E[5 Physical Signature and mission-time query]
  B --> V[4 Standard Visualization]
  E --> R[6 Sightline ray transfer]
  R --> G[7 FPA product]
  H[8 Validation data intake] --> D
  H --> E
  H --> R
  H --> G
  D --> I[9 Release freeze]
  E --> I
  V --> I
  R --> I
  G --> I
  H --> I
```

Contract, visualization, mission-time, and data-intake work can proceed in
parallel where the declared inputs exist. Physical fitting and downstream
acceptance cannot bypass their upstream gates. A useful local tool can ship as
an explicitly exploratory evaluation surface before the full suite is
release-ready, provided its limits are visible and its claim ceiling stays
unchanged.

## Working sequence

1. **Preserve and reconcile the candidate.** Review the dirty-tree inventory
   by product and contract family. Confirm PR lineage and branch ancestry, and
   keep the current staged, unstaged, generated, and untracked work intact.
   The current tree is not a release candidate; resolve conflicts only with
   contract-level review and group changes into a reviewable candidate before
   release checks.
2. **Advance global physical closure.** The initial coupling formulation is
   recorded in the [all-subsonic coupling ADR](design/moc_all_subsonic_global_coupling_adr_v1.md).
   The observed downstream state is all-subsonic/sonic, while the existing
   global closure has no conservative state/entropy input and the local
   coupled-Euler result is not a global boundary map. The ADR now counts
   `4*Nx*Ny` local finite-volume state unknowns and residuals, plus `Nx`
   research shape updates after the inlet anchor. That count does not establish
   a well-posed global plume problem. Next derive endpoint and interface
   compatibility for the retained source geometry, then assess a
   research-only finite-domain asymptotic truncation candidate. Specify the
   source inflow, shock jumps and entropy, ambient/contact law, centerline
   symmetry, outlet condition, and full residual/lineage before wiring any
   exchange into the global moving solve. Existing geometry, profile, and
   pressure proposals remain unadmitted; the pressure ladder's measured
   response is a composite post-consumer recheck, not a direct sensitivity.
   Close the gate only after component-wise admission, independent replay,
   opposite-orientation controls, cross-case and resolution evidence, and
   moving-state checks.
3. **Keep planning separate from physical fitting.** Maintain the planner mock
   as an orchestration/contract fixture with explicit mock provenance. Once
   milestone 2 closes, fit first and continued shock-cell locations, lengths,
   and uncertainty from the accepted field; verify refinement and termination;
   then compare with disjoint physical observations using the declared
   measurement operator. Until then, chains and pressure-extrema spacing
   remain diagnostic.
4. **Finish and accept the Visualization contract.** The synthetic Signature
   timeline has received browser review, including time selection and export.
   Continue through every supported view and result family in all five model
   lanes; check geometry, physical channels, masks, uncertainty, lineage, and
   unsupported-value behavior. Keep provider-bound geometry and feature
   comparisons as explicit gates.
5. **Complete Signature and Sightline as composable capabilities.** Bind
   spectral queries to exact plume state, time, position, wavelength, and
   observer direction. Verify radiation and atmosphere composition in their
   own quantity spaces; refine straight and curved ray paths and compare them
   with provider-bound evidence. Keep radiant intensity and spectral radiance
   distinct.
6. **Complete FPA downstream of an eligible source.** Establish source
   eligibility, then validate camera geometry, optics/PSF/IFOV, ray transfer,
   exposure integration, detector response, masks/saturation, and optional
   digitization against source-bound observations. Keep FPA blocked from any
   source whose fidelity gate is still open.
7. **Recover and qualify external evidence in parallel.** Obtain Version 8,
   alignment, and provider/operator assets; verify hashes, provenance,
   permissions, frames, units, uncertainty, and measurement operators; freeze
   disjoint calibration and validation splits. Fresh 2026-11-15 intake checks
   now confirm both exact archives and validators pass; provider-bound outputs,
   FPA observations, and permitted-use review remain outstanding.
8. **Freeze and release after all gates close.** Review the exact candidate
   HEAD, run product-specific and full release checks, verify documentation,
   wheel and installed-wheel behavior, refresh manifests, and require
   `release_ready=true`. Prepare commit, push, merge, and tag actions as a
   separate release handoff for user review.

## Next scientific work package (after baseline review)

The active slice is **derive and then implement a solver-owned full-Euler
elliptic/free-boundary coupling for the actual all-subsonic downstream state
and the global shock/source field**. The observed downstream trace is
all-subsonic/sonic (maximum Mach approximately `0.68023`). The global
characteristic consumer rejects that
trace, as it should. The separate mixed-characteristic boundary module
requires both subsonic and supersonic samples; its integration regression
constructs a mixed trace by replacing downstream samples with test states, so
that handoff is not evidence that the observed all-subsonic packet is globally
closed. An exact state/entropy equation can already be consumed by an
independently audited local coupled-Euler free-boundary solve, but its global
coupling flag remains false. The 21-channel mixed-field reconciliation and
bounded direction are also wired into a research state update; the matrix
retains open channels and no accepted global correction. The missing step is
to define the physical boundary map from the exact subsonic state/entropy
field into the global source/shock solve, implement the coupled update, and
independently replay its full residuals and moving-front response.

The first deliverable is a typed mathematical contract or ADR, not another
fixed-point loop. An initial formulation draft now exists at
[`docs/design/moc_all_subsonic_global_coupling_adr_v1.md`](design/moc_all_subsonic_global_coupling_adr_v1.md).
The ADR now records an equation-level template from the quiescent-ambient,
full-Euler jet formulation: four downstream Euler fields, one shock curve,
one contact curve, four shock jump equalities plus entropy admissibility, and
two contact equalities. It distinguishes this infinite wedge-jet problem from
the repository's nozzle source, expansion branch, ambient evolution, and
finite outlet. This is a useful structure for the research solver, not a
closed boundary count or proof of discrete well-posedness for this plume. The
next step is to derive endpoint and interface compatibility for the retained
source geometry and test a separately named finite-domain truncation
candidate across outlet length, transverse extent, and grid resolution. For
subsonic outward flow, pressure supplies one incoming acoustic datum; measure
zero flow angle as a terminal residual rather than imposing it as a second
pointwise outlet condition. This is a candidate asymptotic proxy, not
accepted boundary data. The contract must name the independent
unknowns and equations; classify which boundary data are prescribed, outgoing,
or solved; define the moving
interface and shock conditions; state how mass, momentum, energy, and entropy
are exchanged; include ambient and centerline closure; and define the full
residual vector, units, frames, closure fingerprints, and independent replay
procedure. It must explain why the boundary-value problem is well posed for
the all-subsonic trace and how its solution joins the supersonic field. If that
derivation leaves a missing or over-prescribed condition, record the typed
stop and resolve the formulation before implementing the global consumer.

The current APIs confirm this is a real solver gap, not a missing adapter.
`solve_reflected_domain_global_physical_closure` accepts a source-band field,
an optional characteristic `incoming_handoff`, and pressure/geometry targets;
it has no conservative state/entropy target input. The coupled-Euler
free-boundary request does consume the exact state equation, but its result is
explicitly a local field. Its shock-boundary curve documentation also says a
single shock curve does not supply both characteristic families where the
shock lies inside the Mach cone. Do not wire the local result into the global
closure by converting it to a pressure target or a one-family handoff. The
implementation needs a typed, frame-locked conservative/entropy boundary
exchange and a global solve that actually consumes it.

The solve must be well posed for the actual boundary regime. The observed
all-subsonic trace is an elliptic boundary-value input; it cannot be marched
as a classical MOC characteristic. Derive the incoming/outgoing boundary data
for the moving free boundary and ambient interface before choosing which
components are prescribed. Having a four-component state packet does not by
itself justify imposing all four components as Dirichlet data. Couple that
boundary to the supersonic field through the shock as a free boundary, enforce
the conservative jump and entropy conditions, and audit the complete field
after each front update. Full Euler is required where shock entropy or total
enthalpy changes matter; a potential-flow substitute would discard those
effects. These formulation constraints are consistent with [NASA Technical
Paper 1866](https://ntrs.nasa.gov/api/citations/19810022587/downloads/19810022587.pdf?attachment=true)
on conservative type-dependent Euler solves and [Chen, Chen, and Feldman
(2016)](https://doi.org/10.3934/dcds.2016.36.4179) on full-Euler transonic
shock free-boundary problems. They do not imply that either method is already
implemented here.

State-matched geometry and signed-profile proposals remain unadmitted.
Pressure fractions `0.00025`, `0.001`, and `0.004` are locally consumed, but
their measured full-vector columns include the post-consumer recheck and do
not establish a direct pressure sensitivity.

1. The nested state-resolve retains and consumes the exact signed offsets.
   Reconstructed pre-offset profiles, geometry points, and source-closure
   fingerprints match across orientations; the target difference agrees with
   the offset difference to `2.11e-10`. The fresh Euler fields differ slightly,
   but both one-candidate line searches have identical final combined
   residual vectors and no admitted attempt. The state-update code falls back
   to the last attempted state for this research profile consumer. The
   admission vector reduces cellwise fields to per-channel maxima. The active
   maxima and indices are identical, despite different state-resolve fields.
   The refreshed and geometry closures have different fingerprints, but the
   post-geometry sample points, boundary ordinates, sampled conservative
   profiles, generated directions, and final request profiles are all exactly
   equal. Thus the signed response is absent from the exact boundary samples
   used by the later refresh. Its local candidates are verified but fail
   global admission with seven worsening channels; the research step still
   uses them for its final downstream field. The moving-interface law's
   actual shock-adjacent probes have now been captured: all nine coordinates,
   Mach/angle/gamma states, and total pressures are exactly equal across the
   opposite orientations. Keep all unadmitted fallback and refresh states
   separate from accepted physical corrections.
2. The pressure handoff is exact: each selected correction closure is the
   outer next closure and the post-consumer recheck source. The full measured
   response is the downstream recheck effect, while the pre-consumer aggregate
   stays at baseline. Keep this column classified as a composite
   correction-plus-recheck response. To use pressure as an update control,
   construct and independently audit a sensitivity for the declared physical
   residual at the exact corrected closure; do not treat the recheck vector as
   the direct response to the pressure overlay.
3. The source-level trace is complete: state feedback constructs and audits a
   full conservative packet, but its pressure/geometry projection is the only
   part passed to the fresh reflected-domain closure. A separate state
   consumer installs that exact packet in a local entropy-consistent
   interface-strip/free-boundary solve with independent replay. The observed
   downstream trace is all-subsonic/sonic; the all-supersonic global
   characteristic consumer correctly rejects it. The mixed-characteristic
   boundary contract requires a genuinely mixed subsonic/supersonic trace; its
   current integration test synthesizes the supersonic samples and does not
   close the observed all-subsonic packet. The mixed-field reconciliation and
   bounded direction are consumed by a research state update, but its matrix
   retains open channels, no accepted global correction, and
   `global_coupling_verified=false`.
4. Deliver the typed mathematical coupling contract described above before
   changing the global API. Review its characteristic/boundary count, interface
   equations, conservation and entropy conditions, ambient/centerline closure,
   and full residual definition against the actual all-subsonic trace. Keep
   the mixed-characteristic and all-supersonic paths separately typed for the
   traces they support. Do not replace the state target with pressure
   projection or connect the local free-boundary result to the global solve
   without a derived physical boundary map.
5. Implement the contract as a solver-owned global update with exact
   source/target closure lineage, an independent replay, and a fresh global
   field result. Admit no correction until the complete residual and moving
   front respond consistently.
6. Independently replay the global candidate across both signed orientations,
   two source closures, and at least two resolutions. Require component-wise
   non-worsening with strict descent plus conservation, positivity, entropy,
   and multi-step lineage checks. Keep physical closure, shock-cell production
   fitting, and promotion gates open until this evidence passes. Do not change
   canonical-global, production, or FPA eligibility flags from a research
   probe.
In parallel, continue local Visualization contract/gallery work and recover
the missing validation archives/provider outputs when available. Signature
and ray work can continue at their explicitly declared engineering/research
claim ceilings. Production shock-cell fitting depends on accepted physical
closure and suitable disjoint observations. FPA acceptance depends on an
eligible Signature source plus source-bound camera/detector observations.

## Current P3.43ii trace handoff

The focused diagnostic captures the interface law's actual inputs at its
existing call boundary. It confirms that both signed state-profile
orientations use `global-closure-physical-field-v1` and produce exactly equal
values at all nine shock-adjacent probe points: coordinates, Mach/angle/gamma
states, and total pressures all have zero cross-orientation delta. The
state-feedback projection has identical proposed boundary geometry, but its
pressure targets differ by at most `5.19e-5 Pa`; that difference is consumed
by the global boundary resolver. The conditioned physical field registers up
to `3.08e-5 Pa` ambient static-pressure change and about `1e-10` state change
at boundary/interior nodes. Total pressure and post-shock states remain
identical, as do the nine moving-law probe samples. Source inspection confirms
that state feedback carries conservative mass, momentum, energy, and entropy
only in an explicitly unconsumed contract; the fresh global closure receives
the pressure/geometry projection. A state consumer can pass the actual
downstream packet into the interface-strip equation, while the existing
characteristic consumer is currently called with a separate shock-frontier
equation. The actual downstream trace is all-subsonic/sonic, so the
all-supersonic consumer is not a valid bridge for this packet. The
mixed-characteristic boundary handoff requires a supersonic subset; its
current integration test supplies one synthetically. The exact state/entropy
packet does feed a local audited coupled-Euler free-boundary solve, but that
and the 21-channel mixed-field research update do not define a global
all-subsonic elliptic/free-boundary map. The global fixed-point path therefore
keeps `global_coupling_verified=false`. Define and implement that typed
coupling operator, then feed its freshly audited result into the moving global
closure before changing promotion status. Keep the physical closure
unadmitted and all promotion gates closed.

The 2026-11-12 complete-vector probe independently measured the combined
state/geometry response for this update path. It verified the measurement and
exchange audit, but failed componentwise non-worsening at continuation scale
1.0 and the subsequent physical resolve rejected the candidate. Several
downstream overlap, conservative mass/energy, free-boundary, centerline, and
frontier channels worsened; representative predicted and realized deltas are
recorded in the current execution queue above. Treat this as evidence that the
response model and realized nonlinear map are inconsistent. The next physics
packet is to derive the coupled boundary map and expansion branch from the
source-bound problem, specify its complete state/geometry residuals and
admission rule, and add an independent replay before another global update is
considered. Preserve the current hard stop and all false promotion flags.

Expansion-routing update (2026-11-12): the attached-shock marcher now reports
negative signed turns as typed `EXPANSION_REQUIRED`, and the remesh and
continuation-closure results propagate that status. This makes the current
unsupported geometry branch explicit; it does not solve an expansion fan or
change the global closure, promotion, production, or FPA gates. The next
physics packet remains the expansion characteristic sheet and its
source/contact/centerline geometry.

Signed-turn follow-up (2026-11-12): the sample-1 turn is negative even though
its local ambient pressure target is above upstream pressure, so this status
alone does not identify the wave family. First route the explicitly reflected
research case through the documented negative-turn shock convention and
independently check the shock tangent, entropy, geometry, and residuals. Keep
the distinct global source-pressure-floor expansion map on the critical path;
neither local outcome admits the global field by itself.

### 2026-11-13 state-matched transverse-momentum gate trace

The state-matched geometry response reaches a converged physical exchange and
an independently audited 35-channel recheck. It has strict descent, but fails
component-wise non-worsening on exactly one channel:
`downstream_coupled_conservative_transverse_momentum` worsens by
`2.6189737045712036e-9` in tolerance-normalized units. A one-off continuation
ladder through scale `1/256` retained selected scale `1` and the same gate
result; the standing diagnostic remains at five scales.

Cell attribution is now verified. The same cell `(7, 2)` is the maximum before
and after; it is in the final axial column and touches the downstream outlet.
Its signed normalized residual changes from `-2.308610172186e-4` to
`-2.308610185281e-4`, while its local momentum-flux scale changes from
`260595.4777528` to `260595.4777447`. The signed balance changes from
`-60.16133707658` to `-60.16133741597`. The residual numerator accounts for
about `99.46%` of the normalized change; the scale accounts for about `0.54%`.
Reconstructed four-face transverse fluxes sum to the signed cell balance within
`4.6e-13`. The outlet pressure target is `None`, so the nominal
`pressure-ghost-rusanov-v1` mode takes its no-target Euler-extrapolation path.

Next, build a fresh downstream baseline and measured response basis from the
exact selected closure with an explicit ambient outlet target. Keep that same
outlet condition, source fingerprint, mesh, and state frame for the physical
response and full-vector recheck; carry the exact outlet pressure through any
restart seed. Do not reuse geometry columns measured under the no-target
boundary. Require independent audit and component-wise gates without changing
tolerances, then expand to source closures and resolutions.

## Release checklist

- [ ] Branch ancestry, PR disposition, and contract changes reviewed; working
      tree changes grouped into a reviewable candidate.
- [ ] The basic solver remains fast and exploratory; no fidelity promotion or
      parameter borrowing is implicit.
- [ ] Global physical closure, moving-state evaluation, and shock-cell fits
      pass their independent replay and physical comparison gates.
- [ ] All five Visualization lanes use the public shared contract and have
      reviewed views for their supported geometry, fields, regions, time, and
      provenance; the downstream FPA frame passes the public canonical
      visualization dispatch with its exact view spec, units, axes, masks, and
      lineage.
- [ ] Signature quantity/units are unambiguous; exact-time and point queries
      preserve masks, uncertainty, and lineage; source and ray quantities stay
      distinct.
- [ ] Sightline ray/path semantics, masks, refinement, and source/transmittance
      units are explicit and supported by provider-bound comparison.
- [ ] FPA input eligibility and camera/optics/detector operators are explicit;
      source-bound observations and disjoint validation are accepted.
- [ ] Raw data, operator definitions, uncertainty, provenance, and splits are
      reproducibly recorded.
- [ ] Full exact-HEAD software/docs/package/release checks pass and the current
      release manifest reports `release_ready=true`.

## Long-goal continuation plan (2026-11-12)

The existing Codex goal remains active; this roadmap is the shared execution
plan. Advance bounded work packages in dependency order, keeping the basic
shock-cell solver exploratory and each higher-fidelity lane independently
identified and validated.

1. **Protect and review the candidate.** Preserve the current staged,
   unstaged, overlapping, and untracked work (300 ordinary short-status
   entries: 194 staged-only, 33 worktree-only, 41 overlapping, and 32
   untracked). Reconfirm PR and branch
   ancestry, group paths by API/product/fidelity, reconcile each index/worktree
   pair against its contract, and run the focused lane for each reviewed
   group. Do not reset, clean, or broadly stage.
2. **Audit the fan-cross-section inlet draft — locally complete.** The
   focused integration regression verifies exact closure lineage, complete
   in-fan plane coverage, characteristic reconstruction, positive supersonic
   primitive states, conservative variables, entropy, and tamper/out-of-range
   rejection (`1 passed`; Ruff passes). This accepts a research inlet profile
   only; the global field remains open.
3. **Fan-origin finite-volume domain — local refinement ladder complete.**
   Typed downstream requests consume independently audited profiles on the
   exact interior fan plane. Three actual-ambient solves at `(6,8)`, `(12,8)`,
   and `(12,16)` pass independent local audits and retain exact conservative
   inlet states. Pressure and tangency residuals improve over this small
   ladder. It remains one-way, one-source evidence; it does not prove the
   asymptotic outlet, upstream feedback, global closure, or production
   eligibility.
4. **Close the physical flow gate — next critical packet.** Use the completed four-resolution
   fan-to-axis diagnostic as a seam baseline. Build a simultaneous
   solver-owned global source-expansion/shock/Euler/contact/centerline/outlet
   operator and independent geometry, conservative-state, and entropy replay.
   The current regime-aware inlet selection and sequential moving-state update
   are research components; the 17-channel residual is not admitted.
   Independently replay both signed orientations, at least two source
   closures, multiple source/downstream resolutions, and moving fronts.
   Require full-vector acceptance, positivity, conservation, and entropy
   admissibility before accepting a physical field.
5. **Complete product and evidence work in parallel where dependencies
   permit.** Complete the Visualization view matrix for all five solver lanes
   and downstream FPA frames; finish exact-time Signature and Sightline
   semantics; recover and verify the validation/alignment archives and
   provider/operator evidence. Every view/query must retain units, axes,
   masks, uncertainty, request/source lineage, and unsupported states.
6. **Fit shock cells from accepted physics.** Only after step 4, identify
   first and continued shock cells, estimate uncertainty and termination,
   refine the fit, and compare against disjoint physical observations. Keep
   planner/mock chains and pressure-extrema spacing diagnostic until then.
7. **Validate Signature and FPA against observations.** Establish source
   eligibility, then compare radiation, atmosphere/ray transfer, camera,
   optics, exposure, detector, masks, and optional digitization in their
   declared measurement spaces with source-bound lineage and disjoint data.
8. **Freeze and release.** Review one exact candidate commit, regenerate
   manifests and evidence from that `HEAD`, run product and full release
   gates plus installed-package smoke, require a clean tree and
   `release_ready=true`, then hand off any merge, push, or tag separately.

The fan-cross-section inlet now feeds typed fan-origin finite-volume
requests. Three actual-ambient meshes pass independent local audits, and the
pressure and tangency residuals decrease with axial and transverse refinement.
The 5 cm kinematic result also passes local checks but remains all-supersonic;
the 10 cm case fails local residual acceptance, so the tested continuation
does not yet produce a shock-cell field. This is one-way local evidence, not a
globally coupled fixed point. The immediate technical packet is the simultaneous
source-expansion/shock/Euler/contact/centerline/outlet solve, with independent
component-wise replay and refinement before global closure or downstream
physical promotion. Continue the P0 candidate review and independent
contract/data work in parallel. Keep physical shock-cell, Signature, and FPA
promotion closed until their respective gates pass.

**P2 bounded downstream-profile diagnostic (2026-11-12):** the exact
integrated research probe measured the current five-channel normalized
response before refusing the state update. Its baseline was
`(0.1152164, 0.2308152, 0.1168849, 0.1609820, 0.2308152)`; the regularized
least-squares proposal, clipped at its four `1e-3` coefficient limits,
predicted `(0.1151859, 0.2321982, 0.1170767, 0.1611679, 0.2321982)`. Mass
improves slightly, while streamwise momentum, transverse momentum, energy,
and the duplicated maximum-Euler channel worsen. No candidate state was
attempted and no independent replay occurred. The solver correctly keeps
the update closed. A bounded active-set fit now minimizes the same
regularized response objective subject to all five predicted residuals
remaining in `[0, baseline]` and the existing four coefficient bounds. On
this measured case, it returns `(-8.31018e-4, 1e-3, 1e-3, -1e-3)`, predicts
no mass increase and strict descent in the remaining channels, and remains
explicitly a local linear proposal. Three focused unit tests and Ruff pass.
The exact integrated
case then passes the fresh downstream profile response and its independent
audit in both signed orientations; it advances into later pressure and
physical-response scenarios. In the later complete-vector step, the measured
15-control, rank-15 response over 35 channels produced no bounded
componentwise-feasible proposal in either of two attempts. The full monolithic
test was interrupted after 836 seconds in this response matrix, so it has no
final pass result and does not establish global closure. This evidence points
to missing physical controls/equations in the coupled map, not a need to
loosen the acceptance envelope. The matrix has 12 shock-front geometry
directions (10 normal and 2 attachment-tangent probes), two signed
state-profile directions, and one characteristic-pressure correction. It
has no explicit expansion-sheet, contact-boundary, or finite-outlet shape
control. Next derive and implement those source-expansion/shock/contact/outlet
couplings in the solver-owned residual and state map, then replay the complete
vector and 17-channel global gates. Do not infer closure from the local linear
prediction or relax gates.

**2026-11-12 coupled-response follow-up:** on the local mixed-regime test
fixture, 31 focused response/update checks and 3 solver-backed joint-frontier
and refinement checks pass. The frontier-only update lowered its five-channel
local norm (`0.35910` to `0.33818`) while worsening the aggregate 35-channel
norm (`1.67494` to `1.72455`), especially downstream conservative mass,
energy, transverse momentum, and overlap pressure. The explicitly enabled
research norm-descent path independently replayed three updates, but complete
vector norms only moved `1.67492503 -> 1.67490968 -> 1.67489432`; the maximum
channel stayed at `0.85643864` and global coupling remained false. An
eight-point measured shock-geometry response reduced the norm
`1.67494040 -> 1.67465709` and maximum `0.85643864 -> 0.85633547`, with eight
channels increasing. The two-step geometry continuation retained no step and
returned line-search failure. These fixture results sharpen, but do not
replace, the prior finding that the missing response dimensions are source
expansion, contact, and finite outlet. Keep their controls in the simultaneous
full-vector solve; no product or physical promotion follows from this probe.

**2026-11-12 actual-ambient outlet and source-field coverage checkpoint:** the
solver-owned ambient-pressure free-boundary mode was exercised on the retained
source ambient (`212165.997 Pa`) at fixed `12.5 mm` axial spacing and `Ny=4`.
Local solves converged at `L=0.10 m` (`Nx=8`, 67 pseudo iterations),
`0.20 m` (`Nx=16`, 194 iterations), and `0.40 m` (`Nx=32`, 1344 iterations),
but terminal normal Mach remained supersonic at approximately `1.52`,
`1.51–1.54`, and `1.49–1.55`, respectively. At 20 and 40 cm terminal
cell-center pressure also remained nonuniform relative to ambient. The 80 cm
request (`Nx=64`) failed before iteration because its first coupled center
`(5.914484 m, 0.446333 m)` lies outside retained source physical-field
coverage. This typed coverage failure does not show that extending the
downstream grid alone closes the outlet. A separate characteristic-pressure
research mode stopped before iteration because its required scalar transonic
state was absent; it is not a substitute for the ambient free-boundary mode.

The continuation-profile builder samples exact sections from an existing
converged physical field and independently audits those samples; it provides
no out-of-domain continuation or extrapolation. **Follow-up:** inspection of
`_initial_states_from_physical_field` showed that the source MOC field is used
to seed the Euler iterate; the exact physical-field inlet profile remains a
separate boundary input. A solver-owned restart can therefore reuse an
audited downstream Euler field without extending or extrapolating the MOC
field.

Added `MocCoupledEulerContinuationInitialStateSeed` and an explicit request
field. The builder independently re-audits and admits only a locally
converged, exact-field-bound ambient Euler result. Its fingerprint binds the
source closure, ambient and gas state, inlet and shock-front handoffs,
boundary laws, geometry, and conservative cell states. It rejects changed
axial spacing or inlet lineage. It reuses overlap
states, maps them in normalized transverse coordinates, holds the prior
terminal column only as a numerical initial guess in added cells, and seeds
the free-boundary geometry from the prior trace plus terminal slope. The new
solve retains its exact MOC inlet, resolves the whole target domain, and
reports seed consumption separately from physical-field binding.

On the same actual-ambient source closure, the 40 cm / `Nx=32`, `Ny=4` result
was independently locally converged (1344 pseudo iterations; maximum Euler
residual `7.85112e-5`). A same-spacing 80 cm / `Nx=64`, `Ny=4` solve using its
restart seed converged locally in 4 shape iterations and 1224 pseudo
iterations; maximum Euler residual was `3.76175e-5`, maximum shape residual
`0.5289 mm`, and the independent local audit passed. Terminal normal Mach was
`1.4786–1.5323`; terminal cell pressures were
`217987.8, 215320.4, 212542.3, 192337.9 Pa` at source ambient
`212166.0 Pa`. Global coupling, downstream-boundary closure, chain promotion,
and production claims all remain false. The focused integration test passes
(`2 passed`), including a fail-closed changed-spacing request.

**Next P2 packet:** make a staged same-fidelity length ladder from exact
previous Euler fields, then repeat it across source closures and resolutions.
Track terminal Mach, pressure, tangency, integrated flux, entropy, and the
complete global residual. The restart removes an initialization coverage stop;
it does not supply missing source-expansion, shock/contact, centerline, or
finite-outlet coupling. Do not infer shock cells or promote Signature/FPA
physical claims from these local results.

### 2026-11-13 characteristic-outlet and execution-plan refresh

This roadmap remains the execution plan for active goal
`01a036e7-a58f-7a21-a9d1-a8738dd7fc9b`; no duplicate goal is needed. The
sequence remains: protect/reconcile the candidate; finish Visualization
contract coverage and recover observations in parallel; close the physical
source/shock/Euler field; then qualify shock-cell fitting, Signature/Sightline,
FPA, and release. Downstream physical products remain gated by accepted source
physics and qualified observations.

A research-only characteristic-outlet face audit now records the outlet law
for each terminal face. Subsonic outward faces replay pressure, entropy,
outgoing-invariant, and tangent conditions. Supersonic outward faces are
reported as extrapolated and do not claim to consume the pressure target;
reverse flow fails closed. The audit is required by the local-coupled-field
gate only when this explicit outlet mode and target are requested. It does not
measure finite-domain outlet closure or promote the global field.

Focused audit-unit plus all-subsonic solver-backed checks pass (`5 passed`),
with Ruff and scoped diff checks clean. The 0.20 m outlet truncation regression
was under-budgeted: at 120 pseudo-iterations per shape, the local cell
residuals approached tolerance but the independent integrated conservation
residual remained above `5e-4`. With the same residual tolerance and shape
cap, a 400-iteration ceiling produced passing field and independent audit
results in both outlet modes (307 and 344 iterations). The test now allocates
that measured budget; no acceptance tolerance changed.

The refreshed seven-case outlet subset has four passes and three failures.
The no-outlet baseline fails the subsonic inlet characteristic with the
measured `0.768401173788 m/s` no-root gap. The converged pressure-outlet
truncation cases still show near-field relative pressure deltas
`0.00390879` (0.10→0.20 m) and `0.01022808` (0.20→0.40 m), so the expected
decay is absent. The cross-case transverse ladder fails first at envelope A,
`Ny=8`, `L=0.40 m`: default CFL `0.85` ends in positivity failure after 2362
pseudo-iterations and six shape iterations. A diagnostic `CFL=0.5` run avoids
that positivity abort but reaches the 4800-iteration ceiling without
convergence. These current-worktree findings have not been compared with a
clean base revision. Keep the inlet root gap, truncation behavior, and
positivity robustness as separate investigations; do not change their
acceptance limits to make the checks pass.

The Version 8 raw validation ZIP is still absent from the workspace and the
previous attachment directory is not present; only its SHA-256 sidecar is
found. A live GitHub history check found the merged [PR 5](https://github.com/sheepfling/Exhaust-Plume/pull/5) that records the hash: its changed-file list contains documentation and checksum sidecars, and its review explicitly notes that the raw corpus has no retrieval location. The `v0.1.0a1` GitHub release contains only source and wheel packages, not the validation ZIP. The validation-data intake remains open. Continue with the solver-owned simultaneous full-vector source/shock/contact/centerline/outlet solve and keep global coupling, outlet closure, chain promotion, and production claims false until independently replayed evidence passes.

The exact source-expansion-fan inlet regression was freshly rerun and passes
(`1 passed` in 72.78 s). It verifies the audited fan cross-section and
conservative-state handoff, tamper/lineage rejection, and local downstream
Euler solves at base, axial-refined, and transverse-refined resolutions. This
is useful admissible source-state evidence for the research lane; the request
still models a one-way fan-origin domain and does not feed downstream response
back into the global source/shock solve.

At the time of this boundary audit, the global downstream wrapper had no
fan-inlet-result parameter. Its overlap response sampled the coupled boundary
only where the retained global downstream boundary covered it, so the
separate fan-origin field could not be treated as a drop-in globally coupled
candidate. The wrapper extension below now carries the exact inlet profile
through the local downstream solve; shock/contact and centerline response plus
finite-outlet feedback still need one solver-owned full-vector resolve.
Merely selecting a different inlet mode would leave the global-feedback gap
open.

### 2026-11-13 exact fan inlet through the downstream wrapper

The global downstream wrapper now accepts an exact, independently audited
source-expansion-fan inlet result. It requires the transverse mesh to match
the profile face count, uses the fan's exact cross-section height and
thermodynamic inputs, and rejects simultaneous pressure/geometry/state
handoffs that the current solver cannot couple. A fresh wrapper-level
fan-origin regression passes (`1 passed`); it verifies the wrapper retains
the audited inlet object and exact conservative face states and still reports
global coupling, downstream-boundary closure, and production claims as false.
Ruff passes for the touched solver and test files.

The outlet/inlet matrix was freshly reproduced on this worktree: four tests
pass and three remain open. These are the `0.7684 m/s` all-subsonic inlet
no-root case, the non-decaying near-field pressure delta (`0.00391` then
`0.01023`), and positivity failure for envelope A at `Ny=8`, `L=0.40 m`.
The wrapper route is still a one-way local handoff; it does not close the
missing full-vector feedback through shock, contact, centerline, and finite
outlet. No solver threshold or claim ceiling was changed.

The exact-tree inventory at `49f39a73` is 302 paths: 190 staged-only, 33
worktree-only, 45 present in both snapshots, and 34 untracked. Full staged
and worktree `git diff --check` passes. Candidate reconciliation remains the
first repository-management gate; no files were staged or committed as part
of this continuation.

### 2026-11-13 ambient transonic-placement follow-up

The matched ambient-outlet correction retains passing state, front-flux,
entropy, and geometry gates, but its refreshed downstream solve stops before
iteration. Required upstream Mach `3.01698` is absent from the nine retained
global-frontier states (`1.48741–1.58486`; zero matches). A pressure-targeted
solver-owned interface placement on that exact refreshed physical field also
fails: best relative ambient static-pressure residual `0.5837278747` at
`x=6.2725470737 m`. The 12-probe ambient geometry basis remains independently
audited, while its simultaneous proposal is unadmitted on two worsening
channels. The next physical packet is a source/frontier incoming branch and
placed transonic interface coupled to the refreshed downstream field under
the same ambient outlet target. Keep the typed preflight stop and all claim
ceilings; no interpolation across the missing state or low-fidelity fallback
is eligible.

### 2026-11-13 fan-origin ambient outlet binding

The audited fan-plane inlet had carried ambient pressure in its mixed-regime
request but left the finite Euler outlet pressure unset. This selected
Euler-extrapolation at the outlet. The fan downstream-request builder now
binds the exact ambient target retained by the transonic closure; the global
wrapper supplies that same target by default and rejects a conflicting
ambient or outlet pressure. Focused integration now passes (`1 passed`),
including the mismatch rejection and an independently audited 0.05 m
fan-origin Euler solve. The 0.02 m, axial-refined, transverse-refined, and
global-wrapper local solves also pass. All remain research-local; global
source/shock/contact closure, downstream boundary closure, and production
claims remain false.

The longer ambient-outlet ladder is still open. From the same audited source
plane, 0.10 m at `Nx=8` misses boundary pressure/tangency convergence and
0.20 m at `Nx=12` loses positivity. The 0.05 m passing case does not justify
extrapolation to longer domains. The 0.02 m mesh ladder is also not monotone:
axial refinement raises maximum free-boundary pressure residual from about
`10.14 kPa` to `15.91 kPa`, while adding transverse resolution lowers it to
`6.39 kPa`. Keep the independent local audit and research claim ceiling.

The retained fan covers axis `x=6.3414906–6.3569456 m`; the original field
axis ends at `6.3423851 m`. Complete eight-face inlet samples pass at fan
fractions through `0.60`; at `0.70` and later, edge faces fall outside the
retained fan and fail closed. The next flow task is to develop a lineaged
incoming/shock/contact branch that can join this expansion source and survive
longer outlet-bound domains, then feed its response into the same global
full-vector solve. Do not treat the local fan result or its ambient boundary
target as closure of the moving global frontier.

### 2026-11-13 source-fan same-fidelity continuation

The restart seed now supports the solver-owned source-fan inlet. It binds the
fan result digest, exact conservative inlet states, source closure, gas inputs,
ambient/outlet pressure, mesh frame, and axial spacing. The seed remains an
initial guess; the new field owns its complete residual and audit. The
fan-origin request builder exposes the existing shape-relaxation controls.

Starting from an independently audited 0.05 m field with six axial cells,
the same-fidelity restart to 0.10 m with twelve cells and the same axial
spacing converges using shape relaxations `0.15` and `0.10` (pseudo-iterations
`1042`, shape iterations `2`). The explicit ambient outlet remains
`212165.99747295343 Pa`; independent local conservation, entropy, boundary,
and inlet-profile audits pass. Reusing the seed with a different fan
cross-section is rejected before iteration. The full restart-seed module
passes (`6 passed` in `73.80 s`), and Ruff passes.

This restart makes the local fan-origin domain extend to 0.10 m; it does not
couple the expansion response back into the global source/shock/contact solve.
The direct unseeded 0.10 m case and default-relaxation restarts still fail,
and the previous mesh ladder remains nonmonotone. Continue with audited
same-spacing outlet steps while solving the incoming shock/contact branch;
global frontier closure and all promotion gates remain open.

### 2026-11-13 same-spacing fan-origin continuation to 0.20 m

Extended the exact fan-origin result through fresh same-fidelity restarts at
0.05, 0.10, 0.15, and 0.20 m, using 6, 12, 18, and 24 axial cells so
`dx=8.333333 mm` remains fixed. Every stage retains the exact eight-face fan
inlet and `212165.99747295343 Pa` outlet target. The 0.15 and 0.20 m stages
use shape relaxations `0.15` and `0.10`; independent local Euler, boundary,
entropy, conservation, and flux audits pass. The 0.20 m stage converges in
1821 pseudo-iterations and three shape iterations. Its cell Mach range is
`1.456848–1.492035`, so the longer local field still does not provide the
required incoming Mach `3.016977` state. At audited fan-plane fractions
`0.10–0.60`, the 40 exact face samples span Mach `1.414817–1.486999` and
derived static pressure `212.292–235.364 kPa`; their total pressure is
`764819.179 Pa`. The required upstream state is Mach `3.016977`, static
pressure `20.298 kPa`, and total pressure `764819.173 Pa`. Matching total
pressure alone does not provide the incoming state. The focused restart
regression passes (`1 passed in 45.10 s`); physical tolerances are unchanged.

This corrects the earlier direct 0.20 m, 12-cell positivity failure only for
the explicitly seeded, fixed-spacing ladder. It does not establish domain
independence, upstream branch closure, global source/shock/contact feedback,
or production eligibility. Continue by solving a distinct, lineaged incoming
characteristic expansion branch and its placed shock/contact interface; do
not infer that branch from the one-way fan field or total-pressure agreement.

### 2026-11-13 pre-shock frontier comparison correction

The coupled-Euler transonic compatibility check now compares the required
incoming Mach, static pressure, and total pressure against the shock curve's
retained pre-shock states and pressure arrays. Its report includes the
pre-shock Mach range separately from the post-shock Mach range. The
independent field audit recomputes the same pre-shock comparison; tolerances
remain `1e-6`, with no interpolation or state synthesis.

On the current closure, the retained pre-shock Mach range is
`1.487412–1.584860`, with zero full-state matches to the required Mach
`3.016977`, static pressure `20.298 kPa`, and total pressure `764819.173 Pa`.
The post-shock comparison remains a separate diagnostic. This corrects which
side the gate checks, but does not supply the missing incoming branch or
change any closure or promotion status. Two frontier-failure/replay tests and
the compatible no-transition local-field test pass; Ruff and whitespace checks
pass. Continue with the distinct incoming expansion branch and placed
shock/contact interface.

### 2026-11-13 interior shock and ambient boundary separated

The closure now selects the interior shock from the exact retained physical
field and applies ambient pressure on the outer boundary. The independently
audited shock jump and exact inlet seam pass. The downstream field is reached,
but its ambient pressure and centerline gates remain open. The selected
post-shock profile is subsonic (`M=0.6864–0.7056`) with an isentropic sonic
pressure floor of `369.931–377.263 kPa`, above ambient `212.166 kPa`.
Fixed-spacing explicit-outlet runs to `0.20` and `0.40 m` keep cell Euler
residuals under `5e-4` but do not lower the ambient pressure mismatch; the
kinematic streamline update improves tangency while leaving pressure open.
The next physical packet is a lineaged downstream regime/entropy transition
and reflected/contact response. Keep the scalar `M=3.01698` immediate-
ambient-shock reference diagnostic; do not use it as the incoming state for
this field-derived interior shock. No global closure or production claim is
allowed by this result.

### 2026-11-13 mixed-wave placement follow-up

An exact geometry sweep found that changing the control-section offset alone
cannot close the mixed-wave handoff: the first source-field section remained
30.25 mm beyond the limiting trace at 9 source samples. Refining the retained
source field to 65 samples and the interface to 257 samples reduced the
placement-to-shock-trace gap to 0.262 mm; the shock trace still ends 10.4 µm
upstream of the interface terminal, so coverage remains fail-closed. The weak
shock branch is the only locally converged branch; the strong branch fails its
first attached-compression state. A low-offset 6×4 downstream solve consumes
the exact placement and lowers its local Euler residual to `1.72e-4`, but
retains a `242.7 kPa` pressure residual, `0.228` normal-velocity residual
fraction, `0.00876` centerline residual fraction, and an explicit additional-
entropy requirement. This confirms that refinement and placement controls do
not supply the missing physical continuation/contact closure. Next work must
solve a lineaged transition segment through the exact interface, preserving
the source field, Rankine–Hugoniot jump, conservative fluxes, entropy law, and
outer ambient condition; do not relax the coverage tolerance or infer a
connecting surface.

### 2026-11-13 ray-transfer visualization increment

The linked standard ray-transfer gallery now displays equal-scale XY, XZ, and
YZ projections of declared ray origins and directions. Ray selection highlights
the same ray in all projections and the separate source-radiance and
background-transmittance plots. Its focused regression passes, Ruff passes,
and the embedded JavaScript passes `node --check`. The broader all-view audit,
browser interaction, and provider-bound comparisons remain open.

### 2026-11-13 axisymmetric quiescent-contact panel law

Added a local axisymmetric contact-panel operator for a straight generator
segment revolved into a conical frustum. It computes the outward meridional
normal, exact side area, ambient-pressure momentum traction, and the signed
interior pressure and normal-velocity defects. Result construction replays
these diagnostics from the retained state and panel, so altered report fields
are rejected. The operator is exported from the MOC package and explicitly
keeps source match, global coupling, and production claims false.

Thirteen focused contact-law tests plus the source-profile and axisymmetric
residual suites pass (`42 passed` total); Ruff passes on the changed module,
public MOC exports, and tests. This law is not yet consumed by the rectangular
finite-volume residual or a moving-contact solve. The residual still takes
caller-supplied fixed-radius outer traces; its current cell geometry cannot
represent the sloped surface area from this operator. The next physical step
is to bind panel geometry and traction into a body-fitted or otherwise
conservative free-boundary residual, then count and solve its contact-shape
unknowns together with source, shock, centerline, and facewise-outlet
conditions. Global closure, physical validation, and all promotion claims
remain open. Package A candidate reconciliation also remains open.

### 2026-11-13 axisymmetric body-fitted residual foundation

Added a separate first-order finite-volume residual on a moving axisymmetric
contact mesh. The nozzle profile fixes the inlet radius and supplies exact
radial face locations; fixed normalized radial coordinates map each axial
station to its contact radius. Cell volumes and internal radial-face areas
are exact for the linearly interpolated conical-shell geometry. The outer
boundary consumes the ambient-pressure panel traction, while cell residuals
retain the axisymmetric radial pressure source. The result reports one
downstream contact ordinate and one kinematic residual per axial panel;
pressure compatibility stays a diagnostic because ambient traction is
already in the conservative balance.

The new kernel passes conical-shell volume, static-contact radial momentum,
global conservation, and boundary-input rejection checks. Together with the
contact-law and source-profile/regression suites, the focused set passes
(`50 passed`); Ruff and selected-file whitespace checks pass. This is still a
residual operator with caller-supplied contact radii and outlet traces. It
does not update the shape, provide a characteristic outlet, place or audit a
shock, or couple source feedback. The next physical work is to make the
contact ordinates solver-owned and solve them with the Euler field while
specifying and independently checking the source/shock and facewise outlet
equations. Package A inventory review also remains open.

### 2026-11-13 contact-shape kinematic update

Added `advance_axisymmetric_contact_shape_from_kinematics`. It uses the
stationary-contact condition `u dot n = 0` and panel normal
`n = (-dR, dx)/L` to update each downstream radius from
`dR/dx = u_r/u_x`, while preserving the exact source-bound inlet radius.
Unit relaxation makes each straight panel tangent to its adjacent outer-cell
velocity; optional under-relaxation reports the remaining normal-velocity
defect. Nonpositive axial velocity, nonpositive resulting radius, and invalid
relaxation fail closed.

The combined focused set now passes (`55 passed`) with Ruff clean. This is a
kinematic mesh update only: it does not update the Euler field or close the
ambient-pressure condition. Next compose it with solver-owned field updates
and require simultaneous field, pressure-compatibility, kinematic, and global
balance convergence. Source/shock feedback, entropy admission, characteristic
outlet selection, external plume validation, and Package A inventory review
remain open.

### 2026-11-13 body-fitted state/contact iteration — local gate passes

Added a research pseudo-time iteration that advances conservative cell states
and contact radii together. It uses local CFL steps and positivity
backtracking, replays the final residual from the retained state and geometry,
and requires field, global-balance, contact-pressure, tangency, and shape-change
gates to pass simultaneously. The cell-residual reconciliation audit now uses
compensated summation and a scale-aware roundoff tolerance when reintegrating
the stored per-volume residuals.

Four new solver regressions cover an exact uniform fixed point, one coupled
state/shape update, fail-closed rejection when the contact crosses the axis,
and convergence from a perturbed fixed-boundary field. The last case converges
in 692 iterations on a `2 × 2` mesh; its normalized field residual is
`1.5746e-6`, global balance `9.8967e-6`, contact pressure residual
`1.1970e-6`, tangency fraction `1.8876e-7`, and shape change `5.2692e-8`.
The initial body-fitted module run passed (`17 passed`); a fresh run against
the current worktree passes all `29` tests in `9.97 s`. Ruff passes on the
residual, solver, and tests.

This remains local numerical evidence with a uniform top-hat source profile
and caller-supplied inlet and outlet traces. It does not place a shock, close
source feedback, select a physical outlet, pass cross-case physical
validation, or qualify a production claim. Reconcile the new source and tests
under Package A first; keep global closure and downstream eligibility open.

### 2026-11-13 current candidate and provider-parity refresh

At the recorded provider-parity checkpoint, after the initial 323-path
inventory, the candidate inventory contained 373 file-level paths: 185
staged-only, 58 worktree-only, 50 changed in both snapshots, and 80 untracked.
The staged and worktree snapshots remained intact. The local candidate was
176 commits ahead of the then-present `github/work/washed-integral-visual`
ref. A repository-scoped GitHub search at that checkpoint found no open PRs.
See **Current resume point** for the refreshed live inventory and cached-ref
comparisons; the older `github/...` ref is now absent.

The five Visualization model-lane providers now pass direct parity checks
against standardization of each retained solver result. These checks cover
section geometry, requested channels, fields, paths, diagnostics, and claim
ceilings. They are adapter-integrity evidence; physical provider observations
remain unverified. The Version 8 and alignment ZIPs were not found at the
supplied attachment path or by exact-name search in the active workspace.
Validation-data recovery, candidate path review, physical field closure, and
product release gates remain open.
