# Whitepaper Development Plan

## Goal

Turn the current whitepaper into a detailed, source-grounded account of the
system: its interfaces and workflows, the mathematical models behind each
product lane, the numerical and validation evidence, and reproducible figures
generated from the repository. Keep the paper honest about model maturity:
analytic, synthetic, research-only, and externally validated results must be
distinguishable.

Primary files: [`main.tex`](main.tex),
[`system_architecture.md`](system_architecture.md), and the
[`evidence register`](evidence_register.md). Treat implementation, tests,
fixtures, and validation reports as the evidence; do not infer a capability
from a diagram or a planned interface alone.

## Work sequence

Complete one item at a time. Re-check the current source and tests before
writing each section, since implementation and validation evidence can change.

### WP-01 — Evidence and claim map — complete for the current working-tree audit

- [x] Map each subsystem and public interface to its implementation, tests,
  fixtures, validation evidence, and generated artifacts.
- [x] Label each claim by evidence/maturity: analytic or unit-tested,
  synthetic demonstration, research lane, or externally validated.
- [x] Record unresolved evidence and avoid wording that implies validation
  where only a contract, fixture, or internal consistency check exists.
- [x] Document the prescribed mission-time composition seam, its tests, and
  its strict boundary from inferred trajectory/transient physics.

The register is a working-tree audit, not a release-pinned publication
snapshot. Recheck it against the selected commit and test reports during WP-08.
The architecture companion also records a dated structural census of package
and module counts. That census describes source-tree scale only; it does not
claim file-by-file semantic review or test coverage. The generated
`source_index.md` now lists all Python modules and packaged YAML resources,
grouped by subsystem and summarized only from module docstrings. It also links
exact mirrored test paths when present and explicitly marks modules without
such a direct path match; that match is a navigation hint, not a coverage
claim. It also records test modules that statically import each source module,
including symbols explicitly re-exported from package initializers; that is an
import relationship, not proof of exercised behavior. The dependency-free
census/index checks in `tests/test_whitepaper_tex_integrity.py` compare
generated output against
current source paths, require a summary and test-mapping status for every
module, reject known metadata-only or generic boilerplate summaries, and
verify that every emitted path/import link resolves. These checks do not imply
file-by-file semantic review or test coverage.

WP-01 follow-up: the audit found 12 modules without module-level docstrings
and several legacy aerodynamic modules whose first summary line was author,
reference, or generic boilerplate. Those descriptions now state each module's
role; the refreshed index covers all 383 Python modules and one packaged YAML
resource. The integrity guard fails if any module lacks a summary or test-
mapping status, emits a broken matched-test link, or reverts to known
metadata-only boilerplate. A follow-up tightened the `util` package-root
summary to name its helper groups. This makes the index more useful for
navigation, not a substitute for semantic review.

WP-01 navigation follow-up (2026-11-11): `source_index.md` now gives every
module an exact-path test lookup where a mirrored filename exists and lists
test modules that statically import it or an explicitly re-exported symbol.
Static import references are present for 351 of 383 Python modules, including
all 88 MOC model modules and 148 of 150 validation modules; missing references
may still reflect dynamic or grouped use. The integrity test checks both
mapping statuses for every module, verifies emitted test links, and includes a
regression for package re-export resolution. Its focused test passed. The
combined manuscript-integrity, figure-workflow, and sensitivity-workflow gate
passed 12 tests in 138.00 seconds with one expected legacy-name deprecation
warning. These links improve navigation but do not assert test coverage or
semantic review.

**Done when:** every major paper claim has a traceable source/test/evidence
anchor or is explicitly marked as an assumption, limitation, or open item.

### WP-02 — Complete model derivations — complete for the current working-tree audit

- [x] Expand mixture and thermodynamic assumptions: composition basis,
  species/property mixing, state closure, units, and applicable limits.
- [x] Derive the table-backed signature interpolation and domain/validity
  behavior, including exact-only and no-extrapolation cases.
- [x] Derive prescribed schedule scalar/translation interpolation and
  shortest-path quaternion SLERP; distinguish state interpolation from exact
  product re-evaluation and callback-owned physical closures.
- [x] Audit the simplified zone-plume derivation: regime branches, wave-state
  transitions, geometry closure, output boundary, and non-claim.
- [x] Derive straight and curved integral plume balances, state
  reconstruction, caloric mixing assumptions, and termination boundaries.
- [x] Audit gas, mixture, nozzle, expansion, and shock equations for symbols,
  units, implementation boundaries, and principal tests.
- [x] Audit simple zone geometry, first-cell and reduced shock-train formulas,
  including the exact reference-diameter and attenuation definitions.
- [x] Audit MOC conservation, characteristic, interface, entropy, and
  free-boundary equations; distinguish local checks from global closure.
- [x] Audit straight/curved integral and radiometry/measurement equations,
  including units, source assumptions, and claim ceilings.
- [x] Finish the equation-to-symbol/units/code/test crosswalk and compile the
  integrated paper after the audit.

**Done when:** a reader can follow inputs to outputs without silently filling
in constitutive assumptions, unit conventions, or interpolation rules.

Progress: frozen-mixture, table-backed signature, simple zone-plume, straight
integral, and curved integral derivations are now cross-referenced to source
and principal tests. The integral review corrected the distinction between
source-stream caloric mixing and the conserved exhaust-origin tracer, and
narrowed an energy-invariant claim to the conditions under which it holds.
The source audit corrected the shock-train reference diameter and candidate-
cell indexing, and clarified that the straight continuation holds momentum
fixed while adding ambient mass/enthalpy. A simple-plume cross-check corrected
the overexpanded precursor description: the second weak attached shock reuses
the first pressure-equalizing shock's flow-deflection angle, while recomputing
its shock angle for the new upstream state; a regression now asserts the reused
turn. A forced terminal-fan search exhaustion regression now confirms the
legacy behavior: the missed pressure target is logged, but the last fan state
is still returned; the mathematical and numerical sections state this
non-fail-closed acceptance boundary. The focused regression passes. The
expanded-fan, nominal underexpanded, and overexpanded precursor batch passes
9 tests with two expected legacy deprecation warnings. The
equation-to-code/test crosswalk now covers every governing-model
family. The interface inventory also maps the legacy lifecycle/naming
adapters, solver-zone-to-visual geometry adapter, and packaged logging
configuration to their tests and non-physics claim limits. The focused API,
compatibility, zone-adapter, and logging suites passed 22 tests with one
expected deprecation warning. A follow-up curved-plume audit added the
optional buoyancy force/work derivation, the reduced-gravity vertical limit,
the isothermal non-entraining consequence, and the assumption that the
ambient hydrostatic field is supplied rather than validated. Its five
focused tests pass. The manuscript compiles. Seventy-nine gas/nozzle/shock tests pass;
191 targeted MOC tests passed before the broad batch's remaining long-running
solver case was interrupted at 217 seconds (no assertion failure was
reported). That report-level regression subsequently passed in isolation in
359.70 seconds, as recorded in WP-04. WP-02 is closed as a documentation and
traceability milestone.
WP-07 now adds bounded numerical sensitivity and same-case open-lattice
refinement evidence; environment-lock and release-snapshot checks remain in
WP-08.

For the r7 review build, the simple-plume derivation was cross-read again
against the current legacy state/geometry builder, typed shock-cell adapter,
and expansion-fan implementation. The pressure-ratio branches, equal-pressure
terminal fan search, repeated compression turns, fitted three-point slipline,
overexpanded precursor turn reuse, and the documented typed/legacy tolerance
boundary agree with the source. The focused plume, precursor, regime, fixture,
and expansion-fan tests pass 19 cases; the nine emitted deprecation warnings
are from intentionally exercised legacy entry points. This confirms the
documented software behavior for those cases only, not physical plume
accuracy.

A follow-up shock-train sensitivity audit added the implemented finite-
difference Jacobian and first-order covariance map, while making explicit
that cell-count and termination-branch changes can defeat a smooth local
interpretation. The recovered seed has no calibrated covariance artifact;
covariance output is diagnostic software evidence, not a physical uncertainty
bound.

A later MOC entropy-law audit made the ideal-gas entropy variables, central
entropy defect, state-space convexity, roundoff-aware live wave-speed bound,
and fail-closed recheck explicit. It also found that the local state-profile
Jacobian uses a narrower central-defect threshold and omits the live helper's
operation-scale tolerance/recheck; the paper now labels that linearization as
a frozen-wave surrogate, not the exact live-flux Jacobian. Its two focused
tests cover the frozen-wave finite-difference identity and a prescribed
4-by-4 solve, not the full typed request/replay path. The planar finite-volume
residual units are now stated per unit out-of-plane span. The entropy and
state-offset floors are identified as SI-convention software safeguards, not
unit-invariant physical error bounds.

### WP-03 — Derive the radiometry and sensor/FPA chain — complete for implemented operators

- [x] Document gray-gas assumptions and the path from source state through
  emission, attenuation, ray/area integration, and directional signature.
- [x] Document any spectral, atmosphere, optics, aperture/FOV, pixel, exposure,
  detector-response, noise, and digitization operators actually implemented.
- [x] State which quantities are modeled, caller-supplied, synthetic, or not
  yet supported; distinguish radiance from detector measurements.

**Done when:** every stage has equations, units, interface inputs/outputs,
and a clear validity boundary; unsupported stages are not presented as
implemented physics.

Progress: added the measurement-space derivation after auditing the gray
transfer, LOS/FOV, bandpass, FPA, and ADC operators against implementation and
tests. The paper now distinguishes spectral radiance from area-integrated
radiant intensity, records the finite-grid trapezoid and explicit ray/pixel
weights, and labels expected-electron/ADC outputs as deterministic synthetic
operator evidence rather than measured imagery or external validation.
Twenty-six focused sensor, measurement, FPA, and gallery tests pass; the
existing gallery helper-import tests required a test-runner namespace shim in
this environment. The paper compiles and the roadmap/register pass `rumdl`.
Follow-up equation-to-source review of homogeneous and sectioned gray transfer,
Planck/LTE Voigt profiles, projected-area integration, LOS/FOV and bandpass
weighting, atmospheric/background composition, FPA photon conversion, noise
expectations, and ADC rounding found no implementation/documentation mismatch
in the audited paths. The ten focused radiation, signature, sensor, and FPA
test modules pass 70 tests in the current tree. This is operator-consistency
evidence, not physical or detector validation.

For the r7 review build, Sections 4.16--4.17 were cross-read against the
homogeneous transfer composer, gray-ray provider, and far-field integrator.
The near-to-far recurrence, observer-side attenuation integral, projected-
area sum, and deliberate exclusion of background radiance from intrinsic
intensity agree with the implementation. The focused gray, ray-provider,
far-field, and model-signature modules pass 31 tests. No correction was
needed; this confirms operator consistency and does not validate caller-bound
optical properties, ray-grid accuracy, or physical radiometry.

The same r7 source check extended through Sections 4.19--4.20: the LTE
population/stimulated-emission factors, normalized Voigt profile, atmospheric
source/background ordering, solid-angle FOV reductions, wavelength-to-electron
quadrature, Poisson-plus-read variance, and nearest-even ADC clipping agree
with their operators. The ten focused radiation, signature, sensor, and FPA
test modules pass 70 tests in the current tree. This establishes only
software/operator consistency, not gas spectroscopy or detector validation.
The r8 manuscript makes the finite-grid line-profile limit explicit: the
Voigt shape is normalized over the full wavelength axis, while the implementation
samples the caller's finite wavelength nodes without window renormalization or
a captured-area/discretization error estimate. Narrow windows can omit wings
and coarse grids can underresolve line cores; subsequent band/FPA calculations
inherit that sampling choice.

### WP-04 — Make numerical methods and acceptance explicit — complete for the current working-tree audit

- [x] Give the algorithm and stopping/validity criteria for each lane, from
  initialization through iteration or integration to reported result.
- [x] Spell out solver residuals, scaling/normalization, boundary conditions,
  remeshing/refinement behavior, and failure/invalid-result handling where
  applicable, especially for the MOC research lane.
- [x] Describe quadrature and discretization choices, including the current
  gray-signature ray/grid sampling and known error limitations.

**Done when:** numerical procedures and acceptance gates match the current
implementation and tests, and research-only closures are labeled as such.

Progress: expanded the numerical workflow with the implemented bisection
criteria for area--Mach and mixture enthalpy, bounded first-cell and reduced
shock-train semantics, fixed-step straight continuation, adaptive curved
integration/event behavior, the signature bridge's default 17-by-17 midpoint
projected-area grid with 10% margin, direct-provider ray inputs, table lookup
domain rules, and trapezoidal spectral/detector integration. The MOC text now
separates attachment shooting from full-perimeter acceptance and describes
the exact-trace consumer, the bounded local state-profile Jacobian, complete-
vector research proposals versus physical field re-solves, and the narrower
cross-case/resolution harness. It now also distinguishes characteristic
root and intersection criteria, open-fan pressure acceptance, first-cell
shape shooting, fixed-front Euler residual scaling and boundary gates, and
explicit source-patch remeshing from adaptive grid refinement. The simple
mixed-regime chain is now documented as exact-frame/interface admission,
contiguous incoming-characteristic checks, and per-sample ambient flux
closure; its default equation gate, relative residual scales, no-
extrapolation rules, and lack of a separate ambient-pressure-equality or
global free-boundary gate are explicit. The simple plume audit now records both
under/overexpanded state construction and the actual failure-status limits,
including a legacy terminal-fan exhaustion that is logged but not returned
as typed failure, plus the configured-tolerance forwarding mismatch at the
typed/legacy adapter boundary. It also states which tolerances do not
establish error or convergence bounds. The coupled MOC math now distinguishes
the 17-channel solver-owned state update, optional 21-channel fresh-field
reconciliation, caller-framed outer iteration, and 35-channel simultaneous
response proposal from the subsequent physical field re-solve. The module
named the global fixed-point consumer is also described as an
evidence-composition/replay gate, with its explicit false global-closure and
promotion flags preserved even on a converged research status.
The downstream/global boundary-feedback path is now documented as one
outer update plus two downstream iterations by default; strict descent and
terminal downstream/global/downstream rechecks are opt-in and remain research
evidence rather than canonical closure. Focused regression batches pass (75
cross-lane tests, 16 MOC state-Jacobian/simultaneous-update tests, 12
simple-plume/first-cell tests, and 42 focused MOC tests covering primitives,
fans, free-boundary, remesh, coupled-solver, Euler-reconciliation, and
mixed-regime chains); the dedicated simultaneous-update unit suite passes
14 tests, and the proposal-to-physical-resolve integration check passes its
two selected regressions.
The downstream feedback derivation now gives the cell-center pressure
overlay, its $10^3$ Pa profile-update stop, and the separate four-channel
normalized overlap gate; the signed-normal geometry alternative is explicitly
bounded by caller time, local plume height, and a fresh-response descent
requirement. Its regression confirms pressure-profile stationarity can pass
while the complete overlap response remains failed; three focused downstream
feedback regressions passed for that distinction, signed geometry response,
and transonic seam admission.
The two-sided conservative residual corrector is now derived as a $4N$ signed
mass/normal-momentum/tangential-momentum/energy vector, with dimensional
tolerance scaling, a separate RMS descent metric and componentwise closure
gate, the bounded backtracking and directional least-squares rules, optional
anchored shape controls, and the exact-field-re-solve acceptance sequence.
The independent replay audit's stricter per-record descent requirement and
the solver's research-only promotion ceiling are explicit. Five focused
integration tests covering directional correction, audit dependence, shape
correction, stationary front limits, and final-budget closure pass. A new
test-derived one-step residual-history artifact now carries the signed channels,
scaled RMS, exact-field front displacement, and solver/audit gates; it is
explicitly not a convergence result. Its full generator and clean-snapshot
replay remain to be verified in WP-05.
The variable-entropy MOC continuation is now documented from its affine
$\nabla\log p_0$ reconstruction and entropy-source compatibility equations
through the bounded alternating $C^-/C^+$ segment solves, explicit terminal
seam, topology checks, and separate coarse-cell Euler gate. The paper
distinguishes barycentric projection refinement from shared-edge/interior
characteristic remeshing and its consumption by local reflected/free-boundary
closure. Seven focused continuation, audit, remesh, refinement, and
closure tests pass. Source audit surfaced two limitations now called out in
the paper/register: the coarse Euler scalar combines unlike flux units, and
the first axis-anchor diagnostic mixes log-pressure and raw state differences;
neither is presented as a homogeneous physical error norm. The new
entropy-continuation projection-residual figure is integrated in WP-05/06: it
shows the test ladder's scalar residual decreasing from 0.01812 to 0.005768,
with the implementation threshold passed at subdivision sides 12 and 16.
Because these levels project one fixed source band, this remains projection
evidence rather than solved-net convergence.
The caustic lane now distinguishes the bounded opposite-edge intersection
event from a continuum fold criterion, derives its one-sided invariant-
preserving state reconstruction, and gives the scalar attached-shock
invariant residual with bounded scan/bisection acceptance. It also separates
explicit branch selection and no-fallback field bridging, coupled
shock/downstream remeshing, and the simpler constant-invariant trace that
remains non-promotable. Twenty-four focused bridge, remesh, terminal, and
upstream-remesh tests pass, as do both source-strip tests. The integrated
`test_validation_report_retains_solver_generated_shock_and_chain_gates`
regression, previously interrupted after 231 seconds, was rerun by itself and
passed in 359.70 seconds. This verifies report-level gate retention for the
exercised synthetic cases, not physical closure. The caustic crossing/branch/
shock and swept-mesh/frame figures are integrated as bounded test-derived
results; their separate reference inputs, imposed boundary, and topology claim
limits are explicit.
The curved-integral numerical pass now states the conserved-state
initialization, RK45 controls, requested-grid versus adaptive-step distinction,
and the exact max-of-three normalized equilibrium event. It records that the
scalar absolute tolerance spans a nine-component mixed-unit state, that event
crossings can be missed with a non-finite default maximum step, and that
right-hand-side exceptions propagate rather than becoming the typed numerical
failure reason. All 27 tests across the curved-plume solver, ambient,
buoyancy, entrainment, and geometry suites pass, including the event-location
case. The same-problem tolerance/step sensitivity figure and its numerical
reference are now documented in WP-07. The manuscript cites the official
SciPy v1.15.3 RK45 and solve_ivp references, matching the versions recorded
in the current figure/sensitivity manifests and runtime. The package metadata
still leaves SciPy unbounded for general installs; WP-08 therefore adds a
separate, hash-verified paper runtime without changing the package policy.
The ray/support numerical path now derives the exact straight-cylinder chord
construction and the piecewise segment-maximum capsule approximation, records
ray-window and tangency behavior, and distinguishes the straight and
opt-in experimental curved gray providers. The audit also finds that the
single metre-named intersection tolerance is reused in dimensionless and
mixed-dimension guards; it is not a unit-consistent geometry error bound.
Fourteen geometry and gray-provider tests pass. The new canonical geometry-only
figure contrasts exact straight-cylinder support with the varying-radius
segment-maximum capsule union and records finite ray windows, clipped
intervals, hit/miss masks, tolerance, and source geometry. It does not turn the
quarter-arc fixture's limited refinement comparison into monotone convergence
or an observed-order estimate.
The planar geometry audit now records the direct $2\times2$ forward-ray
solve and conditioning cutoff, smallest-forward parabola root policy, polygon
area/self-intersection checks, and the rotation-minimizing swept-tube frame
and topology. It makes clear that intersection residuals are diagnostic,
polygon tolerances mix length and area scales, and display-mesh tests do not
certify a self-intersection-free continuous surface. Twelve focused
intersection, polygon, and curved-mesh tests pass. The new planar-geometry
figure now shows returned ray/parabola solutions and polygon validity statuses
from regression-backed cases. A separate test-derived swept-mesh/frame figure
now covers the sampled curved-plume geometry without claiming continuous
surface topology.
The LaTeX source compiles
and the roadmap/register pass `rumdl`. WP-04 is complete as a documentation
and source-level acceptance audit of the major
model lanes. A fresh 99-test non-MOC batch passed across thermodynamic/nozzle
inversions, simple plume and shock-cell construction, straight/curved integral
plumes, geometry, gray transfer, and measurement/FPA operators; path-specific
MOC test evidence is recorded above. The previously interrupted broad caustic
refinement-report regression now passes in isolation (one test, 359.70 s).
This WP-04 completion does not imply an observed convergence order,
global MOC closure, or external validation. WP-07 adds bounded sensitivity
and same-case open-lattice geometry evidence without implying physical
convergence; external-validation and release-snapshot status must be
reconciled in WP-08. The current one-step residual-history figure is limited to
solver-path evidence. The caustic/shock-branch and swept-mesh/frame figures
now cover two bounded research paths; neither upgrades the physical-closure
claim. The planar-geometry figure covers
ray intersections, ray/parabola roots, and polygon statuses with a geometry-
only claim ceiling.

### WP-05 — Establish a reproducible figure/artifact workflow — complete for the current generated set

- [x] Choose deterministic fixture/case inputs for the current supported
  figure set; identify diagnostic-only report-backed lanes explicitly.
- [x] For every generated figure, retain its generating command, input/configuration,
  backing CSV/JSON, view specification, units, validity masks, model maturity,
  and source/version identity where available.
- [x] Record the optional plotting dependency and keep generated outputs
  separate from source fixtures and validation reports.
- [x] Pin a whitepaper-only, hash-verified reference environment without
  narrowing the package's supported Python range; record its lock hash,
  platform, and artifact-runtime dependency versions in both manifests.
- [x] Verify the full generation command from a clean checkout.

**Done when:** each paper figure can be regenerated and independently traced
to the data and model claim it illustrates.

Progress: the working-tree inventory found four reusable renderer families:
product galleries (`workflow_gallery.py`), five-lane standardized model
galleries (`workflow_model_gallery.py`), table/signature plots and timelines
(`workflow_signature.py`), and downstream FPA galleries
(`workflow_fpa.py`). Their tests exercise deterministic output directories;
the model gallery records a bundle digest and view-spec digest, while product
and FPA manifests retain provider/source identity, view specifications,
artifact paths, and claim guardrails. Several workflows also export CSV/JSON
tables. Repository-owned fixtures exist for a representative underexpanded
case, a first-MVP regression, an isentropic reference, and a washed visual
product; top-level `fixtures/providers/` and `fixtures/products/` also contain
visual and signature inputs. Many gallery tests instead construct synthetic
inputs inline. At inventory time, no dedicated whitepaper figure command or
checked-in canonical figure set was found in the inspected paths. The declared
`exhaust-plume-visualize` entry point covers the
straight visual-product workflow, not these paper galleries as a whole. The
renderers therefore provide useful provenance primitives. The whitepaper now
has a unified generator at `scripts/generate_whitepaper_figures.py`, with
versioned cases in `fixtures/whitepaper/figure_cases_v1.json` plus the
partial-domain table request
`fixtures/whitepaper/table_signature_request_v1.json`, and a default output
location of `docs/whitepaper/generated/`. It covers nineteen figure IDs:
system/interface flow, simple zones, straight and curved integral examples,
explicit gray ray transfer, ray-support geometry, planar intersection/
parabola/polygon diagnostics, gray model signature, table signature, synthetic
FPA operators, MOC component diagnostics, a reconstructed one-step MOC residual
history, a variable-entropy continuation projection-residual ladder, an open
MOC characteristic mesh, curved-integral top-hat cross-stream profiles,
shock-train diagnostics, gas/mixture/nozzle closure, a test-derived
caustic/selected-shock/open-remesh trace, and a curved-plume swept-mesh/frame
visualization.
Each entry records
its view specification, units, validity language, evidence class, claim
ceiling, input/source hashes, artifact hashes, command, Git revision/dirty
state, and Python/package versions. The CLI uses the existing optional
`.[plot]` dependency.

The generator and workflow-test environment is separately pinned by
`docs/whitepaper/requirements.in` and the SHA-256-locked
`docs/whitepaper/requirements.lock`; reproduction instructions are in
`docs/whitepaper/REPRODUCING.md`. The lock is for CPython 3.12.3 on Apple
Silicon macOS and does not narrow the package's Python 3.10--3.13 CI matrix.
Manifest schema v2 records the runtime platform, direct artifact dependency
versions (including PyYAML), and lock hash; the lock is also a hashed source
identity.

The lock was resolved with uv 0.13.1, installed with hash verification into a
fresh temporary CPython 3.12.3 environment, and exercised there: both workflow
modules pass all five tests with one expected legacy-name deprecation warning.
The complete 60-figure and 13-sensitivity-payload bundles were regenerated in
that environment. All manifest source/input and output hashes verify; the
current schema-v2 manifests contain 80 figure source records and 16 sensitivity
source records. This establishes replay for the declared Apple Silicon
reference environment, not bit-identical rendering across operating systems.

The manuscript-integrity suite now also checks every source/input and artifact
hash in the checked-in figure and sensitivity manifests. This complements the
generator tests' temporary-output checks: CI will detect a stale checked-in
bundle even if a fresh generation still succeeds. The focused suite passes all
seven tests, and the current manifests' 279 recorded paths match their hashes.

`tests/src/products/test_whitepaper_figure_workflow.py` runs all nineteen paths
and verifies every declared source and artifact hash. Both tests in the figure
workflow module pass.
Two independent output-directory runs also produced identical hashes for all
60 PNG/CSV/JSON payloads; run-specific manifests retain their command and
output location. Visual QA corrected the 3-D ray display, unclipped titles,
mixed-dimension integral axes, and wavelength display units.
The latest visual pass also corrected simple-plume symmetry-axis framing,
snapped only roundoff-sized axis residuals to zero in the plot/CSV (with the
tolerance recorded), and separated unique zone sequence numbers from the
solver's repeated plume/group indices. The gray-transfer source note no longer
overlaps its axes, and the curved-integral temperature label is unambiguous.
The historical simple-plume fixture is now pinned to source commit
`d1380f6ef352ab64b6b14b2db629e6392d035290` (package `0.1.0.a0`), which exactly
reproduces its zone count, type sequence, and three terminal state values. A
later tag with the same package version and the current branch differ in the
terminal state. The fixture remains unchanged numerically; its README, JSON,
generator manifest, and paper carry the source provenance and current-run
deltas.
The new `ray-support-geometry` case and renderer add a source-bound exact
finite-cylinder versus conservative capsule-union comparison. Its CSV/JSON
retain each finite ray window, tolerance, hit/miss state, interval endpoints,
and geometry policy; the caption explicitly prevents the tolerance from being
read as an error bound or the figure as a flow/radiometric result.
The new `planar-geometry-diagnostics` case uses regression-aligned ray/ray,
ray/parabola, and polygon inputs. It retains accepted/rejected statuses,
selected roots, and polygon signed areas in
`generated/planar_geometry_diagnostics.csv` and `.json`; it does not promote
the kernels to a physical model or treat the residual/tolerance checks as
error bounds. The focused geometry-plus-figure test run passes 10 tests.
The new `moc-entropy-continuation-projection-residual` case reruns the named
variable-entropy integration-test builder and independent refinement-ladder
audit at subdivision sides 1, 4, 12, and 16. Its PNG/CSV/JSON retain the source
band, projected cell counts, per-level residuals, threshold statuses, and
blocked physical/promotion gates. The plot explicitly separates this
barycentric projection from solver-owned characteristic remeshing and marks
the mixed-unit residual as an implementation metric, not an error norm.
The exact refinement-ladder regression passes, as do both tests in the complete
figure-workflow module after adding this figure.
The new `moc-caustic-shock-remesh` case reruns
`test_solver_owned_simple_wave_reaches_open_typed_terminal`. It plots the
bounded crossing of opposite source-cell edges 1 and 3, their independently
reconstructed C$^-$ states, the explicitly selected weak attached-shock
branch, its typed subsonic terminal, and the 119-cell post-shock zone. The
selected edge state is $M=2.95250$, $\theta=0.06252$ rad, and
$p=58.478$ kPa; the other edge state is $M=3.03022$, $\theta=0.10117$ rad,
and $p=52.038$ kPa. The fitted shock has 16 points and maximum angular
residual $1.1695\times10^{-3}$ rad; the terminal downstream Mach is 0.46733.
The exact geometry/state CSV, shock/remesh CSV, result JSON, fixture, and
source identities are in the generated bundle/manifest. The figure preserves
the research ceiling: the simple-wave upstream trace is imposed as a
one-dimensional constant-invariant boundary, its ten-state incoming handoff
is a separate test-constructed reference field, the discrete crossing is not
a continuum-fold proof, physical-cell closure is false, and chain promotion
is blocked. The complete figure/sensitivity workflow modules pass four tests.
The `curved-swept-mesh-frame` figure replays
`test_generate_curved_plume_mesh_uses_station_centerline_radius_and_tangent`
from `tests/src/models/plume/test_curved_plume_geometry.py`. Its 31 synthetic
solver stations and 12 vertices per ring produce 372 ring vertices and 720
triangles. The generated CSVs retain every station frame, vertex, and face;
the maximum sampled radius error is $5.55\times10^{-17}$ m, maximum ring
offset/tangent dot product is $2.19\times10^{-16}$ m, and maximum pairwise
frame orthogonality residual is $6.39\times10^{-18}$. The planar quarter-circle
and rigid-rotation regressions separately cover frame continuity and rotation
invariance. Four curved-geometry tests and the figure workflow pass. These are
sampled geometry checks only; continuous-surface topology is not verified.
All whitepaper CSV writers now specify LF line endings, including the composed
FPA and signature galleries; workflow tests reject CR bytes. This prevents
checkout line-ending normalization from making generated payloads look dirty.

The figure and sensitivity workflow suites passed (4 tests) in an isolated
clean Git snapshot of the latest tracked diff plus all non-ignored untracked
files, with automatic line-ending conversion disabled. Both full generators
then ran in separate clean worktrees of that same snapshot so each manifest
captured a clean source state before its own output generation. Snapshot
`836f3c1a1bf8a31f090a0c00c2f23e44d72e3112` is temporary verification evidence,
not a project release pin. All 60 figure and 13 sensitivity payload hashes
matched the working-tree bundle; that pre-lock snapshot had 79 figure
input/implementation source identities and 15 sensitivity
input/implementation identities. After generation, only the respective
manifest changed in each worktree; CSV payloads stayed LF. The isolated
verification snapshot is not a durable project release revision. Generation
emits a pre-existing
deprecation warning for legacy `calculatePlumeZones` naming; the run completed
successfully. The
Mermaid architecture
companion also has a generated four-column interface/dataflow figure and JSON
backing graph. The MOC report stores summary values but not mesh coordinates;
the new figure deterministically recomputes an open fan/reflected mesh and
pressure-matched free boundary from its recorded case/configuration and
implementation sources. Shock geometry remains intentionally absent because
shock closure is not assembled. The curved-integral profile figure now
reconstructs uniform cross-stream states from the model's circular top-hat
closure and checks balance identities over the complete synthetic integration
sequence. It is not a radial flow solution; its exhaust-origin tracer is not
chemical speciation.

WP-06 progress: architecture, simplified plume, gray IR, ray-support and planar
geometry diagnostics, the variable-entropy projection-residual ladder,
table-backed lookup
(including a deliberately out-of-domain partial-result row), and synthetic
FPA views are integrated in `main.tex`. The MOC centerline/refinement
diagnostic is now paired with a Mach-colored open characteristic mesh,
computed free boundary, local residual/acceptance context, and an explicit
shock-closure omission. These are component-level research diagnostics, not
an accepted physical field. The new integral figure adds speed, temperature,
density, and exhaust-origin tracer profiles across the modeled section at
three stations, with independent balance residuals; all radial uniformity is
closure-imposed. The built-in LaTeX compiler succeeds with the new math and
figure; rendered-PDF placement is now visually checked in the WP-08 review
copy, with the user's review still pending.

The gas/mixture/nozzle figure is now integrated too: its left panel derives
composition, caloric, density, and enthalpy-inverse identities for the
70/30 mass-fraction nitrogen/oxygen unit-test case; its right panel separates
both area--Mach branches and marks tested geometry points for three
constant-gamma values. The generated CSV/JSON retain the numerical curve,
branch, area residuals, and exit-versus-throat mass-flow closure. The caption
makes clear that the CHEM-0 frozen mixture is not wired into the
calorically-perfect nozzle API. This is local regression evidence, not
chemistry coupling or external validation.

### WP-06 — Build the paper figure set — complete for the audited evidence scope

- [x] System/workflow diagram: modules, data flow, and principal interfaces.
- [x] Simplified plume: geometry/zones, shock-cell structure, and labeled
  input/state assumptions.
- [x] MOC research result: characteristic mesh and computed open free
  boundary, plus local residual/acceptance context; shock geometry is
  explicitly omitted because shock closure is not assembled; show research
  status visibly.
- [x] Variable-entropy continuation: show the bounded source band and
  test-derived barycentric projection-residual ladder with its per-level
  gates; distinguish projection from a newly solved characteristic net.
- [x] Integral plume: centerline and cross-stream state/exhaust-origin-tracer
  profiles with conservation/closure diagnostics; profiles are explicitly
  identified as top-hat reconstructions, not radial resolution or chemical
  speciation.
- [x] Gray IR: representative ray/chord geometry, source and transmitted
  spectra, and directional signature; identify gray approximation and sampling.
- [x] Geometry/ray support: distinguish exact finite-cylinder intersections
  from the conservative varying-radius capsule union; visualize finite ray
  windows, clipped intervals, hit/miss masks, and tolerance policy.
- [x] Planar geometry kernels: illustrate accepted/rejected forward-ray and
  ray/parabola intersections plus polygon validity statuses; keep tolerance and
  residual limits explicit.
- [x] Table-backed signature: interpolated surface plus valid-domain/mask view,
  clearly distinguished from a physics-generated signature.
- [x] Sensor/FPA: only if supported by a reproducible case; label synthetic or
  operator-only outputs and show the relevant validity/saturation layers.
- [x] Gas/mixture/nozzle closure figure: identify a fixture-backed property or
  area--Mach/nozzle case, derive its assumptions and branch, and show only
  outputs reproduced by the governing tests.
- [x] Caustic/shock branch figure: the retained test path includes both
  crossing-edge states, explicit weak-branch identity, shock/remesh outputs,
  and open physical-closure/promotion gates. The simple-wave boundary and
  reference handoff remain test inputs, not observed physical flow.
- [x] Swept-mesh/frame figure: show actual solver centerline/radius/frame
  output, triangle connectivity, and direct sampled checks; state that these do
  not prove continuous-surface manifoldness or self-intersection freedom.

**Done when:** each major lane is represented by at least one explanatory
figure, with axes, units, captions, maturity, and evidence links; unsupported
lanes are explicitly omitted or marked as future work.

### WP-07 — Add convergence, sensitivity, and uncertainty evidence — complete for the declared numerical scope

- [x] Run resolution/refinement studies for applicable characteristic, ODE,
  ray, spectral, and other discretized calculations.
  - [x] Curved integral ODE: same requested 81-station grid, five internal
    maximum-step settings, and a tighter numerical reference.
  - [x] Curved gray signature: five projected-area midpoint grids, with
    direction/wavelength validity masks retained and compared.
  - [x] MOC open fan/reflected-boundary component: replay the same recorded
    CJ--UEJ case and adapter assumptions at characteristic counts 16, 32, and
    64; report only open-lattice geometric differences and solver statuses.
    This is not physical-field or first-cell convergence.
  - [x] Spectral/detector quadrature: refine nested wavelength grids while
    holding gray inputs, rays, detector response, and FPA operator fixed;
    compare against split-interval adaptive quadrature.
- [x] Report observed differences/order only where the assumptions for that
  estimate hold; include residual and conservation diagnostics.
  - [x] Report dimensional curved-ODE trajectory differences and exact
    constant-source endpoint balance residuals; no order is inferred.
  - [x] Report gray ray-grid differences against the finest tested grid and
    preserve mask changes; no convergence claim is inferred.
  - [x] Report FPA expected-electron differences and observed composite-
    trapezoid order where the piecewise-smooth integrand and knot-aligned
    nested grids support the estimate; expose the saturated ADC result.
  - [x] Report MOC open-lattice geometric differences without inferring
    full-field error or observed order; retain its local residuals and
    physical-closure gates.
  - [x] Variable-entropy continuation: replay the test's barycentric
    projection ladder at sides 1/4/12/16 and retain the residual gate per
    level. This is a projected-cell diagnostic with a mixed-unit scalar, not a
    solved-net convergence result or observed-order estimate.
- [x] Add parameter sensitivity or uncertainty evidence for conclusions that
  depend materially on closure, gray emissivity/absorption, mixture inputs, or
  sampling resolution.
  - [x] Curved integral: OAT constant-entrainment multipliers of 0.5/1/2 and
    independent ±10% changes to source/ambient temperature, $c_p$, and $R$;
    fixed output stations and solver settings, with endpoint and stationwise
    responses. Declared design-screening ranges only, not uncertainty bounds.
  - [x] Perturb explicit gray emissivity and absorption through the actual ray
    provider and check its homogeneous-segment transfer identity.
  - [x] Perturb constant integral entrainment and each source/ambient
    thermodynamic input over declared design-screening brackets; do not label
    this OAT sweep as probabilistic uncertainty.

Progress: added `scripts/generate_whitepaper_sensitivity.py` with versioned
inputs in `fixtures/whitepaper/sensitivity_cases_v1.json`. It generates five
figures and eight backing tables under
`docs/whitepaper/generated/sensitivity/`, with source/input/output hashes,
runtime versions, git state, validity, and claim ceilings in
`sensitivity_manifest.json`. The curved ODE sweep compares
the same 81 requested stations for max steps 0.2, 0.1, 0.05, 0.025, and
0.0125 m against a 0.003125 m tighter numerical reference; dimensional
endpoint balances are checked against the exact integrated constant-ambient
sources. The gray parameter grid varies emissivity and absorption through the
real ray provider and checks $T=e^{-\tau}$ and
$L_{\mathrm{source}}=S(1-e^{-\tau})$. The ray-grid study uses 5, 9, 17, 33,
and 65 midpoint samples per transverse dimension, retaining mask comparisons.
The spectral study holds the four rays and the three-knot detector response
fixed, refines 3--129 wavelength nodes, and compares FPA expected electrons to
adaptive quadrature split at the optical/detector knots. The nested-grid
observed order is approximately 2.00003--2.01927 for this piecewise-smooth
fixture; all fixture ADC pixels saturate at 4095 counts. The five-study
sensitivity workflow test and the MOC same-case replay test pass. The added
curved-integral OAT study checks the analytic
mass/tracer consequence of entrainment changes and records endpoint plus
81-station response for six observables across entrainment and six
thermodynamic inputs; its ranges are explicitly design-screening choices, not
physical uncertainty bounds. These are synthetic numerical/operator studies,
not external-validation evidence or general error bounds. The MOC component
test now reruns the same near-sonic-adapter case at 16/32/64 characteristic
counts and matches the reported centerline endpoint, open-boundary extent,
and maximum radius; this checks the open-lattice geometry sequence, not
physical shock-cell convergence. The complete sensitivity test module and
generator now also pass in the current isolated clean snapshot; the 13 payload
hashes and all 15 input/implementation identities match the current bundle.
This is reproducibility evidence, not a release pin or physical validation.

**Done when:** numerical accuracy claims are supported by generated data and
commands, and known unestimated errors are stated next to the affected result.

### WP-08 — Integrate, cite, and release-check the paper

- [x] Integrate figures and derivations into `main.tex`; keep the architecture
  companion consistent with actual module boundaries and interfaces for the
  current working-tree audit.
- [x] Add scientific references for governing relations and model limitations;
  distinguish literature support from repository evidence in the crosswalk.
- [x] Reconcile abstract, conclusions, subsystem tables, and maturity language
  with the current working-tree validation status.
- [x] Compile the existing LaTeX project and statically check equation
  references, bibliography keys, labels, links, and included image paths. The
  built-in compiler succeeds; all 58 labels and 31 reference commands (24
  unique targets) resolve, all cited keys exist, and all 28 included images
  are present.
- [x] Add a lightweight pytest guard at
  `tests/test_whitepaper_tex_integrity.py` for architecture-census freshness,
  generated source-index freshness,
  repository source/test/fixture path resolution (including declared globs),
  duplicate labels/BibTeX keys, unresolved references/citations, crosswalk
  coverage, included figure paths, generated figure-family coverage,
  sensitivity-image inclusion, and source/input/artifact hashes in the
  checked-in manifests. Its seven focused tests pass; it complements
  rather than replaces a LaTeX build or rendered-page inspection.
- [x] Document an isolated external `latexmk` manuscript-build recipe and
  rendered-page QA gate in `REPRODUCING.md`. The Python artifact lock does
  not pin TeX; the guide explicitly avoids claiming byte-identical PDFs and
  requires a reviewed source revision and PDF checksum for publication.
- [x] Visually inspect all 28 image assets included by `main.tex` for
  legibility, clipping, and claim-status visibility. Corrected the MOC
  component figure's bottom status box, which overlapped its x-axis label;
  regenerated the full 60-payload bundle and passed the figure-workflow test.
- [x] Build and visually inspect a review PDF from the current working tree.
  The current 79-page copy was checked in four page-range contact sheets and
  at full resolution around the revised entropy derivation, MOC Jacobian,
  subsystem tables, and bibliography. This caught and fixed table overprinting,
  long-equation overflow, and a new overfull tolerance line. The built-in
  compiler succeeds; the latest external build has no overfull-box,
  unresolved-reference, or unresolved-citation warnings.
  At that audit point, the review copy was
  `output/pdf/whitepaper-review-2026-10-21-r4.pdf`; the updated r5 copy,
  including the characteristic-theory citation, is recorded below.
- [x] User reviewed the R16 PDF and accepted its content and layout on
  2026-10-21. This is not a release approval or source pin.
- [x] Repeat the figure/sensitivity test modules and full artifact generation
  in independent clean worktrees of an isolated snapshot after the latest
  pytest import-path correction; audit every generated artifact hash and
  figure source identity.
- [x] Triage the legacy simple-plume terminal-state mismatch against the
  historical fixture's provenance; explain, reproduce, or update the fixture
  only with source-backed evidence.
- [x] Pin and verify a whitepaper-only reference environment; keep it separate
  from the package's cross-version CI/install contract and capture its lock
  hash and platform in generated manifests.
- [ ] Pin a durable publication revision in the project and rerun the release
  audit against that exact revision; reconcile its final maturity claims.
  At the r7 audit point, the worktree had 210 changed paths (78 modified and
  132 untracked), with no staged changes;
  this includes the requested review PDF. The changes span documentation,
  source, tests, scripts, fixtures, generated evidence, and `pyproject.toml`.
  The MOC reflected-domain test alone has 18,390 changed diff lines. This is a
  mixed implementation/evidence/documentation change set, not a docs-only
  publication candidate. Preserve it; do not stage, commit, or tag it as a
  publication revision without an explicitly reviewed revision and approval.

Progress: all nineteen core generated figure IDs have at least one selected
image in `main.tex`; all five WP-07 sensitivity PNGs are included. The
manuscript now includes all three table-signature views and adds the synthetic
detector-response input to the FPA output figure, for 28 image paths. The
low-information two-pixel dark-electron, noise-variance, and digitized-count
maps remain generated but are not embedded; the evidence register records
this selection and the integrity test checks manifest coverage. Included
captions state input source and claim ceiling. The bibliography crosswalk maps
all fourteen
cited sources to manuscript uses and claim boundaries; the source metadata and
DOI/institutional records were checked for this working-tree draft. The
bibliography now emits clickable source links in the compiled document. The
planar characteristic and shock-theory derivation now cites Courant and
Friedrichs' mathematical treatment, and its branch-coverage sentence points
to the module catalogue rather than promising a future treatment. The
primary Dormand--Prince 5(4) method is cited separately from the versioned
SciPy implementation documentation; that API version matches the current
artifact manifests, while the project dependency and publication environment
remain unpinned.
The abstract and conclusion now synthesize the mathematical and numerical
findings as bounded claims, including the fixture-specific quadrature order,
the open-boundary-only MOC refinement, and the simple-plume terminal-state
discrepancy. History localized the fixture values to commit
`d1380f6ef352ab64b6b14b2db629e6392d035290` at package `0.1.0.a0`; replaying
those inputs at that exact source reproduces all three stored terminal values.
The later same-version `v0.1.0a0` tag points to different plume code, explaining
why the current branch and tag replay differ. The fixture numbers were
preserved, and its README, JSON provenance, generator manifest, and paper now
record the exact source identity and current-run deltas. The obsolete "Next
drafting passes" list was replaced with the actual remaining release gates.
The latest built-in LaTeX compile succeeds. A source audit counts 28 included
image paths, 58 unique labels, 31 reference commands (24 unique targets), and
14 unique citation keys; no labels/references or bibliography keys are
unresolved, and all images exist.
The current-tree review PDF has now had a complete visual pass; user review
and approval are pending. The figure/sensitivity workflow modules pass 4
tests, the direct MOC residual-line-search regression passes, and the earlier
broader figure/FPA/signature/sensitivity batch passed
20 tests. The latest isolated verification snapshot
(`836f3c1a1bf8a31f090a0c00c2f23e44d72e3112`, temporary and not a project
release pin) includes the gas/mixture/nozzle closure, caustic/shock-remesh, and
swept-mesh/frame figures alongside the residual-history, planar-geometry, and
entropy-projection additions,
renderers, manuscript, and artifact-generating code/data/test changes, with
automatic line-ending conversion disabled. The four workflow tests passed in
that clean snapshot; both full generators completed in separate clean
worktrees from it. In that pre-lock snapshot, outputs matched across all 60
figure payloads, 13 sensitivity payloads, 79 figure source identities, and 15
sensitivity source identities.
Both manifests captured clean source state before generation; afterward, only
the respective manifest changed in its worktree. This establishes reproducible
generation for the audited contents, not a durable project release revision.
Ruff and
`rumdl` pass on the relevant generator, regression test, plan, and
evidence register. The shared FPA/signature gallery suites pass under the standard
`pytest` executable because `pyproject.toml` adds the repository root to its
configured import path for their shared `tests.src...` helper imports. The
WP-07 and core generated PNGs were visually checked at artifact resolution,
and final rendered-PDF page placement and bibliography layout have now been
visually inspected in the requested review copy. The editor's own preview
could not be inspected because Codex computer-use access to its app window was
denied by the current safety policy; the review PDF was generated separately
after the user asked to see it. A bibliography audit added a catalog/preview
link to the cited Chandrasekhar radiative-transfer book; the built-in compiler
and external `latexmk` both succeed, the final external log is warning-free,
and all 79 pages of r3 were inspected in four contact sheets before the later
reproducibility paragraph update. The refreshed r4 PDF was built with latexmk
4.88 / TeX Live 2026; its final log has no overfull/underfull boxes, unresolved
references, or unresolved citations. All pages were inspected in four contact
sheets, with full-resolution checks on pages 44 (new lock explanation), 70
(release gates), and 78--79 (appendix/table and bibliography). No layout defect
was found.
After the simple-plume acceptance caveat was tightened, pages 13 and 42--43
were re-rendered at full resolution; pages 70 and 78--79 were also checked for
the release note and bibliography link. No layout defects were found. The
79-page A4 review copy at that audit point was
`output/pdf/whitepaper-review-2026-10-21-r4.pdf`.
User review is pending. The worktree is broadly
dirty and contains uncommitted source changes, so a release commit cannot be
inferred or pinned as part of this audit. The MOC mesh is represented while
shock/global closure remains open; integral cross-stream profiles are
explicitly top-hat reconstructions, not radial or chemical-species solutions.
The current working tree was re-audited after the review build: the built-in
LaTeX compiler succeeds, and the figure/sensitivity workflow modules pass all
five tests in the fresh hash-locked reference environment (one expected
legacy-name deprecation warning). The current schema-v2 manifests verify all
80 figure and 16 sensitivity source records and all 73 payload hashes; they
record the lock digest and Python/platform/package versions. Ruff and Rumdl
pass on the whitepaper generators, workflow tests, roadmap, evidence register,
and reproduction guide. The previous r5 audit recorded 206 changed paths.
The previous r6 working-tree snapshot had 209 changed paths (78 modified, 131
untracked) and no staged paths; counts include review PDFs and generated
artifacts and are a state snapshot, not a release boundary.

The previous review artifact was
`output/pdf/whitepaper-review-2026-10-21-r6.pdf`, built from the current
uncommitted source after documenting the prescribed mission-time subsystem.
It is 81-page A4. The built-in compiler succeeds; the focused mission-timeline
suite passes 23 tests and Rumdl passes on the roadmap, evidence register, and
architecture map. The external latexmk 4.88 / TeX Live 2026 build has no
overfull/underfull boxes or unresolved references/citations. All 81 pages
were inspected in six contact sheets, with full-resolution checks on pages
3, 6--7, and 75--81; no layout defects were found. The PDF SHA-256 is
`47aeb527dc0bbec6ca2c1411f8b1a6119dcf6db2936f956a81a3fea9267b5610`.
User review and source revision selection remained pending at r6.
`REPRODUCING.md` now also records the external manuscript build command and
the distinction between a successful compile and rendered-page review. The
three-test manuscript-integrity guard now checks coverage of all generated
figure IDs and all sensitivity PNGs, along with source references and paths.
Together with the two artifact workflow modules, the combined run passes eight
tests with one expected legacy-name deprecation warning.

**Done when:** the PDF compiles cleanly, figures/citations resolve, and every
conclusion is traceable to a stated model, assumption, and evidence item.

## Cursor working rule

For each work item, first inspect the relevant implementation, tests, fixtures,
and docs; then make the smallest coherent documentation change; finally run
the relevant tests or artifact-generation command and update this checklist.
Do not fabricate scientific data or silently promote a research/synthetic
result to a validated claim. Keep generated evidence and source edits reviewable
as separate changes.

## Review-build history and remaining gate

The previous r7 review artifact was
`output/pdf/whitepaper-review-2026-10-21-r7.pdf`, an 82-page A4 PDF. Its SHA-256
was `bf32c7eb1b326f69e52504df540e3ddcfc202803bfb3811f3a6e2ca516000111`.
The signature figure embeds all three views, and the FPA figure includes its
synthetic detector-response curve. Three low-information FPA maps remain in
the gallery but are not embedded.

The previous r8 review artifact is
`output/pdf/whitepaper-review-2026-10-21-r8.pdf`, an 83-page A4 PDF built from
the current uncommitted tree. The built-in editor compile and external
latexmk 4.88 / TeX Live 2026 build succeed; the external log has no LaTeX,
box, citation, or reference warnings. All 83 pages were inspected in seven
contact sheets, with full-resolution checks on pages 40, 43, and 82--83; no
layout or bibliography defects were found. The SHA-256 is
`71ee362ad9ed38d57ff339c4542c6f6eaadaf14fef4685e652cb4065abdc9f9a`. Section
4.19 now states the finite-window Voigt normalization/truncation boundary and
the absence of a spectral-grid error estimate.

The previous r9 review artifact is
`output/pdf/whitepaper-review-2026-10-21-r9.pdf`, an 83-page A4 build. It
corrects the release-gates paragraph's stale self-reference from r6 to r9.
The built-in editor compiler and external latexmk 4.88 / TeX Live 2026 build
succeed; the final external log has no LaTeX, box, citation, or reference
warnings. The extracted text differs from r8 only at that PDF path. Pages
73--74 were re-rendered and checked at full resolution; no layout defects
were found, while the previous complete 83-page r8 visual pass remains
applicable to unchanged pages. The SHA-256 is
`76fa8c6b5f9390b087d66686710c18a3b00c812a24f0fdddfa254bf001ab1dbf`.

The previous r10 review artifact was
`output/pdf/whitepaper-review-2026-10-21-r10.pdf`, an 83-page A4 build. It
adds the exhaustive, generated source index to the manuscript appendix and
updates the release-gates self-reference. The built-in editor compiler and
external latexmk 4.88 / TeX Live 2026 build succeed; the final external log
has no LaTeX, box, citation, or reference warnings. Pages 81--83 were
rendered at full resolution: the added note is readable, with no clipping;
the existing appendix table and bibliography page breaks remain intact.
The unchanged pages retain the prior complete 83-page r8 inspection, and the
targeted r9 pages received their own full-resolution review. The SHA-256 is
`c89c03a5e1e3527e8047cf54d7b4308a5920eabfbf354d598fb0b3bdf4fed745`.
The generated source index lists 383 Python modules and one packaged YAML
resource; it is explicitly navigation-only, not semantic review or coverage.

The previous r11 review artifact was
`output/pdf/whitepaper-review-2026-10-21-r11.pdf`, an 83-page A4 build. It
retains the source-index appendix and updates the release-gate self-reference.
All 383 indexed Python modules now have concise module docstrings; the
dependency-free integrity test rejects a generated index with any missing
module summary. Ruff passes across `src`, `tests`, and `scripts`; Rumdl passes
on the five whitepaper Markdown files; the index freshness check passes; and
the figure, sensitivity, and manuscript-integrity suite passes 11 tests with
one expected legacy-name deprecation warning. The built-in editor compiler
and external latexmk 4.80 / TeX Live 2023 build succeed. The external final
log has no LaTeX, box, citation, or reference warnings. Pages 73 and 80--82
were rendered and inspected at full resolution; the updated release pointer,
source-index note, appendix table, and bibliography flow are readable without
clipping. The unchanged pages retain the prior complete r8 inspection and
the r9/r10 targeted reviews. The PDF SHA-256 is
`e3ad9bc1aefae8019bedc94ea8a4489076cd2114efad66a2fbb7867b609ad467`.

The previous r12 review artifact is
`output/pdf/whitepaper-review-2026-10-21-r12.pdf`, an 83-page A4 build. It
removes a stale future-tense statement from the lane summary and updates the
release-gate self-reference. The built-in editor compiler and external
latexmk 4.80 / TeX Live 2023 build both succeed; the final external log has
no LaTeX, box, citation, or reference warnings. Page 4 was rendered at full
resolution and checked: the revised source/test-audit statement fits cleanly
above the lane table. The unchanged pages retain the prior full r8 review
plus the targeted r9--r11 checks. The PDF SHA-256 is
`d47f6cd89493ab7ae0b25aabc76e2d69ff78e0059190283b5a9f87c48f45e51e`.

The previous r13 review artifact is
`output/pdf/whitepaper-review-2026-10-21-r13.pdf`, an 83-page A4 build. It
reconciles stale future-tense figure guidance with the generated artifacts
now in the paper, clarifies that the unified artifact build is paper-specific
rather than a replacement for runtime gallery APIs, and changes the MOC
summary to present tense. The built-in editor compiler and external latexmk
4.80 / TeX Live 2023 build succeed; the final external log has no LaTeX, box,
citation, or reference warnings. Pages 27 and 73 were rendered at full
resolution and checked: the MOC evidence boundary and updated release pointer
are legible without clipping. Unchanged pages retain the prior full r8 review
and the targeted r9--r12 checks. The PDF SHA-256 is
`fc2c8698f3710b511f088642954e4073d43f98115984d567afe17edf596bd15e`.

The previous r14 review artifact is
`output/pdf/whitepaper-review-2026-10-21-r14.pdf`, an 83-page A4 build. It
adds a direct link to the digitized 1904 primary volume containing Prandtl's
cited paper, and updates the evidence crosswalk and release-gate self-reference.
The built-in editor compiler and external latexmk 4.80 / TeX Live 2023 build
succeed; the final log has no LaTeX, box, citation, or reference warnings.
Pages 73 and 82--83 were rendered at full resolution: the release pointer,
new citation/link, and bibliography flow are legible without clipping. The
unchanged pages retain the prior full r8 review and targeted r9--r13 checks.
The PDF SHA-256 is
`71aafc2c451e5cfd6ce0679fab3240a1d97569dcd806e3bfb3ad569915233bb8`.

The previous r15 review artifact is
`output/pdf/whitepaper-review-2026-10-21-r15.pdf`, an 83-page A4 build. It
adds explicit SI units for spectral source radiance, absorption coefficient,
propagation length, wavelength, and dimensionless optical depth/transmission
to the gray-transfer derivation, and states the implemented gray-emissivity
bound for the optional Planck source. The built-in editor compiler and
external latexmk 4.80 / TeX Live 2023 build succeed; the final external log
has no LaTeX, box, citation, or reference warnings. Pages 31 and 35--37 were
rendered and visually checked at full resolution; the new units and Planck
conditions fit cleanly, and the ray-transfer equations, figure, and following
section remain legible without clipping. Unchanged pages retain the prior
full r8 review and targeted r9--r14 checks. The PDF SHA-256 is
`d46650f852d598686d16f6f7731a3f761d1c284432f2aaedd8cfb3dc59180828`.

The current r16 review artifact is
`output/pdf/whitepaper-review-2026-10-21-r16.pdf`, an 83-page A4 build. It
adds the missing gray-gas transfer derivation: the no-scattering transfer ODE,
the source-function relation, integrating-factor integration, homogeneous
formal solution, optical depth, transmittance, and emitted source-radiance
term, with SI units and the wavelength/propagation-length distinction. The
built-in editor compiler and external latexmk 4.80 / TeX Live 2023 build
succeed; the final external log has no LaTeX, box, citation, or reference
warnings. Pages 31 and 34--37 were rendered and visually checked; the ODE
derivation, units, ray-transfer figure, and adjacent equations remain legible
without clipping. The targeted gray-transfer suite passes 31 tests. Unchanged
pages retain the prior full r8 review and targeted r9--r15 checks. A fresh
current-tree run of the figure workflow, sensitivity workflow, and manuscript
integrity suites passes 12 tests in 76.20 seconds, with one expected legacy
name deprecation warning. The PDF SHA-256 is
`ba0fd0fa308b4f872e66f78495496c77c261bd416697a3b606a3bfd0befb38c4`.

The R17 working-tree review artifact is
`output/pdf/whitepaper-review-2026-11-12-r17.pdf`, an 83-page A4 build. It
updates the mission-time contract to include a fixed-schema mapping of
finite numeric operating controls, linear control interpolation, and
inclusion of sampled controls in the exact dynamic-state fingerprint. The
public integration guide, architecture map, and evidence register describe
the same boundary. External `latexmk` 4.80 / TeX Live 2023 succeeds; the final
log has no LaTeX, box, citation, or reference warnings. Pages 6--7 were
rendered and visually inspected; the equation, resolver limits, and following
FPA description fit without clipping. The focused mission-timeline suite
passes 26 tests and Ruff passes on the implementation/test files. The PDF
SHA-256 is
`d8191222d38de8b56bfb57cbe010e415e2ee1e874246bf99d79ec8b9346ec8cc`. R17 is
a review artifact from the current dirty tree, not a user-approved or
publication-pinned revision; it does not validate transient flow or chemistry.
Before the final PDF rebuild, the 384-module source index and the figure and
sensitivity manifests were regenerated. The manuscript-integrity suite passes
7 tests and the figure/sensitivity workflow suites pass 5 tests; one expected
legacy plume API deprecation warning remains.

The primary-source audit confirms the 1904 article's volume/year and pages
against the digitized volume and the publication record, and confirms the
publisher, archive, and agency metadata used by the remaining literature
crosswalk. These sources contextualize equations and methods; they do not
validate repository implementations.

WP-08 has one gate left: selection of an exact project revision for a durable
publication pin and release audit. On 2026-10-21, the user reviewed R16 and
accepted its content and layout; this is not release approval or source
selection. R16 remains a historical review artifact from the then-uncommitted
tree. The manuscript's release-gate paragraph was reconciled on 2026-11-11
and the editor compiler succeeded, but no replacement PDF has been exported
or reviewed. The reference dependency lock is complete and tested, but does
not pin the source revision. The approved 228-path candidate is staged but
uncommitted. After the user selects and authorizes an exact project revision,
rerun the release audit against that revision before creating a durable pin.
The clean-snapshot result establishes reproducibility for the audited code,
cases, and manuscript figure, but is not a project release pin.

Candidate-preparation audit (inventory baseline 2026-10-21; user authorized
staging on 2026-11-11): branch
`work/washed-integral-visual` is at
`73ff486c03e70a94df000e8f3db6b5a4a6abf2b6`. The proposed reviewable series
separates (1) model/API and research-validation implementation with its tests
and fixtures, (2) product-lane/release tooling and related status
documentation, and (3) reproducible whitepaper sources, generators, cases,
generated evidence, integrity tests, and the user-approved R16 review PDF.
The user approved staging the exact 228-path inventory, and that scope is now
staged; it remains uncommitted and is not yet an exact durable source revision.
The two broader planning documents, superseded review PDFs, and `tmp/`
render/build files remain unstaged and preserved. The staged diff passes
`git diff --cached --check`. Do not treat staging or the approved R16 layout as
a project release pin: after the user authorizes a commit, rerun the manuscript
and artifact audits against the resulting exact revision before pinning it.

Continuation audit (2026-11-11): the manuscript's remaining-release-gates
paragraph now records the user's 2026-10-21 acceptance of R16 content and
layout, while explicitly distinguishing that review from release approval or
source-revision selection. The existing LaTeX source compiled successfully
with the built-in editor compiler after this correction. The durable revision
and exact-revision release audit remain open.

Candidate verification follow-up (2026-11-11): the two newly staged
frontier-residual contract tests pass (2 tests in 0.11 seconds), covering
frame/unit preservation, bounded control, audit replay, and rejection of
unidentified frame metadata. The built-in editor compiler also succeeds on
the saved `main.tex`. These checks validate the focused test delta and source
compilation. A direct staged-index audit found zero checksum mismatches
across 140 unique paths in the figure manifest and 29 in the sensitivity
manifest. Candidate-wide Ruff passes all 134 staged Python files; Rumdl passes
all eight staged Markdown files after normalizing 22 double-space findings in
the validation status documents. These checks do not constitute a full
MOC-suite run, a new exported or visually reviewed PDF, or an exact-revision
release audit.

The manuscript's release-gates section now identifies R16 as the accepted
historical PDF and states that it predates the wording correction; it does not
misrepresent the editor preview as a newly delivered PDF. The latest staged
reflected-domain MOC test hash is
`dfae7bc105e6038d8aec8f751626f3e96e3cedb5f72734fcda0ad9c28aba2a21`; the
figure manifest records this same hash in both the caustic/shock payload and
the top-level source inventory. This confirms manifest identity for that test
file in the staged candidate. The
manuscript-integrity, figure-workflow, and sensitivity-workflow suites passed
12 tests in 138.00 seconds after the module-index import-reference update, with
one expected legacy-name deprecation warning.
The changed simultaneous-response MOC regression passed separately in 364.34
seconds. These are software/artifact consistency and regression results, not
physical validation or proof of global MOC closure. The R16 PDF remains
unchanged; the exact-revision publication audit is still required.

Exact staged-snapshot replay (2026-11-11): a temporary audit copy was
reconstructed from `HEAD` plus the 228-path staged patch, excluding the
current unstaged and untracked work. Ruff passed all 134 staged Python files,
Rumdl passed all eight staged Markdown files, and the staged reflected-domain
test content matched the source hash recorded in the figure manifest. Of the
12 manuscript, figure-workflow, and sensitivity-workflow tests, 11 passed in
the first run; the remaining test failed because the plain archive had no
Git metadata and reported a null revision. After creating a clean temporary
Git commit inside that audit copy, the same sensitivity test passed. Thus all
12 cases passed across the two runs, although not in one uninterrupted run.
The temporary commit supplied test metadata only; it is not a durable project
revision. The exact publication revision and post-commit release audit remain
open.

WP-06's defined caustic/shock and swept-mesh/frame figure gaps are now covered
by source-bound test traces, with their open physical/topology gates retained.
No generated figure is evidence of continuous-surface topology or physical
validation. The new planar geometry and entropy-projection figures are
solver-backed diagnostics, not physical validation or convergence proofs.
Keep documented OAT and open-lattice diagnostics within their existing claim
boundaries.

The planar polygon Euler residual was cross-checked against
`validation/moc_euler.py::_cell_flux_residual`: signed polygon area determines
outward normals, the sampled normal flux is integrated by the endpoint
trapezoid, and the Euclidean four-component imbalance is divided by the
documented max-one scale built from edge length and endpoint infinity norms.
`measure_moc_physical_field_euler_audit` applies the caller-selected default
`1e-2` cell threshold independently of the `1e-8` shock-jump threshold and
explicitly treats it as diagnostic, not canonical Euler closure. The full MOC
Euler validation module passes 19 tests. A new parameterized operator-level
regression checks two hand-computable square-cell pressure balances, including
the max-one normalization floor, and verifies invariance under reversed
vertex ordering. Existing field-level tests continue to establish finite
residual retention, open-field rejection, and a refinement trend. The source
audit found no equation mismatch; these local residual checks still do not
establish global Euler closure.

The MOC operator regression and architecture census guard were both present
before r9. The path-resolution guard found and corrected the stale r6
review-copy reference and accepts the intentional caustic-test wildcard only
when it matches files. A source-index freshness guard was then added, bringing
the manuscript-integrity suite to six passing tests against r10. The combined
figure/sensitivity workflow and integrity suite passes 11 tests in 97.37
seconds, with one expected legacy plume API deprecation warning. These tests
exercise both generators in temporary output directories and check their
source/artifact identities; they are separate from the earlier clean-snapshot
replay. The final publication build and visual inspection must still be
repeated against the user-selected exact revision.
