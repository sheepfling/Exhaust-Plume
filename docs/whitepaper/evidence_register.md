# Whitepaper Evidence Register

This register is the WP-01 claim-to-evidence index for
[`main.tex`](main.tex) and [`system_architecture.md`](system_architecture.md).
It maps major subsystem and product claims to implementation, tests, current
validation records, and artifact generators. It is an index, not a claim that
every helper function has been audited. The architecture companion includes a
dated structural source-tree inventory at
[`Source-tree module inventory`](system_architecture.md#source-tree-module-inventory-2026-12-26-working-tree);
file counts there are not semantic-review or test-coverage claims.

## Evidence language

- **Analytic/local:** equations, invariants, unit tests, regression tests, or
  internal residual checks establish a stated software/model property. This
  alone is not external physical validation.
- **Synthetic:** an operator or workflow is exercised with constructed or
  repository-owned fixture data. This verifies composition/semantics only
  within that fixture's scope.
- **External comparison:** a provider-bound result is compared with an
  independently sourced measurement or benchmark using a named operator,
  domain, metric, and provenance. A diagnostic or blocked comparison is not an
  accepted validation result.

The current working tree contains uncommitted changes. References below are
therefore a working-tree audit, not a pinned publication snapshot. Recheck the
register against the chosen release commit before publication.

## Subsystem and product map

| Claim area / interface | Implementation boundary | Principal local tests / fixtures | Validation and claim ceiling | Generated artifacts and figure-coverage note |
| --- | --- | --- | --- | --- |
| Versioned API, DTOs, provider lifecycle; visual `plume.visual.sectioned-tube@1`, signature `plume.signature.spectral-radiant-intensity@1`, ray `plume.optical.spectral-ray-transfer@1` | `src/exhaust_plume/api/`, `contracts/`, `providers/`; wire contracts summarized in [`system_architecture.md`](system_architecture.md#primary-wire-interfaces) | `tests/src/api/`, `tests/src/contracts/`, `tests/src/providers/`; provider conformance and contract fixtures | Interface/schema correctness only. Capability registration does not prove a provider supports every lane. | The included source-grounded architecture figure shows lifecycle/data-flow boundaries; it is not model validation or a universal provider-capability claim. |
| Compatibility, zone-to-visual adapter, and runtime support | `api/compatibility.py`, `api/adapters.py`, `compat/legacy_plume.py`, `log/`, and `etc/logging_config.yaml` | `tests/src/api/test_canonical_api.py`, `test_existing_zone_adapter.py`, `tests/src/compat/test_legacy_plume.py`, `tests/src/log/test_log.py` | Canonical lifecycle/result identity is preserved only through explicit adapters; legacy count/index helpers validate their inputs and the count alias emits a deprecation warning. Zone geometry adaptation is display-only; logging configuration is operational support. None is new physics or validation evidence. | `system_architecture.md` and the paper appendix now identify these cross-cutting seams and their local test families; no separate scientific figure is warranted. |
| Gas, frozen mixture, and nozzle | `src/exhaust_plume/models/gas/`, `models/nozzle/` | `test_calorically_perfect.py`, `test_frozen_mixture.py`, `test_area_mach.py`, `test_geometry.py`, and `test_exit_state.py` | Local state/property identities under declared calorically-perfect or frozen-mixture assumptions. The mixture primitive is not a chemistry or spectral provider and is not coupled into the nozzle/MOC equations. | `gas-mixture-nozzle-closure` shows the test-derived 70/30 N2/O2 composition/property/state identities separately from the constant-$\gamma$ nozzle area branches, test points, and exit/throat mass-flow check. Source-bound numeric CSV/JSON retain values and residuals; this is not chemistry coupling or external nozzle validation. |
| Simple zone plume, expansion/shocks, first shock cell | `models/plume/plume_solve.py`, `models/shock_cells/`, `util/aero/` | `tests/src/models/plume/test_plume_solver.py`, `test_overexpanded_precursor.py`, `tests/src/util/aero/test_expansion_fan.py`, and `tests/src/models/shock_cells/test_regime.py`, `test_first_mvp_fixture.py`; analytic/regime fixtures | Engineering approximation and bounded geometry. The terminal underexpanded pressure-fan search logs but does not propagate iteration exhaustion as a typed failure; a deterministic forced-exhaustion test verifies that it returns the last fan state. The typed adapter uses the configured regime tolerance for its first classification but does not forward it to the legacy builder (which defaults to $10^{-4}$), so custom strict tolerances can yield inconsistent regime diagnostics. The overexpanded precursor's second weak attached shock reuses the first shock's flow-deflection angle; its angle is recomputed for the equalized state. Not a resolved flow field or a radiation prediction; provider-specific benchmark comparison remains pending. | The included `simple-plume` schematic labels isentropic, expansion-fan, and oblique-shock regions and records historical-fixture versus current-run terminal-state deltas. It remains engineering geometry, not a resolved flow field. |
| Reduced-order shock train | `src/exhaust_plume/models/shock_train/` | `tests/src/models/shock_train/`; calibration/sensitivity fixtures | [`PRODUCT_LANE_STATUS.md`](../validation/PRODUCT_LANE_STATUS.md) limits this to an experimental visual envelope. Archive diagnostics do not close calibration-versus-validation separation. Covariance propagation is first-order finite-difference software behavior; no calibrated covariance is available, parameter covariance is not PSD-validated, and discrete stop/cell-count changes can invalidate a local smooth interpretation. | The included `shock-train-diagnostic` shows partial pressure-extrema spacing overlap and a one-parameter sensitivity; the comparison is explicitly not accepted. No independent calibration/validation data or calibrated covariance supports a stronger figure. |
| Straight and curved integral plume | `src/exhaust_plume/models/integral/`, `models/plume/curved_plume*` | `tests/src/models/integral/`, `tests/src/models/plume/`; conservation, ambient, entrainment, geometry, and buoyancy tests | Straight continuation uses one supplied calorically perfect gas and holds axial momentum flux fixed while adding ambient mass/enthalpy; its zero momentum residual is a closure bookkeeping check, not a full entrained-momentum balance for nonzero ambient axial speed. Curved caloric mixing uses initial source-stream fraction, distinct from the conserved exhaust-origin tracer, and rejects spatial changes in ambient `c_p`/`R`. Optional buoyancy applies $(\rho-\rho_a)A\mathbf g$ and the work source $\mathbf F'_b\cdot\mathbf V$ under an assumed hydrostatic pressure field; constant-density analytic tests verify reduced-gravity speed/isothermal limits and initial curvature, not hydrostatic-atmosphere validity. Curved-integral provider comparison and curved-flow external validation remain pending. | The paper includes a synthetic centerline case and test-derived top-hat cross-stream state/tracer profiles with balance diagnostics. These are not provider-generated radial-flow or chemical-species solutions; provider-bound comparison remains open. |
| Planar MOC and coupled mixed-regime research lane | `src/exhaust_plume/models/moc/`, `src/exhaust_plume/validation/moc_*.py`; global state audit/Jacobian in `models/moc/global_mixed_regime_state_consumer.py` and `validation/moc_global_mixed_regime_state_profile_jacobian.py`; transonic admission, upstream-characteristic equation/compatibility, and samplewise normal closure in `global_mixed_regime_transonic_interface.py`, `global_mixed_regime_upstream_characteristic_equation.py`, `global_mixed_regime_upstream_characteristic_compatibility.py`, and `global_mixed_regime_normal_closure.py`; exact-frame state update/outer iteration in `validation/moc_global_mixed_regime_solver_owned_coupled_state_update.py` and `_outer_iteration.py`; downstream/global boundary feedback and composition in `validation/moc_global_coupled_boundary_condition_feedback.py` and `moc_global_mixed_regime_global_fixed_point_consumer.py`; complete-vector proposal/fresh physical resolve in `validation/moc_global_mixed_regime_simultaneous_residual_update.py`; cross-case vector harness in `validation/moc_global_mixed_regime_full_residual_vector_refinement.py` | `tests/src/models/moc/`, including `test_reflected_domain.py`; `tests/src/validation/test_moc_global_mixed_regime_state_profile_jacobian.py`, `test_moc_global_mixed_regime_simultaneous_residual_update.py`, `test_moc_refinement_report.py`, `test_moc_cj_uej_component_validation.py`; primitive, shock, field, free-boundary, and residual-contract suites | Research-only. [`PRODUCT_LANE_STATUS.md`](../validation/PRODUCT_LANE_STATUS.md) reports a CJ-UEJ diagnostic over 10/19 points (RMSE 0.06577) as not accepted. The state-profile Jacobian module implements an exact-request replay audit, but its two focused tests only finite-difference-check the frozen-wave trace and exercise a prescribed 4-by-4 solve; they do not exercise typed request assembly, per-cell frame construction, or replay end to end. Its local entropy-wave threshold also omits the live flux helper's operation-scale roundoff term and final defect recheck, so it is a bounded surrogate rather than an exact derivative of the live interface law. Seventeen-channel solver-owned state updates and 35-channel simultaneous response proposals remain separately gated, and a response proposal requires a fresh field re-solve. The named global fixed-point consumer composes and replays frontier/terminal-feedback evidence; it does not itself solve canonical global closure. The boundary-feedback defaults are one outer global update and two downstream feedback iterations; optional terminal downstream--global--downstream recheck still does not establish canonical closure. The samplewise moving-interface flux closure is a local handoff, not ambient-pressure matching or canonical global free-boundary closure. A same-case 16/32/64 characteristic-count replay now checks open-boundary geometric changes only; it is not a field-error norm, physical first-cell convergence, or observed order. Canonical global reflected-field closure, physical-field refinement acceptance, and provider-bound external validation remain open. | The included MOC figures show the open characteristic mesh, not-accepted component comparison, and test-derived residual/remesh diagnostics with their open gates and fixture lineage; they do not show an assembled shock or canonical global closure. |
| Geometry, model visualization, and visual providers | `src/exhaust_plume/geometry/`, `products/model_visualization.py`, `providers/*visual.py` | `tests/src/geometry/`, `tests/src/products/test_model_visualization.py`, `tests/src/products/test_model_gallery.py`, provider tests | Geometry/serialization/visual-channel evidence only; visual envelopes are not flow fields or radiative claims. | `ray-support-geometry` shows exact finite-cylinder versus segment-maximum capsule geometry, finite windows, clipped intervals, hit/miss, and tolerance provenance. `planar-geometry-diagnostics` adds regression-backed forward-ray, ray/parabola-root, and polygon-status cases. The separate `curved-swept-mesh-frame` figure exposes sampled solver centerline/radius/frame and triangle data; none certifies continuous-surface topology or a physical flow field. |
| Table-backed signature, LTE line source, and composition-to-source bridge | `products/signature.py`, `products/model_signature.py`, `providers/signature_table.py`, `radiation/` | `tests/src/products/test_signature_mvp.py`, `tests/src/providers/`, `tests/src/radiation/`; synthetic table and caller-bound source cases | Local interpolation/conformance and synthetic source-operator checks. External intrinsic-signature evidence and a verified source asset remain pending; do not imply solved flow, automatic chemistry, or sensor-space validation. | The included `table-signature` heatmap, spectrum, and angular views retain the out-of-domain invalid/masked row and identify a lookup fixture; `gray-model-signature` separately shows the explicit synthetic source bridge. No additional figure is warranted at this evidence scope. |
| Gray ray transfer and directional signature | `providers/gray_ray_transfer.py`, optical providers, `radiation/gray.py`, `radiation/far_field.py`, `products/model_signature.py` | `tests/src/providers/test_gray_ray_transfer.py`, `tests/src/radiation/`, `tests/src/products/test_model_signature.py` | Straight gray-transfer analytic checks and synthetic projected-area/lineage checks are local evidence. External path/sensor comparisons remain pending; gray is not line-by-line chemistry or detector output. | The whitepaper includes caller-bound source/transmission and chord results, the separate exact-cylinder/capsule ray-window figure, directional signature/masks, and sampling sensitivity. These remain synthetic/operator evidence, not external radiometry. |
| Sensor/FPA downstream operators | `validation/measurement_operators.py`, `sensor_operators.py`, `fpa_operators.py`, and `products/workflow_fpa.py`; no FPA provider | `tests/src/validation/test_measurement_operators.py`, `test_sensor_operators.py`, `test_fpa_operators.py`, and `tests/src/products/test_fpa_gallery.py`; synthetic ray fixtures | [`fpa_boundary_validation_v1.json`](../validation/fpa_boundary_validation_v1.json) and lane status limit this to explicit path/FOV/bandpass operators and deterministic expected-electron/expected-count operators. No external FPA observations or measured detector-count validation are present. | The PDF includes expected-electron, validity/saturation, and caller-declared detector-response views; captions identify synthetic/operator output. Dark-electron, noise-variance, and digitized-count maps remain in the gallery but are not embedded. |
| Prescribed mission-time composition | `src/exhaust_plume/products/mission_timeline.py`; public exports include `MissionState`, `MissionTimeline`, `MissionCursor`, `MissionVisualizationEvaluator`, `MissionSignatureEvaluator`, `MissionProductEvaluator`, and `MissionFpaEvaluator` | `tests/src/products/test_mission_timeline.py`; midpoint interpolation of named numeric controls and state-schema matching, functional cursor, exact visual playback, fresh signature evaluation/query, readiness-block behavior, FPA time/pose/dynamic/ambient lineage mismatches, and incompatible sample timelines | Schedule interpolation and callback composition only. Flow, depletion, atmosphere, chemistry, optics, and instrument behavior remain caller-owned; no temporal product interpolation or inferred transient physics. | Mermaid boundary and equations are in [`system_architecture.md`](system_architecture.md#prescribed-mission-time-composition) and [`main.tex`](main.tex). No separate scientific figure is warranted: a workflow diagram would show interface composition, not physical validation. |
| Workflow, comparison, and artifact provenance | `products/workflow_gallery.py`, `workflow_model_gallery.py`, `workflow_signature.py`, `workflow_fpa.py`, `workflow_comparison.py` | `tests/src/products/test_visualization_gallery.py`, `test_model_gallery.py`, `test_fpa_gallery.py`, `test_signature_mvp.py`; workflow/manifest tests | Reproducible artifact semantics and source/view lineage are testable locally; a rendered plot is not evidence of physical accuracy. | The whitepaper has a unified source-bound generator, versioned cases, figure-to-claim coverage table, and PNG/CSV/JSON manifests. The broader native product galleries remain separate; a durable release revision is still pending. |

## WP-05 artifact-generation inventory (working tree)

The native gallery renderers remain separate reusable Python APIs with
distinct manifest schemas. The paper-specific generator composes selected
source-bound cases into one manifest-verified artifact build; it does not
replace the native product workflows with a common runtime API.
`workflow_gallery.py` renders standard product results
and writes a view specification, provider/result lineage, artifact inventory,
and guardrails; several views also emit numeric CSV tables.
`workflow_model_gallery.py` writes the standardized bundle, a bundle-bound
view specification and station inspector, per-view artifacts, and a manifest
with model status and claim limits. `workflow_signature.py` covers
table-backed spectra/angular views and timeline galleries.
`workflow_fpa.py` writes source/operator lineage, per-layer view specs,
validity/saturation layers, pixel-value CSV, and explicit synthetic-output
guardrails. These schemas overlap in purpose but are not one common manifest
contract.

Tests establish deterministic artifacts in temporary output directories;
for example, `test_model_gallery.py` checks bundle/spec digests and exact
artifact paths, while `test_fpa_gallery.py` checks source digest, CSV, views,
and synthetic claim guardrails. Test-local constructions are useful contract
fixtures, not automatically canonical scientific cases. Checked-in inputs
include `tests/fixtures/legacy_baseline/representative_underexpanded_case.json`,
`tests/fixtures/physics/first_mvp_regression_v1.json`,
`tests/fixtures/validity/isentropic_reference_v1.json`, and
`tests/fixtures/sectioned_tube_washed_v1.json`. Product/provider assets also
exist under top-level `fixtures/contracts/`, `fixtures/products/`, and
`fixtures/providers/`; the latter include straight-visual and signature-table
definitions loaded by `test_product_fixtures.py`. Each candidate still needs
a link to the intended model lane and figure claim.

The `exhaust-plume-visualize` entry point covers a straight visual-product
definition/mesh/preview path, not the product, model, signature, and FPA
gallery APIs as a group. The paper-specific command is
`scripts/generate_whitepaper_figures.py`; its versioned case inputs are in
`fixtures/whitepaper/figure_cases_v1.json` plus the partial-domain table
request `fixtures/whitepaper/table_signature_request_v1.json`; its default
output directory is `docs/whitepaper/generated/`. The command covers nineteen
figure IDs, including a source-linked system/dataflow diagram, exact-cylinder
versus capsule ray-support geometry, planar ray/parabola and polygon diagnostics,
a test-derived one-step MOC residual history, a variable-entropy projection-
residual ladder, reconstructed open MOC characteristic mesh, gas/mixture/nozzle
closure, curved-integral top-hat profiles, a test-derived caustic/selected-
shock/open-remesh trace, and a test-derived curved-plume swept-mesh/frame
visualization. Signature and FPA views reuse their existing renderers where
available. The generator writes numeric
CSV/JSON payloads plus a source-bound figure manifest with view specs, units,
validity language, evidence class, claim ceiling, input/source hashes,
artifact hashes, command, Git state, and dependency versions.

The artifact runtime is isolated from the package's broad install contract:
`requirements.in` pins the direct generator/test dependencies and
`requirements.lock` hash-pins the transitive set for CPython 3.12.3 on Apple
Silicon macOS. `REPRODUCING.md` documents setup and replay. Both manifest
schemas are now v2 and record platform, PyYAML with the other direct runtime
versions, the lock path/hash, and the lock among their hashed source inputs.
The lock does not freeze the OS font/graphics stack or establish cross-platform
pixel identity.

`tests/src/products/test_whitepaper_figure_workflow.py` regenerates the full
set and checks every declared source and artifact hash. The latest isolated
pre-lock clean Git snapshot (verification-only commit
`836f3c1a1bf8a31f090a0c00c2f23e44d72e3112`, not a project release pin) passed
the figure and sensitivity workflow suites (4 tests). Both full generators
then ran in separate clean worktrees of that snapshot. All 60 figure payload
hashes and 13 sensitivity payload hashes matched the working-tree bundle; all
79 figure-source identities and 15 sensitivity
input/implementation identities matched. Both manifests recorded a clean
source checkout at capture, and after generation only the respective manifest
changed in its own worktree. CSV artifacts use
explicit LF line endings, so generated payloads remain clean across Git
checkout settings. This is reproducible construction, not physical
validation or a durable project release pin.

After adding the reference lock and manifest schema v2, the complete generator
and workflow-test suite was run in a fresh Python 3.12.3 virtual environment
synced with `uv pip sync --require-hashes`: 5 tests passed with one expected
legacy-name deprecation warning. The two bundles were regenerated in that
environment. Every checked-in manifest source/input and artifact hash verifies:
80 figure source records cover 60 payloads, and 16 sensitivity source records
cover 13 payloads. Both manifests report lock hash
`6d16c9bc45101d9b18fc830929fd15f8dc0d029e78fa911b44da3f05d4c22812` and the
same CPython 3.12.3 / Darwin arm64 runtime, including PyYAML 6.0.2. This proves
the reference environment's artifact/test replay, not a clean Git release
snapshot or physical validation.
The seven-test manuscript-integrity suite also hashes every source/input and
artifact record in the checked-in manifests. It detects stale bundled
payloads or source identities independently of successful temporary
regeneration; the current 279 manifest records all verify.
Both generators capture Git state before output generation
(`repository_state_capture: before_output_generation`), so their manifests
describe the source checkout rather than newly written outputs. Regression
tests cover the capture point when outputs are inside the checkout. Figure
coverage remains intentionally partial: the MOC component report stores
centerline and summary values, not mesh coordinates or general residual
histories. One separate test-derived nine-sample one-step residual trace is
rebuilt from solver outputs; it does not stand in for a general convergent
history. The generator also recomputes the open fan/reflected characteristic
mesh and pressure-matched free boundary from the report's recorded
case/configuration plus implementation sources; shock geometry remains absent
because shock closure is not assembled.
The integral cross-stream plots are top-hat reconstructions with an
exhaust-origin passive tracer; they are not radial-flow solutions or
chemical-species fields. The generated architecture view is a simplified
module/interface map, not a complete runtime call graph. Do not infer physical
validation from reproducible rendering.

## Current generated whitepaper figure coverage

| Figure ID | Generated artifacts | Evidence boundary |
| --- | --- | --- |
| `system-architecture` | `generated/system_architecture.png`, `generated/system_architecture_graph.json` | Source-grounded interface/dataflow summary; not a complete runtime call graph or universal provider-capability claim. |
| `simple-plume` | `generated/simple_plume_zones.png`, `generated/simple_plume_zones.csv` | Fixture scalar summary is reproducible from exact source revision `d1380f6ef352ab64b6b14b2db629e6392d035290` (package `0.1.0.a0`); the later same-version tag and current branch differ in terminal state. The manifest retains fixture revision/package, expected values, actual-minus-expected deltas, and match flags. Display/CSV geometry mirrors finite meridional zones, snaps only roundoff-sized axis values to zero, and separates sequential zone IDs from solver plume/group IDs. Engineering zones, not a resolved flow field. |
| `straight-integral` | `generated/straight_integral.png`, `generated/straight_integral.csv` | Explicit pressure-matched calorically-perfect demonstration; finite spatial domain is not a plume endpoint. |
| `curved-integral` | `generated/curved_integral.png`, `generated/curved_integral.csv` | Synthetic constant-ambient/entrainment centerline; no cross-stream state field or external validation. |
| `curved-integral-top-hat-profiles` | `generated/curved_integral_top_hat_profiles.png`, `generated/curved_integral_top_hat_profiles.csv` | Speed, temperature, density, and exhaust-origin tracer reconstructed as radially uniform at three stations by the explicit top-hat closure; numerical balance checks are not physical validation or chemical speciation. |
| `gray-ray-transfer` | `generated/gray_ray_transfer.png`, `generated/gray_ray_transfer.csv` | Caller-supplied Planck continuum/absorption and explicit 3-D rays; no chemistry or line-by-line spectroscopy. |
| `ray-support-geometry` | `generated/ray_support_geometry.png`, `generated/ray_support_geometry.csv`, `generated/ray_support_geometry.json` | Geometry-only comparison: exact finite cylinder versus conservative segment-maximum capsule union; finite windows, clipped intervals, hit/miss, and tolerance are retained. The tolerance is not a coherent geometric error bound. |
| `gray-model-signature` | `generated/gray_model_signature.png`, `generated/gray_model_signature.csv`, `generated/gray_model_signature.json` | Synthetic curved-envelope bridge, sparse wavelengths, explicit optical profile; not validated radiometry. |
| `table-signature` | `generated/signature_spectrum.png`, `generated/signature_angular.png`, `generated/signature_heatmap.png`, `generated/table_signature_result.csv`, `generated/table_signature_result.json` | Lookup-only fixture; the partial request includes an out-of-domain row retained as invalid/masked. |
| `fpa-operator` | `generated/fpa/` gallery and manifest | Synthetic expected-electron/ADC operators and validity/saturation layers; not measured imagery. |
| `moc-component-diagnostic` | `generated/moc_component_diagnostic.png`, `generated/moc_component_diagnostic.csv` | Centerline and open-boundary summary only; report remains not accepted with physical/shock closure open. |
| `moc-conservative-residual-history` | `generated/moc_conservative_residual_history.png`, `generated/moc_conservative_residual_history.csv`, `generated/moc_conservative_residual_history.json` | One test-derived nine-sample update: exact-field re-solve accepted and scaled RMS decreases by only $1.16\times10^{-6}$ fractionally; normal-momentum residual remains about $4.17\times10^3$ times tolerance, audit consistency is false, physical/canonical shock closure is false, and promotion is blocked. Solver-path evidence only, not convergence or physical validation. |
| `moc-open-characteristic-mesh` | `generated/moc_open_characteristic_mesh.png`, `generated/moc_open_characteristic_mesh.csv` | Recomputed open fan/reflected mesh, cell-average Mach encoding, and pressure-matched free boundary; no shock curve because shock closure is not assembled; report remains not accepted. |
| `moc-entropy-continuation-projection-residual` | `generated/moc_entropy_continuation_projection_residual.png`, `.csv`, `.json` | Test-derived projection of the same seven-cell continuation with per-level residual/audit flags; mixed-unit scalar, not a new characteristic solve, observed convergence order, physical closure, or production validation. |
| `planar-geometry-diagnostics` | `generated/planar_geometry_diagnostics.png`, `.csv`, `.json` | Regression-backed forward-ray, parabola-root, and polygon-validity cases; geometry-kernel diagnostics, not flow-field evidence or geometric error bounds. |
| `shock-train-diagnostic` | `generated/shock_train_diagnostic.png`, `generated/shock_train_diagnostic.csv` | Partial pressure-extrema spacing diagnostic and sensitivity; measurement operator is not accepted for physical shock-cell validation. |
| `gas-mixture-nozzle-closure` | `generated/gas_mixture_nozzle_closure.png`, `generated/gas_mixture_nozzle_closure_mixture.csv`, `generated/gas_mixture_nozzle_closure_nozzle.csv`, `generated/gas_mixture_nozzle_closure.json` | Test-derived frozen-mixture identities and separate constant-$\gamma$ nozzle branches/geometry cases. The CSV includes numeric branch curves, geometry residuals, and throat/exit-flow comparison; no coupling or external validation is claimed. |
| `moc-caustic-shock-remesh` | `generated/moc_caustic_shock_remesh.png`, `generated/moc_caustic_shock_remesh_geometry.csv`, `generated/moc_caustic_shock_remesh.csv`, `generated/moc_caustic_shock_remesh.json` | One test-derived bounded opposite-edge crossing with independently reconstructed C$^-$ states, an explicitly selected weak attached-shock prefix, 119-cell post-shock zone, and typed subsonic terminal. The 16-point fit's maximum angular residual is 0.0011695 rad and terminal downstream Mach is 0.46733. The upstream simple-wave trace is an imposed one-dimensional constant-invariant boundary; the ten-state input handoff is a separate test-constructed reference field. Physical-cell closure is false and chain promotion is blocked; no continuum-fold proof, observed physical field, or external validation is claimed. |
| `curved-swept-mesh-frame` | `generated/curved_swept_mesh_frame.png`, `generated/curved_swept_mesh_frames.csv`, `generated/curved_swept_mesh_vertices.csv`, `generated/curved_swept_mesh_faces.csv`, `generated/curved_swept_mesh_frame.json` | Test-derived synthetic curved-plume geometry: 31 solver stations, 12 ring vertices per station, 372 vertices, and 720 uncapped triangles. Sampled radius, tangency, and frame orthogonality residuals are near floating-point precision. The artifact stores every frame, vertex, and face but does not certify continuous-surface manifoldness/intersection freedom, a converged fluid field, or radiometric accuracy. |

The exact generating command, source identities, status/masks, artifact hashes,
and dependency versions are in `generated/figure_manifest.json`. The FPA
renderer also retains its native `generated/fpa/gallery_manifest.json`.

The publication selection is explicit: every core manifest figure ID has at
least one image in `main.tex`, and all five WP-07 sensitivity PNGs are
included. The current r8 selection is 28 image paths, not every rendered PNG
variant. All three table-signature views (heatmap, spectrum, angular cut) are
shown. For the FPA gallery, the PDF includes expected electrons, the
validity/saturation layer, and the caller-declared detector-response curve;
dark-electron, noise-variance, and digitized-count maps remain in the gallery
manifest but are not embedded. The manuscript-integrity test enforces family
coverage and tracks included paths against these manifests; it does not
require every alternative view from a covered family to be embedded.

## WP-07 generated sensitivity evidence

`python scripts/generate_whitepaper_sensitivity.py` consumes
`fixtures/whitepaper/figure_cases_v1.json` and
`fixtures/whitepaper/sensitivity_cases_v1.json`; its inputs, implementation
sources, output hashes, command, runtime versions, and current Git state are
recorded in `generated/sensitivity/sensitivity_manifest.json`.

| Study | Artifacts | Evidence boundary |
| --- | --- | --- |
| Curved-integral ODE max-step comparison | `generated/sensitivity/curved_ode_refinement.png`, `curved_ode_refinement.csv`, `curved_ode_station_differences.csv` | Same synthetic problem and fixed requested output stations, compared with a tighter numerical reference. Dimensional endpoint balance residuals are checked against integrated constant ambient sources. Not an exact-error bound, an observed order, or general solver tolerance calibration. |
| Curved-integral closure/mixture OAT sensitivity | `generated/sensitivity/curved_integral_parameter_sensitivity.png`, `curved_integral_parameter_sensitivity.csv`, `curved_integral_parameter_station_differences.csv` | Constant-entrainment multipliers 0.5/1/2 and separate ±10% changes to source/ambient temperature, $c_p$, and $R$; six endpoint and 81-station observables use the same numerical controls. The declared ranges are design-screening brackets, not material bounds, a probability model, or physical validation; OAT omits interactions. |
| Gray source/absorption perturbation | `generated/sensitivity/gray_transfer_parameter_sensitivity.png`, `gray_transfer_parameter_sensitivity.csv` | Explicit emissivity and absorption multipliers passed through the actual ray-transfer provider; homogeneous transfer identity checked. The parameter grid is not a probability model or material uncertainty estimate. |
| Projected-area ray-grid refinement | `generated/sensitivity/gray_signature_sampling_sensitivity.png`, `gray_signature_sampling_sensitivity.csv` | 5, 9, 17, 33, and 65 midpoint samples per transverse dimension, compared to the finest tested grid with validity-mask changes retained. No spectral-grid refinement, radiometric accuracy, or asymptotic-order claim. |
| FPA wavelength quadrature | `generated/sensitivity/fpa_spectral_quadrature_sensitivity.png`, `fpa_spectral_quadrature_sensitivity.csv`, `fpa_spectral_quadrature_samples.csv` | Seven nested wavelength grids (3--129 nodes) compare the actual composite-trapezoid FPA operator with adaptive quadrature of the declared piecewise-smooth gray/detector interpolants. The observed order is approximately 2 for this synthetic case; every fixture ADC output is saturated at 4095 counts. This is not measured-detector validation or a universal spectral error estimate. |

`tests/src/products/test_whitepaper_sensitivity_workflow.py` runs the five
studies and verifies all manifest input/source/output hashes, row coverage,
the OAT nominal identity and analytic mass-flow response, transfer identities,
same-problem balance records, mask comparisons, FPA quadrature reference
coverage, the expected order range, and pre-generation Git-state capture. The
workflow module passes in both the current working tree and the isolated clean
snapshot. The test and generated cases remain synthetic/operator evidence;
they do not establish physical validation or a project release revision.

## WP-07 same-case MOC characteristic refinement

`docs/validation/moc_cj_uej_component_validation_v1.json` records one CJ--UEJ
source geometry and a fixed near-sonic adapter at characteristic counts
16/32/64 for the same underexpanded-fan/open-boundary/reflected-zone solver
path. The paper reports the centerline endpoint, open-boundary extent, and
maximum boundary radius, plus successive geometric differences; it does not
estimate a full-field error norm or observed order. The new regression in
`tests/src/validation/test_moc_cj_uej_component_validation.py` reruns the three
resolutions and checks their reported geometry and open/shock-closure states.
This is a reproducible same-case numerical diagnostic for the open lattice only.
The CJ source-state mismatch, assumed exit state, absent shock closure, and
not-accepted external comparison remain explicit blockers to a physical
first-cell or global-closure conclusion.

## Two-sided conservative residual corrector trace

`euler_two_sided_conservative_residual_solve.py` consumes the signed
mass/normal-momentum/tangential-momentum/energy residual at each front sample,
scales each family by its dimensional tolerance, proposes a front update, and
accepts only after an exact two-sided field re-solve and post-solve residual
measurement. The solver's RMS descent metric and four componentwise closure
gates are distinct. Its companion validator,
`moc_euler_two_sided_conservative_residual.py`, independently replays retained
updates, verifies front/field lineage, recomputes residual norms and directional
steps, and requires strict descent for each accepted recorded step. The
integration coverage is in five named cases in
`tests/src/models/moc/test_reflected_domain.py`: directional correction,
independent-audit requirement, active-channel shape correction, stationary
front-limit/no-promotion, and closure on the final budgeted step. Those five
focused cases pass in the current working tree.

The generated `moc-conservative-residual-history` figure pairs each signed
family maximum divided by its own tolerance with the scaled RMS descent metric
and the signed displacement along the prior front normal. It is regenerated
from the named test helper and records the full signed per-sample arrays,
request, solver/audit IDs, and open gates. This is one accepted update from a
test-derived nine-sample research case: RMS falls from 1885.439248 to
1885.437058 (relative decrease $1.16\times10^{-6}$), while the maximum
normal-momentum residual remains about $4.17\times10^3$ times tolerance. The
solver and independent audit both reach iteration limits; the audit does not
establish local consistency, global physical/canonical shock closure is false,
and promotion remains blocked. It is solver-path evidence only, not a general
convergence result or physical validation.

## Variable-entropy characteristic continuation trace

The bounded entropy-characteristic continuation, projection refinement,
shared-edge/interior-intersection remesh, and local closure composition are
implemented in the four modules cited in `main.tex`'s numerical MOC section.
The seven focused cases in
`tests/src/validation/test_moc_euler_entropy_characteristic_field.py` cover
alternating characteristic construction, independent audit, the projection
ladder, shared-edge and interior-row remesh, and local closure composition.
They pass in the current working tree. They establish local geometry,
topology, pressure/source lineage, and state transitions only: coarse
continuation and characteristic-remesh status can be locally audited while
their separate finite-volume Euler gate is false; the closure composer checks
that gate before using the remesh. The tested projection ladder can reduce
the scalar cell residual without solving a new characteristic net, so it is
not an observed-order study.

The paper also flags two mathematical limitations found in the implementation:
the cell residual norm combines unlike mass, momentum, and energy flux units
under a single scale, and the first reflected-axis `pressure_residual` combines
a log-pressure mismatch with raw state-component differences. Those quantities
must remain labeled implementation diagnostics, not dimensionally uniform
physical error bounds. The new `moc-entropy-continuation-projection-residual`
figure combines the seven-cell source band, a four-side barycentric projection,
and the tested $(1,4,12,16)$ projection ladder with its per-level independent
residual-gate states. In this deterministic test case the reported scalar falls
from 0.01812 to 0.005768 and crosses the implementation $10^{-2}$ threshold at
side count 12. The figure and JSON/CSV distinguish projection from solved
characteristic remeshing and preserve the local topology/lineage gates and
research-only status. This is neither an observed-order study nor a physical
error estimate because the scalar mixes unlike flux units; no physical
closure, external validation, or promotion is implied.

## Caustic, branch restart, and shock-remesh trace

The discrete caustic detector and one-sided seed live in
`models/moc/source_strip.py`; bounded family restart and explicit old/new
field selection are in `caustic_continuation.py`, `caustic_restart.py`, and
`caustic_bridge.py`. Local attached-shock/invariant compatibility and the
coupled shock/downstream-field remesh are in `caustic_shock.py` and
`caustic_remesh.py`; the bounded upstream Cauchy patch and the separate
constant-invariant terminal experiment are in `caustic_upstream_remesh.py`
and `caustic_terminal.py`.

The paper records the implementation's claim limits: the event is a bounded
opposite-edge intersection in a rejected quadrilateral, not a Jacobian-based
continuum fold test; each edge reconstructs its state independently and must
preserve its inferred characteristic invariant; branch choice is explicit;
and field gaps/overlaps do not trigger fallback or silent averaging. A
locally entropy-admissible attached-shock state is only a compatibility
candidate. Even the coupled shock/downstream remesh leaves ambient physical
closure separate. The simple-wave terminal path imposes a one-dimensional
constant-invariant trace and remains non-promotable despite its typed
normal-shock terminal.

Twenty-four focused cases pass across
`test_caustic_bridge.py`, `test_caustic_remesh.py`,
`test_caustic_terminal.py`, and `test_caustic_upstream_remesh.py`. They cover
explicit branch choice, exact event seams, bounded coverage, preserved gaps,
no-fallback sampling, coupled remesh, and open-terminal semantics. The
source-strip tests also pass. The canonical
`moc-caustic-shock-remesh` figure is generated by
`scripts/generate_whitepaper_figures.py --figures moc-caustic-shock-remesh` from
the named `test_solver_owned_simple_wave_reaches_open_typed_terminal` case in
`tests/src/models/moc/test_caustic_terminal.py` and its versioned case in
`fixtures/whitepaper/figure_cases_v1.json`. At the retained crossing, edge 1
has $M=2.952496$, $\theta=0.0625180$ rad, $p=58{,}477.96$ Pa and is selected
as upstream; edge 3 independently gives $M=3.030223$,
$\theta=0.1011703$ rad, $p=52{,}037.55$ Pa. Their reconstructed invariant
residuals are approximately $1.22\times10^{-12}$ and
$2.68\times10^{-12}$, respectively. The retained event lies at
$(x,r)=(0.6584202,0.0569707)$ m and crosses opposite edges 1 and 3 of the
rejected quadrilateral. The selected weak attached-shock branch has 16 points;
its maximum fitted angular residual is $1.169485\times10^{-3}$ rad. The
post-shock zone has 119 cells/120 nodes and the terminal normal-shock
downstream Mach is 0.467326. Local seam, prefix, mesh, and terminal tests pass,
but physical closure is false and chain promotion is blocked. The test imposes
a one-dimensional constant-invariant upstream simple-wave trace; its ten-state
incoming handoff comes from a separate test-constructed uniform
attached-shock reference field, not an observed physical flow. The figure
therefore documents one solver test path, not a continuum fold criterion or
validated plume solution. The integrated
`test_validation_report_retains_solver_generated_shock_and_chain_gates`
regression was rerun in isolation after an earlier interruption at 231
seconds; it passed in 359.70 seconds. This confirms report-level retention of
solver status and closure/promotion gates for the selected synthetic cases,
not physical field closure or external validation.

## Curved-integral adaptive integration and event trace

`curved_plume_solver.py` initializes the nine-component conserved state and
passes its coupled balance RHS to SciPy `solve_ivp`; closures for entrainment,
external force/energy, and caloric reconstruction are explicit interfaces.
The numerical workflow uses default RK45, scalar `rtol=1e-8` and
`atol=1e-10`, `max_step=inf`, and a uniform 201-station output request. All
27 tests across `test_curved_plume.py`,
`test_curved_plume_ambient.py`, `test_curved_plume_buoyancy.py`,
`test_curved_plume_entrainment.py`, and `test_curved_plume_geometry.py`
pass in the current working tree. They cover exact free-jet and crossflow
limits, source-term balances, precondition rejection, and the equilibrium
terminal event, as well as the distinct ambient, buoyancy, entrainment, and
swept-geometry operators.

The optional event is the first downward zero crossing of the maximum of
three threshold-normalized measures: exhaust-origin mass fraction,
temperature excess over ambient, and plume/ambient relative speed. Defaults
are respectively `1e-3`, `1 K`, and `0.5 m/s`; termination is disabled by
default. The solver appends the event state even when it falls between
requested output stations. The paper calls out two acceptance limits: a
single absolute tolerance acts on position, mass flow, momentum, power, and
tracer components with different units, and an uncaught RHS/closure exception
propagates rather than returning the result's `NUMERICAL_FAILURE` enum. The
unbounded default maximum step also provides no guarantee against missed
multiple event crossings. A same-problem max-step comparison is now generated
from the repository's constant-ambient synthetic case. It fixes the requested
output grid, records differences to a tighter numerical reference, and checks
the exact integrated balances for that constant-source case. The observed
differences are small and non-monotone; this is not a clean-checkout run, an
error/order bound, or evidence that the scalar mixed-unit absolute tolerance
is adequate for general states. The repository declares SciPy without a
version constraint; the current test environment uses 1.15.3.
For WP-07/08, pin the publication environment and cite the version-matched
official [RK45 reference](https://docs.scipy.org/doc/scipy-1.15.3/reference/generated/scipy.integrate.RK45.html)
for the local error scale and [solve_ivp reference](https://docs.scipy.org/doc/scipy-1.15.3/reference/generated/scipy.integrate.solve_ivp.html)
for event direction and missed multiple crossings per step.

## Geometry intersections, ray support, and swept-mesh trace

`geometry/ray_intervals.py` computes exact finite-cylinder intervals for
straight constant-radius supports and ordered unions of segment-maximum
capsules otherwise. The straight Gray provider rejects curved supports; the
separate `CurvedGrayRayTransferProvider` requires an explicit opt-in and uses
homogeneous optical spectra only. Fourteen focused cases pass across
`tests/src/geometry/test_ray_intervals.py`,
`tests/src/providers/test_gray_ray_transfer.py`, and
`tests/src/providers/test_curved_gray_ray_transfer.py`: exact center and
transverse chords, misses/tangencies, transform invariance, ordered capsule
coverage, the selected quarter-arc comparison, and provider gates.

The generated `ray-support-geometry` figure provides a canonical diagnostic
for the straight exact-cylinder case and varying-radius capsule-union case,
including declared ray windows, returned intervals, hit/miss, and the
configured tolerance. Its case, numeric rows, source identities, and support
policy are retained in the whitepaper artifacts; this does not establish
curved-support convergence.

The `intersection_tolerance_m` value is used by the implementation in
distance, dimensionless direction, and discriminant comparisons. It therefore
does not define a single unit-coherent geometric error bound. The quarter-arc
test only compares two refinement-pair changes and does not establish monotone
convergence or an error order.

The planar forward-ray/parabola solvers and polygon validator are in
`geometry/intersections.py` and `geometry/polygons.py`; the curved-plume
rotation-minimizing frame and ring mesh are in
`models/plume/curved_plume_geometry.py`. Twelve focused cases pass across
`tests/src/geometry/test_intersections.py`,
`tests/src/geometry/test_polygons.py`, and
`tests/src/models/plume/test_curved_plume_geometry.py`. The paper now states
the ray condition/forward gates, polynomial root policy, signed-area and
self-intersection checks, and ring/frame construction. It also records that
ray residuals are diagnostic rather than acceptance gates, polygon tolerance
mixes length and area quantities, and display-mesh tests do not prove a
manifold or non-self-intersecting continuous surface. The new
`planar-geometry-diagnostics` figure and its CSV/JSON use deterministic cases
aligned with `test_intersections.py` and `test_polygons.py`; solver statuses,
selected roots, rejected candidates, and tolerances are retained. The new
`curved-swept-mesh-frame` figure replays the 31-station setup from
`test_generate_curved_plume_mesh_uses_station_centerline_radius_and_tangent`.
It retains all 372 sampled ring vertices and 720 triangle indices, five
tangent/normal/binormal triad locations, and 31 rows of centerline/radius/frame
data. The maximum sampled radius difference is $5.55\times10^{-17}$ m, the
maximum ring-offset/tangent dot product is $2.19\times10^{-16}$ m, and the
maximum frame orthogonality residual is $6.39\times10^{-18}$. The complete
`test_curved_plume_geometry.py` module passes four tests, including separate
planar quarter-circle frame-continuity and rigid-rotation invariance checks.
These direct sampled checks do not establish continuous-surface topology or
bound interpolation error; the fixture is a synthetic solver case, not
physical/radiometric validation. The ray-support figure remains scoped to
`ray_intervals.py`.

## WP-08 manuscript build and release audit

The existing `docs/whitepaper/main.tex` compiles successfully with the built-in
LaTeX editor compiler. The current static source audit finds 58 unique labels
and 31 reference commands (24 unique targets), all resolved; all cited keys
exist in `references.bib`, and all 28 included image paths resolve under
`docs/whitepaper/`. The bibliography contains 14 entries, with the 14 unique
citation keys mapped in the crosswalk below. The previous r5 79-page review
copy is
`output/pdf/whitepaper-review-2026-10-21-r5.pdf`, built after adding the
Courant--Friedrichs characteristic/shock reference and updating the release-
gate pointer. The built-in compiler and external latexmk 4.80 / TeX Live 2023
build succeed; the final external log has no overfull/underfull boxes or
unresolved references/citations. Pages 11--12 and 78--79 were rendered and
checked at full resolution after the citation update; page 70 was also checked
after the release-copy pointer changed. All 79 r5 pages were inspected in four
contact sheets with no additional layout defects. The preceding r4 copy
received its separate full-page-range review; r5 changes are limited to the
cited mathematical paragraphs and bibliography/release-copy pointer. The r5
PDF SHA-256 is
`6f3cdbdca3a1127aaf542b49d8540af601515271b4b824a09119c43c2920cc40`.
That superseded copy represented the then-current uncommitted tree, not a
pinned release.

The previous r6 review copy is
`output/pdf/whitepaper-review-2026-10-21-r6.pdf`, an 81-page A4 build from the
uncommitted tree after documenting prescribed mission-time composition. The
built-in compiler succeeds; external latexmk 4.88 / TeX Live 2026 reports no
overfull/underfull boxes or unresolved references/citations. All 81 pages
were inspected in six contact sheets; pages 3, 6--7, and 75--81 also received
full-resolution inspection, with no layout defects found. Its SHA-256 is
`47aeb527dc0bbec6ca2c1411f8b1a6119dcf6db2936f956a81a3fea9267b5610`.
The focused mission-timeline suite passes 23 tests, and Rumdl passes on the
roadmap, evidence register, architecture map, and reproduction guide. The
review PDF represented the then-current uncommitted tree, not a pinned
release. `REPRODUCING.md` now includes an isolated
external `latexmk` build recipe and requires recording the TeX toolchain,
source revision, rendered-page review, and PDF checksum; it explicitly does
not present the Python artifact lock as a TeX or byte-identical-PDF lock.
The dependency-free `tests/test_whitepaper_tex_integrity.py` guard checks
unique labels and bibliography keys, referenced-label/citation resolution,
that every bibliography entry is cited, one-to-one citation-key coverage in
this literature crosswalk, generated-family and sensitivity-image coverage,
and included image paths; its three focused tests pass. The combined
manuscript-integrity and artifact workflow run passes eight tests with one
expected legacy-name deprecation warning. These static checks do not
replace the successful LaTeX compile or rendered-PDF inspection.

The r6 working-tree snapshot had 209 changed paths (78 modified and 131
untracked), with no staged paths; this includes the review PDFs, generated
artifact set, and whitepaper environment/reproduction files. The
reference-lock workflow tests and source/artifact hashes pass as described
above. This checkout is still not a pinned publication revision.
The isolated snapshot
`836f3c1a1bf8a31f090a0c00c2f23e44d72e3112` proves clean artifact generation,
but is not a project release commit or an approved publication revision. A
durable pin and final maturity audit remain open until the exact project
revision is reviewed and approved.

The previous r7 review copy is
`output/pdf/whitepaper-review-2026-10-21-r7.pdf`, an 82-page A4 build from the
then-current uncommitted tree. Its selected figures include all three
table-signature views (heatmap, spectrum, angular cut) and the FPA
detector-response curve; the low-information dark-electron, noise-variance,
and digitized-count maps remain available in the generated gallery but are
not embedded. The built-in editor compiler succeeds. External latexmk 4.88 /
TeX Live 2026 reports no LaTeX warnings, unresolved references, or unresolved
citations. All 82 pages were inspected in six contact sheets; pages 39, 43,
and 81--82 also received full-resolution inspection, with no placement,
clipping, or bibliography defects found. Its SHA-256 is
`bf32c7eb1b326f69e52504df540e3ddcfc202803bfb3811f3a6e2ca516000111`.
The r7 tree had 210 changed paths (78 modified and 132 untracked), with none
staged. Its PDF represented the uncommitted worktree, not a pinned publication
revision.

The previous r8 review copy is
`output/pdf/whitepaper-review-2026-10-21-r8.pdf`, an 83-page A4 build of the
then-current uncommitted manuscript. The existing editor compiler succeeds, and
external latexmk 4.88 / TeX Live 2026 reports no LaTeX, box, reference, or
citation warnings. All 83 pages were checked in seven contact sheets; page 40
(the new finite-window Voigt note), page 43 (the FPA figure), and pages 82--83
(appendix and references) were also inspected at full resolution. No clipping,
overlap, or bibliography layout defects were found. The added line-profile
caveat states that Voigt normalization is over the full wavelength axis while
the operator samples only the finite caller grid, without renormalizing or
estimating omitted-wing or grid-resolution error. Its SHA-256 is
`71ee362ad9ed38d57ff339c4542c6f6eaadaf14fef4685e652cb4065abdc9f9a`.
The r8 snapshot had 211 changed paths (78 modified and 133 untracked), none
staged.

The previous r9 review copy is
`output/pdf/whitepaper-review-2026-10-21-r9.pdf`, 83-page A4, SHA-256
`76fa8c6b5f9390b087d66686710c18a3b00c812a24f0fdddfa254bf001ab1dbf`. It
updates the release-gates paragraph's stale self-reference from r6 to r9.
The built-in editor compiler and external latexmk 4.88 / TeX Live 2026 succeed;
the final log contains no LaTeX, box, reference, or citation warnings.
Extracted text differs from r8 only in that filename. Pages 73--74 were
re-rendered and visually checked at full resolution; unchanged pages retain
the prior complete 83-page r8 inspection. No layout defects were found.
The six whitepaper integrity tests pass, including repository-path resolution
for source/test/fixture/script/doc/artifact citations and intentional wildcard
patterns, plus generated source-index freshness.

The previous r10 review copy was
`output/pdf/whitepaper-review-2026-10-21-r10.pdf`, 83-page A4, SHA-256
`c89c03a5e1e3527e8047cf54d7b4308a5920eabfbf354d598fb0b3bdf4fed745`. It
adds the generated exhaustive source index to the manuscript appendix and
updates the release-gate self-reference. The built-in editor compiler and
external latexmk 4.88 / TeX Live 2026 succeed with no LaTeX, box, reference,
or citation warnings. Pages 81--83 were visually checked at full resolution:
the new paragraph fits and appendix/bibliography flow remains readable.
Unchanged pages retain the complete r8 visual inspection; the r9-specific
pages also received their own full-resolution review. The generated index
lists 383 Python modules and one YAML resource from the live tree, grouped for
navigation and summarized from module docstrings; it makes no semantic-review
or test-coverage claim.

The previous r11 review copy was
`output/pdf/whitepaper-review-2026-10-21-r11.pdf`, an 83-page A4 build with
SHA-256
`e3ad9bc1aefae8019bedc94ea8a4489076cd2114efad66a2fbb7867b609ad467`. It
retains the exhaustive source-index appendix and updates the release-gate
self-reference. Every one of the 383 indexed Python modules now has a concise
module docstring; the integrity regression rejects a missing module summary.
The source-index freshness check passes; Ruff passes on `src`, `tests`, and
`scripts`; Rumdl passes on the five whitepaper Markdown files; and the
figure/sensitivity/manuscript-integrity batch passes 11 tests with one
expected legacy-name deprecation warning. The built-in editor compiler and
external latexmk 4.80 / TeX Live 2023 build succeed, with no LaTeX, box,
citation, or reference warnings in the final external log. Pages 73 and
80--82 were rendered and visually checked at full resolution; the updated
release pointer, source-index description, appendix table, and bibliography
flow are legible without clipping. Unchanged pages retain the prior full r8
review and the targeted r9/r10 checks. The build remains a review copy of a
broadly uncommitted worktree, not an approved or pinned publication revision.

The previous r12 review copy is
`output/pdf/whitepaper-review-2026-10-21-r12.pdf`, an 83-page A4 build with
SHA-256
`d47f6cd89493ab7ae0b25aabc76e2d69ff78e0059190283b5a9f87c48f45e51e`. It
removes the stale future-tense lane-summary sentence and points the release
gate to R12. The built-in editor compiler and external latexmk 4.80 / TeX Live
2023 build succeed; the final external log contains no LaTeX, box, citation,
or reference warnings. Page 4 was rendered at full resolution; the revised
status sentence fits above the lane table without clipping. The unchanged
pages retain the complete r8 review and targeted r9--r11 page checks. This is
still a review PDF built from a broadly uncommitted working tree, not a pinned
or user-approved publication artifact.

The previous r13 review copy is
`output/pdf/whitepaper-review-2026-10-21-r13.pdf`, an 83-page A4 build with
SHA-256
`fc2c8698f3710b511f088642954e4073d43f98115984d567afe17edf596bd15e`. It
updates stale figure-coverage guidance to match included artifacts, clarifies
the paper-specific unified artifact build, changes the MOC summary to present
tense, and updates the release-gate self-reference. The built-in editor
compiler and external latexmk 4.80 / TeX Live 2023 build succeed; the final
external log has no LaTeX, box, citation, or reference warnings. Pages 27 and
73 were rendered and visually checked at full resolution. The unchanged pages
retain the prior full r8 review and targeted r9--r12 checks. This remains a
review copy from a broadly uncommitted working tree, not a pinned or
user-approved publication artifact.

The previous r14 review copy is
`output/pdf/whitepaper-review-2026-10-21-r14.pdf`, an 83-page A4 build with
SHA-256
`71aafc2c451e5cfd6ce0679fab3240a1d97569dcd806e3bfb3ad569915233bb8`. It adds
a direct link to the digitized 1904 primary volume for Prandtl's cited article
and updates the evidence crosswalk and release-gate self-reference. The
built-in editor compiler and external latexmk 4.80 / TeX Live 2023 build
succeed; the final external log has no LaTeX, box, citation, or reference
warnings. Pages 73 and 82--83 were rendered and visually checked at full
resolution. Unchanged pages retain the prior full r8 review and targeted
r9--r13 checks. This remains a review copy from a broadly uncommitted working
tree, not a pinned or user-approved publication artifact.

The previous r15 review copy is
`output/pdf/whitepaper-review-2026-10-21-r15.pdf`, an 83-page A4 build with
SHA-256
`d46650f852d598686d16f6f7731a3f761d1c284432f2aaedd8cfb3dc59180828`. It
adds explicit SI units for gray-transfer spectral radiance, absorption,
length, wavelength, optical depth, and transmission, and states the Planck
source's implemented emissivity range. The built-in editor compiler and
external latexmk 4.80 / TeX Live 2023 build succeed; the final external log
has no LaTeX, box, citation, or reference warnings. Pages 31 and 35--37 were
rendered and visually checked at full resolution. The unchanged pages retain
the prior full r8 review and targeted r9--r14 checks. This remains a review
copy from a broadly uncommitted working tree, not a pinned or user-approved
publication artifact.

The current r16 review copy is
`output/pdf/whitepaper-review-2026-10-21-r16.pdf`, an 83-page A4 build with
SHA-256
`ba0fd0fa308b4f872e66f78495496c77c261bd416697a3b606a3bfd0befb38c4`. It
adds the gray-gas transfer derivation from the no-scattering transfer ODE
through its integrating-factor solution, optical depth, transmittance, and
source-radiance contribution, with explicit units and wavelength/propagation
length distinction. The built-in editor compiler and external latexmk 4.80 /
TeX Live 2023 build succeed with no LaTeX, box, citation, or reference
warnings. Pages 31 and 34--37 were rendered and visually checked; the new
derivation and neighboring ray-transfer equations and figure remain legible
without clipping. The targeted gray-transfer suite passes 31 tests. This
remains a review copy from a broadly uncommitted working tree, not a pinned or
release-approved publication artifact. On 2026-10-21, the user reviewed R16
and accepted its content and layout; this does not select a source revision or
approve release. A fresh current-tree run of the figure workflow, sensitivity
workflow, and manuscript-integrity suites passes 12 tests in 76.20 seconds,
with one expected legacy-name deprecation warning.

The line-profile integration limit is also explicit in the evidence boundary:
`radiation/lines.py` evaluates normalized Voigt values only on the declared
finite wavelength axis; a narrow band can omit wings and a coarse grid can
underresolve a core. No captured-area or spectral-discretization estimate is
produced, so subsequent band/FPA results inherit this caller-owned sampling
choice. The LTE and cross-section inputs remain caller supplied; this is not
spectroscopic or external-radiometry validation.

The planar polygon Euler residual in Section~\ref{sec:euler-field} was checked
against `validation/moc_euler.py::_cell_flux_residual` and its audit caller.
The orientation-aware outward normal, endpoint trapezoid, four-component
Euclidean residual, max-one/infinity-norm scale, and default `1e-2` cell
diagnostic threshold agree with the implementation; the separate shock-jump
threshold defaults to `1e-8`. The full `test_moc_euler.py` module passes 19
tests, including a new parameterized square-cell regression that checks the
hand-computed `2/13` and `0.05` normalized residuals and reversed-vertex
orientation invariance. Existing field-level tests cover finite retention,
open-field rejection, and a refinement trend. This source and test audit found
no equation mismatch; the local residual checks do not claim global Euler
closure.

The planar residual and architecture census regressions were added after r8
and before r9. The source-path audit also found and corrected the stale review
PDF reference; the repository-path guard now accepts globs only when they
resolve to at least one existing path. A generated source-index freshness test
was added after r9. The combined figure/sensitivity workflow and six-test
integrity suite passes 11 tests in 97.37 seconds, with one expected legacy
plume API deprecation warning. Workflow tests regenerate into temporary
directories and verify declared source/artifact hashes; this does not replace
the earlier isolated clean-snapshot replay or pin a publication commit.
Rebuild and re-audit against the user's selected exact revision after review.

## Cross-cutting open evidence

1. The repository's release ledger keeps `release_ready` false and distinguishes
   local/synthetic checks from external validation. Preserve that boundary in
   the abstract, captions, and conclusions.
2. Some validation reports are component diagnostics, not accepted
   provider-level comparisons. In particular, do not convert the MOC diagnostic
   RMSE, a synthetic gray signature, or synthetic FPA counts into a validated
   product claim.
3. The current paper represents all nineteen core generated figure IDs using
   selected views, plus all five WP-07 sensitivity PNGs, with source-bound
   manifests and backing tables. It does not embed every alternate table-
   signature/FPA gallery image; see the explicit publication-selection note
   above. The final release audit must still check each referenced artifact
   hash and its
   rendered PDF placement; optional research-lane figures remain omitted when
   solver-owned data or closure is unavailable.
4. This audit does not pin a Git commit or test-run report. The final paper
   snapshot must do so and re-run the cited tests against that exact revision.
   The current review PDF is not that snapshot; user review and exact revision
   selection remain open. Rebuild and inspect the PDF again if the selected
   release revision differs from this working tree.
5. The fourteen bibliography entries are mapped to manuscript claims below;
   publication metadata and direct DOI/institutional records have been
   checked for the current working tree. Recheck the crosswalk against the
   pinned release snapshot; literature sources explain context/equations but
   do not establish that this implementation conforms or is validated.

## WP-08 literature crosswalk

| Source and record | Manuscript use | Boundary on the claim |
| --- | --- | --- |
| Ames Research Staff (`ames1953compressible`), NACA Report 1135; [NASA NTRS](https://ntrs.nasa.gov/archive/nasa/casi.ntrs.nasa.gov/19930091059.pdf) | Perfect-gas isentropic, nozzle, Prandtl--Meyer, and shock relations | Standard relation reference; does not validate the repository's zone construction or MOC implementation. |
| Courant and Friedrichs (`courant1948supersonic`; 1948; [Springer publisher record](https://link.springer.com/book/9780387902326)) | Mathematical theory of compressible characteristics, simple waves, and shock discontinuities | Foundational theory context; it does not establish that the repository's research lane achieves global closure or matches physical exhaust-plume behavior. |
| Prandtl (`prandtl1904waves`; 1904; [digitized original volume 5](https://archive.org/details/PhysikalischeZeitschrift_20181205)), Pack (`pack1950wavelength`; 1950; [Oxford Academic](https://academic.oup.com/qjmam/article-abstract/3/2/173/1942101)), Powell (`powell2010celllength`; 2010; [SAGE](https://journals.sagepub.com/doi/10.1260/1475-472X.9.1-2.207)) | Circular supersonic jet cell-spacing comparison and coefficient history | The digitized 1904 volume and Powell's publisher-hosted reference list support the primary article's year, volume, and pages. The code's legacy name is `prandtl_pack_first_cell_spacing`, but its default 1.306 is Prandtl's approximation, not Pack's commonly reported 1.22 refinement; none establishes exhaust-plume accuracy. |
| Planck (`planck1901spectrum`; 1901; [Wiley](https://onlinelibrary.wiley.com/doi/10.1002/andp.19013090310)), Mohr et al. (`mohr2025codata`; 2025; [NIST/AIP DOI](https://doi.org/10.1063/5.0279860)) | Blackbody wavelength spectrum and exact SI constants | Supports the source law/constants only; emissivity and gas absorption remain caller-bound. |
| Chandrasekhar (`chandrasekhar1950radiative`; 1950; [bibliographic record](https://obnb.uk/p6968070-radiative-transfer)) | Formal solution for homogeneous scalar radiative transfer | General radiative-transfer reference; repository-specific segment order and interfaces remain code/test claims. |
| Morton, Taylor, and Turner (`morton1956plume`; 1956; [Royal Society DOI](https://doi.org/10.1098/rspa.1956.0011)); Ricou and Spalding (`ricou1961entrainment`; 1961; [Cambridge Core](https://www.cambridge.org/core/journals/journal-of-fluid-mechanics/article/abs/measurements-of-entrainment-by-axisymmetrical-turbulent-jets/73EEC5773E9A7ABBF18FF4F7DB2FEE09)) | Contrasting plume/jet entrainment theory and measurements | Different assumptions and flow regimes; cited expressly as context, not derivation or validation of the coded exhaust closure. |
| Voigt (`voigt1912lines`; 1912; [Bavarian Academy](https://publikationen.badw.de/de/003395768)); Gordon et al. (`gordon2026hitran`; 2026; [HITRAN2024 article](https://doi.org/10.1016/j.jqsrt.2026.109807)) | Voigt line-shape context and an example of a modern spectroscopic database | The repository accepts explicit synthetic/caller-bound line parameters and does not bundle HITRAN data or validate spectroscopy. |
| SciPy v1.15.3 API documentation (`scipy1153solveivp`; versioned [`solve_ivp`](https://docs.scipy.org/doc/scipy-1.15.3/reference/generated/scipy.integrate.solve_ivp.html)) | RK45 tolerance and event-detection semantics | The figure and sensitivity manifests record SciPy 1.15.3 and the dedicated paper lock pins it for this reference artifact environment, matching the cited API. `pyproject.toml` intentionally leaves SciPy unbounded for general installs; this lock does not pin the publication source revision or OS rendering stack. |
| Dormand and Prince (`dormand1980embedded`; 1980; [DOI](https://doi.org/10.1016/0771-050X(80)90013-3)) | Embedded fifth/fourth-order Runge--Kutta pair underlying the documented RK45 method | Supports the numerical method family, not the version-specific software behavior or the plume model physical accuracy. |

This source-to-claim map is not a comprehensive literature review. The
scientific references and current software/API reference are distinguished
from implementation tests, generated fixtures, and independent physical
validation throughout the manuscript.

## WP-01 outcome

Major subsystem claims now have an implementation/test/validation/artifact
anchor or an explicit evidence gap. The main LaTeX appendix provides the
equation-to-code/test crosswalk; this register adds interface, maturity,
external-evidence, and figure-coverage boundaries. Revalidate both against the
release snapshot during WP-08. The current architecture census also matches
the live source tree: 391 Python modules and one YAML resource, including the
documented package, model-subpackage, and validation-prefix breakdowns. Its
regression checks counts only, not per-file meaning or coverage. The generated
`docs/whitepaper/source_index.md` enumerates every Python module and packaged
YAML resource; it uses first-line module-docstring summaries, and each of the
391 modules now has a concise module-level description. Its freshness check
is navigation evidence, not semantic review or test coverage. This pass added
module docstrings to 12 previously undocumented modules and replaced several
metadata-only or generic summary lines with role descriptions; a regression
now rejects an index containing any missing module summary or known
missing-docstring, author, reference, or generic boilerplate first line. The
`util` package-root summary now names its helper groups. This remains
navigation evidence rather than a semantic audit.
