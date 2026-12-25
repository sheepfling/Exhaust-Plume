# Exhaust-Plume product suite execution roadmap v1

Status: active long-running goal; execution queue refreshed 2026-12-15.

This is the live technical queue for the active goal. The program sequence,
product boundaries, fidelity policy, dependencies, and final acceptance
criteria are summarized in the
[`master plan`](product_suite_master_plan_v1.md). Record technical evidence,
rejected approaches, measurements, and dated implementation details in
[`product_suite_completion_plan_v1.md`](product_suite_completion_plan_v1.md).
Use [`visualization_evaluation_plan_v1.md`](visualization_evaluation_plan_v1.md)
for the detailed Visualization view matrix.

This roadmap is the short-form plan for the active long-running goal. Advance
it in bounded packets: choose a deliverable and acceptance gate, make the
changes needed for that packet, run its scoped validation, and record the
exact candidate, evidence, limitations, and next dependency in the completion
ledger. Keep evidence and promotion decisions specific to each product and
solver-fidelity lane.

The live execution queue below is the current plan of record. Later sections
labelled historical or dated snapshots retain technical context and do not
override that queue.

## Goal

Complete and release three products with explicit contracts and separately
qualified evidence:

1. **Visualization** — inspect plume geometry, regions, fields, slices, paths,
   time series, and diagnostics through standard, renderer-neutral APIs.
2. **Signature** — query source-bound spectral radiant intensity and resolved
   ray radiance by wavelength, direction, position, and mission time.
3. **Focal-plane array (FPA)** — compose an eligible Signature/ray source with
   camera, exposure, detector, pixel, and digitization models.

The suite is complete only when each product passes its own local contract
checks and held-out validation in its own measurement space, the reviewed
candidate has been integrated into `main`, and a clean exact-candidate release
audit reports `release_ready=true`. Then freeze that audited commit, create
the versioned release tag, and push the commit and tag together. The tag,
package, and release manifest must all identify the same audited `HEAD`.

## Program sequence

Work this goal as gated product packets, with candidate review running across
the sequence:

1. **Control the candidate and contracts.** Reconcile the branch delta and
   worktree separately. Assign each change to a product, API contract, solver
   fidelity, test lane, and evidence record. Keep the fast basic shock-cell
   solver stable and bounded; develop curved/global higher-fidelity solvers
   behind separate contracts and promotion gates.
2. **Admit evidence.** Recover the exact validation archives, recheck current
   bytes, settle source-specific rights, and bind each observation to its
   provider, measurement operator, units, frame, uncertainty, and held-out
   split. A source screen is a candidate lead until it is comparable to a
   provider.
3. **Complete Visualization.** Standardize supported model outputs through
   the renderer-neutral API, with slices, projections, regions, fields,
   trajectories, time-series, and diagnostics. Validate each view against
   geometry or feature observations in the observation's own scope.
4. **Admit physical flow sources and fit production cells.** Close the
   high-fidelity flow/shock boundary, conservation, entropy, support, and
   refinement gates. Fit production shock-cell chains only from admitted
   sources and indexed measurements. Keep planner and quick-look fits in
   their own fidelity lanes.
5. **Complete Signature.** Bind evolving mission states to qualified flow,
   chemistry, atmosphere, radiation, and ray-transfer operators. Distinguish
   spectral radiance from radiant intensity and channel-integrated radiance;
   validate angular, spectral, spatial, and temporal outputs separately.
6. **Complete FPA.** Consume eligible resolved radiance through camera/optics,
   exposure, detector, pixel, noise/full-well, and digitization operators.
   Require calibrated held-out pixel/count observations for acceptance.
7. **Accept and release.** Decide acceptance independently for each product.
   Integrate only the reviewed scope, resolve conflicts, package the APIs and
   data policy, then release from one clean exact commit whose manifest,
   package, and tag agree.

Evidence recovery and candidate review can proceed alongside local contract
work. Physical source admission gates production cell fitting; qualified
resolved radiance and calibrated detector data gate FPA acceptance. No
product inherits another product's validation, and no fidelity lane promotes
by accidental reuse.

## Working plan and exit gates

### Next review packets

Use the following queue to select the next independently verifiable change.
The candidate inventory currently records 222 dispositions and 523 pending
paths. These counts describe review coverage only. Refresh them with
`python -m scripts.check_candidate_inventory --review-coverage` after changes.
Use `--check-roadmap` to verify the recorded snapshot against the inventory.

| Packet | Deliverable | Exit evidence | Dependency |
| --- | --- | --- | --- |
| A · Candidate review | Review pending paths in contract-aligned groups and record scope, ownership and disposition. | Inventory matches Git status and branch delta; `--require-reviewed` passes. | Current integration base and candidate snapshot. |
| B · Public interfaces | Reconcile supported Visualization, Signature and FPA schemas, examples, units, masks and provenance. Keep fidelity labels explicit. | Scoped contract tests and installed-package examples pass for each product. | Can run alongside A. |
| C · Evidence intake | Record data availability, rights, measurement definitions, uncertainty and held-out splits for each product. | Exact archive and provenance checks pass independently for each admitted source. | External data and permissions. |
| D · Product acceptance | Maintain separate local and external acceptance records for Visualization, Signature and FPA. Record unsupported cases and failed gates. | Each product has matching held-out evidence and an explicit acceptance decision. | B and C; downstream acceptance also requires an eligible upstream source. |
| E · Integration and release | Integrate the reviewed scope, resolve conflicts, build packages and audit the exact clean commit. | Full CI and release audit pass, with matching package, manifest and tag identities. | A through D. |

Keep unresolved research models explicitly labeled and outside production
claims. Record each packet's commands and outcomes in the completion ledger.
The existing technical sections below retain the detailed evidence and
fidelity-specific gates.

Use this section as the short execution checklist for the active long-running
goal. The work-package details, dependencies, and technical history follow
below; the dated implementation evidence stays in the
[`completion ledger`](product_suite_completion_plan_v1.md), and branch/path
review stays in the [`candidate reconciliation`](product_suite_candidate_reconciliation_v1.md).

### Current review snapshot — 2026-12-16

<!-- review-snapshot: {"unique": 745, "branch": 560, "worktree": 380, "shared": 195, "modified": 205, "untracked": 175, "reviewed": 222, "pending": 523} -->

The inventory covers 745 unique paths. The branch delta contains 560 paths
and the worktree contains 380, with 365 branch-only paths and 195 shared
paths. There are 205 modified tracked files and 175 untracked files.
The inventory records 222 dispositions and 523 pending reviews. These counts
describe the current checkout and do not establish release acceptance.

### Progress snapshot — 2026-12-15

| Stage | Status | What closes it |
| --- | --- | --- |
| Candidate review and integration scope | **In progress** | The refreshed inventory covers 725 unique paths (560 branch-delta, 306 full worktree, 141 shared), with 86 reviewed dispositions and 639 unreviewed. Full Git status is 147 modified tracked paths plus 159 untracked paths; none are staged. Continue in bounded, contract-aligned review packets and decide the integration scope. |
| Visualization | **Local contracts ready; external acceptance open** | Finish the supported result/view matrix, then pass held-out geometry or feature comparisons against a matched provider. |
| Physical flow and production shock cells | **Bounded local refinement passes; no global source admitted** | The separate level-2 characteristic refinement passes its local gates, but does not reach attachment. Legacy global fixture stops at `behind_first_ray`; exact-Euler attachment has a `0.82%` total-pressure mismatch. Global shock-strip cell residuals are `1.14e-7`–`1.81e-7` at 9–49 samples, above the unchanged `1e-7` diagnostic. Residual grows with shock strength. Refining the exact fixed front either inserts points on a zero-strength Mach segment or raises residual to `3.01e-7`/`7.60e-7` at 15/27 samples; 51 fails field closure. The 57 remesh has no selectable attempt and 65 fails strict shock total-pressure loss. The remaining work is coupled shock/characteristic and conservative cell closure, not tolerance tightening. Source admission remains false. |
| Mission evolution and Signature | **Local propagation/replay checks pass; physical acceptance open** | The bounded vertical RK4 lane passes its focused propagation/timeline/three-product handoff selection (`45 passed`); Ruff and Pyright are clean. Keep it explicitly unvalidated. Compare trajectory, engine, mass/burn, and atmosphere against provider-bound held-out data, then bind eligible evolving plume, chemistry, radiation, and ray operators and pass independent spectral, angular, spatial, and temporal comparisons. |
| Focal-plane array | **Synthetic/local checks only; measured acceptance open** | Bind qualified resolved radiance and calibrated optics/detector data; pass held-out pixel/count checks. |
| Release | **Not ready** | Accept all three products independently, integrate the reviewed scope, and pass the clean exact-`HEAD` package and release audit. |

The characteristic-preserving refinement passes a bounded level-2 local
audit: 45 nodes and 64 cells, maximum Euler residual `0.00816`, characteristic
compatibility and source pressure-lineage residuals below `1e-8`, connected
topology, and zero positive-area overlap pairs. Level 1 reports its expected
Euler failure at `0.01319`. The independent audit uses a separate cell-flux
evaluator. This result is bounded local consistency, not global closure, and
the mesh does not cover the first attachment point. Current global blockers
are recorded separately in the execution queue below. Keep source admission
and production cell fitting false while those gates and data/provider review
continue.

### Live execution queue — 2026-12-15

This is the single control queue for the active long-running goal. Advance one
reviewable packet at a time. Record its candidate, scope, focused evidence,
claim ceiling, unresolved gate, and next dependency in the
[`completion ledger`](product_suite_completion_plan_v1.md). Keep the committed
branch delta and uncommitted worktree as separate review scopes.

| Order | Workstream | Current evidence | Deliverable and exit gate |
| --- | --- | --- | --- |
| **0 — Candidate control** | `feature/global-state-feedback` is at `af5e90be`, 941 commits ahead of `upstream/main`, not integrated, and dirty. The inventory has 745 unique paths (560 branch-delta, 380 worktree, 195 shared), with 214 dispositions and 531 `unreviewed`. Git status has 205 modified tracked paths and 175 untracked paths. | Keep branch and worktree review scopes separate; review the refreshed inventory in bounded contract-aligned units. Integrate only reviewed units. Inventory review does not accept a product or physical source. |  |
| **1 — Evidence and rights** | V8 and alignment archives have historical hash/member verification, but the current payloads are absent and the release-run alignment evidence is unverified. Eggers and THX5 subsets do not match existing solver outputs. NASA-CR-68540 is a Signature lead without digitization/provider comparison; NASA-TM-110382 is an APU infrared-image lead without its electronic payload or bound band/view operator. NASA Plug20/TM-20210010291 is a public-use Visualization candidate: Appendix A is nozzle CAD, B acoustic spectra plus `Plug20_Database.txt` operating conditions, C pixel-coordinate BOS displacement maps, and D phased-array acoustic TIFFs. The four appendix ZIPs are not staged. Companion NASA/TM-20230006779 is a separate PIV Visualization candidate with nozzle CAD and ASCII velocity fields; its two supplements are also not staged. Neither dataset currently matches an accepted provider, and neither is Signature/FPA evidence. | Recover exact archives and rerun safe-archive/member-hash/alignment preflights. Digitize and review the Rocketdyne profiles with uncertainty and a defined `N_r` operator; pursue the APU electronic payload and bind its scan/band/view operators. Acquire the Plug20 appendices and PIV supplements, verify member terms, hashes, units, calibration, coordinates, masks, and case conditions, then test whether a compatible dual-stream nozzle Visualization provider exists. Keep both NASA sources candidate-only until an eligible provider and held-out comparison are defined. |  |
| **2 — Visualization** | Renderer-neutral APIs, standard views, typed spatial capabilities, and five-lane galleries have local contract/render coverage. The five-lane gallery packet passes 20 focused tests, Ruff, and Pyright; representative basic and planar-MOC field views were inspected. External geometry and feature acceptance remains open. | Complete the allowed result/view matrix or mark unsupported pairs. Then compare one rights-cleared, provider-matched geometry/feature set on predeclared held-out cases, retaining axes, units, frame, masks, uncertainty, fidelity, and lineage. |  |
| **3 — Physical flow and shock cells** | The separate bounded four-triangle characteristic refinement passes at level 2 (45 nodes, 64 cells, maximum Euler residual `0.00816044`, characteristic/pressure lineage `<1e-8`, connected topology, zero overlaps); level 1 fails Euler at `0.0131876`. It does not reach the first forward attachment point. The legacy `_canonical_field` fixture stops at `(1, 0)` with `behind_first_ray`. Exact-Euler attachment rejects its first forward pair for relative total-pressure mismatch `0.00820604585`. Reproduction of the 9-sample global field covers 52/52 cell samples; cell 6, the terminal `post-shock-shock-strip` adjoining the zero-turn axis endpoint, is the maximum at `1.1445118e-7`. The 17/33-sample cases also exceed the unchanged `1e-7` assertion (`1.5074e-7`, `1.7421e-7`). The per-equation audit identifies transverse momentum as the limiting balance at 9/17/33 samples; at 33 it is `1.7421161e-7`, with mass and energy each `7.4943950e-8` and streamwise momentum `5.8362152e-8`. Inserting midpoints into the sampled straight terminal shock produces characteristic-degenerate zero-strength tangents, so simple polygon subdivision is not a valid smooth-front refinement. The `1e-8 m` forward-trace tolerance now survives physical-field to ambient-strip conversion; the focused regression passes and the strip report validates the short forward segment. The global two-sided solver reaches its interface law, where the default interior diagnostic probe reports an undefined front speed at the zero-strength endpoint; the previous partial-channel mismatch that masked this failure is fixed. Exact boundary-trace probing yields no interface motion. These are interface diagnostics, not cell closure. Tightening position/shock-angle tolerances does not change the 9-sample maximum; stricter invariant tolerance prevents remesh selection. A 65-sample candidate fails earlier at strict shock total-pressure-loss validation. These are separate artifacts and blockers; none admits a source. | WP3-A0 trace provenance and typed failure reporting are verified. Keep the `1e-7` assertion unchanged. First construct a smooth, source-owned terminal shock/characteristic state and solve its geometry with conservative cell flux; preserve exact shock jumps, characteristic compatibility, and pressure lineage. Then derive variable-entropy/total-pressure transport across the attachment; construct connected opposite-family support; couple reflected boundary, responsive shock/front, and downstream field. Require independent global conservation, Rankine–Hugoniot, entropy/pressure lineage, boundary, topology, overlap, distinct-case, and refinement gates before source admission; require eligible measurements before production shock-cell fitting. |  |
| **4 — Mission time and Signature** | Mission cursor/timeline and angular/time views replay caller-supplied states. The bounded vertical point-mass RK4 propagator in `src/exhaust_plume/products/mission_propagation.py` now passes the combined focused propagation/timeline selection (`45 passed`), Ruff, and Pyright. Tests cover throttle-knot retention, exact burnout, PDAS table bounds, timeline interpolation, step refinement, claim flags, and exact Visualization, Signature, and FPA snapshot binding from one propagated schedule. The lane uses declared throttle, pressure-corrected constant engine performance, bounded USSA-1976 table lookup, vertical gravity/drag, and propellant depletion; it remains explicitly unvalidated and cannot authorize a production claim. The three-product handoff uses synthetic flow, radiation, ray-transfer, and detector fixtures. NASA-TM-X-1518 now has hashed report provenance and plot-digitized candidate altitude/range and velocity/time curves; it remains unaccepted because radar uncertainty, independent holdouts, and a compatible multi-stage inclined model are open. Fastrac and SABER screens remain candidate-only. NASA-CR-68540 adds published radial spectral-radiance profiles (`N_r` per unit radius) without a matched provider or uncertainty model. NASA-TM-110382 offers published band-integrated APU images and measured-field summaries, but its electronic image/field payload, scan calibration, and matched provider are unavailable. No physical radiance/ray comparison is accepted. A local request-specific ray query supports an explicit ray/wavelength grid at any in-range mission time with exact request/state binding; this adds API capability, not physical validation. | **WP4-M1:** compare altitude, velocity, throttle, mass/burnout, and ambient state against rights-cleared, provider-bound trajectory and engine data using predeclared operators, uncertainty, and holdouts. Then bind eligible evolving flow, chemistry, atmosphere, spectral-radiation, and ray operators. Digitize the Rocketdyne profiles and build their exact measurement operator; pursue the APU electronic payload and band-integrated image operator. Validate time, position, wavelength, angle, and measurement-space outputs independently. Keep radiant intensity, resolved radiance, radial radiance distribution, and channel-integrated radiance distinct. |  |
| **5 — Focal-plane array** | Camera, pixel, detector, full-well, noise, ADC, and visualization operators have synthetic/local checks. No calibrated camera/detector pixel or count observation is admitted; there is no eligible FPA provider. | Bind FPA to an eligible resolved-radiance source and calibrated optics/exposure/detector observations. Validate expected counts, noise, saturation, masks, and digitization on a held-out set. Synthetic galleries remain software evidence only. |  |
| **6 — Acceptance, integration, and release** | Product acceptance is open independently for VIS, SIG, and FPA. The 2026-12-15 product validator reports `local_status=passed`, `external_status=comparison-pending`, and `release_ready=false`. A `0.1.0.a2.dev0` wheel built from the dirty worktree and imported from an isolated target; its SHA-256 is `b7e80d4b051dd0e6a6694102f679360f8c8b3cde38e096f4f8015716f2dbf619`. The release audit still has no alignment archive, an older frozen code commit, and an unclean candidate. | Accept each product only in its own measurement space. Review and integrate the accepted scope into `main`, resolve conflicts, regenerate docs/manifests, build and inspect the package, then require a clean exact-`HEAD` audit with `release_ready=true` before tagging and pushing that same commit. |  |

**Latest WP3-A1 diagnostic — 2026-12-15:** a full x/y front-coordinate fit
on the synthetic uniform-shock fixture lowers the 9-sample maximum cell
residual to `6.27e-8` and the 17-sample value to `5.92e-8`. These are isolated
shape fits and do not define a shared source-owned front law or pass the
remaining global closure gates. At 33 samples, 62 free coordinates, 12
evaluations, and 6 invalid trials reduce the maximum only from `1.3832e-7` to
`1.3808e-7`; the strict `1e-7` gate still fails. Do not retain or promote
these diagnostic coordinates. Continue WP3-A1 by deriving a coupled
source-characteristic/front/cell-flux solve, then independently check shock,
characteristic, boundary, topology, entropy/pressure lineage, and refinement
before moving to WP3-B/C or physical-source admission.

**Dependencies:** evidence intake and candidate review can proceed alongside
local product work. Visualization acceptance requires its own matched feature
provider. Production shock-cell fitting requires admitted physical flow and
eligible indexed measurements. Signature claims require a qualified source
and operator chain. FPA acceptance requires qualified resolved radiance plus
calibrated camera/detector observations. Release depends on all three product
decisions, a reviewed integration scope, and one clean exact candidate.

### Mission-evidence packet — WP4-M1a, in progress

Use NASA-TM-X-1518 (WASP) as a candidate-screening task, not as accepted
validation data. The official report has been downloaded temporarily and
hashed (`fe2f4515588d13b1c4420fc8446e9d4be18310026e0df9d68684fabb3b1012fa`);
Figures 15 (altitude/range) and 17 (radar velocity/time) were rendered and
visually inspected. The report records 3% accuracy for telemetered data, but
that is not an uncertainty estimate for every plotted measurement. NTRS lists
the report PDF without raw trajectory attachments. The solid-flight traces
have been digitized into 147 altitude/range and 95 velocity/time candidate
points with recorded axis fits and pixel bounds; their overlays were visually
reviewed. The radar measurement uncertainty remains unreported. Next, complete
the figure-credit review and seek indexed radar, telemetry, motor, and mass
histories. Before comparing, decide whether the current vertical single-stage
propagator can represent a compatible observable. The flight was two-stage,
launched at 77.7 degrees, and included Recruit motors and wind, so a full
trajectory comparison needs a separately scoped compatible model or another
better-matched source. Exit when the source is rejected with a reason or bound
to a named provider, operator, uncertainty, and disjoint holdout plan. No
Signature or FPA claim follows from this mission-data screen.

**Physical-flow implementation update — 2026-12-15:** the caustic upstream
Cauchy remesh now accepts paired total-pressure rows for its centerline and
outer traces and carries them through the bounded strip. The focused
source-strip/remesh selection passes (`22 passed`). This preserves supplied
pressure lineage; it does not solve entropy transport, generate the missing
outer trace, or close the physical field.

For the existing 8-characteristic M2 test fixture, the two caustic-edge
static pressures are about 52.0 and 58.5 kPa, below the 101.325 kPa ambient
pressure. The ambient-pressure outer-source marcher correctly rejects the
caustic state as a seed. Do not connect those solvers directly: the next
physical step must couple the shock/front and upstream field, with the ambient
boundary as a separate closure condition.

**Signature radiation implementation update — 2026-12-15:** added
`op.radiation.axisymmetric-radial-chord-v1` to map masked annular source and
absorption profiles to line-of-sight spectral radiance, transmittance, and
optical depth. It preserves the axial station and frame and is scoped to one
axisymmetric cross-section. NASA-CR-68540 remains candidate-only: the plotted
profiles have been identified, but no digitized points, measurement uncertainty
model, or provider-bound comparison are admitted. The
`signature-product-v1` lane passes (`119 passed`), including the new operators;
this remains local software evidence. The dirty-candidate wheel includes the
operator and passes an isolated import/evaluation check; it is not a release
artifact.

**MOC lattice-topology audit update — 2026-12-15:** same-family chord
intersections in the nozzle-lip reflected-zone report are now tagged with the
validity of their containing quadrilateral cell. The audit enforces
consistency between that tag and its invalid-cell index set. The regenerated
17/33/65/129-sample cases place every reported crossing inside a
self-intersecting invalid cell; none is a topology-valid crossing. These are
mesh-topology diagnostics, not integrated characteristic curves or a shock
fit. The focused cross-pair and companion-support selection passes (`13
passed`), with Ruff and Pyright clean. No source, shock, or product claim is
admitted.

**Entropy-remesh frontier update — 2026-12-15:** the bounded entropy source
was continued for 4, 6, and 8 cycles, then remeshed with 8 subdivisions per
side and probed with the one-triangle outgoing-frontier bridge. The remeshes
contain 448/704/960 cells, but maximum cell Euler residuals are
`0.0137414/0.0139874/0.0145897`, all above the `0.01` gate. Every free-boundary
attempt still covers only its zero-strength first shock point; the next point
is outside exact frontier support by `0.001833/0.001974/0.002035 m`. More
continuation cycles therefore do not close the seam. A separate negative-only
outer-angle bracket at 1.01 times the local static pressure, with signed-turn
opt-in, still makes the linear-centerline law request a positive `0.002703 rad`
turn at sample 1 and a shock-tangent y component of `+0.579`; a source-local
inward-turn callback without the bridge also finds no state at that same
sample. This candidate needs a connected source-owned field extension and a
responsive boundary law; neither a denser remesh nor skipping the unsupported
sample is sufficient. The bounded fixtures remain research diagnostics and
admit no physical source. The focused 32-side Euler-gate and frontier-bridge
regressions pass (`2 passed in 42.28s`): they verify that local cell residual
acceptance can pass while interior characteristic closure remains false, and
that the bridge reports the unsupported next sample without extrapolation.
These are fail-closed local checks, not physical closure evidence.

**Connected frontier-layer update — 2026-12-15:** the first extension probe
marched from the axis back toward the outer edge and failed because it used
the wrong boundary ordering. Repeating the march in the exact stored
outer-to-axis order solved all 32 C+ segments on the 4-cycle, 32-subdivision
fixture. The layer has 63 nondegenerate triangles, monotone boundary x, and
maximum independently recomputed cell Euler residual `0.00642929` against
the `0.01` local gate. The independent free-boundary audit verifies all
segments, source pressure lineage, cell connectivity, and residuals.

This gives a bounded, source-owned local layer; it does not close the shock.
The coupled attempt still fails at shock sample 1: upstream flow angle
`0.1631661 rad`, downstream angle `0.1708986 rad`, and positive turn
`0.0077326 rad` yield a shock tangent directed away from the centerline.
No downstream physical field is assembled, and source admission,
physical-closure, and production-promotion flags remain false.

**Responsive-law diagnostic update — 2026-12-15:** a callback based on the
local layer state and radial position produces a nominally converged
9-sample field. The independent Euler/RH audit rejects it: at 9 samples the
maximum mass, momentum, and energy jump residuals are about
`4.33e-4/4.12e-4/4.33e-4`; at 65 samples the maximum remains `1.80e-4` even
though the maximum cell residual falls to `0.00867595`. Tightening the shock
angle tolerance to `1e-4 rad` instead causes ambient attachment failure. This
heuristic is diagnostic-only and is not a candidate production shock law.

**Ambiguous source-support finding — 2026-12-15:** the 65-sample local-state
shock diagnostic’s largest RH residuals occur where the trajectory crosses a
remesh overlap, not at the boundary attachment. At sample 44, the point
`(3.740023843, 0.023953863) m` is covered by three remesh triangles (indices
6382, 6383, and 6724). Their interpolated flow angles are respectively
`0.060724`, `0.060564`, and `0.064466 rad`; all three individual cell Euler
residuals are below `0.01`. The previous sampler returned the first matching
triangle, then selected a different cell at sample 45. This produced tangent
residuals `-5.436e-4` and `+5.605e-4 rad` at samples 44/45 and concentrated
RH residuals of `1.649e-4` and `1.803e-4` there.

Changed `_FrontierBridgeDiagnosticSampler` to compare every containing cell’s
interpolated `(theta, nu, log(total pressure), gamma)` signature and return no
state when overlaps disagree by more than `1e-8`. Added a unit regression for
conflicting versus consistent overlaps and an assertion against the actual
remesh fixture. Focused checks pass (`2 passed`), Ruff passes, and Pyright
reports zero diagnostics. This rejects an arbitrary source state; it does not
repair the remesh, close the shock, or admit a physical source.
The existing remesh topology summary reports `status=OPEN`,
`connected=true`, and `forms_closed_zone=true`, but exposes no overlap count
or invalid-cell indices and does not flag cells 6382/6383/6724. Its current
connectivity report cannot replace an explicit triangle-intersection and
multiply-covered-state audit.

**Independent remesh-overlap audit — 2026-12-15:** added a separating-axis
triangle-interior test and an x-sweep candidate-pair filter to the independent
continuation/remesh audit. The 4-cycle fixture has 28/112/448/1,792/7,168
triangles at 2/4/8/16/32 subdivisions per side, with 0/75/321/1,536/9,915
positive-area overlap pairs. The 32-side maximum SAT penetration is
`0.0526566 m`. Shared edges are not counted as overlaps. The 2-side audit
passes; the 4-, 8-, 16-, and 32-side audits return `CELL_OVERLAP_FAILURE`,
and the high-level free-boundary audit propagates that result as
`REMESH_FAILURE`. The focused independent-audit selection passes (`5
passed`); Ruff and Pyright are clean. This proves the current refined mesh is
not a valid unique-state source. It does not repair the generator or admit a
physical flow source.

### Next execution packet

1. **WP3-A0 — Trace-tolerance lineage and typed failure reporting. Complete.**
   The exact-field regression passes and confirms that the `1e-8 m` forward
   tolerance survives ambient-strip conversion and report serialization. The
   interior diagnostic law now uses exact post-shock traces at pinned
   endpoints, so its zero-strength attachment has the compatible zero-speed
   limit. The focused global integration test reaches the later fixed-front
   result. A conservative residual line search reduces its normalized norm
   from `2.3990` to `2.3929`, then fails descent at `2.3961`; it does not close
   the interface or terminal-cell residual. The legacy canonical-field model
   test still fails while assembling its fixture at `behind_first_ray`.
2. **WP3-A1 — Close the terminal weak-shock cell conservatively.** A fresh
   9-sample reproduction covers all 52 cells and localizes the maximum
   (`1.1445118e-7`) to cell 6, the final `post-shock-shock-strip` adjoining
   the zero-turn axis endpoint. The 17- and 33-sample cases also fail at
   `1.5074e-7` and `1.7421e-7`. The independent per-equation audit identifies transverse momentum as
   limiting at all three resolutions. At 33 samples it is `1.7421161e-7`,
   while mass and energy are each `7.4943950e-8` and streamwise momentum is
   `5.8362152e-8`; this corrects the earlier energy attribution. Candidate upstream
   states along the straight terminal segment are nearly constant, while its
   weak shock turn is induced by the sampled geometry. Inserting a midpoint
   creates a characteristic-degenerate, zero-strength tangent, so polygon
   subdivision does not recover a smooth front. A cubic-Hermite diagnostic
   with an attached first endpoint and a Mach-wave terminal tangent also fails
   exact shock fitting at sample 1 after 2x/4x densification for each base
   resolution (`9/17/33`); the local geometry requests no positive attached
   turn. A further source-resampled geometry-response probe shifted the
   penultimate shock point by a fraction of the terminal segment's axial span.
   The best tested correction was negative at 9 samples (`1.0978e-7`) and
   positive at 17/33 samples (`1.4256e-7`/`1.5576e-7`); no case crossed the
   strict gate.
   Opposite resolution trends reject a shared point-nudge as the closure.
   A bounded four-coordinate search over the last two interior points, with
   every candidate re-sampled from the source band and rebuilt through exact
   shock/field closure, bottoms out near `1.0287e-7` in cell 6 at 9 samples.
   Geometry-only response remains above the gate even on this expanded local
   search.
   Confirmed that this strict gate uses the bounded, varying states and
   pressures returned for each cell: replacing those samples with a constant
   state makes the same polygon meshes close to roundoff (`2.2e-16` maximum),
   which is only a geometry check and cannot substitute for the physical cell
   audit. A shared envelope-skew sweep from `-0.5` to `0.5` did not close the
   9/17/33 family: at `0.5`, the residuals were `8.7494e-8` and
   `1.0243e-7` for 9/17 samples, while the 33-sample remesh failed; at `0.1`,
   all three remeshed but residuals were `1.0776e-7`, `1.4130e-7`, and
   `1.5987e-7`. Keep this profile search diagnostic-only. The remaining
   unknowns are coupled source state and front response, not a single shared
   profile skew.
   The trace-referenced profile was then run through the exact global Euler
   assembly at 9/17/33 samples. Each selected positive-compression front ended
   `0.164`–`0.167 mm` upstream of the retained centerline source edge; the
   global Euler solver returned `global_euler_source_frontier_failure` rather
   than extrapolating. Lowering the amplitude bracket reduced the 9-sample gap
   to `0.041 mm`, but did not produce an endpoint root; the lower bracket
   produced no valid attached-shock trial across all resolutions. The new
   focused regression asserts this typed support stop and the blocked
   promotion flags (`3 passed`). The trace profile does not provide a supported
   finite shock for this nearly uniform synthetic source.
   Construct a smooth, source-owned terminal shock/characteristic state
   that enforces positive attached compression along the front and permits
   zero strength only at the supported terminal endpoint. Reconcile its
   conservative cell flux while preserving exact Rankine–Hugoniot,
   characteristic, and pressure-lineage constraints. Keep the `1e-7`
   assertion unchanged. The
   focused validation fails at all three resolutions with
   residuals `1.1445e-7`, `1.5074e-7`, and `1.7421e-7`; its `1e-7` assertion is
   stricter than the local field audit's `1e-2` default. Reintegrating edge
   fluxes with 2–32 point Gaussian quadrature and invariant/log-pressure state
   interpolation leaves the maximum near `1.1765e-7`, so quadrature order is
   not the correction. Resolve the source-owned terminal state/geometry
   coupling while preserving exact shock jumps, characteristics, and pressure
   lineage. Tolerance tightening does not solve the seam. The independent
   audit now serializes named per-cell mass, x/y momentum, and energy residuals;
   the limiting channel is y-momentum at cell 6/13/29 for 9/17/33 samples.
   Follow-up coupled response probes reject simple geometric fixes: smooth x/y
   perturbations of the full shock trace by `+/-1e-4 m` fail exact shock fitting
   at sample 1 or 6 because the source no longer supplies positive attached
   compression. Nonuniform source resampling with endpoint-clustered ordinate
   fractions also fails to reduce the residual: uniform sampling remains best
   at `1.1445118e-7`; power-law distributions tested at exponents `0.5`, `0.75`,
   `1.5`, and `2` increase the maximum, while exponent `3` has no complete
   remesh. The next correction must change the source-derived turn/front
   coupling while solving the exact shock and characteristic state together.

   A bounded response probe tested a shared smooth axial front mode,
   `x_i' = x_i + a sin(pi i/(N-1))`, with fixed ordinates. Each candidate
   was re-sampled from the source band, refit with the exact shock solver, and
   reassembled through the ambient/centerline field. At `a=-5e-6 m`, the
   9-sample maximum falls to `9.9696e-8`, but 17/33 samples remain at
   `1.3686e-7`/`1.3832e-7`. At `a=-1e-5 m`, 9/17 measure
   `9.6353e-8`/`1.2251e-7`, while the 33-sample candidate loses positive
   attached compression at sample 31. A second smooth mode improves the
   9-sample case but leaves 17 above `1.2e-7` and either worsens or breaks
   33-sample closure. These are offline shape-response diagnostics, not a
   source-owned front law; no geometry, threshold, or promotion flag changed.
   The result rules out this shared low-dimensional correction and keeps
   source state, front tangent, and conservative cell flux in the coupled
   solve.

   A separate `test_moc_euler.py` selection currently has three failures: the
   9-sample open companion strip measures `0.010645476` against its unchanged
   `1e-2` local gate, and dependent chain/refinement audits fail closed. The
   17/33 companion cases remain below that gate. Preserve the per-equation
   normalization and resolve the 9-sample field or document an explicit
   fail-closed resolution disposition before treating this selection as green.
   A bounded amplitude sweep changes the residual but has no resolution-stable
   solution: low-end bracket selections reduce the 9/17-sample residuals,
   while the 33-sample case either fails remeshing or remains above `1e-7`
   at tested amplitudes. At amplitude `1.8e-4 rad`, the 33-sample local cell
   residual is `1.4117e-7`. Fresh common-bracket probes with skew zero give
   9/17 residuals `6.4395e-8`/`8.4827e-8` for `[1.5e-4, 2.0e-4] rad`, but
   the 33-sample case fails global Euler closure; `[1.0e-4, 1.5e-4] rad`
   gives `2.8627e-8`/`3.7717e-8` at 9/17, but no selectable 33-sample
   remesh. At 33 samples `[1.8e-4, 1.0e-3] rad` closes locally but remains
   at `1.4117e-7`. The explicit trace-referenced profile also fails because
   the selected endpoint lies outside the retained centerline source edge.
   These settings do not supply a common cross-resolution correction. One
   9-sample run at `1.5e-4 rad` has a
   candidate-remesh endpoint residual of `-1.2329e-4 m` against the `1e-6 m`
   shooting tolerance, while the outer exact-Euler local-closure status
   passes. Source inspection resolves this: the remesh retains the best
   complete bounded trial even when its endpoint shoot has no root; the outer
   solve may use that trial as candidate geometry, re-fit the shock with exact
   Euler equations, and audit the resulting field. The outer status therefore
   does not claim endpoint-shoot convergence. Keep both nested statuses
   visible and do not conflate them. The amplitude sweep is a sensitivity
   diagnostic, not an optimized or accepted physical correction.
   A 65-sample trial fails earlier on strict shock total-pressure loss and is
   not a convergence result. Sweeping the existing supported envelope skews
   `(-0.75, 0.0, 0.75)` selects `+0.75` and lowers the 9-sample residual to
   `8.0834e-8`, but the 17/33 cases select `0.0` and retain their failures.
   No common cross-resolution profile passes; the isolated 9-sample result is
   not an accepted solver correction.
   A fresh replay on 2026-12-15 reproduces all three strict-gate failures.
   Source-band triangles covering the sampled front agree at their shared
   points (the duplicated 9-sample points agree within `5.6e-17 rad` in
   Prandtl–Meyer angle and `1.3e-9 Pa` in total pressure), so first-cell
   selection ambiguity is not the terminal residual cause in this fixture.
   Three smooth anchored normal modes, perturbed by `±1e-4 m` and then
   re-sampled from the source band, are rejected by the exact shock fitter at
   samples 1–6 because they request no positive attached turn. The front
   therefore cannot be corrected independently of its incoming state. Keep
   the unchanged `1e-7` gate and solve the source-owned characteristic state,
   front tangent, and conservative cell flux together; do not add a sampler
   fallback or a geometric point correction.
3. **WP3-B — Resolve the attachment state handoff.** The first exact-Euler
   forward pair `(1, 0)` has relative total-pressure mismatch `0.00820604585`.
   Derive source-owned variable-entropy transport and verify its lineage
   independently. Preserve the fail-closed mismatch while this law is open;
   do not average pressures or tune callbacks around it.
4. **WP3-C — Couple the global field.** The old `_canonical_field` stops at
   `behind_first_ray`, and the passing local refinement does not cover that
   attachment. Build connected opposite-family support from the declared
   physical source, then close the reflected boundary, responsive shock/front,
   and downstream field. Require independent Euler, characteristic,
   Rankine–Hugoniot, pressure/entropy, boundary, topology, overlap, and
   refinement gates across distinct cases. Keep physical-source admission
   false until all pass and eligible external data supports the declared
   domain.
5. **WP0 — Candidate inventory refreshed; review in parallel.** The inventory
   now has 725 rows and 639 `unreviewed` dispositions, matching 560 branch
   paths and 298 full live worktree paths with 141 shared. The thirteen new
   mission-propagation paths are reviewed and dispositioned. Select further
   bounded review groups and keep branch commits and dirty worktree changes
   separate.
6. **WP1 and product evidence — parallel intake.** Recover and rights-review
   the exact validation/alignment archives; select a held-out Visualization
   feature/provider pair; retrieve the Plug20 BOS/CAD appendices and companion
   PIV CAD/velocity supplements; digitize NASA-CR-68540 Figures 22–24 with
   uncertainty and a matching Signature operator; seek the NASA-TM-110382
   electronic APU image/field payload and its band/view operator; and seek
   calibrated FPA observations. Keep all new data candidate-only until rights,
   provider compatibility, and measurement-space comparison are established.

After source admission, fit and validate production shock-cell chains. Qualify
Signature against source-bound spectral/angular/spatial/time measurements,
then qualify FPA against calibrated optics and held-out pixel/count data.
Integration, package inspection, tagging, and push are final release steps and
must use one clean candidate whose exact `HEAD` passes the release audit.

### Historical work-package detail — superseded 2026-12-12

This earlier packet breakdown is retained for technical context. The live
queue above is authoritative for current status and next actions.

| Order | Work package | Current state | Deliverable and exit gate |
| --- | --- | --- | --- |
| **0** | Candidate control and integration review | Active. `feature/global-state-feedback` is 941 commits ahead of `upstream/main`; a live GitHub search on 2026-12-12 found no open PRs. The worktree has 126 modified tracked files and 136 untracked files (262 total), with no staged changes or index conflicts. The inventory covers 700 unique paths: 560 branch-delta paths and 262 worktree paths with 122 overlapping. Local `main` diverges from `upstream/main` by 14 commits on each side and its tree differs across 173 paths; this candidate is based on current `upstream/main`. | Reconcile the 560-file committed branch delta separately from the worktree; map each path to contract, product, fidelity, tests, and evidence. Treat GitHub `upstream/main` as the current integration base and review local-only history before carrying any of it forward. Triage regression clusters and generated-artifact retention. Open an integration PR only after the candidate is clean and its review scope is concrete. |
| **1** | Standard Visualization | Local standard APIs, views, typed spatial payloads, and five-lane fixture galleries are in place. | Close supported result/view coverage or mark unsupported combinations; preserve request/result identity, axes, units, frame, masks, uncertainty, fidelity, and provenance. Then pass held-out geometry/feature comparisons with eligible data. |
| **2** | Signature over mission state | Schedule/cursor replay and angular/time galleries are locally checked. They replay caller-provided states; they do not advance vehicle, propulsion, chemistry, atmosphere, or plume physics. | Bind each exact state to eligible flow, radiation, atmosphere, and ray operators; expose spectral radiant intensity separately from resolved radiance; pass held-out spectral, angular, temporal, and ray comparisons. Add a separately declared propagator where physical state evolution is required. |
| **3** | Focal-plane array | Local downstream contracts and synthetic operator checks exist; no eligible resolved-radiance source or calibrated camera/detector corpus is admitted. | Bind eligible radiance, optics/camera, exposure, detector, pixel, and optional digitization operators to each result; pass calibrated held-out pixel/count comparisons. Synthetic output cannot satisfy this gate. |
| **4** | Data, rights, and measurement operators | Earlier intake verified the V8 and alignment ZIPs (138 and 16 members; 137 and 15 internal checksums), but the payloads are absent from this workspace and were not found in the attachment/temp search or reachable Git objects; no fresh archive preflight is possible. Source-specific rights and provider-bound comparisons remain open. NASA pressure/PLIF digitizations and NASA-TM-103135 time-sequenced SSME spectra are screening leads, not held-out observations. NASA TN D-2327 adds a public-use Mach-2.22 contoured-nozzle case with nozzle coordinates and schlieren views at pressure ratios 14.4 and 37.7. Figure 15(b) plots average Riemann-wave location for two ambient-pressure series, but its scanned markers are not yet reproducibly classified/digitized, and the report notes wave pulsation comparable to apparent shock thickness without a numeric spread. No current axisymmetric provider has closed-plume or reflected-shock capability. LACE/UVPI archive custody and present access remain unverified. | Restore the exact content-addressed archives and rerun byte/member checks; resolve applicable rights; bind provider, case, operator, units, frames, uncertainty, lineage, and disjoint splits. Finish D-2327 Figure 15(b) manual marker review and calibration, recover or bound the physical wave-position spread, and develop/qualify a source-compatible axisymmetric shock provider before comparison. Keep geometry-only, pressure-only, relative spectral-shape, Signature, and FPA observations within their measured scope. |
| **5** | High-fidelity physical source | Current 2026-12-12 MOC report remains failed: 72 cases, 46 failure/diagnostic records, exit 1, no source admission. The solver-generated field still stops at `behind_first_ray`; the first C+ ray parameter is negative by 12.4–12.7% of a shock segment across 9/17/33 samples. The focused coupled-closure regression now fails before global assembly: its uniform-source ambient helper returns `AMBIENT_ATTACHMENT_FAILURE` at `(1, 0)` with `behind_first_ray` across 9/17/33 samples. The separate 65/129 `behind_second_ray` result was traced to a legacy fixture that reapplies its 9-sample terminal secant only to the final chord. A smooth centerline-conditioned Hermite control closes local geometry from 9 through 129 samples, but its maximum cell residual remains 0.16566 at 129 samples. A separate seven-cell entropy-continuation diagnostic has maximum residual 0.01812; a 32-side characteristic remesh independently audits at 0.00917671 (16-side is 0.01186277). The exact-source support audit still has disconnected pair support and no in-domain interpolated characteristic crossing. This CharacteristicState simple-wave diagnostic is not an axisymmetric rotational solution. | **Next physical packet:** keep the exact nozzle-lip continuation as numerical research and explain its support failure; in parallel, test whether the NASA TN D-2327 Mach-2.22 case can provide a matched axisymmetric geometry/shock comparison. It does not supply a complete measured radial thermodynamic field, so it cannot alone admit a physical source or validate Signature/FPA. Obtain a compatible radial state profile or derive one from a fully specified nozzle/inlet/gas model, then solve the reflected shock and downstream field. Require conservation, entropy/total-pressure transport, boundary closure, distinct cases, and refinement before source admission. No fixture or approximate model is admitted as a production source. |
| **6** | Production shock-cell chains | Blocked on WP-5 physical-source admission and eligible indexed measurements. | Fit first and continued cells with stable topology, identity, length, uncertainty, termination, and solver lineage; pass independent held-out checks across cases and refinements. Quick-look, planner, and reduced-order chains remain separate. |
| **7** | Product acceptance | Open independently for all three products. | Make separate Visualization, Signature, and FPA accept/reject decisions in their own measurement spaces; no product inherits another product's evidence. |
| **8** | Integration and release | Not merged into `main` or release-ready. Current branch is dirty; the recorded release freeze targets an older commit and provenance is incomplete. | Merge the reviewed scope into `main`; run the required lane, static, API/docs, rights/provenance, provider, build/install, and release-manifest gates against one clean exact `HEAD`. Tag and push only after `release_ready=true` names that same commit. |

WP-1 through WP-4 can progress in parallel where inputs satisfy their
contracts. WP-5 is the physical critical path. WP-6 requires both WP-5 and
eligible WP-4 evidence; WP-7 requires each product's own evidence; WP-8
requires the accepted product scope and integrated exact candidate.

### Historical milestone sequence — superseded 2026-12-12

Use the live execution queue above for current status and exit gates.

| Milestone | Work | Exit condition |
| --- | --- | --- |
| **A. Reconcile the candidate** | Review the feature-branch delta and dirty worktree against current `upstream/main`; map code, tests, generated evidence, contracts, and fidelity lanes. No open PRs were found. | Every changed path is retained, revised, or dropped with a reason; integration scope and review units are explicit. |
| **B. Close local product contracts** | Finish supported Visualization result/view combinations and exports; source-bound Signature queries and mission-state interfaces; downstream ray, camera, exposure, detector, pixel, and digitization bindings. | Each supported combination has a contract and scoped local checks; unsupported combinations are explicit. Synthetic output is not physical acceptance. |
| **C. Admit evidence** | Restore the exact V8 and alignment archives, recheck their recorded hashes, resolve source rights, bind providers and measurement operators, and declare uncertainty and disjoint splits. Acquire calibrated FPA observations. | Current bytes and provenance are verified, and each comparison has an eligible provider, measurement space, uncertainty, and held-out split—or remains an explicit blocker. |
| **D. Close the physical source** | Continue source-owned characteristic support and globally coupled shock/flow closure in the isolated high-fidelity lane. Keep basic, reduced-order, integral, curved, and MOC solvers on separate contracts and promotion gates. | Independent boundary, conservation, entropy/total-pressure, coverage, case-diversity, and refinement audits pass before physical-source admission. |
| **E. Fit and accept products** | Fit production shock-cell chains only after physical-source admission; make separate held-out decisions for Visualization, Signature, and FPA in their own measurement spaces. | Cell topology, identity, length, uncertainty, termination, and lineage are stable; every claimed product lane passes its own eligible comparison. |
| **F. Integrate and release** | Integrate reviewed scope, resolve conflicts, document and package the products, and audit the clean exact candidate. | Mainline, package, release manifest, and version tag identify the same commit; all required gates pass and `release_ready=true`. |

The external archives are an immediate evidence-input task: prior integrity
checks passed, but neither ZIP payload is available in this workspace. Do not
mark Milestone C complete from historical hashes alone.

### Historical physical-source packet — superseded 2026-12-12

Work WP-0 candidate review alongside eligible WP-1–WP-4 product and evidence
tasks. Restore the exact external archives before a fresh corpus preflight;
meanwhile, use repository supplements only within their narrower scope. The
first physical-source packet is a source-derivation and support audit, not a
release or promotion step:

1. Keep the two current MOC findings separate. The uniform-source
   `behind_first_ray` report is a synthetic boundary-conditioned regression:
   its first C+ intersection parameter remains negative at 9/17/33 samples.
   The exact nozzle-lip case is a different 17-state source-owned trace; it
   supplies no post-shock states, and its pointwise ambient-pressure shock law
   was rejected because it reverses the flow above the centerline and leaves
   source support. Neither result validates the other case.
2. Continue support diagnosis on the current exact trace as a numerical
   research task; do not call its uniform-derived state a measured nozzle
   profile. In parallel, use the acquired NASA TN D-2327 report for two
   separately scoped candidate observations: the Mach-2.22 schlieren
   boundary/internal-shock figures and Figure 15(b)'s Riemann-wave axial
   location trend. The latter's PDF page 103 (printed page 101) has circle and
   square series for ambient pressures 2.16 psid and 0.51 psia. Its 600-dpi
   scan has an approximate log-axis calibration, but automatic marker
   candidates are not yet reliably classified; do not publish extracted
   measurements until a manual point review, repeatable calibration, and
   digitization uncertainty are recorded. The report describes its plotted
   wave positions as averages and notes pulsation comparable to apparent
   shock thickness, so the measurement spread must also be bounded. No current
   provider matches this comparison: the axisymmetric MOC is an open-field
   primitive without closure or a shock fit, and the basic shock-cell model
   is not an axisymmetric nozzle solution. Develop and qualify a distinct
   source-compatible axisymmetric provider before scoring Figure 15(b). For
   the schlieren feature figures, likewise confirm that any provider uses the
   report's Mach-2.22 contoured nozzle and compatible axisymmetric equations.
   The report's three-dimensional
   irrotational calculations are method context, not planar or rotational
   validation. These observations can support geometry/shock-location
   comparisons only; a complete radial state still requires an acquired
   profile or a separately documented nozzle/inlet/gas derivation.
3. For any source admitted to the physical lane, derive the reflected-family
   state and finite connected support while carrying invariant, entropy,
   total-pressure, and provenance data. Preserve strict forward-ray,
   orientation, centerline, and ambient-boundary checks. Once that support
   exists, solve the responsive shock and connected
   downstream characteristic field together. Audit complete coverage,
   boundaries, shock jumps, conservation, entropy/total-pressure transport,
   multiple distinct cases, and increasing resolutions before source
   admission. Keep the Hermite terminal-wedge residual study as a separate
   numerical-closure diagnostic; a local remesh residual pass is not physical
   closure.
4. In parallel, advance only eligible product/evidence work: held-out
   Visualization features, source-bound spectral/angular/time/ray Signature
   comparisons, calibrated FPA pixel/count observations, and data-rights and
   operator bindings. Record missing providers or observations as blockers;
   do not substitute synthetic fixtures.

The packet is complete when its derivation and support results are reproducible
at declared refinements, typed failures remain intact where support is absent,
and the next coupled-field step has a source-owned boundary condition. Product
acceptance, WP-6 shock-cell fitting, and release remain gated on their own
evidence and dependencies.

**First exact-source support audit — 2026-12-12:** the reproducible report is
[`moc_nozzle_lip_reflected_support_diagnostic_v1.json`](validation/moc_nozzle_lip_reflected_support_diagnostic_v1.json),
generated by [`audit_nozzle_lip_reflected_support.py`](../scripts/audit_nozzle_lip_reflected_support.py).
For the uniform-derived dry-air `M=2` nozzle case, the invariant-compatible
source-pair lattice has two cell components at every resolution from 9 to 129
samples; its same-family chord-crossing count grows `0, 2, 4, 8, 13`. The
largest compatibility invariant residual stays below `2.0e-12 rad`. The
nearest opposite-family support segment does not bracket the constant-ray
origin proxy; its distance-to-segment-length ratio grows from `0.67` to `6.68`
as the source is refined. RK4 paths using a linearly interpolated opposing
invariant produce no in-domain crossings; their reported crossings lie beyond
the retained boundary support. These are source-pair topology and bounded
interpolant diagnostics, not integrated physical characteristics or a shock
location. The first discrete C+ chord-crossing invariant jump halves from
`0.03246` to `0.00406 rad` over 17–129 samples, and each such crossing is
beyond the retained boundary's axial support. Do not interpret that vanishing
grid jump as a finite shock. The immediate WP-5 task is to explain the
disconnected source-pair topology and derive the source-owned reflected-family
continuation before attempting coupled shock fitting; do not extend the path
interpolants beyond their declared support.

Keep the five Visualization solver lanes explicit: basic shock-cell,
reduced-order shock train, straight integral, washed/curved integral, and
planar/reflected MOC. Keep global mixed-regime closure as a separate physical
research lane. Throughout the plan, `shock-cell-basic-v1` remains quick-look
Visualization; separate approximate Signature compositions
stay explicitly non-production; higher-fidelity and curved-flow solvers keep
their own contracts and evidence; underexpanded and overexpanded regimes do
not share closure claims. A local contract pass, synthetic fixture, fitted
shock, or attractive rendering never substitutes for physical source
admission or held-out product acceptance.

## Product and solver boundaries

- Keep the fast `shock-cell-basic-v1` provider at its quick-look Visualization
  ceiling. A separate `evaluate_model_signature` composition may combine its
  request-bound support with an explicit caller-owned gray or LTE line profile
  for non-production engineering Signature studies. This does not add
  Signature or ray-transfer capability to the provider and does not make the
  Signature output an FPA source.
- Keep higher-fidelity, curved, reduced-order, optical, and research solvers
  independently selectable with their own contracts, configurations,
  validation evidence, and claim ceilings. Do not gradually upgrade the fast
  lane in place or let one lane inherit another lane's acceptance evidence.
- Treat solver fidelity and pressure regime as separate eligibility axes. The
  current nozzle-lip fan/reflected-boundary research path is underexpanded
  (`p_exit > p_ambient`) and must keep rejecting overexpanded requests. The
  strong curved-shock overexpanded regime (`p_ambient > p_exit`) has its own
  global, rotational/mixed-regime closure problem and cannot inherit this
  fan's equations or acceptance evidence. NASA-CR-142675 is a method-form
  lead for that separate regime, not validation data for the active R4b
  underexpanded shock-onset work.
- Treat a plume visualization as geometry/field inspection only. FPA
  eligibility requires a source that produces the required resolved spectral
  radiance plus an explicit camera, exposure, detector, pixel, and (when used)
  digitization chain. WP-3 must document which model/source lanes meet that
  input contract; do not infer FPA suitability from a rendered plume or
  shock-cell fit.
- Keep product acceptance independent: Visualization is judged against
  geometry/features, Signature against spectral/angular/time/ray measurements,
  and FPA against calibrated pixel/count observations.

## Plan for working through the goal

This is one active long-running goal. Work it in bounded packets, each tied to
the affected public contract, solver-fidelity lane, implementation, focused
regressions, and evidence record. Keep local software readiness separate from
physical or external acceptance.

### Practical sequence

| Phase | Work | Exit condition | Dependency |
| --- | --- | --- | --- |
| **1. Stabilize the candidate** | Review the committed 560-file branch delta and the separate 262-path dirty worktree delta in paired contract, solver, validation, and evidence packets. Reconcile mainline/PR state and triage regression clusters. The pushed feature branch is 941 commits ahead of `upstream/main`; the last audit found no open or associated PR. Determine a reviewable integration route after the change map is reconciled. | Each branch and worktree path has a disposition and focused contract/lane evidence; no merge conflict is unresolved; generated evidence artifacts have an explicit retention/reproduction policy; integration PR scope is explicit. A dirty candidate remains work in progress. | Start here for integration decisions; focused product work can continue alongside it. |
| **2. Finish independent product and evidence lanes** | Visualization: close held-out geometry/features after local view coverage. Signature: use the existing bounded `MissionTimeline`/`MissionCursor` replay contract, bind eligible state-specific flow/radiation/ray resolvers, and qualify radiometric/angular/time/ray queries. FPA: identify eligible resolved-radiance sources and obtain calibrated camera/detector observations. Validation: settle rights, operators, provenance, units, uncertainty, and disjoint splits; advance the NASA-TM-84521 plotted-pressure candidate only with original indexed data or additional digitized cases and a predeclared held-out split. The NASA Wilkes figures 9–11 now have a reproducible plot-digitized geometry candidate; resolve marker case identities and a compatible sonic-orifice provider before any held-out comparison. Screen the NASA Inman PLIF lead for rights-cleared source images and a separately eligible sonic-orifice provider before extracting observations. | Each lane has explicit inputs and a reproducible comparison in its own measurement space, or a named evidence blocker. | Can proceed while physical flow work continues, but cannot claim an unqualified source. |
| **3. Admit the physical source** | Derive connected source-owned reflected support and solve the global flow/shock closure across boundaries, conservation, entropy, distinct cases, and refinement. | Independent closure audits pass and the source is explicitly admitted for its declared domain. | Physical critical path; failed or synthetic probes remain diagnostic. |
| **4. Fit production shock-cell chains** | Fit first and continued cells from an admitted physical source and eligible measurements; preserve identity, topology, length, uncertainty, and termination. | Held-out cell checks pass across cases and refinements without borrowing planner or reduced-order evidence. | Requires phases 2 and 3 inputs. |
| **5. Accept and release** | Decide Visualization, Signature, and FPA independently; integrate the reviewed candidate into `main`; audit docs/API, data rights, packaging, and the exact candidate. | Every claimed product passes its own gate; reviewed integration PR(s) are merged; one clean exact `main` `HEAD` has `release_ready=true`; package and version tag resolve to that same commit. | Requires applicable phase 2–4 gates and completion of the integration review. |

The immediate physical packet is to resolve the solver-generated
post-shock `behind_first_ray` gap and to reduce the independent Euler cell
residual of a centerline-conditioned smooth fixture. The old 65/129
`behind_second_ray` event is localized to nonconvergent endpoint conditioning
fixture geometry. Candidate review continues in paired
contract/implementation/evidence batches. Eligible Visualization, Signature,
FPA, and validation-data packets proceed in parallel where their inputs meet
the declared contracts. The NASA-TM-84521 Mach-2 centerline curve remains a
reproducible, plot-digitized screening candidate that exposes a pressure-
profile mismatch with the quick-look solver; it is not held-out acceptance
evidence. Test-lane partition hygiene is closed for the 173 currently assigned
modules, but this does not replace running and dispositioning tests in those
lanes. Typed spatial-capability adapters and galleries are locally complete;
held-out geometry/feature acceptance remains open.

The NASA Inman PLIF feature dataset is a second, separately scoped
Visualization acquisition lead. Its NASA report provides measured shock-cell
feature definitions and a stated image-scale uncertainty, but rights are
restricted pending terms, the source images are absent, and no current provider
matches its sonic-orifice start condition and measurement space. The immediate
evidence action is source/rights resolution and provider eligibility review;
do not digitize or claim acceptance until both are resolved. This evidence is
not Signature or FPA data.

The separate NASA Wilkes PLIF packet is now staged at
[`nasa_wilkes_plif_features_v1`](validation/supplements/nasa_wilkes_plif_features_v1/README.md).
It contains 113 automated plotted-marker detections across figures 9–11,
reproducible overlays, and source/crop/script digests. Missing per-marker case
and Reynolds-number identities prevent a defensible operating-point split;
the points remain a visualization screening candidate and are not accepted
provider evidence. The next evidence step is to recover indexed case mapping
or source observations and establish a matching sonic-orifice provider.

### Earlier integrated execution snapshot — superseded 2026-12-12

This is the single active long-running goal already recorded for this
workspace. The table below summarizes current status and scope; the detailed
packet-level order is in `Current execution order — plan of record` below. The
[`completion ledger`](product_suite_completion_plan_v1.md) retains detailed
technical findings and dated packet evidence.

| Order | Workstream | Current position and next deliverable | Completion gate |
| --- | --- | --- | --- |
| **A — Candidate control** | `feature/global-state-feedback` at `af5e90be`; its diff from `upstream/main` contains 560 files, 1,622,871 insertions, and 865 deletions across 941 commits. The local worktree has 262 changed paths (126 tracked modifications, 136 untracked; none staged). A live repository-scoped GitHub search on 2026-12-12 found no open PRs. Local `main` is 14 commits ahead and behind `upstream/main`, with a 173-path tree difference; the feature candidate itself is 941 ahead and 0 behind. | Review the committed branch delta and dirty worktree separately, map both to contracts/fidelity/evidence, and disposition generated artifacts. Use the current upstream default branch as integration base; review, do not blindly merge, local-main-only commits. Keep the suite not integrated and not releasable until the candidate is reviewed and accepted. |  |
| **B — Visualization** | Standard API adapters cover the four compatibility result families, canonical request/result-bound views for tube geometry, Signature, and ray transfer, and the three typed spatial capabilities. The focused API/view/contract selection passes (`74 passed`), standard/canonical-v1/ray/spatial galleries pass (`51 passed`), and five-lane adapter/gallery integration passes (`37 passed`). Ruff and Pyright are clean for the reviewed packets. Compatibility contracts and views both reject negative source radiance. Representative rendered outputs were inspected; five-lane fixtures are software evidence, not provider evidence. The NASA Wilkes feature packet is reproducible screening data only; held-out geometry/feature comparisons remain open. | Cover every supported result family and lane or explicitly mark it unsupported; pass held-out geometry/features with request/result identity, axes, units, frames, masks, uncertainty, fidelity, and artifact lineage. Label display-mesh interpolation; do not infer a 3-D field by revolving zone polygons or infer shape from an AABB or area. |  |
| **C — Signature** | Local Signature and ray contracts/views exist. `MissionTimeline` provides bounded schedule sampling, and immutable `MissionCursor.advance_to`/`advance_by` advances through that schedule; pose, altitude, throttle, and propellant interpolate between knots, while numeric dynamic/ambient paths interpolate only when explicitly selected. The focused mission-timeline module passes (`36 passed`). The Signature time gallery shows exact altitude, throttle, propellant, operating-point, and caller-owned dynamic/ambient state beside each angular map. This replays caller-supplied states; it does not integrate vehicle, chemistry, atmosphere, or plume physics. External provider-bound spectral/angular/time/ray comparisons remain unaccepted. | Claimed lanes pass held-out spectral, angular, temporal, and ray comparisons. Preserve the distinction between spectral radiant intensity and resolved radiance, and bind each result to its exact source state and measurement operator. |  |
| **D — Focal-plane array** | Local downstream boundary checks pass for expected values and seeded synthetic noise. No calibrated external camera/detector observations have been admitted, and no current Signature composition is FPA-source eligible. | An eligible resolved-radiance source and applied operators bind to the exact image; calibrated held-out pixel/count comparisons pass for each claimed lane. Synthetic samples do not satisfy this gate. |  |
| **E — Validation evidence** | Earlier intake runs verified the V8 and alignment archives (138 and 16 members; 137 and 15 internal checksums), but neither ZIP payload is currently available in the workspace, searched temporary/attachment paths, or reachable Git objects. The recorded preflight has 10 blocked comparisons; source rights remain pending. NASA-TM-84521 and NASA Wilkes PLIF geometry markers are reproducible plot-digitized candidates, not raw observations or held-out results. Wilkes markers lack case/Reynolds-number identity and cross-figure correspondence. The exact SABER orbit file is source-checksum-verified and one published STS-112 band-radiance detection is reproduced locally; source terms, calibration-version suitability, and provider comparability remain open. Calibrated FPA observations are absent. | Restore the exact archives and rerun intake; resolve applicable rights; bind providers and measurement operators before predeclaring held-out splits; reproduce each comparison from admitted assets and preserve each dataset's measured scope. SABER's preliminary Level 1B H2O channel radiance needs an atmospheric transport/radiative-transfer provider and does not validate near-nozzle flow, intrinsic spectral radiance, rays, or FPA. THX5/Eggers evidence does not validate rocket-plume behavior outside its measured domain. |  |
| **F — Global physical source** | The checked-in 2026-12-12 compact manifest `docs/validation/moc_primitive_validation_candidate_2026-12-12.json` binds the full report in its `.json.gz` companion: 72 cases, 46 failure/diagnostic records, `moc-foundation-gate-failed`, `claim_status=not_accepted`, no source admission, and no low-fidelity promotion. The solver-generated field still stops at `behind_first_ray`. The smooth Hermite control's maximum cell Euler residual remains `0.16566` at 129 samples. On a separate seven-cell entropy-continuation diagnostic, the 32-side characteristic remesh lowers the independently audited maximum cell residual to `0.00917671` (16-side: `0.01186277`) and passes local edge/intersection/lineage checks. The remesh still reports `interior_characteristic_closure_verified=false` and `physical_closure_verified=false`; projection refinement at level 3 also remains diagnostic. A separate axisymmetric MOC regression verifies convergence toward the planar large-radius limit under refinement; it adds no axis reflection, ambient matching, shock fit, or source admission. | Keep `behind_first_ray` open as a solver-source support blocker. Extend the connected source-owned characteristic/remesh through the responsive reflected/free boundary and complete internal characteristic closure; pass independent conservation, entropy/total-pressure, boundary, multi-case, and refinement audits before source admission. A local 32-side residual pass or characteristic-limit regression does not admit a diagnostic fixture or physical source. Keep fixtures and low-fidelity solvers non-promotable. |  |
| **G — Production shock-cell chains** | Waiting on physical-source admission and eligible measurements. Keep planner, reduced-order, and quick-look chains in their separate lanes. | First and continued physical cells retain topology, identity, length, uncertainty, termination, and solver lineage, with independent held-out checks across cases and refinements. |  |
| **H — Product acceptance and release** | Fresh 2026-12-12 dirty-tree audit: local product lanes pass, external status remains `comparison-pending`, and `release_ready=false`. Visual, Signature, and straight optical comparisons are pending; FPA is boundary-validated-downstream only; mission-time composition passes. The release audit confirms the worktree is dirty, the freeze targets `b73cb609` rather than `af5e90be`, provider preflight is not accepted, and release provenance is false. Diagnostic snapshots and hashes are in the completion ledger. | Visualization, Signature, and FPA each pass their own measurement-space gate; rights, package, API/docs, and release audits pass against one clean exact `HEAD`; manifest reports `release_ready=true`; then the versioned tag and pushed package resolve to that same audited commit. |  |

**Test-lane ownership checkpoint — 2026-12-10:** the first fresh partition
check found `tests/src/products/test_spatial_capability_gallery.py`
unassigned. It is now assigned to `visual-product-v1`. The rerun partitions
all 172 test modules across 13 lanes, and the focused gallery regression
passes (`4 passed`). This closes manifest ownership hygiene for the current
inventory; it does not mean all lane tests ran or satisfy external product
acceptance.

**Execution order:** A is the integration control gate. B–E and F can advance
in parallel when inputs satisfy their declared contracts and fidelity. G
requires both F and eligible E evidence. H requires the claimed product gates,
the required source/data audits, and one clean exact candidate.

```mermaid
flowchart LR
  A[Candidate review and regression triage]
  B[Visualization]
  C[Signature]
  D[FPA]
  E[Data and rights admission]
  F[Global physical source closure]
  G[Production shock-cell chains]
  H[Product acceptance and release]
  A --> H
  B --> H
  C --> H
  D --> H
  E --> G
  F --> G
  E --> H
  G --> H
```

For each packet, set the acceptance condition before implementation, keep
checks scoped to the affected contract and fidelity lane, and record exact
`HEAD`, paths, evidence, limitations, and next dependency in the completion
ledger and candidate reconciliation. Local tests, synthetic demonstrations,
renderer completeness, and a fitted local shock do not substitute for source
admission or held-out product acceptance. Do not transfer evidence across
products or solver lanes.

| Product/workstream | Finish the product by delivering | Acceptance gate |
| --- | --- | --- |
| **Visualization** | Standard renderer-neutral views for every supported public result family and solver lane: plume geometry and regions, fields and multiple slices, paths, comparisons, diagnostics, time histories, angular maps, and reproducible exports. Preserve request/result identity, axes, units, frames, masks, uncertainty, and fidelity in each view. | API/view coverage is closed; supported views pass contract and held-out geometry/feature checks. A display interpolation is labeled as such and is not presented as a solved physical slice. |
| **Signature** | Evolve source state over mission time and position, including trajectory pose/altitude, burn or throttle, chemistry, atmosphere, and selected solver. Query spectral radiant intensity and resolved ray radiance by wavelength, direction, location, and exact time; show angular heat maps and trajectory/time-series views. | Keep radiant intensity and radiance distinct. Every result binds the exact state, source, and measurement operator; claimed lanes pass held-out spectral, angular, temporal, and ray comparisons. |
| **Focal-plane array** | Compose an eligible ray-radiance source through camera/optics, exposure, detector response, pixel integration, and optional digitization; retain calibration and operator lineage in images and comparisons. | Contract and synthetic operator checks pass, then calibrated camera/detector observations pass held-out pixel/count comparisons. Without those observations the lane remains an engineering adapter with deterministic expectations and seeded synthetic noise samples, not an externally validated FPA product. |
| **Physical source and shock cells** | Admit a connected, responsive flow/shock solution with source-derived boundaries, conservation, entropy/total-pressure transport, case diversity, and refinement; then fit first and continued shock cells with stable topology, identity, lengths, uncertainty, and termination. | The physical source clears every independent closure gate before cell fitting. Production cell claims require independent and held-out measurements across cases and refinements. Planner, reduced-order, and quick-look results remain separate. |
| **Validation and release** | Bind each datum to its source digest, rights, measurement operator, provider, units/frames, uncertainty, and disjoint calibration/validation/holdout split. Review and freeze one exact candidate, then build and audit the package. | Each product passes in its own measurement space; rights and package checks pass; every required result refers to the same clean `HEAD`; the release manifest reports `release_ready=true`. |

### Execution order

1. **Stabilize the current candidate (A):** reconcile the branch and PR state,
   disposition every changed path, and classify the full-suite failures by
   shared cause. Keep fixture defects distinct from solver defects; preserve
   strict physical promotion gates. The latest completed
   `planar-moc-primitives-v1` lane is diagnostic (`585 passed, 328 failed,
   10 errors`), not a full-suite result. Its dominant shared-field setup
   failure and the four remaining entropy-characteristic closure expectations
   stay separate triage items.
2. **Advance independent product and evidence packets (B–E):** close
   Visualization coverage, source-bound Signature queries, FPA operator
   contracts, corpus rights/provenance, and provider/measurement bindings.
   These can proceed in parallel when their inputs satisfy their declared
   fidelity and eligibility.
3. **Close the physical source (F):** derive connected characteristic and
   Euler support, resolve responsive shock onset, and pass boundary,
   conservation, entropy, coverage, multi-case, and refinement checks. This is
   the physical critical path; local visualization work can continue while it
   is open.
4. **Fit production shock-cell chains (G):** use only an admitted physical
   source and eligible measurements. Keep planner and reduced-order chains in
   their own lanes.
5. **Accept and release (H):** make separate Visualization, Signature, and
   FPA decisions, then run the complete audit against one clean exact
   candidate.

### Historical status snapshot — 2026-12-12

This summarizes the current state; the single authoritative packet queue is
the later `Current execution order — plan of record` section. The existing
suite-wide long-running goal remains the single control goal.
The active branch is `feature/global-state-feedback` at `af5e90be`. Its
committed diff from `upstream/main` contains 560 files, with 1,622,871
insertions and 865 deletions across 941 commits; the local worktree separately
has 262 changed paths (126 tracked modifications and 136 untracked files),
with no staged changes. The last repository-scoped open-PR search and
commit-associated PR lookup on 2026-12-12 found none. The candidate is dirty,
not merged into `main`, and not a release candidate.

**Plan of record and working order:**

1. **WP-0 — control and review the integrated candidate.** Keep the current
   dirty branch as work in progress. Reconcile PR/mainline state before an
   integration decision, map changed paths to product contracts, fidelity
   lanes, tests, and evidence, and disposition regression clusters in bounded
   packets. Do not make release claims from this tree.
2. **WP-5A — resolve the current physical-field blocker.** The corrected
   fixture proves the shock-boundary fit converges under refinement, but its
   post-shock field fails at the first characteristic intersection as
   `behind_first_ray`. Structured diagnostics now retain the failed layer and
   boundary indices, family ray angles, and signed intersection parameters.
   Across 9/17/33 samples the first C+ parameter remains negative at about
   12.4–12.7% of the shock-segment length, while the shock secant and both
   characteristic directions converge. This is not repaired by mesh
   refinement. Trace the source-owned incoming-family support and coupled
   shock response; preserve family and shock-side conventions unless governing
   geometry supports a change. Require a
   source-owned condition and finite connected support; do not bridge the gap
   with interpolation or relax the gate. The former 65/129 `behind_second_ray`
   result is fixture-specific: the legacy refinement path copied the 9-sample
   terminal secant onto only the final chord, shifting the penultimate source
   state. A smooth Hermite control derives the terminal tangent from the exact
   attached-compression turn and zero-flow-angle centerline condition; its
   ambient and centerline geometry closes at 9/17/33/65/129 samples. Its
   independent maximum cell Euler residual decreases from 0.18682 to 0.16566,
   but remains above the 0.01 gate. The high-fidelity source is not admitted.
   The separate solver-generated `behind_first_ray` geometry is recorded in
   [`moc_first_ray_support_diagnostic_v1.json`](validation/moc_first_ray_support_diagnostic_v1.json);
   the endpoint control and residuals are in the current MOC candidate manifest.
   A separate reflected/free-boundary probe now exposes the lower-level
   negative-turn option explicitly, defaulting off. The seed and remesh start
   angles match to `2.2e-14 rad`, so the tested bracket is correctly referenced
   to the attachment state. A negative-only bracket still has no ambient-
   pressure root; the zero-strength root selects the attachment angle, but the
   affine centerline law then requests `0.170899 rad` at an interior source
   state with `theta=0.165518 rad`, producing a positive turn and an
   away-from-centerline tangent. A new exact-source nozzle-lip zone provides a
   17-point descending trace that satisfies the zero-strength-start geometry
   contract. Inverting the local weak-shock polar to ambient pressure along
   that source curve makes downstream flow angle cross zero at `y=0.10496 m`,
   well above the centerline; the integrated candidate exits the supported
   zone at sample 8. Do not use pointwise ambient pressure as the downstream
   shock law. Derive the shock and post-shock characteristic field together;
   retain the support failure and centerline-direction gates.
3. **WP-1 through WP-4 — progress eligible product/evidence packets in
   parallel.** Visualization: finish the supported result/view matrix and
   acquire held-out geometry/features. Signature: bind each exact scheduled
   mission state to eligible flow, radiation, atmosphere, and ray resolvers;
   acquire spectral/angular/time/ray evidence. Treat `MissionTimeline` as
   caller-state replay; vehicle and propulsion evolution need a separately
   declared propagator. FPA: document resolved-radiance source eligibility and
   obtain calibrated camera/detector pixel/count observations. Validation:
   restore the unavailable archives before fresh intake; resolve
   source-specific rights, provider binding, units, frames, operators,
   uncertainty, and disjoint splits. Advance only tasks
   whose inputs meet their contracts.
4. **WP-5B — close and admit a physical source.** After the first-ray support
   issue is understood, close the connected C− frontier, responsive shock,
   ambient attachment, centerline reflection, entropy/total-pressure
   transport, and Euler residuals in one solve. Pass independent audits across
   distinct cases and refinements before source admission.
5. **WP-6 — fit production shock-cell chains.** Start only from an admitted
   physical source and eligible indexed measurements. Preserve cell identity,
   topology, length, uncertainty, termination, and solver lineage across cases
   and refinements; keep quick-look, planner, and reduced-order lanes separate.
6. **WP-7 — accept each product in its own measurement space.** Visualization
   requires held-out geometry/features; Signature requires source-bound
   spectral, angular, temporal, and ray evidence; FPA requires calibrated
   pixel/count evidence from eligible resolved radiance. One product's pass
   cannot stand in for another's.
7. **WP-8 — freeze and release one exact candidate.** Run the complete required
   test-lane, static, API/docs, rights/provenance, provider-comparison,
   build/install, and release-manifest gates against a clean exact `HEAD`.
   Tag and push only after the manifest reports `release_ready=true` for that
   same commit.

For every packet, record the contract and fidelity lane, acceptance condition,
changed paths, focused verification, physical/data evidence, limitations, and
next dependency in the completion ledger and candidate reconciliation. Mark a
gate complete only from its declared evidence; local software checks do not
admit a physical source or external product claim.

### Validation-source acquisition update — 2026-12-10

NASA-TM-84521 is now recorded as a primary source lead for the physical
shock-cell evidence packet and in the source-rights audit. Its Appendix A
includes Mach 2.0 contoured-nozzle, no-tab centerline static-pressure surveys
over multiple operating conditions. NASA reports public-use terms, dry
unheated air, 1–2 mm axial probe increments, pressure-setting and instrument
accuracy information, and plots of `p/p_a` versus `x/d`. It is materially
better matched to cold-air shock-cell pressure/spacing evidence than the
previously screened nozzle-exit profile source.

The published report provides curves, not original indexed probe arrays.
Therefore it is not yet admitted as an exact-index observation archive and
does not close the physical-source gate. One plot-digitized supplement now
records the Mach-2, `beta=2.00`, centerline curve with page/crop hashes, tick
calibration, and uncertainty. A bounded `shock-cell-basic-v1` screening run
places its finest sampled centerline shock intercept at `x/d=4.9854` versus
the plotted first pressure-peak proxy at `4.8827`; the next centerline pressure
minimum is `0.3269 p/p_a` in the plot and `1.0000 p/p_a` in the model. The
comparison is diagnostic-only, has no held-out split, and exposes a pressure
mismatch. Locate the original arrays or digitize additional Mach-2 cases
under a predeclared split before provider acceptance. Use these profiles only
for the axial pressure/extrema operator, not as a measured shock-boundary map
or full flow field. Keep WP-5 MOC closure independent: this evidence cannot
repair unsupported reflected-characteristic support or admit a source by
itself.

### NASA Fastrac Signature/optics evidence screen — 2026-12-12

The primary NASA/TP-2000-210075 report contains a narrower measurement lead
than its existing abstract-level corpus row: for test 21 it reports two
515.4 nm detector-channel apparent-radiance estimates, plus channel
field-of-view, passband, solid-angle, and detector-channel-to-radiometer
time-lag details. The
reduction gives 1.2 and 0.84 W cm^-2 sr^-1 um^-1 for channels 1 and 2 using
14 and 19 cm FWHM fields of view and an effective 20 nm filter. The report
describes 20 kHz, 12-bit channel acquisition but does not publish the raw
synchronized time histories. See the [NASA NTRS record](https://ntrs.nasa.gov/citations/20000044344),
[official report PDF](https://ntrs.nasa.gov/api/citations/20000044344/downloads/20000044344.pdf),
and the [measurement intake record](validation/nasa_fastrac_2000_measurement_intake_v1.json).

This advances source screening, not product validation. The reported values
are FOV-averaged, band-derived apparent spectral-radiance estimates, not intrinsic
spectral radiant intensity, resolved ray radiance, a spectrum, or FPA pixels.
The lags are cross-correlations between spatially separated views and cannot
stand in for a mission-time radiance series. Acquire raw emission-radiance
histories, calibration
and response curves, exact geometry, test state, and uncertainty before
building a provider-bound comparison. Keep Signature acceptance, ray-transfer
acceptance, FPA acceptance, and source admission false until their separate
measurement operators and eligible inputs pass.

A source-specific Planck unit screen now converts the report's radiance units
to SI and inverts the two channel values at 515.4 nm. The resulting
monochromatic brightness-equivalent temperatures are 2230.24 K and 2168.45 K,
with a 2199.35 K arithmetic mean, consistent with the report's approximate
2200 K radiance-equivalence summary. The calculation does not apply the
unavailable measured filter curve and is not a bandpass/provider comparison;
its focused regression passes (`1 passed`). The test-lane ownership check now
partitions 173 modules across 13 lanes.

### NASA Inman PLIF acquisition screen — 2026-12-10

The NASA paper *Simulating Underexpanded Plumes in Martian and Lunar
Environments* points to Jennifer Inman's 2007 dissertation dataset and
reports three baseline cases plus additional cases in the detailed assessment.
For sonic-orifice Run 78 it defines measured Mach-disk location, diameter, and
primary wavelength from NO PLIF images, with an image-scale lower-bound
uncertainty of approximately 3% of nozzle diameter. This is a strong candidate
for a dedicated Visualization geometry lane because its observables are plume
features rather than radiance.

The source is not admitted: the NASA record flags possible copyright-protected
portions, the dissertation and original image/data assets are absent, and
current solvers do not provide a matching sonic-orifice input and feature
output contract. The NASA Inman record is now in the rights audit and
acquisition matrix as restricted pending terms. Next steps are to establish
asset-specific reuse terms, obtain the original image/data lineage, and
identify or implement a separately versioned sonic-throat-to-plume provider
with a PLIF-compatible measurement operator. Only then can multiple operating
points be split into calibration and held-out cases. Keep this lane separate
from the existing supersonic-startline MOC, Signature, ray-transfer, and FPA
claims.

### Next physical-source packet — characteristic geometry and onset gate, 2026-11-18

The current R4b result is a same-family-invariant edge-crossing candidate with
a vanishing one-sided state jump, not a verified physical caustic or finite
shock. The family invariant audit is complete; independent characteristic
geometry and source coverage remain unresolved.

1. **Classify the edge families — complete.** At 9/17/33/65
   samples the `source-interior-remesh` event is at source index `N`, boundary
   interval `0`, and crossing edges `(1, 3)`. Both reconstructed edges carry
   C− and each preserves its edge invariant to at most `2.42e-12 rad`. The
   difference between the two crossing C− invariants falls
   `0.06491/0.03246/0.01623/0.008114 rad`; flow-angle, Mach, and pressure
   jumps also decrease at every refinement. The focused invariant-refinement
   regression passes (`2 passed`). This establishes same-family invariant
   labeling only; it does not prove that the polygon chords trace the physical
   characteristic curves or that a finite shock forms. Preserve unsupported
   ranges; do not bridge them by interpolation.
2. **Validate characteristic geometry and support — active.** The fan-source
   sweep does not refine the long crossing edges: their axial spans remain
   about `0.44–0.48 m` and `0.487 m`. Comparing each chord with the
   C−-direction integral under linear endpoint-state interpolation gives
   `5.9–6.6°` angular mismatch that does not decrease; treat this as a warning
   diagnostic, not an exact characteristic-path audit. The bounded source
   field also stops sampling one outer-source C− path near `x=0.467 m`, while
   the endpoint-only centerline construction places its axis hit at
   `x=0.810 m`. In a separate row-construction probe, all boundary-to-axis
   endpoint solves converge, but marching the pressure boundary in source
   order stops at the second point as `behind_second_ray`; reversing the order
   produces a boundary sequence whose axis-source ordering runs backward.
   A source-owned cross-pair lattice from 9 through 257 source samples
   increases valid node pairs from `59/81` to `45,482/66,049`. The valid
   source-index node graph is connected at every resolution, while accepted
   quadrilateral cells form two separate 2-D patches and leave 2–3 valid
   nodes unused by cells. Candidate/valid cell counts are `34/34`,
   `159/157`, `668/664`, `2,741/2,733`, `11,110/11,097`, and
   `44,714/44,684`; invalid/self-intersecting cells grow from 0 to 30.
   Same-family C+ chord crossings grow from 1 to 3, 8, 13, and 29 at
   17/33/65/129/257 samples, while their K+ jump halves at each refinement
   (`0.03246` to `0.00203 rad`). The C+ chord tangent mismatch remains about
   `2.1–2.35°` without convergence, so these are not verified characteristic
   curves or a physical caustic. Occasional C− chord crossings also remain
   suspect (about `21°` tangent mismatch). Nearest-node gaps do not preserve a
   matched source-index frontier and are not a physical convergence measure.
   Implement bounded within-characteristic continuation/refinement with
   explicit intermediate states and source identity; require tangent
   convergence, matched-frontier refinement, and connected valid 2-D cell
   support before identifying a physical caustic. A separate RK4 path audit
   holds `K+` fixed and linearly interpolates `K−` in x between adjacent
   boundary states. At 17/33/65 source states it integrates 108/427/1,702
   supported paths, with median endpoint defects of about 85/40/20 μm. At 17
   source states, crossings and median defect are stable from 4 to 8 RK4
   subdivisions. Crossing counts are 2/5/9 versus 1/3/8 for the source-pair
   chords, with no same-cell event correspondence. This documents a distinct
   interpolated-path candidate;
   it does not validate the opposing-family interpolant. A reciprocal C− RK4
   audit now records source-order reversals and crossing candidates. A
   no-extrapolation check against the retained pressure boundary classifies
   every cross-pair lattice node and every integrated path as outside the
   boundary-supported plume domain at 17/33/65 source states; all reported
   path crossings are outside retained axial support. The reciprocal C−
   audit integrates 190/731/2,869 paths, records 1/2/8 reversed source
   intervals, and finds 1/1/0 raw crossings; none is in-domain. Thus the
   previous node/path counts describe algebraic candidates only, not
   plume-field coverage. First derive connected, source-owned boundary and
   companion family support that reaches the candidate interaction region. A
   separate source-strip remesh audit finds its M=1.9 and M=2.0 crossing
   candidates inside the outer pressure boundary at 9/17/33/65 states, but the
   retained state-carrying zone cannot sample any event point. Only 2 of 6
   sampled crossing-edge locations are zone-supported, and 2 of 6 lie beyond
   the pressure boundary's axial support. These long-edge intersections are
   unresolved remesh geometry, not solved caustics. Then repeat
   both path audits and require in-domain endpoint closure, matched crossing
   identity, tangent convergence, and connected in-domain cell support under
   source and path refinement.
3. **Derive the post-onset source continuation — queued behind step 2.** Write
   the characteristic-family equations and source mapping for the intended
   geometry, and identify which incoming and companion-family states must be
   solved from the nozzle source, centerline reflection, and pressure boundary
   after a verified coalescence. Use a measured profile if eligible;
   otherwise label the exact research fixture and its limits. Establish
   finite overlapping state support across onset. If the planar or
   axisymmetric source contract cannot provide a required boundary state,
   record the missing datum and update the source contract before implementing
   a continuation.
4. **Formulate a responsive shock fit from coupled conditions.** Use the
   upstream characteristic compatibility, shock geometry, Rankine–Hugoniot
   jump, entropy/total-pressure lineage, and downstream/ambient boundary
   conditions together. Do not prescribe a downstream flow-angle profile or
   hold an invariant constant unless derived from the selected source model.
   NASA CR-3121 is a method reference for steady perfect-gas duct shock
   fitting; its empirical coalescence trigger is not a free-jet plume
   criterion and must not be copied without a separate derivation and
   validation.
5. **Apply a predeclared stop gate.** Across distinct cases and increasing
   source resolutions, require connected state support, a finite nonzero
   shock-strength limit, local jump residuals, entropy admissibility, and
   independent boundary/conservation closure. If any condition fails, retain
   the typed failure and continue source/data derivation; do not proceed to
   production shock-cell fitting.

Eligible Visualization, Signature, FPA, and validation-data packets continue
in parallel under their existing contracts and fidelity ceilings. WP-6
remains gated on this physical-source admission and eligible measurements.

The most recent `PYTHONPATH=.:src pytest -q` attempt was stopped at about 89%
after 515.50 seconds. Its observed tally (`1,193 passed, 350 failed, 10
errors`) is partial and must not be reported as a completed suite result. The
largest reproduced cascade enters through `_canonical_field()` in
`test_reflected_domain.py`: its setup returns no field because ambient
attachment fails at the first downstream node `(1, 0)` with
`behind_first_ray`. This is a source-support failure, separate from the
fixture's signed-turn geometry failure and from other independent defects.
The refreshed AST call/fixture graph now finds 246 test functions dependent on
`_canonical_field()` or `_patch()`: 10 tests call `_canonical_field()`
directly and 35 call `_patch()` directly. The graph includes pytest fixture
parameters. Eleven downstream alternating-source contract checks have been
removed from this dependency set by switching them to an explicit synthetic
open-strip source. The earlier 257-test and 265-test tallies predate that
separation; the preliminary shock
solver itself reports `field_failure`, and the uniform-shock fallback reports
`geometry_failure`; neither may be substituted as a closed physical field.
Detailed reproduction and disposition criteria are in the
[`candidate reconciliation`](product_suite_candidate_reconciliation_v1.md).

The latest physical-source packet connects the exact nozzle-lip fan to an
independently audited ambient boundary and assembles a source-bound open
characteristic zone. At 17 samples it has 153 nodes and 152 cells; the
state-carrying boundary-characteristic audit finds no intersections in that
zone. Its next reflected row stops at `(17, 5)` as `behind_first_ray`, with
disjoint support `((0, 4), (16, 17))`. The focused nozzle-lip, zone, and
crossing selection passes (`18 passed`); Ruff, Pyright, and `git diff
--check` pass. The one-sided caustic seed jump decreases under 9/17/33/65
refinement and therefore remains a finite-grid source-spacing event, not a
finite shock. Physical closure and production promotion remain false.

The remesh contract slice now uses a separate, invariant-checked synthetic
open strip for requests that only exercise source-row shape, reflection seams,
and typed rejection. The fresh outer-curve adapter test uses a pressure-matched
analytic source and confirms that the resulting remesh remains bounded and
non-promotable. The sequence planner's current seed fixture is a solver-built
closed characteristic fan from a prescribed downstream boundary; because it
does not carry a fitted upstream shock state/pressure row, the planner correctly
returns `STATE_NOT_CARRIED` before invoking the next-remesh callback. This
retains the upstream-coupling gate while the physical source is unresolved.
The exact multi-remesh handoff branch remains unverified until a valid
upstream-coupled seed is available. That earlier dependency graph reached 257
tests before eleven downstream contract checks were separated; 246 tests
currently remain dependent on the shared fixture cluster.

A separate post-shock closure audit found that a fitted shock with downstream
total pressure near 0.765 MPa could be accepted alongside boundary nodes at
1.8 MPa. The closure gate now checks every node against the fitted downstream
pressure range and binds both shock and centerline boundary rows to their
source pressures, including nonuniform pressure loss. The post-shock module
passes (`42 passed`); this repairs local pressure-lineage validation, not the
open global reflected-source closure.

The source-strip caustic remesh now preserves explicit family-specific total
pressure: it requires the new C+ pressure and a complete C- pressure row for
nonuniform strips, verifies the retained source prefix, and attaches each new
node to its C- pressure. The focused source-strip selection passes (`5
passed`), Ruff passes, and Pyright reports zero diagnostics. This repairs
entropy/total-pressure lineage in the open remesh patch; it does not add
post-shock support or physical closure.

The exact-Euler attachment continuation is now a typed research adapter. It
builds its terminal C+ trace from the exact final shock state and supported
attachment nodes, exposes source-pair identity and missing terminal indices,
and carries each sample's total pressure into the reflected patch and
alternating source band. Focused Euler integration checks pass (`65 passed`
across the two affected validation modules); Ruff and Pyright are clean. The
6-, 9-, 13-, and 17-sample uniform fixtures cover complete and gapped terminal rows. The
shaped first-crossing entropy mismatch remains fail-closed. This local handoff
still produces an open, nonphysical source band and does not fix the actual
`behind_first_ray` closure case.

The entropy-characteristic continuation applicability audit confirms that
its passing refinement ladder is not a route through this source-support gap.
Its test source is a prescribed shaped shock: the initial entropy-carry trial
has Euler residual `0.0159808952`, and the local characteristic field is a
six-node/four-cell construction from that separate fixture. Four continuation
cycles add seven cells but have maximum cell Euler residual `0.0181186620`;
projected state refinement lowers this to `0.0074528609` at 12 subdivisions
and `0.0030207809` at 32. The refinement module explicitly projects the
existing triangles and does not solve a new characteristic net. The
source-owned uniform ambient-attachment candidate still fails at source node
`(1, 0)` with `behind_first_ray` and returns no field. Keep the projected
residual improvement as local diagnostic evidence only.

After that local handoff, R4b still requires source-owned nonuniform
reflected-family states with finite overlapping support after the
zero-strength onset, extension of the state-carrying characteristic domain,
and coupling of the shock to the new family. The source-strip shock wrapper
now exposes explicit controls for negative turns and zero-strength starts,
traces, and endpoints; defaults stay strict. A two-sample Mach-tangent trace
sampled from the prescribed Cauchy test strip starts the shock march, which
stops at sample 4 when it leaves that strip. This is a wrapper/domain
regression, not a physical plume result.

The separate `MocCausticSimpleWaveTrace` route is an imposed
constant-invariant research boundary condition from a one-sided caustic state,
not a source-resolved 2-D trace. On the current nozzle-source fixture its
prepared local bridge gives a positive turn and the shock tangent points away
from the centerline; the terminal path correctly returns `SHOCK_FAILURE` at
sample zero. The caustic upstream-remesh API also takes caller-supplied
centerline and outer traces; its analytic test traces are not physical source
data. The exact nozzle-lip zone now provides a source-owned descending trace,
but it does not provide post-shock states. A pointwise ambient-pressure
compression law on that trace crosses to negative downstream flow angle above
the axis and loses source support when marched. Continue by deriving the
post-shock reflected family and its finite connected support; do not infer
post-shock state from the upstream trace. A 4-Mach/4-ambient sweep found no finite
reflected-origin jump: every candidate-bearing case's one-sided angle jump
halves under each 2x source refinement, while other cases have no ray-origin
candidate or fall outside the fan solver's domain. A full pairwise state
reconstruction after 1/2/4 centerline-reflection steps also found no
opposite-index support or cells bridging the new-family seam. This rules out
simple triangular-mesh widening as the missing physics. Independently audit
the connected field, then boundary closure, conservation,
entropy/total-pressure transport, source-backed case diversity, and
refinement before source admission. Keep the ray proxy and zero-strength
bridge diagnostic-only; do not extrapolate unsupported states or fit
production shock cells from them.

A fresh full source-pair sweep checked the exact open fan/boundary states at
Mach 1.9, 2.0, and 2.2 with 17, 33, and 65 samples. All nine boundaries
converged, but each N-by-N pair grid supported exactly `N*(N+1)/2` nodes
(153, 561, and 2,145) and 120, 496, and 2,016 complete quads. Every other
pair failed the forward-characteristic geometry check. This confirms that
reindexing or filling the existing lattice cannot supply the missing family.
NASA TN D-2327 describes a richer free-jet net: nozzle-lip expansion rays,
leading-characteristic/opposite-lip sources, and reflected weak-compression
rays, with explicit same-family intersections where the internal shock forms.
That report uses three-dimensional irrotational equations; use its source
topology and interaction sequence as a method reference, not as planar
validation evidence. The next implementation must derive the missing
source-owned family and its same-family interaction from an explicit source
profile, then close its connection to the existing planar lane without
promoting the ray-envelope proxy.

The nozzle-lip source now has a centered simple-wave sampler: it returns
source-coincident C+ states from exit pressure to ambient pressure, sampled in
Prandtl--Meyer angle while retaining the exact source point, constant total
pressure, and `theta - nu` invariant. A typed source-bound continuation
marches that fan through centerline reflection to an ambient-pressure
boundary, then independently audits pressure and streamline tangency. The
source-bound fan also assembles through the standard reflected-zone topology
and state-carrying crossing audit. At 17 samples it yields 153 nodes and 152
cells, with no crossings inside the open zone.

One centerline-reflection continuation from the 17-sample boundary reaches
source pair `(17, 5)` and stops as `behind_first_ray`; its candidate frontier
has disjoint support `((0, 4), (16, 17))`. The one-sided angle jump at the
candidate remesh event decreases from `0.03865 rad` at 9 samples to
`0.00484 rad` at 65 samples. This is a source-spacing event, not a finite
shock.

**Next bounded R4b action:** derive source-owned nonuniform reflected-family
states from source data that supplies the characteristic topology needed
beyond the single-lip open fan. A distinct full-height `PlanarNozzleExitProfile`
and `build_planar_nozzle_startline` adapter now map source-provided states at
the lower lip, centerline, and upper lip into entropy-aware planar MOC states,
retaining source identity, profile digest, per-span mass flow, gas/composition,
and total-temperature checks. The combined planar/axisymmetric profile,
startline, and public API contract selection passes (`41 passed`). The
fixtures are synthetic and the adapter is research input only; no measured
planar exit profile has been admitted. Next derive how the mapped source row
supplies the leading/opposite-lip family, then implement reflected
weak-compression characteristics with finite overlapping support across the
first unsupported region and their same-family interaction.
Only after that source-owned support exists, couple the responsive shock
through the source-strip zero-strength-start interface. Audit
Rankine--Hugoniot jumps and entropy/total-pressure lineage;
the onset must have a nonzero shock-strength limit under source refinement
before the downstream family is coupled. NASA's
[Mach-disc study](https://ntrs.nasa.gov/api/citations/19740003928/downloads/19740003928.pdf)
describes this wave sequence for an axisymmetric jet; use it as a mechanism
reference, not as planar validation evidence. The existing entropy
continuation/refinement path is not a substitute: its prescribed-shock source
is separate from the failed source-owned ambient-attachment case, and its
projected mesh does not extend characteristic support.

The newly reviewed NASA [free-jet characteristic study](https://ntrs.nasa.gov/api/citations/19640013118/downloads/19640013118.pdf)
adds a topology reference: lip-origin expansion lines, a leading/opposite-lip
family, reflected weak-compression lines, and same-family interactions that
can coalesce into the internal shock. Its derivation assumes three-dimensional
irrotational, isentropic flow with constant ambient pressure and specific-heat
ratio. Therefore the next R4b packet starts with a source-family equation and
contract note that states the intended geometry and maps each family to
source-owned state data. Only after that derivation is reviewed should the
planar lane receive an implementation; keep the axisymmetric route separate
unless its equations are independently derived and its input contract is met.

In parallel, continue only product and evidence packets whose inputs meet
their declared contracts and fidelity:

- **Visualization:** the listed canonical/compatibility APIs, five model
  lanes, comparisons, timelines, and FPA views have local contract/gallery
  evidence (`134` cross-surface checks; `92` focused FPA checks). The planar
  rotational-MOC source strip now also has a renderer-neutral x–y/axial view
  and offline hashed gallery (`3` focused regressions); exact solver nodes,
  source brackets, and open-cell geometry are preserved with no inferred
  cell-center values. The separate axisymmetric nozzle-startline MOC lane now
  also has an exact x–r/front/node and local-residual view with an offline
  hashed gallery (`3` focused regressions); the axis state stays separate
  boundary data outside the singular update. Both MOC views stay
  research-only. Close any remaining
  public-result/view gaps, then obtain held-out geometry and feature evidence.
  Preserve frames, axes, units, masks, uncertainty, and the label that
  display-mesh cuts are interpolated views.
- **Signature:** keep mission state, time, position, attitude, burn/throttle,
  chemistry, and selected solver bound to each query. Complete source-bound
  spectral, angular, and ray evidence. Keep spectral radiant intensity
  distinct from resolved ray radiance; local APIs and galleries do not qualify
  physical radiation.
- **FPA:** the local camera, detector, pixel, digitization, seeded-noise, and
  views remain software evidence. Find eligible resolved-radiance sources and
  calibrated camera/detector observations; until then, keep external FPA
  acceptance blocked.
- **Validation data:** continue rights, provenance, uncertainty, measurement
  operator, provider-binding, and split review. All 10 provider comparisons
  remain blocked. THX5 is scoped to matched downstream air-jet measurements;
  Eggers requires a separate turbulent-air-jet model and exact measurement
  operator. Neither dataset supplies rocket-plume, Signature, ray, or FPA
  validation for the present lanes.

Production shock-cell chains remain gated on both an admitted physical source
and eligible measurements. Finish with separate held-out decisions for
Visualization, Signature, and FPA, then freeze one clean exact candidate and
release only when the audit reports `release_ready=true`. Record every packet's
paths, exact `HEAD`, focused evidence, fidelity lane, and disposition in the
candidate reconciliation and completion ledger.

## Working-branch policy

Continue on the active `feature/global-state-feedback` work branch. Keep
`main` as the integration base. Reconcile upstream and PR state before
starting integration packets; the current branch is 941 commits ahead of
`upstream/main`, and the last audit found no open PR, so the feature work is not
yet merged. Review its file/commit scope and decide on one or more
contract-aligned PRs before merging. At each
packet boundary, record its file scope, contract and fidelity lane, exact
candidate revision, focused evidence, and next dependency in this roadmap and
the completion ledger. Do not treat a dirty candidate as a release.

## Stage completion criteria (reference)

This table expands the plan summary above. Use the following
`Current execution order — plan of record` for the active packet sequence.
Keep the product contracts and solver-fidelity lanes independent throughout.

| Stage | Deliverable | Completion condition | Dependency |
| --- | --- | --- | --- |
| **A — Reconcile the candidate** | Review the branch against mainline, product/API contracts, fidelity boundaries, and validation evidence; disposition each changed path in paired, reviewable packets. | PR/base state is current; every changed path has a contract, fidelity lane, evidence status, and disposition; focused checks cover reviewed changes. Dirty work remains a development candidate. | First control gate. Independent product and research packets may proceed while review continues. |
| **B — Finish Visualization** | Complete the renderer-neutral API-to-view matrix across standard result families and five plume lanes, including slices, fields, paths, regions, comparisons, exports, and Signature/ray/time views. | Exact request/result identity, axes, units, frames, masks, uncertainty, fidelity, and export lineage survive each supported view. No implicit angular/time interpolation. Held-out geometry/features are separately accepted. | Contract and gallery work can proceed without physical-source admission if inputs retain their true fidelity labels. |
| **C — Finish evolving Signature** | Replay source states by time and position, including trajectory, altitude, attitude, burn/throttle, chemistry, atmosphere, and solver choice; support wavelength, direction, angular-map, time-series, and resolved-ray queries. | Radiant intensity remains distinct from resolved radiance; each query binds source and measurement operator. Claimed lanes pass held-out spectral, angular, temporal, and ray comparisons. | Local contract work is independent; physical acceptance needs an admitted source and eligible measurements. |
| **D — Finish FPA composition** | Carry eligible resolved radiation through camera/optics, exposure, detector response, pixel integration, and optional digitization; acquire calibrated camera/detector observations. | Source/operator lineage and invalid masks survive the chain; held-out observations pass in pixel/count space for each claimed detector lane. | Software contracts can proceed in parallel. Physical acceptance needs eligible ray input and measured FPA data. |
| **E — Admit validation evidence** | Complete corpus/source rights, provenance, measurement-operator mappings, provider bindings, uncertainty/units/frames, disjoint calibration/validation/holdout splits, and missing FPA observations. | Every comparison is reproducible from source digests and declared operators/splits; each datum is admitted for its stated scope. Missing or incompatible evidence remains an explicit blocker. | Runs alongside B–D and F. Evidence admission is required for product acceptance and physical shock-cell validation. |
| **F — Admit the higher-fidelity physical source** | Close a connected characteristic/Euler field and responsive shock frontier with source-derived axis/ambient boundaries, entropy/total-pressure transport, conservation audits, distinct cases, and refinement studies. | Independent coverage, boundary, conservation, entropy, shock, and refinement gates pass before any physical-source promotion. | Research critical path; eligible B–E work continues in parallel. Physical shock-cell fitting waits here. |
| **G — Complete physical shock-cell chains** | Fit the first and continued cells from an admitted source; retain topology, identity, length, uncertainty, termination, and solver lineage. | Independent and held-out topology/length checks pass across cases and refinements. | Requires F and eligible E observations. Planner and reduced-order chains remain separate. |
| **H — Accept and release** | Make independent Visualization, Signature, and FPA acceptance decisions, then freeze and audit one exact candidate. | Each product passes in its own measurement space; all required checks use the same clean `HEAD`; release manifest reports `release_ready=true`. | Requires each product's upstream contracts, source, evidence, and acceptance gates. |

**Plan order:** A is the integration/review control gate. B–E can advance in
parallel where inputs meet their declared fidelity. F is the physical research
critical path. G waits for F and admitted measurements. H is the final
product-specific acceptance and exact-candidate release gate. The current
goal already covers this full sequence; this is one active goal, not separate
product goals.

Stages B–E can advance concurrently where their inputs are eligible. Stage F
is the physical-source research critical path. Stage G waits for F and admitted
measurement evidence. Stage H waits for the separate product acceptance
decisions; local software checks or completion of one product do not
substitute for the others.

## Historical detailed work-package status — refreshed 2026-11-18

This status table is retained as a dated research snapshot and is superseded by
the integrated status and current next packet at the beginning of this plan.
Use the completion ledger for the detailed dated findings below. Parallel
work is allowed only when its input fidelity and contract are explicit.

| Order | Work packet | Status | Exit condition / dependency |
| --- | --- | --- | --- |
| **0 — Candidate control (Stage A)** | Reconcile and review the dirty feature-branch candidate in paired implementation/test/evidence packets. The base is current (`upstream/main` is an ancestor; no open PR was found), so this is review and stabilization, not a pending merge. Classify the full-suite failures by shared cause and keep source-invalid fixtures separate from solver defects. | **In progress.** The combined free-boundary, ambient-strip, chain, and caustic-terminal selection passes (`79 passed`); Ruff, Pyright, and `git diff --check` pass for this packet. The ambient-strip tests now assert the typed `behind_first_ray` support stop and reject earlier success expectations that depended on the same unsupported field. Terminal-patch chain and planner wrappers forward the explicit zero-strength/negative-turn options with strict defaults. The reflected-remesh contract slice adds 10 focused passes, while the exact multi-remesh handoff remains gated on a valid upstream-coupled seed. A completed `planar-moc-primitives-v1` run reports `585 passed, 328 failed, 10 errors`; this is a lane result, not a full-suite result. The entropy-characteristic module reports `32 passed, 4 failed`; four closure expectations stop at bounded source support and need fixture/solver triage. A separate bounded shock-coupling packet now exposes negative turns through the solver and planner with strict defaults and an explicit opt-in, without changing physical-closure or promotion flags. Physical source support remains unresolved. All 220 changed paths (122 modified tracked and 98 untracked) still need disposition; the full-suite baseline remains diagnostic (`1,160 passed, 404 failed, 10 errors) and has not been rerun on this candidate. | Every changed path has a product/API contract, fidelity lane, evidence status, paired focused check, and disposition. Repair shared failure causes without weakening physical gates. Continue paired candidate review while independent product and source packets proceed. |
| **1 — Mission-time ray-radiance gallery (Stage B)** | Finish the time-linked gallery over `MissionRayTransferTimeline`: exact-snapshot ray geometry and radiance/transmittance/optional optical-depth spectra, masked time-by-ray heatmap, separate source trajectory and ray frames, lineage JSON/CSV, hashes, and offline selector. | **Local packet complete.** Public exports, focused regressions (`43 passed` with mission-timeline coverage), artifact hash checks, and representative visual review are complete; Ruff and Pyright pass. | Physical ray-transfer accuracy and held-out acceptance remain separate Stage E evidence gates. The gallery is diagnostic-only and does not qualify a source or FPA chain. |
| **2 — Product contract and view closure (Stages B–D)** | Maintain renderer-neutral coverage for standard result families, five solver lanes, comparisons, and mission timelines; close source-bound evolving Signature queries; map eligible ray sources through the FPA operators. | **Local contract-to-renderer matrix complete for the listed surfaces.** The broad compatibility/canonical, five-lane model, comparison, mission-time, and FPA gallery selection passes (`134 passed`). The separate axisymmetric rotational-MOC research lane now has an offline equal-scale x–r field and exact-node trace view (`4 passed`), bound to its source profile/result with display values checked against the retained solver payload and no inferred cell values or closure. The focused FPA operator/view/readiness/product-lane/mission selection passes (`92 passed`); FPA spec/projection/gallery schemas bind exact image and sample digests, and static/offline views keep raw charge, stored charge, sampled electrons, detector saturation, and ADC rails separate. Ruff and Pyright pass for the FPA implementation, and its mask gallery was visually inspected. Held-out geometry/feature and Signature/ray acceptance, blooming/nonlinearity, camera/detector calibration, and calibrated FPA acceptance remain open. | Local view contracts retain request/result identity, axes, units, frames, masks, uncertainty, and fidelity. Product decisions still require held-out evidence in their own measurement spaces. |
| **3 — Validation evidence admission (Stage E)** | Resolve source/member rights, provider bindings, measurement operators, units/frames/uncertainty, and disjoint calibration/validation/holdout splits; acquire eligible FPA observations. | **Open.** THX5 has a digest-verifying loader and exact/nearest recorded-coordinate selectors. Eggers has a digest-verifying table reader, exact station access, and a generated intake report. The eligibility audit rules out the current open rotational MOC and bulk integral lanes for Eggers; no matched comparison exists, and the staged tables lack pointwise uncertainty. All 10 existing provider comparisons remain blocked; calibrated FPA observations remain missing. | Bind eligible model values at actual measured coordinates, define uncertainty/model discrepancy and case splits, and reproduce comparisons from source digests. For Eggers, first provide a distinct turbulent-air-jet model/operator; do not synthesize an MOC nozzle profile. |
| **4 — Globally coupled physical source (Stage F)** | Derive source-owned characteristic families and boundaries; resolve reflected-compression coalescence as a finite responsive shock; close the connected flow/shock field with entropy, total-pressure, conservation, coverage, boundary, distinct-case, and refinement audits. | **Research-only; open critical path.** The exact-source nozzle-lip fan reaches an independently audited ambient boundary and a 17-source open zone with 153 nodes and 152 cells. The `(i,0)` zone nodes form a 17-point descending source trace from the ambient boundary. A local weak-shock inversion to ambient pressure crosses zero downstream angle by source index 8 at `y=0.10496 m`; its marched shock exits exact zone support at sample 8 and creates no post-shock field. The prior next reflected row still stops at `(17, 5)` with `behind_first_ray` and split support `((0, 4), (16, 17))`. The caustic one-sided angle and pressure jumps shrink under 9/17/33/65 refinement, so no finite shock is established. Physical source admission remains false. | Use the exact trace only as a source-owned start condition. Derive the shock and downstream characteristic field together; pointwise ambient-pressure matching is rejected as global closure. Then establish finite overlapping reflected-family support, couple the responsive shock, and audit connected coverage, boundaries, conservation, entropy/total-pressure, distinct cases, and refinement. Keep zero-strength bridges and ray proxies diagnostic-only; do not fit or promote production shock cells until every physical-source gate passes. |
| **5 — Production shock-cell chains (Stage G)** | Fit first and continued cells from the admitted physical source; retain cell identity/topology, lengths, uncertainty, termination, and solver lineage. | **Waiting on Stage F and admitted Stage E measurements.** Planner and reduced-order chains remain separate. | Independent and held-out cell topology/length checks pass across distinct cases and refinements. No planner or reduced-order evidence transfers to the physical chain. |
| **6 — Product acceptance and release (Stage H)** | Run independent product acceptance, freeze one exact clean candidate, build/package it, and produce the release audit. | **Not ready.** Current release manifest is `release_ready=false`. | Visualization, Signature, and FPA each pass in their own measurement space; required checks bind to the same clean `HEAD`; rights and package checks pass; the final manifest reports `release_ready=true`. |

### Immediate handoff

Continue Stage F from the newly characterized moving support frontier. The
exact-Euler attachment fixtures at 6/9/13/17/25/33/49 samples support
15/15, 33/36, 70/78, 120/136, 258/300, 449/528, and 989/1176 pairs. Their
minimum-supported `C-` source indices form a staircase. Four-corner cells
from the supported pairs form one connected patch at every resolution, with
6/18/47/89/211/386/894 cells; the additional M=1.8/2.2 and M=2.5 operating
cases produce connected 97/98/84-cell patches. All have one boundary cycle,
no nonmanifold edges, and local Euler flux residual below `1.7e-13`. These
prescribed local fixtures establish a candidate remesh topology only; they do
not close a plume source. Preserve the shaped-shock first-forward-pair
entropy rejection as a separate typed failure.

The typed validation remesh
`build_moc_euler_ambient_attachment_patch` independently recomputes supported
source states, rejects unsupported/entropy-incompatible nodes, builds the
ragged quadrilateral patch, and verifies shared-edge topology and cellwise
Euler residuals. The corresponding model assembler is now integrated into
exact-Euler field assembly. Its six-cell regression remains an open patch:
`state_sampling_available=false`, no downstream handoff, and
`physical_closure_verified=false`; chain promotion and production claims stay
blocked. The planner's typed open-stop regression and focused verification
are complete. The separate rotational strip now has a typed source-bound
assembler, exact interpolation lineage, independent reconstruction, and
refinement/coverage regressions. Continue R4b from the existing nozzle-fan,
ambient-boundary, and reflected-source pipeline: derive a nonuniform
reflected-family source with finite overlapping support after the zero-strength
onset, extend the state-carrying characteristic domain, and couple the shock
and new family before global closure audits. In parallel, continue Stage A
candidate review and eligible Visualization, Signature, FPA, and validation
packets. Production shock-cell fitting remains gated on admitted physical
closure and eligible measurements.

### Latest Stage F research lead — 2026-11-17

A separate planar rotational probe pairs a fitted shock front with the
solver-generated pressure-matched ambient boundary. Resampling the ambient
boundary at shock-front x coordinates and omitting the shared attachment
sample produces connected `CONVERGED_OPEN` one-layer strips at 9, 17, 33,
and 65 shock samples. The strips contain 8, 16, 32, and 64 nodes,
respectively, with `N-2` cells, positive forward margins, maximum
entropy-gradient mismatch near `1.4e-17`, and maximum characteristic
compatibility residual near `1.3e-12`.

This is a useful source-bound interpolation path, not a closed plume field.
The ambient pressure for this probe is derived from the first shock-downstream
state; it is therefore not an independent operating-condition boundary. The
typed assembler rechecks ambient pressure and tangency, retains each source
bracket/fraction, and has an independent reconstruction audit. The 9/17/33/65
refinement tests pass; a narrowed pressure/tangent-valid boundary is rejected
when it no longer covers the shock. A separate attempt to attach to actual
atmospheric pressure still fails its ambient bracket/geometry checks.

The next bounded packet is the existing R4b physical-source path: derive
nonuniform source-owned reflected-family states with finite overlapping
support beyond the zero-strength onset, extend the state-carrying domain, and
couple the shock and new family. The pressure-matched strip is not an
independent atmospheric boundary. Physical closure, chain promotion, and
production claims remain false.

## Historical position — 2026-11-18

This branch snapshot is historical. The current candidate and product status
are summarized in the 2026-12-10 integrated plan above.

- **Integration baseline (WP-0):** branch `feature/global-state-feedback`,
  `HEAD` `af5e90be`; `upstream/main` (`f7c8b5ab`) is an ancestor and the latest
  connected GitHub search found no open PRs. The worktree has 122 modified
  tracked paths and 98 untracked files (220 changed paths), with no
  staged changes. The untracked count uses `git status --untracked-files=all`
  so files inside untracked directories are included.
  No unresolved index entries or conflict markers were found. The tracked diff
  passes `git diff --check`; candidate-level contract review and packetization
  remain open. See the [candidate reconciliation](product_suite_candidate_reconciliation_v1.md).
- **Visualization (WP-1):** canonical v1 galleries and the five-lane model
  gallery exist, and the canonical static gallery now renders its default
  section cut plus caller-specified arbitrary plane cuts with aligned channel
  images and point exports. The compatibility sectioned-tube API also returns
  arbitrary display-mesh slices. The consolidated canonical/compatibility
  Visualization API, public-contract, and gallery selection passes
  (`127 passed`). The public result-field map is recorded in the Visualization
  evaluation plan. Canonical Signature/ray projection axes now reject boolean
  numeric aliases; the focused v1 adapter selection passes (`25 passed`). A
  compatibility Signature uncertainty parser also rejects booleans and
  numeric strings under its declared numeric schema; its gallery module passes
  (`38 passed`). A
  renderer pass across all five distinct model lanes now
  produces seven artifacts per lane, selects and records available default
  fields, and keeps `production_claim_allowed=false`; the focused model-gallery
  selection passes (`29 passed`). The full five-lane view matrix and held-out
  geometry/feature acceptance remain open. The mission-time ray-transfer
  gallery now exports exact per-snapshot geometry and spectra, a masked
  time-by-ray radiance heatmap, separate source/ray frames, and hashed lineage
  artifacts; its gallery-plus-timeline selection passes (`43 passed`) with
  Ruff/Pyright clean. The gallery remains diagnostic pending held-out ray
  evidence.
- **Signature (WP-2):** mission-time state evaluation, angular/time-series
  views, and exact-direction/exact-wavelength value queries are implemented
  locally. The refreshed Signature-table, Signature-workflow, and mission-time
  selection passes (`67 passed`). The table supports declared wavelength,
  direction-cosine, and optional time interpolation; its output is unresolved
  spectral radiant intensity. Mission position and attitude are carried by
  state-bound evaluation and are not applied as range loss to intrinsic
  intensity. Spectral radiant intensity remains distinct from resolved ray
  radiance. Provider-bound physical evidence and held-out acceptance remain
  open.
- **FPA (WP-3):** local ray/camera/detector composition, deterministic gallery,
  and a count-space observation comparator exist. Images now retain the exact
  ray-result digest; digitized expectations retain the exact source-image
  digest, prediction contexts retain the exact expected-image digest, and
  comparisons require the declared atmospheric-path/operator chain to match
  the actual image. The refreshed operator, observation, visualization,
  gallery, and mission-time selection passes (`82 passed`).
  Explicit ideal-pinhole and Brown-Conrady pixel-center mappers build
  world-frame rays from caller-supplied camera pose and calibration, and bind
  row/column mapping to the exact request digest and carry calibration
  digests through the FPA image, ADC, and view. The Brown-Conrady inverse fails
  outside its declared calibration domain and at singular/folded local
  Jacobians. The inverse remains inside the calibrated ideal-coordinate disk
  even when valid distorted edge pixels lie outside that disk. A standalone
  `MissionRayTransferEvaluator` now re-resolves the exact ray request/result at
  a prescribed mission state and supports source-position, ray-index, and
  wavelength queries without requiring detector composition; it preserves
  masks and ray/request lineage. Its `MissionRayTransferTimeline` requires one
  wavelength axis and stable caller-declared ray-index meaning. The refreshed
  mission-timeline selection passes (`35 passed`), including existing FPA
  composition checks. Collection weights remain caller-supplied; real camera
  calibration, vignetting/etendue, and source-lane eligibility remain open.
  FPA numeric boundaries reject boolean and string
  coercion across detector response, camera metadata, pixel matrices, exposure,
  and ADC settings. Ruff passes and Pyright reports `0 errors`.
  Calibrated held-out FPA observations and
  detector-specific pixel acceptance remain missing.
- **Validation evidence (WP-4):** Version 8 and alignment archives have
  fresh verification on 2026-11-17: Version 8 (`79c2a34d…`) has 138 members,
  the alignment archive (`569aa7f0…`) has 16, and all 137 internal checksums
  verify. Structure is valid across 17 benchmarks, 19 sources, 60 indexed
  products, and 78 mappings. All 10 provider comparisons remain blocked;
  source/member rights, complete provider bindings and measurement operators,
  disjoint external comparisons, and measured FPA payloads remain open. Fresh
  local product-lane checks pass, but external status is pending. NASA AIRIS
  hyperspectral flame imaging is screened as a scoped FPA acquisition lead;
  its public record links no calibrated raw cube or detector calibration, so
  it does not close an observation gate or qualify rocket Signature physics.
  NASA Eggers's axisymmetric turbulent-jet axial and profile tables are now
  staged as a data-only subset with the NTRS source notice and exact member
  hashes ([candidate record](validation/nasa_eggers_mach222_validation_candidate_v1.json),
  archive SHA-256 `768d530ec988da4d6a3049a0a6d1ed98a67376b9b4c59a95b23194372e5fa04b`).
  Its x/R=0 profile lacks an r=0 radial sample and includes a subsonic outer
  region, so it does not directly satisfy the current supersonic MOC
  startline contract. It is a limited turbulent-jet velocity/density
  comparison candidate, not rocket Signature/FPA evidence.
- **Physical source and shock cells (WP-5/WP-6):** global MOC closure remains
  research-only. Companion-family support, connected downstream coverage,
  boundary/conservation/entropy closure, distinct-case refinement, and an
  independently admitted shock frontier are still required before physical
  shock-cell fitting. Planner and reduced-order cell chains remain separate
  from the physical chain; the direct basic provider retains its Visualization-only
  ceiling, with only a separate caller-profiled non-production Signature adapter.
  The nozzle contracts now include immutable radial `NozzleExitProfile` input
  with station thermodynamics, source reference/digest, circular mass-flow
  integration, and an optional expected-flow check. The profile reports
  physical validation and production claims false. A source-bound adapter
  maps uniform-enthalpy supersonic profiles into separate axisymmetric
  research startline data; it rejects subsonic stations, varying
  gas/composition, and nonuniform total temperature. A bounded axisymmetric
  marcher now consumes that startline and builds a connected open meridional
  mesh from adjacent radial states. Centerline reflection, ambient matching,
  global Euler closure, source admission, and shock fitting remain open; the
  state now reconstructs dimensional perfect-gas temperature, pressure,
  density, and velocity from total temperature and source-bound entropy
  reference. The active plume fan still starts from a uniform quasi-1D exit.
  A fresh source-derived fan/free-boundary probe assembled connected open
  strips for `M=1.9, 2.0, 2.2` at 16, 32, and 64 characteristic intervals
  (153/152, 561/560, and 2,145/2,144 nodes/cells). This clears the strip
  assembler for those cases only; at `M=2.0` the opposite-family support
  estimate remains 14.87 mm outside its origin at 64 intervals, while at
  `M=2.2` no forward boundary-ray origin candidate is available. Connected
  open-strip assembly does not establish a finite shock or global closure.
  The global-frontier test fixture still fails at startup: its
  constant upstream angle gives a shock tangent that points away from the
  centerline, and a sign-only change reaches a separate forward-intersection
  failure. A separate straight-ray reflected-boundary probe locates the first
  adjacent inward `C-` ray-envelope intersection at 8/16/32/64 fan divisions;
  its one-sided angle jump halves under refinement while its location
  converges. It is a boundary-ray onset proxy, not the state-carrying
  characteristic caustic, a shock fit, or closure result. A complete
  centerline-C+ / pressure-boundary-C- source pairing has no origin-bracketing
  support through 512 fan divisions at `M_e=2.0`; nearest distances are
  14.865/14.265/13.965/13.815 mm at 64/128/256/512. Its one-sided angle, Mach,
  and pressure jumps shrink with refinement while the origin x-coordinate
  remains outside the segment. This is not finite shock support; a different
  source-derived reflected-family construction is required. A fresh
  160-case uniform-source sweep over Mach 1.3–5.0, upstream angles 0.15–0.8
  rad, and four linear-to-centerline turn profiles found no connected-field
  closure. The positive-angle/negative-turn case does generate a descending
  shock and ambient boundary, but its first interior characteristic pair
  fails `behind_first_ray`. Scalar tuning of the uniform source is therefore
  not the next step. A bounded constant-direction boundary-ray envelope proxy
  retains 29/64 and 22/64 interior intersections at 64 divisions for
  `M_e=1.9/2.0`; its 32/64/128 retained fractions stay near 44%, with source
  pair gaps explicit. It is not the caustic of the state-carrying curved
  characteristic field. A separate audit of all 64 adjacent pairs of
  state-carrying `C-` traces in each 64-division open zone finds no crossings
  inside that zone. The distinct centerline-reflected source-strip continuation
  does detect a state-carrying mesh crossing at both `M_e=1.9` and `2.0` over
  8–64 divisions. Its one-sided angle, Mach, and pressure jumps shrink with
  refinement, but the two-state shock resolver rejects both orientations. An
  explicit-invariant local bridge converges for one orientation; its turning
  angle halves per grid doubling and its total-pressure loss falls by roughly
  eightfold, from `1.20e-5` to `4.92e-11` at `M_e=1.9` and from `2.04e-6` to
  `9.17e-12` at `M_e=2.0` over 8–512 divisions. This is the zero-strength
  caustic limit, not a finite shock. Continue by sourcing a nonuniform
  reflected family that supports finite post-onset shock growth, then solve
  the coupled shock/new-family field before fitting or promoting cells.
- **Acceptance and release (WP-7/WP-8):** the current dirty snapshot builds a
  source archive and wheel, installs the wheel into an isolated target, imports
  seven installed product/solver modules, and starts all four installed CLI
  entry points with `--help`. The archive intake is freshly verified at 138
  and 16 members; alignment verifies 137 internal checksums, and all 10
  provider comparisons remain blocked. The release manifest remains
  `release_ready=false`.
  Local contract and package checks do not substitute for held-out
  measurement-space acceptance, a clean exact-`HEAD` freeze, or complete
  provider and rights evidence.
- **Integration regression status:** the latest correctly configured full
  run on 2026-11-17 (`PYTHONPATH=.:src pytest -q`) ended with `1,160 passed,
  404 failed, 10 errors, 18 warnings` in 660.62s. Compared with the prior
  recorded full run, 33 more tests passed and the failure/error counts did not
  change. The principal repeated setup failure remains `_canonical_field` in
  `test_reflected_domain.py`: its Mach 2 upstream state has a `-0.2 rad` flow
  angle while its prescribed downstream turn is positive, so the signed shock
  tangent points away from the centerline and the first shock fit returns
  `GEOMETRY_FAILURE`. A positive-angle probe instead reaches
  `behind_first_ray`; neither fixture establishes a source-consistent field.
  Focused reproductions confirm two separate cases: the reflected-domain test
  `test_global_physical_field_binds_an_audited_profile_to_the_coupled_lane`
  fails before a shock fit at sample zero, while
  `test_marched_attached_shock_generates_and_closes_the_field` obtains a
  converged local shock fit but its uniform-source post-shock lattice fails at
  the first characteristic intersection with `behind_first_ray`. Treat the
  former as invalid fixture geometry and the latter as unresolved field
  support; neither outcome is fixed by relaxing orientation or closure checks.
  The latest full focused `test_free_boundary.py` module reproduces 31 failures
  and 11 passes. A synthetic bounded-domain field is now rejected by the
  physical chain-promotion boundary; the remaining failures include downstream
  handoff/planner checks that depend on the shared uniform-field helper. A
  direct weak-branch sweep of
  140 uniform-source cases (`M=1.4–4.0`, upstream angle `0.1–0.7 rad`, four
  bounded linear-to-centerline turn profiles) produced zero closed fields; 80
  stopped at `behind_first_ray`. At the reference `M=2`, turn `0.15 rad`,
  `beta - turn - mu_2 = -0.12216 rad`, so the fitted shock tangent is 0.12216
  rad shallower than the adjacent downstream `C-` ray. This local geometry
  explains why grid refinement or scalar uniform-source tuning does not supply
  the missing family. The independent shock-only companion-boundary tests
  pass (`2 passed`), confirming that a second-family input is an explicit
  contract requirement.
  The failures also include dependent zone, Euler-audit,
  entropy-characteristic, and MOC-measurement cases; classify those into
  setup cascades and independent defects before repairing them. Preserve
  physical gates: do not fix counts by flipping signs, skipping failures, or
  promoting prescribed fields. This is the current repository-wide regression
  result, not a release gate. The report-builder, endpoint, post-shock, and
  selected entropy-frontier focused regressions recorded below still pass as
  fail-closed software checks. The full suite must be rerun after the next
  repair packet.

Keep one active long-running goal for the suite. The work-package table below
is the execution plan: reconcile WP-0 first; continue WP-5 as the physical
critical path while WP-1 through WP-4 progress independently where their work
does not assume an unqualified source; start WP-6 only after WP-4/WP-5 admit
its source and evidence; then complete each product's WP-7 acceptance and the
exact-candidate WP-8 release gate. The completion ledger retains dated
technical evidence and rejected approaches.

## Historical detailed execution order — superseded 2026-12-12

This is the single active queue for the existing long-running goal. The goal
already covers the full suite; do not create a duplicate. The work-package
table, dependency graph, and milestone handoffs below define scope and exit
gates. The completion plan retains dated technical evidence and rejected
approaches.

1. **WP-0 candidate review and regression triage.** Reconcile the branch and
   PR state, then review the 560-file committed delta and separate 262-path
   dirty candidate in paired API/product, solver, validation-runtime, and
   data/rights/documentation packets. Separate
   shared fixture cascades from independent defects. Current evidence is
   candidate at `af5e90be`, 941 commits ahead of `upstream/main`, no staged
   changes, and the last audit found no open or associated PR. Define the
   integration PR scope only after the path/contract map is reviewed. Review
   the retention and regeneration path for the 55.3 MB generated MOC report.
   Do not label an interrupted or lane-specific test run as a full-suite pass.
2. **WP-1–WP-4 independent product and evidence work.** The local typed
   spatial views now cover zone fields, support AABBs, and projected-area
   metadata; continue the complete Visualization matrix and held-out
   geometry/feature comparisons. The NASA Wilkes PLIF figure candidate is
   reproducible screening input; resolve case identities and provider
   eligibility before defining a held-out split. The Signature schedule/cursor replay contract
   is locally verified (`36` mission-timeline tests); bind each state to
   eligible flow, radiation, atmosphere, and ray resolvers, then qualify
   spectral/angular/time/ray outputs. Any vehicle or propulsion dynamics must
   come from a separately declared propagator. Document FPA source
   eligibility and obtain calibrated pixel/count observations. Restore the
   unavailable V8 and alignment payloads before fresh intake; then resolve
   source-specific rights, provider bindings, measurement operators, units,
   uncertainty, and disjoint splits. Keep these workstreams moving when their
   declared inputs are already eligible.
3. **WP-5 physical-source admission.** Continue the research critical path
   without promoting fast or reduced-order solvers. Derive the source-owned
   reflected family and connected downstream support; close and independently
   audit the field, boundaries, conservation, entropy/total-pressure transport,
   distinct cases, and refinement. Keep shock orientation, `behind_first_ray`,
   and other unsupported states as typed blockers.
4. **WP-6–WP-8 gated fitting, acceptance, and release.** Fit production
   shock-cell chains only from an admitted source and eligible measurements.
   Then accept Visualization, Signature, and FPA independently in their own
   measurement spaces. Merge the accepted integration PR scope into `main`,
   then freeze, package, and audit one clean exact `main` `HEAD`; the release
   manifest must report `release_ready=true` before tagging/pushing.

**Immediate WP-5 regression packet — completed:** the terminal
`post-shock-ambient-centerline` triangle is the dominant residual seam in the
smooth Hermite control. At 33 and 129 source samples, the solver-owned
characteristic remesh reports a cell residual of about `0.01689` and
`0.01710`; entropy carry reduces its compatibility residual below `1e-8`,
while the coarse cell residual remains about `0.01669` and `0.01689`. The
level-1/2/3 projected subcell residuals decrease to `0.00731` and `0.00739`
at level 3, but the ladder explicitly reports
`internal_characteristic_closure_verified=false` and
`physical_closure_verified=false`. The focused guard passes for both source
resolutions (`2 passed`); Ruff and Pyright pass for the test module. The next
solver packet must construct connected characteristic support through this
terminal region and independently close the field; further projected
subdivision alone cannot pass the source-admission gate.

The next bounded physical-source packet is R4b. The NASA/CR-1999-209842
screen found documented mean duct conditions and a four-probe reduction
method, but no linked numerical profile file; Appendix A gives shifted
pitot/cone-pressure plots without point-resolved total temperature, mixture,
or flow-angle data. Determine whether source arrays can be recovered or the
figures can be digitized with defensible uncertainty and enough state to build
the startline. If not, record the source as insufficient and keep adapter
fixtures explicitly synthetic while the geometry-specific characteristic-
family derivation proceeds. Then derive source-owned nonuniform
reflected-family states with finite overlapping support past the first
missing ray, test coupled shock response, and reclose the connected field.
Preserve entropy/total-pressure lineage and typed stops; do not extend the
uniform fixture adapter by interpolating unsupported physical states. Keep
WP-0 candidate review and R1 failure-cluster disposition in parallel.

The uniform-reference exact-Euler discriminator is now classified as a
negative control, not the R4b target. At 9/17/33/65 samples, the first
forward pair remains `(2, 1)` while its forward margin decreases from
`77.58 mm` to `9.56 mm` and its relative total-pressure mismatch decreases
from `1.337e-3` to `1.519e-4`. The first-forward location and entropy jump
therefore collapse with source spacing; this fixture does not demonstrate a
finite shock. Do not spend the physical-source packet loosening its geometry
or entropy tolerances. Continue with the source-owned nozzle-fan reflected
family and distinguish its support frontier from this uniform control.

The current source-owned `M_e=2` nozzle-lip control was also re-run at the
same resolutions (`p0=2 MPa`, `T0=900 K`, exit radius `0.05 m`, ambient
`101325 Pa`, dry air). The first reflected extension remains disconnected:
valid source ranges are `[0,2] + [8,9]`, `[0,4] + [16,17]`,
`[0,9] + [32,33]`, and `[0,19] + [64,65]`. The retained caustic seed moves
toward `(x,y)=(0.63,0.060) m`, while its flow-angle jump falls from
`0.03865` to `0.004841 rad` and its static-pressure jump from `6440` to
`733 Pa`. The source fan and ambient boundary converge locally, but this
one-row continuation stays open and the seed remains explicitly unsolved.
Derive the post-onset source family and responsive shock growth from this
source-bound region; do not treat the seed as a fitted shock.
The combined free-boundary, ambient-strip, chain, and caustic-terminal
selection passes (`79 passed`). The ambient-strip tests now retain the typed
`behind_first_ray` support stop instead of claiming downstream closure from
that unsupported fixture. Terminal-patch chain and planner wrappers forward
explicit zero-strength and negative-turn controls; defaults remain strict.
The physical support gap remains open. The full-suite baseline remains
diagnostic (`1,160 passed, 404 failed, 10 errors`) and has not been rerun on
the current candidate. Continue eligible
WP-1–WP-4 product and evidence work alongside both packets. Do not start WP-6
from planner output, reduced-order chains, the ray-envelope proxy, or the
zero-strength caustic bridge.

The latest bounded discriminator sweep covered 175 uniform-reference
combinations (Mach `1.2–5`, positive upstream angle `0.02–0.3 rad`, and outer
angle `-0.1–0.15 rad`, nine shock samples, negative turns explicitly enabled).
No candidate closed a post-shock field: 97 shock fits reached layer 0 and
failed the first intersection as `behind_first_ray`; the remaining cases
failed compression, tangent-direction, or typed-terminal gates. For the
representative Mach 2 shock, reversing the adjacent C+/C- source ordering
still yielded zero forward intersections (`behind_second_ray`). The active
R4b task therefore remains derivation of new source-owned reflected-family
support; pair-order changes and relaxed geometry tests are not supported by
this evidence.

## Historical work sequence and handoffs — superseded 2026-12-15

The following older work-package numbering is retained for context. The live
execution queue and next packet near the top of this roadmap are authoritative.

| Packet | Work and deliverable | Exit gate | Status / dependency |
| --- | --- | --- | --- |
| **WP-0 Candidate control** | Track the base, candidate, outstanding PRs, API contracts, merge conflicts, solver lanes, and focused evidence. Keep each integration packet reviewable. | PR and conflict state is reconciled; no unresolved merge paths; change-to-contract map and evidence match the candidate; no release claim for a dirty tree. | The 2026-12-15 GitHub check found no open or candidate-associated PR. The local comparison is 560 changed files across 941 commits ahead of `upstream/main`; the refreshed inventory covers 705 unique paths (560 branch, 279 worktree, 134 overlap), with 33 dispositions and 672 unreviewed. Nine Euler residual/continuation and report-failure paths have review dispositions, and source admission remains false. The candidate reconciliation records both scopes; broader review and integration planning remain open. |
| **WP-1 Visualization** | Complete standard API-to-view coverage across supported result families and all five plume lanes: overview, orthogonal and cross-plume slices, stations/channels, regions/cells, paths, masks, comparisons, time selection, provenance, and export. | Supported views reproduce from exact request/result lineage and expose units, frames, validity, uncertainty when supplied, and fidelity. Held-out geometry/feature checks are separately recorded. | In progress. A five-lane integration now renders seven artifacts per lane from lane-specific standardized fixture results and verifies bundle/artifact digests; the focused model-view/gallery/MOC selection passes (`37 passed`). Compatibility API, canonical tube/Signature/ray views, typed spatial capabilities, and radiometric contract checks pass (`74 passed`); standard, canonical-v1, ray, and spatial gallery selection passes (`51 passed`). These are local fixture and renderer checks; held-out provider geometry/features remain open. Keep planner mocks and quick-look output visibly labeled. |
| **WP-2 Signature and mission evolution** | Replay caller-declared mission states through the bounded timeline/cursor contract, then resolve the selected flow, radiation, atmosphere, and ray operators at each state. Support exact spectral, directional, angular-map, and trajectory/time queries. | Replayed states and queries bind exact source and operator identities; masks, axes, units, uncertainty, and fidelity survive. Radiant intensity and resolved radiance remain distinct. Each admitted source/operator has held-out spectrum, angle, time, and ray evidence. | The functional schedule/cursor contract and exact angular/trajectory galleries are locally verified (`36` mission-timeline tests pass); the gallery binds exact state inputs to each Signature sample. The timeline does not integrate vehicle, propulsion, chemistry, atmosphere, or plume dynamics. State-specific physical resolvers and qualified external evidence remain open. |
| **WP-3 FPA composition** | Map eligible source/model lanes. Compose eligible resolved-radiance inputs through camera pose/projection, exposure and spectral response, detector response, electron/noise model, pixel integration, optional ADC, masks, and provenance. | Deterministic source/operator replay and local pixel contracts pass; calibrated held-out camera/detector observations pass in pixel space. Unsupported camera or source physics stays explicit. | Ideal pinhole and calibrated Brown-Conrady radial/tangential pixel-center mappings are implemented with caller-supplied weights, exact request digests, and calibration digests carried into image/ADC/view outputs. The inverse solver stays inside its declared calibration disk for valid distorted edge pixels. Real camera calibration, vignetting/etendue, source-lane eligibility, a separate FPA observation corpus, and held-out acceptance remain open. |
| **WP-4 Validation evidence** | Preserve corpus digests; resolve provenance and rights; bind measurement operators, units, frames, uncertainty, providers, and disjoint splits; acquire missing FPA observations. | Reproducible source and comparison manifests identify exact cases, operators, evidence roles, and splits. Missing evidence stays an explicit blocker. | Runs in parallel with WP-1–WP-3 and WP-5. Earlier checks verified both archives (V8: 138 members; alignment: 16), but both ZIP payloads are currently unavailable; restore them before fresh intake. Source rights remain pending. NASA-TM-84521 and NASA Wilkes figures 9–11 have reproducible plot-derived candidates only. Wilkes case identities/cross-panel links and a compatible sonic-orifice provider are unresolved; no holdout is defined. Other provider comparisons and measured FPA payloads remain open. |
| **WP-5 Global physical source** | Derive a physically constrained companion characteristic boundary; close the connected downstream field, entropy transport, Euler energy/momentum, ambient and centerline conditions, and responsive steady shock frontier. | Independent component-wise audits pass for complete coverage, boundaries, multiple distinct cases, and increasing resolutions. Only then admit the source for downstream physical products. | Critical path; research only. See the next packet below. |
| **WP-6 Physical shock-cell chain** | From an admitted source, identify and fit the first and continued cells, preserving topology, cell identity, length, uncertainty, termination, and solver lineage. | Independent topology/length audits and held-out comparisons pass across cases and refinements. | Blocked on WP-5 and qualified observations. Existing reduced-order/planner chains remain separate. |
| **WP-7 Product acceptance** | Validate Visualization geometry/features, Signature spectral/angular/time/ray quantities, and FPA pixels/detector response in their respective measurement spaces. | Each product and source/operator combination has a documented held-out accept/reject decision with provenance, units, frames, masks, and uncertainty. | Requires qualified sources, operators, and observations. Local software tests alone do not qualify a product. |
| **WP-8 Release** | Freeze one clean candidate and run the complete test, static, API/docs, build/install, lane, provider-comparison, and release-manifest matrix. | Every required gate refers to the same exact `HEAD`; manifest reports `release_ready=true`; release handoff follows. | Blocked on WP-4 through WP-7 as applicable. |

## Dependencies and parallel work

```mermaid
flowchart LR
    WP0[WP-0 Candidate control]
    WP1[WP-1 Visualization]
    WP2[WP-2 Signature]
    WP3[WP-3 FPA]
    WP4[WP-4 Evidence and operators]
    WP5[WP-5 Physical source]
    WP6[WP-6 Physical shock cells]
    WP7[WP-7 Product acceptance]
    WP8[WP-8 Release]

    WP0 --> WP1
    WP0 --> WP2
    WP0 --> WP3
    WP0 --> WP4
    WP0 --> WP5
    WP5 --> WP6
    WP4 --> WP6
    WP1 --> WP7
    WP2 --> WP7
    WP3 --> WP7
    WP4 --> WP7
    WP5 --> WP7
    WP6 --> WP7
    WP7 --> WP8
```

WP-1 through WP-4 can proceed while WP-5 is open where their work does not
claim unqualified physical inputs. Physical shock-cell promotion and
source-dependent Signature/FPA acceptance require WP-5 and the relevant WP-4
evidence gates. No downstream gate can be inferred from an upstream software
test.

## Milestone handoffs

Use these handoffs to keep the long-running goal understandable as individual
packets land. The work-package table above remains the detailed scope and
acceptance record.

| Milestone | Work | Handoff condition |
| --- | --- | --- |
| **M0 — Integrated candidate** | WP-0 | Mainline and PR state are current; the candidate diff is mapped to contracts, products, solver lanes, and evidence; affected focused lanes pass. A dirty candidate is labeled work in progress. |
| **M1 — Standard Visualization** | WP-1 | Every supported public result has the promised renderer-neutral views, exact source/request lineage, units, frames, masks, fidelity, and reproducible export. Held-out geometry and feature acceptance is reported separately. |
| **M2 — Evolving Signature** | WP-2 | Mission states replay over time and position; spectral intensity, angular queries, and resolved ray radiance retain distinct contracts and exact source/operator provenance. Supported queries have product-specific evidence. |
| **M3 — Downstream FPA** | WP-3 | Eligible ray/Signature inputs compose through camera, exposure, detector, pixel, and optional digitization contracts with deterministic lineage. Physical pixel acceptance waits for calibrated observations. |
| **M4 — Validation evidence ready** | WP-4 | Data identity, rights, measurement operators, uncertainty, and disjoint splits are recorded; required evidence is available or its absence is an explicit release blocker. |
| **M5 — Admitted physical source** | WP-5 | Connected flow, shock, boundary, conservation, entropy/total-pressure transport, coverage, case diversity, and refinement audits all pass. Research candidates remain isolated until then. |
| **M6 — Physical shock-cell chain** | WP-6 | First and continued cells have stable topology, identity, length, termination, uncertainty, and solver lineage, with held-out acceptance across cases/refinements. |
| **M7 — Product acceptance and release** | WP-7–WP-8 | Visualization, Signature, and FPA each pass in their own measurement space; the clean exact-HEAD release audit reports `release_ready=true`. |

M1–M4 can advance in bounded packets while M5 is under research, provided
they do not claim an unqualified physical source. M6 depends on M5 and eligible
evidence. M7 depends on each product's own upstream gates; completing one
product does not imply the others are accepted.

## Historical run-order notes — superseded 2026-12-10

This section preserves earlier packet notes for their technical findings. Its
old queue and candidate counts are historical; the authoritative queue is the
2026-12-10 practical sequence and current next packet near the start of this
document.

Use the work packages above as the plan of record. Keep a single active
long-running goal for the full suite; each implementation or evidence packet
should close one bounded item and update the completion ledger with its exact
candidate, checks, outcome, and next dependency.

**Next execution order:** keep the existing active goal and advance in bounded
packets. R1's ambient-strip and wrapper packet is closed (`79 passed` in its
focused selection). The active R1 follow-up is the shared reflected-field
fixture/failure-cluster classification described above; keep physical-source
tests fail-closed and make any synthetic consumer fixture explicitly
non-promotable. The last complete full-suite run (`1,160 passed, 404 failed,
10 errors`) remains the 2026-11-17 diagnostic baseline. The later run was
interrupted and yielded only a partial tally, so it is not a comparable suite
result. In parallel, continue R2 candidate review in independent file groups
using the 215-path inventory and the product, API, fidelity, and evidence
contracts. The endpoint, report, post-shock, and selected entropy-frontier
regressions remain closed with their typed physical blockers intact.
The FPA exact-image and applied-operator binding subpacket is complete with
its paired API and validation tests. Continue the remaining FPA source/evidence
review, then proceed through the product/API, MOC, validation-runtime, and
corpus/rights/documentation packets.
The five-lane gallery render is a completed Visualization baseline, not the
end of WP-1. Continue with the full API-to-view matrix and export review. In
parallel, advance eligible Signature/FPA contract and evidence work and WP-5
source-derived companion-boundary research. WP-6 remains gated on source and
evidence admission; product acceptance and release remain held-out and
exact-candidate gates.

The historical parallel packet order at that checkpoint was:

1. **R2 / packet 1 — public contracts and product surfaces:** review the
   canonical and compatibility Visualization, Signature, and FPA changes with
   their paired regressions; disposition each path and record its contract,
   fidelity ceiling, and focused evidence in the candidate reconciliation.
2. **R4a — diagnostic complete; R4b next:** the constant-direction
   boundary-ray envelope proxy preserves source-pair indices and rejected gaps
   at 32/64/128 fan divisions. It is not a characteristic caustic. Separate
   state-carrying trace audits find no adjacent boundary-origin `C-` or
   centerline-origin `C+` crossing in six source-derived 64-division open
   zones. Continue with an integrated, source-derived reflected family and
   extend its solved domain; keep shock fitting, closure, and promotion
   disabled until the physical traces provide finite, overlapping support.
3. **R3 — eligible product/evidence work:** continue the full standard
   Visualization view/export matrix, source-bound Signature evidence, FPA
   source eligibility and observation intake, and corpus rights/operator/split
   review. These packets may proceed without WP-5 admission only when their
   inputs and claims stay within the declared fidelity.
4. **R4b — connected physical-source closure:** use source-derived,
   nonuniform companion states to obtain overlapping finite one-sided support;
   then close and independently audit the connected flow, boundaries,
   conservation, entropy/total-pressure transport, case diversity, and
   refinement. Do not begin WP-6 from the straight-ray envelope proxy.
5. **WP-6 through WP-8:** after source and evidence admission, fit and validate
   physical shock-cell chains, make separate held-out Visualization,
   Signature, and FPA decisions, then freeze and audit one clean exact-`HEAD`
   release candidate.

### Packet discipline

Keep one product or solver lane and one evidence question in each execution
packet. Before implementation, record its work-package ID, exact file scope,
contract and fidelity ceiling, dependency, and acceptance condition. At
handoff, record the exact `HEAD`, focused validation selection, outcome, and
whether the evidence is software-contract, synthetic, provider-bound, or
held-out physical evidence. Do not combine results from different fidelity
lanes into a shared pass/fail claim. When a packet discovers a new dependency,
update the queue and continue with the earliest unblocked packet.

### Immediate recovery subpackets — refreshed 2026-11-18

These are subpackets within WP-0, WP-1–WP-5 above; the `Current execution
order — plan of record` section controls their sequencing.

| Order | Packet | Exit condition |
| --- | --- | --- |
| **R0 — complete** | Reconcile the MOC report regression with the actual solver outcomes. Keep per-case refinement attempts and stable report fields; test that unsupported shock/remesh paths remain typed blockers and non-promotable. | Passed: the report now records the invalid startup shock, zero-closure frontier attempts, typed dependent blockage, and non-promotion. |
| **R1 — active** | The free-boundary, ambient-strip, chain, and caustic-terminal selection passes (`79 passed`). The first reflected-remesh contract slice passes 10 focused tests; eleven downstream alternating-source and input-validation checks now pass using an explicitly synthetic, nonpromotable source. Classify the remaining `_canonical_field()` setup cascade and independent failures; exact multi-remesh handoff remains gated on a valid upstream-coupled seed. The latest interrupted full-suite attempt observed `1,193 passed, 350 failed, 10 errors` at about 89%; this is partial evidence, not a suite result. | Separate invalid signed-turn fixture geometry, unresolved `behind_first_ray` physical support, downstream contract-only needs, and unrelated defects. Keep physical closure fail-closed; synthetic downstream fixtures remain non-promotable. Preserve the 175-case source-support finding, typed stops, strict wrapper defaults, and promotion gates. Classify the remaining 246 dependent tests before interpreting another full-suite run. |
| **R2 — queued / ongoing in parallel** | Review the 215-path inventory in four paired packets: (1) public API/product contracts with product regressions; (2) MOC/nozzle solver changes with model regressions; (3) validation runtime/scripts with validation regressions; (4) corpus, rights, manifests, and cross-cutting docs. Keep exact file lists, `HEAD`, contract/fidelity mapping, checks, and dispositions in the [candidate reconciliation](product_suite_candidate_reconciliation_v1.md). | Every changed path is dispositioned; local behavior stays within its product and fidelity contract; unsupported physical states remain typed and non-promotable; missing evidence remains an explicit blocker. |
| **R3** | Continue WP-1–WP-4 work independent of physical-source admission: complete the standard-API Visualization matrix, provider-bound Signature evidence, FPA observations, and rights/operator bindings. | Local contracts pass in their own lanes; missing external evidence remains an explicit blocker. |
| **R4a — diagnostic complete** | Trace intersections of constant-direction inward `C-` rays from retained ambient-pressure boundary states, with local free-boundary clipping, stable source-pair identity, explicit rejected gaps, and 32/64/128-resolution evidence. Separately inspect piecewise-linear state-carrying boundary-origin `C-` and centerline-origin `C+` traces in the solved MOC lattice. | The ray envelope is explicitly a proxy, not a physical characteristic caustic or shock. Six source-derived 64-division cases have no adjacent crossing in either audited trace family; the paired crossing-audit regressions pass (`5 passed`). These within-zone results do not support shock fitting or promotion and do not establish behavior beyond the open-zone boundary. |
| **R4b — active physical critical path** | Screen NASA/CR-1999-209842 for usable planar exit-profile measurements, then derive source-owned reflected-family data with finite overlap and independently supported post-onset growth. Extend state-carrying characteristics; solve and audit the connected field. | Appendix A currently provides plotted pitot/cone-pressure surveys, not an admitted numeric profile. Recover source-traceable points and uncertainty or record the candidate as insufficient. The existing ray proxy has only 5/29 and 10/57 lattice-supported samples at `M_e=1.9` on 64/128 grids (about 17%); at `M_e=2.0`, the 64-grid supports 0/22. The explicit-invariant bridge's 8–512 refinement tends to zero shock strength in both cases. Do not extrapolate, call the proxy a caustic, or use the zero-strength bridge as a finite shock. Physical source admission requires all independent gates to pass. |
| **R5 — gated** | Fit and validate physical shock cells, then complete product-specific held-out acceptance and exact-candidate release. | WP-6–WP-8 gates pass in dependency order; the final exact-`HEAD` manifest reports `release_ready=true`. |

R2 progress: the canonical v1 Visualization/Signature/ray adapter and static
gallery slice is reviewed with its compatibility plane-slice counterpart.
Both slicers now reduce coplanar triangle regions to their boundary, so an
end-cap-aligned cut yields one closed contour rather than triangulation spokes.
The ray gallery separates requested query intervals from returned
plume-intersection overlays, and the adapter rejects intersections outside
the exact query interval. The five-lane model standardizer now rejects
non-integer section counts at its public boundary, and its lane-specific
claim ceilings remain covered. The Signature timeline now requires unit
observer directions and binds each spectral result to the exact request
digest, preventing same-shape axis changes from being paired with stale
results. Its mission/timeline selection previously passed (`45 passed`), with
Ruff and Pyright clean. The refreshed table, Signature, and mission selection
passes (`67 passed`) and rejects booleans and numeric strings in table axes,
values, and snapshot times. Compatibility Signature and ray-view objects reject malformed
directions, wavelength axes, masks, geometry, and transmittance. The Flux
contract and glyph also reject negative-semidefinite second moments and
invalid pose/scalar fields. The consolidated API, contract, and gallery
selection passes (`105 passed`). Ray-transfer views preserve pagination
tokens. Flux glyphs carry the payload frame, provenance, applicability, and
uncertainty alongside the envelope context. Sectioned-tube geometry, meshes,
and slices retain `support_definition`. Next complete the gallery-export
review and five-lane model-view matrix.

The compatibility Signature line projection now also retains its provider-
defined uncertainty payload verbatim alongside the exact direction index.
The focused standard Visualization module passes (`17 passed`).

The public result-field map now covers all four compatibility and three
canonical v1 plume result families; the focused adapter/gallery selection
passes (`93 passed`). The five-lane model-view audit and held-out geometry
acceptance remain open.

The five-lane gallery's polygon view now annotates declared region types and
labels, identifies null scalar samples in its legend, and exports the selected
polygon/value/mask rows in `model_field_samples.json`. The model-gallery and
model-adapter selection passes (`29 passed`); broader held-out geometry and
feature acceptance remains open.

An all-five render through the distinct model adapters produced seven
artifacts per lane. Default specs record the first available field/channel,
long field titles wrap, and the static renderer selects Matplotlib's Agg
backend. The contract-fixture run retained `production_claim_allowed=false`
for all lanes; this is renderer evidence, not external validation.

R2 public-contract audit (2026-11-17): canonical and compatibility display-mesh
plane-slice functions now reject boolean coordinates before float conversion;
their returned slice records also reject boolean plane origins and normals.
Both focused API modules pass (`35 passed`), and the broader standard
Visualization/API/gallery selection passes (`127 passed`). Ruff, Pyright, and
`git diff --check` pass. This closes a numeric type-boundary gap only; it
does not change the display-mesh interpretation or qualify physical geometry.

R2 canonical projection subpacket (2026-11-17): Signature and ray view records
now reject boolean values that compare equal to exact numeric request axes,
indices, and returned intersection coordinates. The canonical visualization
API selection passes (`25 passed`), with Ruff and Pyright clean. This completes
that narrow software-contract review slice; compatibility galleries,
mission-time Signature, and FPA contract paths remain in packet 1 review.

WP-5 family-band regression checkpoint (2026-11-17): the source-derived
caustic band's current anchor state points inward, so the requested
centerline-attached shock fails its tangent geometry check at sample zero.
The regression now preserves that typed, non-promotable physical failure.
Planner handoff tests use a separately labeled synthetic seed because the
uniform reference field does not contain the upstream shock states required
by the coupled-chain contract. The combined bridge/family-band selection
passes (`26 passed`); Ruff, Pyright, and `git diff --check` pass. No physical
solver gate was relaxed or closed. Next derive overlapping, source-consistent
one-sided states and a front with the required orientation before attempting
finite shock fitting; keep the global closure and promotion gates false.

The last full-suite result is a diagnostic baseline for R1, not an acceptance result.
For the `M_e=2.0` reference case, the retained centerline-C+ and
pressure-boundary-C- pairing has no state-carrying intersection at the
refined zero-strength onset; the nearest is `14.88 mm` away at 64 divisions.
A new invariant-compatible support audit finds a different regime at
`M_e=1.9`: an adjacent boundary-C- pair and a shared centerline-C+ source
bracket the ray-based origin estimate's x-coordinate. The closest 2D distance
falls from `1.416` to `0.698` to `0.343 mm` at 64/128/256 divisions. The
one-sided flow-angle jump halves at each refinement. This is source-state
coverage of a zero-strength onset only; the ray-based origin remains a
candidate, and no finite shock fit, downstream reclosure, or promotion
follows. Continue with
source-consistent characteristic marching through the post-onset interaction
before attempting finite-front fitting.

The earlier report metadata mismatch is corrected. The report helper returns a
complete schema when the diagnostic caustic remesh fails and does not invoke
downstream-field planners without a bounded downstream field. The Cauchy
contract probe uses a separately labeled prescribed fixture and still reports
no physical closure or promotion. The direct shock/remesh paths remain blocked
by geometry and source-support failures. The post-shock pressure gate permits
a declared zero-strength endpoint, but the downstream field still fails at its
first characteristic intersection. The endpoint regression and long report
gate now pass; see the latest completion-ledger entry for remaining blockers.

### 1. Establish and maintain the integration baseline (WP-0)

- Inventory the open pull requests and branches intended for integration;
  record their base, scope, contract impact, validation evidence, and merge
  conflicts.
- Reconcile the candidate against the repository's mainline and merge the
  outstanding work in reviewable units. Resolve conflicts by preserving the
  public API contracts and solver-fidelity boundaries, then rerun the affected
  focused lanes.
- Keep the candidate branch, base commit, dirty state, and exact `HEAD`
  visible in the roadmap. A dirty integration workspace is work in progress,
  not a release candidate.

**PR/mainline handoff (checked 2026-11-16):** this worktree is on
`feature/global-state-feedback` at `af5e90be`, with uncommitted changes. The
connected GitHub view reports no open PRs; [PR #5](https://github.com/sheepfling/Exhaust-Plume/pull/5),
[PR #6](https://github.com/sheepfling/Exhaust-Plume/pull/6),
[PR #7](https://github.com/sheepfling/Exhaust-Plume/pull/7), and
[PR #8](https://github.com/sheepfling/Exhaust-Plume/pull/8) are merged. Latest
`upstream/main` (`f7c8b5ab`) is already an ancestor through merge commit
`d397d02c`, so there is no identified PR or mainline merge waiting. Begin with
a change/contract inventory and reconcile the dirty candidate before treating
it as the integrated suite. Recheck the open-PR list at the start of later
integration packets.

### 2. Advance the product foundations and evidence in parallel (WP-1–WP-4)

These tracks can proceed while the global physical source remains open, as
long as every result carries its true fidelity and source eligibility.

- **Visualization:** finish the API-to-view coverage matrix for every public
  standard result family and each supported plume lane. Cover overview,
  arbitrary and orthogonal slices, axial/radial stations, regions/cells,
  paths, masks, comparisons, time selection, provenance, and export. Check
  exact request/result lineage, units, frames, validity, uncertainty, and
  solver fidelity. Use the dedicated
  [`visualization_evaluation_plan_v1.md`](visualization_evaluation_plan_v1.md)
  for the view-by-view checklist.
- **Signature:** finish replayable mission evolution and query surfaces for
  wavelength, direction/angular maps, ray transfer, position, and time. Keep
  spectral radiant intensity distinct from resolved radiance; carry masks,
  units, frames, uncertainty, source identity, and operator identity through
  every query.
- **FPA:** finish the explicit optical/ray, camera, exposure, spectral
  response, detector, pixel integration, noise, and optional digitization
  chain. Preserve source-to-request-to-pixel-map identity throughout.
- **Validation evidence:** verify archive identity and safe intake, resolve
  member-level reuse rights, define provider and measurement-operator
  mappings, preserve uncertainty and disjoint splits, and obtain calibrated
  FPA observations. Keep missing or restricted evidence visible as a blocker.

Each track first closes its local contract and deterministic replay checks.
Product acceptance remains a later held-out gate; local contract coverage or
synthetic demonstrations do not establish physical accuracy.

### 3. Close the global physical source before physical promotion (WP-5)

This is the current scientific critical path. The latest evidence shows that a
local rotational strip can be constructed only with an explicit companion
reference; it does not establish a globally connected field. The current
reflected-domain fixture also has an inconsistent signed shock branch, and a
sign-corrected probe reaches a separate first-characteristic intersection
failure.

Proceed in this order:

1. Supply or derive the complete nozzle-exit/startline profile: position,
   flow angle, Mach, and total-pressure/entropy lineage, plus the ambient
   pressure boundary.
2. Derive the connected companion characteristic boundary and resolve the
   zero-strength attachment through the transition to the mixed-characteristic
   shock. Do not extend a constant-entropy invariant across a curved shock
   with measured entropy variation.
3. Solve the shock, ambient companion, and centerline/terminal boundary in
   one connected characteristic domain. The current entropy-aware
   shock/companion strip stops short of the axis, and the layer marcher rejects
   it as a source front; a one-layer strip is not a continued physical field.
   In the current prescribed fixture, continuing its mixed-characteristic
   inner front fails the forward-ray check for every adjacent pair at 9, 17,
   and 33 samples. Do not treat a relaxed guard or same-geometry refinement as
   the closure method; derive the connected net and boundary data together.
4. Update the reflected-domain fixture from that connected source profile.
   Preserve shock orientation and forward-intersection checks.
5. Reclose the downstream field, ambient and centerline boundaries, and
   responsive shock frontier together. Report coverage/topology, entropy
   transport, streamline total pressure, and component-wise Euler
   mass/momentum/energy residuals.
6. Repeat on distinct operating cases and increasing resolutions. Admit a
   source only when every independent boundary, conservation, transport,
   coverage, and refinement gate passes.

Until that gate passes, keep this lane research-only and keep global closure,
physical shock-cell, and dependent production claims false.

### 4. Fit the physical shock-cell chain (WP-6)

After WP-5 source admission and availability of eligible observations, fit the
first and subsequent shock cells. Preserve cell topology and identity,
termination, lengths, uncertainty, and source/solver lineage. Validate against
independent topology and length measurements across distinct cases and
refinements. Keep quick-look, planner, reduced-order, and physical chains
separately named and selectable.

### 5. Run product-specific held-out acceptance (WP-7)

Make separate decisions in the product's own measurement space:

- Visualization: geometry, region boundaries, slice fields, and tracked
  features against held-out spatial observations.
- Signature: spectrum, angle, trajectory/time response, and resolved ray
  quantities against provider-bound measurements with the correct radiometric
  operator.
- FPA: calibrated image/pixel response against held-out camera and detector
  observations.

For every decision retain case identity, data split, operator, units, frame,
masks, uncertainty, provider, and accepted/rejected status. A pass in one
product or solver lane cannot substitute for another.

### 6. Freeze and release one exact candidate (WP-8)

Only after the required product gates pass, freeze a clean candidate and run
the release matrix on that exact `HEAD`: focused and full tests, static checks,
public API and documentation checks, build/install, fidelity-lane validation,
corpus and rights audit, provider comparisons, and release-manifest checks.
Release is complete only when the manifest reports `release_ready=true` and
every required result refers to the same candidate.

## Detailed queue and evidence references

The authoritative execution queue is the **Current execution order — plan of
record** section above. The detailed WP-5 reflected-characteristic packet
follows below; dated acquisition and validation subtasks remain in the
completion ledger. Keep one active queue so execution order does not diverge
between sections.

### Parallel validation packet: Black Brant measured-spectrum shape

The official IOP article, Rialland et al., “Infrared signature modelling of
a rocket jet plume — comparison with flight measurements,” *Journal of Physics:
Conference Series* 676 (2016), 012020, is available under CC BY 3.0 with
author, title, journal, and DOI attribution. The inspected 13-page PDF has
SHA-256 `8228e34a7f8082307b3f4fe3a6fce3735aa2195a7d04bcc9b2769fcf3885a7f4`.
Figure 8 shows measured apparent spectral intensity for the 7.9 km case over
1900–5000 cm⁻¹ (measurement resolution 4 cm⁻¹; calculation resolution
5 cm⁻¹). Its x-axis and curve are usable, but numeric y-axis ticks are absent.
Figures 9–10 likewise omit numeric ordinate ticks. The source describes 51
spectral-image frames over 20 seconds, but those original frames are not in
the article or recovered corpus.

**Delivered artifact:**
[`black_brant_1997_ir_primary_v1.zip`](validation/supplements/black_brant_1997_ir_primary_v1.zip)
contains the Figure 8 curve as normalized relative apparent spectral
intensity, source PDF/SVG/crop hashes, figure/page and crop bounds, x-axis
calibration, curve-tracing method, digitization uncertainty, full attribution,
and an overlay preview. Its SHA-256 is
`e7b03904e0d93006d734de39c2f321f469f568975e88da82191037fee706efd9`. The
CSV retains the source wavenumber axis and labels wavelength as derived; it
does not invent ordinate magnitudes or label normalized values as radiance.
The supplement contains 1,284 vector vertices, including 191 repeated-x
vertices preserved from vertical segments in the source path.

**Artifact gate passed:** two independent generations produced the same ZIP
SHA-256. CSV checks confirm monotonic wavenumber over 1900.296–4999.281 cm⁻¹,
peak normalization to 1, correct derived wavelength conversion, and finite
uncertainty bounds; the package CRC and per-file checksums pass. The overlay
was visually checked against the red measured curve. The figure-trace bounds
are ±2.417 cm⁻¹ and ±0.002906 in normalized intensity; these exclude
instrument and measurement uncertainty.

This gate makes a traceable shape-only measurement artifact available. It
does not accept a Signature provider. Compare only after the apparent/path-
affected measurement is bound to the matching atmospheric, line-of-sight,
spectral-response, and instrument operators. Absolute spectral intensity,
temporal evolution, resolved ray radiance, and FPA pixels remain unsupported
by this figure.

After this artifact, continue seeking the original calibrated frames or a
measurement source with absolute spectral calibration and complete observer
and instrument metadata. Keep this evidence work parallel to WP-5; neither
the digitization nor a normalized-shape match can admit the global flow source
or unlock physical shock-cell fitting.

The internal `op.sensor.spectral-density-coordinate-transform` now converts
between per-cm⁻¹ and per-metre density using the absolute Jacobian and retains
units and masks. The complete external `operator.sensor.black_brant_imager`
still has no safe equivalent: Figure 8 compares spatially integrated sensor
measurements, and the pixel/image footprint, calibration, and spectral
line-spread response are not available. The digitized polyline also has 191
repeated wavenumber vertices. Do not arbitrarily collapse them; define a
source-resolution-aware sampling method only with applicable instrument
response and uncertainty. Keep this separate from model/provider acceptance.

The NASA CR-150348 PDF was retrieved from the official NTRS download on
2026-11-16 and inspected from `/tmp`; its SHA-256 is
`11e23b0cac42b9315992cd01ced94af159c8b068ae4e1f9018fcf64d65dac8e3`, size
25,223,032 bytes, and length 296 pages. The NTRS record reports public-use
terms and describes approximately 210,000 digital data points in Appendix C.
The downloaded scan's contents list Appendix C, but its final page is still
headed Appendix B; the delivered PDF therefore does not appear to contain the
promised digital time-history appendix. It does contain the summary tables and
plotted time histories. Those measurements are a possible auxiliary source
for matched pressure/heat-transfer comparisons after digitization and
operator review; they do not validate the planar MOC directly, supply spectral
radiance or calibrated FPA pixels, or replace the missing provider-bound data.
The NASA [NTRS record](https://ntrs.nasa.gov/citations/19770021268) and
[report PDF](https://ntrs.nasa.gov/api/citations/19770021268/downloads/19770021268.pdf)
are the primary-source references. The FAA eVTOL report remains rights-pending:
public access/distribution has not established reuse terms for its
contractor-authored tabulations.

## Historical WP-5 packet details — superseded 2026-12-12

The nozzle provider currently produces a uniform quasi-one-dimensional exit
state. The planar MOC fan provides an open lip-expansion construction, not a
resolved nozzle startline or the reflected wave field. The local lip solver
does compute ambient-matched Mach and initial turning from the nozzle-exit
state while preserving `theta - nu`, following the initial-turning relation in
NASA's [method-of-characteristics free-jet study](https://ntrs.nasa.gov/api/citations/19640013118/downloads/19640013118.pdf).
That is the source boundary condition; it is not a downstream closure.

The next physical mechanism is the reflected characteristic net. In NASA's
[nozzle free-jet characteristic study](https://ntrs.nasa.gov/api/citations/19740003928/downloads/19740003928.pdf),
compression waves reflected from the ambient-pressure boundary coalesce with
waves of the same family to produce the embedded shock; reflected shock waves
also return to the free boundary and change its later state. That report's
underexpanded calculation is axisymmetric, so use its wave-interaction
sequence as a method reference, not as validation data for this planar lane.

A local candidate was exercised at 33, 65, 129, and 257 samples. It starts
from the derived lip state, permits a zero-strength shock start, applies
Rankine--Hugoniot jumps, carries the shock-side `C+` invariant to a state at
ambient pressure, and integrates the boundary from the lip. The lip state
matches exactly; maximum local shock-jump residual is below `2.4e-14`, and
maximum ambient-pressure residual is below `1.5e-15`. The characteristic
assembler still rejects front ordering at every resolution: all generated
interior nodes move toward increasing `y` instead of preserving the required
front order. This rejects pressure plus shock-side `C+` as a sufficient
companion-boundary solve. Do not relax the orientation or ordering checks.

Proceed in this order:

1. Acquire or derive an explicit radial nozzle/source profile with geometry,
   flow direction, local state, gas, and exact provenance. The immutable
   `NozzleExitProfile` contract checks integrated mass flow. The new
   `build_axisymmetric_nozzle_startline` adapter binds the complete profile
   digest, separates the axis state from off-axis meridional states, and
   requires a fully supersonic profile with one gas/composition and uniform
   total temperature. A bounded axisymmetric open-field marcher now advances
   the radial states and checks local compatibility residuals and connected
   mesh topology. The MOC states now expose dimensioned perfect-gas
   thermodynamic and velocity primitives. No source-backed profile has been
   admitted, and there is no axis reflection, ambient closure, or global
   conservation audit. Preserve the uniform quasi-1D ceiling until the
   physical lane passes independent closure. The NASA Eggers TN D-3601 case is
   a candidate for limited turbulent-jet velocity/density comparison, but it
   is not a complete supersonic nozzle startline; see the source disposition in
   the [validation acquisition matrix](validation/provider_validation_acquisition_matrix_v1.md).
   In a parallel Visualization-evidence path, screen the NASA TN D-2327
   Mach-2.22 contoured-nozzle schlieren figures for boundary/internal-shock
   feature digitization against a compatible axisymmetric provider. This
   figure-based case does not supply the full radial state required by this
   step, and its three-dimensional irrotational solution does not validate the
   planar or rotational MOC lane.
2. March the initial lip fan to the ambient boundary and reflect the proper
   characteristic family back into the plume, carrying entropy/total-pressure
   data with the source states. Do not replace the incoming reflected-family
   data with a fitted angle or spatial offset.
3. Refine the detected centerline-reflected, state-carrying `C-` mesh crossing
   across cases and resolutions. The straight-ray boundary envelope is only a
   geometric proxy and cannot establish this onset. The two-state resolver
   rejects both orientations. The explicit-invariant bridge produces only a
   vanishing-strength limit over 8–512 divisions, so do not treat it as a
   finite shock. Derive the new family and opposite-family invariant from the
   physical source, then provide source-owned overlap across the candidate
   shock-front domain before fitting a shock from nonuniform upstream states.
4. Couple the resulting shock, reflected companion family, ambient boundary,
   and centerline/terminal conditions in one connected domain. The existing
   caustic restart and bridge are open constructions; a candidate shock march
   that leaves their sampled domain is a typed stop, not closure. Re-solve
   after every candidate-front update.
5. Audit characteristic coverage/order, topology, streamline total pressure,
   entropy transport, Euler mass/momentum/energy, ambient and centerline
   residuals, and shock-front response across distinct cases and increasing
   resolutions.

**2026-12-12 branch probe:** the remesh free-boundary wrapper and planner now
carry an explicit `allow_negative_turn` diagnostic option, default false, and
serialize its value. The seed attachment angle is
`0.19531271647042342 rad`; the remesh start angle is
`0.19531271647040233 rad`, agreeing to `2.2e-14 rad`. For the negative-only
bracket (`theta_start - 0.01` to `theta_start - 0.001 rad`), both attachment
pressure residuals are positive (`0.0355894`, `0.00351504`), so no shock is
fitted. Including the zero-strength endpoint selects the ambient-matched
attachment angle, but the affine centerline law then requests
`0.1708986269 rad` at the first interior source state
`theta=0.1655181245 rad`. The resulting `+0.00538050 rad` local turn gives a
positive tangent y component `+0.580503` and fails the centerline-direction
gate. The mismatch is in the downstream angle law across the spatially varying
source state, not in the seed/remesh attachment angle. The exact nozzle-lip
zone now supplies a 17-point source-owned descending trace that satisfies the
zero-strength-start contract. Pointwise local compression to ambient pressure
crosses to negative downstream angle at `y=0.10496 m`, above the axis; its
marched candidate leaves source support at sample 8. The next source task is a
coupled shock/post-shock characteristic solve with centerline and ambient
conditions, not another prescribed angle or pointwise ambient-pressure law.
This wrapper option does not admit a source or relax any promotion gate.

The axisymmetric interior-point primitive uses the cylindrical terms in NASA
NACA Report 841, equations 23--36, and remains separate from the planar
rotational-MOC lane. A bounded startline marcher now assembles a connected,
open meridional mesh while retaining compatibility residuals and profile
identity. Local equation and topology tests do not establish that an input
profile is physically admitted, nor do they establish axis reflection,
ambient matching, global conservation, a reflected plume family, a shock-front
fit, or a production claim. Source-backed startline comparison and independent
refinement/conservation audits remain a separate WP-5 packet; they do not
replace the active planar R4b handoff above. Keep the axisymmetric and planar
lanes separate, and do not transfer evidence between them without an explicit
shared acceptance argument.

If the reflected net does not yield a connected field, retain the typed stop
and measured evidence before changing the formulation. Keep global closure,
physical shock-cell fitting, and dependent production claims false until every
independent gate passes.

## Fidelity and product boundaries

Keep these solver lanes independently selectable, versioned, and validated:

| Solver lane | Current intended ceiling |
| --- | --- |
| Basic shock-cell solver | Fast, optional quick-look Visualization; the separate explicit-profile Signature adapter may produce non-production engineering studies. No direct ray-transfer or FPA eligibility. |
| Reduced-order shock train | Planner and chain-level exploration; mock/reduced status stays visible. |
| Straight integral plume | Straight-axis Visualization and only explicitly supported Signature studies. |
| Washed/curved integral plume | Curved-flow research and separately qualified Signature studies. |
| Planar/reflected MOC | Higher-fidelity planar/reflected research within its declared geometry. |
| Global mixed-regime closure | Research until WP-5 passes; candidate physical source only after admission. |

Improving one lane never silently promotes another. Keep flow, chemistry,
radiation, atmosphere, ray transfer, camera, and detector response as explicit
contracts with units, validity, uncertainty, and source lineage. Label mocks,
gray/table estimates, and research outputs by their actual evidence level.

### Basic solver product-eligibility decision — current boundary

The direct `shock-cell-basic-v1` provider remains Visual-only. A separate
explicit-profile composition through `evaluate_model_signature` is allowed
for gray-approximate or caller-bound spectral-engineering studies, and always
retains `production_claim_allowed=false`. This matches the established model
Signature adapter and its five-lane readiness/evaluation tests. The provider
does not acquire Signature or ray-transfer capabilities, and the resulting
unresolved radiant intensity is not an FPA input. The basic lane remains
`focal_plane_array=not_supported`.

The prior 2026-11-16 note that rejected even exploratory approximate Signature
composition conflated provider capability with a separately versioned
downstream adapter. The machine-readable fidelity matrix now distinguishes
direct provider capabilities from these non-production Signature
compositions. The basic geometry, its endpoint diagnostic proxy, and its
quick-look claim ceiling remain unchanged. FPA eligibility, external
Signature acceptance, and production promotion remain open gates.

## Long-running goal work loop

Advance one reviewable packet at a time. For each packet, record in the
completion ledger:

1. Candidate branch and `HEAD`, affected product/API, and solver fidelity.
2. The physical or contract question and a concrete deliverable.
3. The acceptance condition chosen before implementation.
4. Focused checks and independent audits run, with exact outcomes.
5. What the evidence establishes, what it does not establish, and the next
   dependency.

Keep the long-running goal active through product-specific acceptance and
release. Do not mark the goal complete because local contracts pass or because
the physical critical path is temporarily waiting on data.
