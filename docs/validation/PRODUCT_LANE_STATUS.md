# Product-lane acceptance status

Use the [coverage matrix and master roadmap](../product_suite_master_plan_v1.md)
for the unified candidate. This ledger retains provider-specific checks and
earlier data recovery results. Recheck the archives and provider assets for
each release candidate.

## Current lanes

| Lane | Provider/product | Local evidence | External evidence | Claim ceiling |
| --- | --- | --- | --- | --- |
| `planar-moc-primitives-v1` | `plume.visual.planar-moc` -> `plume.visual.sectioned-tube@1` | Research-only lifecycle, retained planar field envelope, and claim-ceiling checks pass alongside the existing MOC diagnostic evidence | CJ-UEJ MOC diagnostic quantifies 10/19 centerline points (RMSE 0.06577) but remains not accepted; the 9-sample reflected-field closure fails independent total-pressure transport along shock-origin paths and the tangent ambient boundary (`1.18946e-6` log residual versus `1e-8`); production shock fitting, disjoint closure evidence, and provider-specific external validation remain pending | Research-only illustrative planar visualization; no production VIS/SIG/RAY/FPA claim |
| `axisymmetric-rotational-moc-research-v1` | `plume.axisymmetric-nozzle-startline` -> open meridional research field | Source-bound radial startline contract, axisymmetric characteristic update, and bounded connected-open-mesh marcher remain explicitly non-promotable; THX5 and Eggers datasets are staged with source hashes and separate measurement channels | The THX5 parser reports 236,924 PIV rows and nine Raman stations per channel; its nearest plane to x/D=1 is x/D=1.0061437. The new Eggers reader verifies both tables and preserves all 30 exact profile stations and source row order. The x/R=0 profile still lacks r=0 and radial velocity, includes a subsonic outer layer, and has no pointwise uncertainty. Neither source has a matched model/operator comparison. See the [THX5 intake](nasa_thx5_measurement_intake_v1.json), [Eggers candidate record](nasa_eggers_mach222_validation_candidate_v1.json), and [Eggers measurement intake](nasa_eggers_measurement_intake_v1.json) | Research-only axisymmetric open flow; no physical-source admission, responsive shock, production Visualization, Signature, ray-transfer, or FPA claim |
| `planar-moc-gray-transfer-v1` | `plume.planar-moc-gray-ray-transfer` -> `plume.optical.spectral-ray-transfer@1` | Cell-wise polygon intersections, wavelength interpolation, ordered gray segment composition, planar miss/out-of-plane masks, explicit slice-depth area weights, and Signature lineage pass local checks | Provider-bound planar ray/path comparison and external spectral evidence remain pending | Research-only gray transfer through a retained 2-D planar-MOC slice with caller-supplied per-cell optics and extrusion depth; no resolved 3-D, chemistry, detector, FPA, or external-validation claim |
| `shock-cell-basic-v1` | `plume.straight-analytical` and `plume.shock-cell-analytical` -> `plume.visual.sectioned-tube@1` | Both bounded visual providers pass contract, deterministic-serialization, conformance, finite/positive geometry, straight-axis, arc/extent, channel-shape, and claim-ceiling checks | Corpus structure is verified; provider-specific benchmark/operator comparison remains pending | Engineering-approximate straight visual geometry and named features only; no spectral, ray, detector, mixing, or curved-flow claim |
| `shock-cell-reduced-order-v1` | `plume.shock-train-reduced-order` -> `plume.visual.sectioned-tube@1` | Explicit calibration, physical-versus-safety termination, reduced-order geometry labels, visual-only capability, and canonical conformance checks pass | CJ-UEJ archive is verified; the same-phase pressure-extrema spacing operator is diagnostic-only, and the closure calibration/validation split remains blocked | Experimental visual envelope only; downstream cells are scaled reduced-order geometry; no resolved MOC, spectral, ray, detector, or FPA claim |
| `signature-table-mvp-v1` | `signature.table-lookup` -> `plume.signature.spectral-radiant-intensity@1` | Table shape, interpolation, no-extrapolation, fixed-angle exact-only tables, time-axis, partial-result, reproducible fixture digest, measurement-space mismatch guard, explicit LTE line-source and caller-bound LTE population bridge, provenance, and conformance tests | Pending a verified source asset and intrinsic-signature evidence | Versioned table/interpolation and caller-bound LTE line-source/population spectral engineering only; no reactions, non-LTE inference, geometry, ray field, atmosphere, optics, or detector claim |
| `washed-integral-v1` | `plume.visual.curved-integral` -> `plume.visual.sectioned-tube@1` | Canonical lifecycle, snapshot, curved sectioned-tube output, claim ceiling, and conformance tests pass | Provider-specific benchmark/operator comparison and curved-flow validation remain pending | Engineering-approximate curved visual geometry only; no spectral, ray, detector, or FPA claim |
| `optical-transfer-v1` | `plume.gray-ray-transfer` -> `plume.optical.spectral-ray-transfer@1` | Exact finite-cylinder intervals, homogeneous and piecewise-axial slab/chord transfer, layer separation, miss semantics, and analytic/refinement checks | External sensor/path comparisons remain pending; gray analytic evidence is not corpus validation | Homogeneous or piecewise-axial gray transfer through a straight support only; no chemistry, atmosphere, detector, or FPA claim |
| `curved-optical-transfer-v1` | `plume.curved-gray-ray-transfer` -> `plume.optical.spectral-ray-transfer@1` | Curved sectioned-support path intersections and homogeneous gray segment composition pass local provider checks | Curved path/operator comparison and external validation remain pending | Gray engineering transfer through conservative piecewise capsule supports only; no resolved curved-flow radiation or detector claim |
| `focal-plane-array-v1` | No provider; locally tested downstream adapters and evaluation gallery | Ideal-pinhole and bounded Brown-Conrady mappings, ray-to-pixel expected-electron integration, deterministic ADC expectation, and seeded Poisson-plus-Gaussian samples pass local checks; exact-image/sample-bound static and offline interactive views expose raw/stored/measured samples and separate full-well/ADC masks; gallery artifacts carry SHA-256 digests | Recovered corpus and alignment archive are hash-verified, but the corpus has no FPA observation members; camera calibration, calibrated full-well/nonlinearity characterization, and calibrated detector observations are not admitted | Synthetic detector samples are engineering fixtures only; no calibrated or externally validated FPA image, detector-count/noise model, or detection claim |

The local optical evidence is recorded in
[`optical_transfer_validation_v1.json`](optical_transfer_validation_v1.json).
It is deliberately limited to the exact straight-cylinder gray-transfer
provider. The earlier curved-support report recorded four nonmonotonic
path lengths. The current six-level check compares each to the analytic
reference. The final absolute error at 65 sections is 3.44e-5 m, within the
1e-4 m tolerance. This remains a local geometric diagnostic. The original
release report and its source identity are preserved.

The cross-cutting CHEM-0 source-property primitive is locally verified in
`tests/src/models/gas/test_frozen_mixture.py`. It preserves explicit species
and composition basis, supports constant or bounded tabulated `c_p(T)`, and
checks composition round trips, mixture `R/c_p/c_v/gamma`, density, enthalpy,
and bounded enthalpy inversion. This is property evidence only: the primitive
is not a chemistry or Signature provider. Its derived state can now be bound
to the explicit LTE line-source and caller-bound population bridge for
source-temperature, composition, and population provenance. Transition
cross-sections and partition functions remain caller-owned; reactions,
non-LTE closure, inferred spectroscopy, and external validation remain out of
scope. This does not change any product lane's claim ceiling or release status.

For the open P2 mixed-regime seam, the coupled request now also exposes an
independently audited scalar transonic/normal-shock pressure reference. It
quantifies the supersonic pre-shock Mach and total-pressure loss needed to
reach a target below the isentropic subsonic bound, but it does not place a
transition in the 2-D mesh or promote a physical shock cell.  The coupled
field result now retains both that transition reference and its scalar audit;
the independent coupled-field audit checks their exact control-section
lineage.  This improves traceability without changing the research-only claim
ceiling.

The global coupled candidate now also retains the independently measured
solver-owned variable-entropy/mixed-regime boundary reference that is bound to
the exact global closure request.  The report verifies request and closure
identity and exposes a separate research-reference status.  This reference is
not consumed as the coupled-Euler boundary condition and does not change the
open canonical reflected-field, refinement, physical-length, or external
validation gates.

The independent streamline-pressure audit now checks both shock-origin paths
through the bounded MOC field and total-pressure conservation along its
tangent ambient boundary. On the 9-sample fixture, both transport checks fail
at `1.18946e-6` log pressure against `1e-8`, while the local boundary/source
lineage audit passes. The closure remains available for research and its
separate production-promotion gate remains false; this evidence does not
qualify the planar-MOC lane for Signature, ray, or FPA promotion.

The cross-product operator evidence is recorded in
[`ray_signature_consistency_v1.json`](ray_signature_consistency_v1.json). It
validates synthetic projected-area summation, ray misses, wavelength-grid
identity, and parent snapshot lineage. It is an adapted, gray-approximate
signature result and remains below the external-validation claim ceiling. The
historical expected-value FPA boundary evidence is recorded in
[`fpa_boundary_validation_v1.json`](fpa_boundary_validation_v1.json); the
downstream lane has no provider ID. The current seeded-noise extension is
recorded separately in
[`fpa_noise_sampling_validation_v1.json`](fpa_noise_sampling_validation_v1.json).
The deterministic
`op.sensor.fpa-pixel-detector` and `op.sensor.fpa-digitization` are validated on
a synthetic ray fixture. Seeded
`op.sensor.fpa-noise-realization` samples Poisson photo-plus-dark charge and
additive Gaussian residual noise from the expected image; its digitized sample
retains the source-image and sample digests. An optional integer full-well
capacity now clips stored charge and retains a detector-saturation mask
distinct from the ADC rail mask; the sampled result retains the full-well
setting and both masks. Tests check repeatability, the full-well boundary,
mask lineage, and the declared mean/variance behavior. This is software
sampling evidence only: the NumPy version and generator are recorded, but
full-well calibration, blooming, nonlinearity, calibrated noise, real camera
measurements, and detection remain outside the claim. See
[`fpa_full_well_validation_v1.json`](fpa_full_well_validation_v1.json). The
lane makes no externally validated image or measured detector-count claim.

The FPA visualization/readiness record is preserved in
[`fpa_visualization_readiness_v1.json`](fpa_visualization_readiness_v1.json).
It makes the future detector-pixel-count measurement operator and required
camera/detector metadata explicit, while keeping the recovered corpus's lack
of FPA observation data as a blocker. A static or interactive FPA gallery is
an evaluation surface over deterministic outputs and optional seeded synthetic
samples, not an external validation result. The sample-view schemas, exact
image/sample digest bindings, rendered mask review, and artifact hashes are
recorded in
[`fpa_sample_visualization_validation_v1.json`](fpa_sample_visualization_validation_v1.json).

The branch-level quality and release freeze is recorded in
[`release_freeze_v1.json`](release_freeze_v1.json). It is a local completion
candidate, not an external-validation release: `release_ready` remains false.

The basic flow providers advertise Visualization only. A separate
`evaluate_model_signature` composition may consume their standardized support
with an explicit caller-owned gray or LTE line profile and return a
non-production Signature study; it does not change the provider capability or
make that far-field result an FPA input. The independent ray-to-signature
adapter consumes a resolved ray result without changing either upstream
provider. Cross-fidelity comparisons produce residual reports and do not
modify the basic provider's configuration, training data, or claim ceiling.

## Release gates

The completion branch cannot call a lane externally validated until all of the
following are true:

1. The referenced archive is present, its SHA-256 digest matches
   `corpus_intake_manifest_v1.json`, its license and retrieval provenance are
   recorded, and the archive passes the safe ZIP intake check.
2. Each claim names a benchmark, product, measurement operator, metric,
   applicability domain, uncertainty treatment, provenance, limitation, and
   evidence role.
3. VIS and SIG run their own provider-specific acceptance suites. Shared API
   conformance is necessary but is not product evidence by itself.
4. A ray/FPA claim additionally passes the cross-product operator checks for
   ray misses, support containment, spectral/band consistency, and snapshot
   lineage. The shock-cell provider cannot satisfy these gates by supplying
   geometry alone.

The recovered Version 8 and separate alignment archives now satisfy the
integrity gate. Repository fixtures and regression tests remain engineering
evidence, not experimental validation; the exact external operator namespace
remains distinct, while provider-specific comparisons, source/member rights,
and missing FPA observations still block external claims.

**Current report note — 2026-12-12:** the checked-in
[`moc_primitive_validation_v1.json`](moc_primitive_validation_v1.json) below
is a historical candidate report. The latest dirty-tree diagnostic is
[`moc_primitive_validation_candidate_2026-12-12.json`](moc_primitive_validation_candidate_2026-12-12.json)
with its compressed full trace at
[`moc_primitive_validation_candidate_2026-12-12.json.gz`](moc_primitive_validation_candidate_2026-12-12.json.gz).
It records 72 cases, 46 failure/diagnostic records, and
`moc-foundation-gate-failed`; source admission and low-fidelity promotion
remain false. See the [master roadmap](../product_suite_master_plan_v1.md)
for the next physical-source packet.

The [caustic branch refinement screen](moc_caustic_branch_refinement_candidate_v1.json)
adds 12 planar research cases across M=1.9/2.0 and 8–256 source samples. Both
event edges are C−, and the finite-resolution edge pair's direct jump residuals
shrink under refinement. Linear inverse-count fits estimate the caustic locus,
with all-count and finest-three locations agreeing within 0.00017 m axially
and 0.000009 m radially. The edge-separation extrapolation is consistent with
a zero-strength onset, but is not an error bound or shock solution. This does
not close the caustic support gap or admit a source.

The standalone planar-MOC foundation baseline is recorded in
[`moc_primitive_validation_v1.json`](moc_primitive_validation_v1.json). Its
reflected characteristic zone now has explicit connected one-perimeter mesh
evidence, the shock candidate records total-pressure loss, and a separate
prescribed-boundary C- continuation reaches the symmetry line. The validation
record also runs a solver-generated marched attached-shock reference with
closed-field and 9/17/33-sample refinement diagnostics, plus a three-cell
solver-generated chain reference and a three-cell prescribed-boundary planner
mock that check terminal-trace consumption and monotonic total-pressure
handoff; the typed normal-shock chain-stop probe also records its planner
handoff before physical termination. The reflected-zone shock probe is
domain-bounded and records the
expected upstream-field failure when the candidate shock exits that lattice;
the source-strip continuation extends that diagnostic domain under an explicit
constant-`K+` simple-wave assumption, but the separate boundary-trace
extension remains diagnostic-only. The report also records a terminal
source-window attempt after the full continuation reaches a characteristic
caustic, plus a bracketed constant-invariant shock closure attempt; the
canonical bracket does not straddle a centerline closure and is not promoted.
The same report also remeasures the solver-owned quasi-one-dimensional
free-boundary reference at declared 5/7/9 resolutions. Its fixed seam,
parameter, perimeter, scalar-root, mass-flow, and outlet-height gates pass,
while the rising embedded 2-D divergence diagnostic keeps the evidence
explicitly research-only and blocks chain promotion.
The latest caustic report additionally executes the solver-owned constant-
invariant simple-wave terminal lane: it verifies the exact event state,
attached-shock prefix, open post-shock zone, typed subsonic terminal, and the
one-step planner's exact incoming handoff. That lane remains explicitly
non-promotable until the physical caustic remesh and mixed-regime perimeter
are solved.
The reflected-zone shock entry point now drives the attached-shock march from
the solved reflected state/pressure callbacks and independently reports the
first outside-domain sample; the canonical attempt is expected to stop there,
so no continued cell is promoted from that result.
The caustic validation also adapts its converged old-family/restarted-family
bridge to the generic bounded upstream-source contract. The adapter preserves
one-sided branch selection and returns no state or pressure across the measured
gap; it is solver-owned research plumbing and does not promote an open caustic
band or expand the planar-MOC claim ceiling. A separate validation probe now
also covers an explicit centerline-conditioned Cauchy remesh and its one-step
shock-chain boundary; it passes the bounded source/topology and typed
upstream-field-stop checks while the canonical outer trace and physical closure
remain pending.
The same research lane now has a multi-cell sequence planner: the first
continued cell consumes the initial bounded remesh, and every later cell must
receive a distinct solver-produced remesh from the exact preceding handoff.
Remesh/source-strip reuse, missing providers, and upstream events become typed
non-physical boundaries; this does not promote the Cauchy lane or alter the
fast visualization/reference providers.
Later remesh requests must now also echo the exact incoming state/total-pressure
handoff; absent or changed provenance is rejected before a source domain can
be reused.
The committed validation report now records a three-cell research-only
sequence audit with two accepted remesh domains and a typed reuse stop; it does
not claim a physical caustic shock chain or provider readiness.
The latest report also exercises the explicit reflected-domain Cauchy remesh:
the prior single ``C-`` front is retained only as a reflection anchor, a new
outer source curve is required, exact handoff provenance is checked for the
fresh-domain sequence, and the bounded result remains research-only.
The same remesh now has an independent ``op.moc.reflected-domain-remesh``
measurement operator. It rechecks the raw incoming trace, polarity, reflection
seam, source rows, scalar pressure lineage, mesh topology, and bounded state
sampling, including the typed single-front reuse rejection. A passing audit is
still non-production: physical closure, canonical mixed-regime continuation,
and external validation remain open.
The same validation report now exercises a bounded scalar ambient-pressure
shoot against the actual post-shock outer perimeter. Its synthetic pressure
coordinate reaches a candidate root but the independent streamline-tangency
gate rejects it, while the reflected-zone adapter stops at the first missing
upstream sample. Neither bounded result is promoted to a physical cell.
The same report now runs the independent MOC shock-cell geometry and chain
operators over the prescribed field, solver-generated reference, and
three-cell planner mock. Those operators verify explicit perimeter topology,
geometry metrics, and supplied shock total-pressure loss, but they do not
create external observations or promote any fixture to a validated physical
cell.
The caustic continuation report also verifies the exact one-sided seed-to-new-
family-band anchor and carries a typed non-physical
``characteristic-caustic`` decision when the old-family bridge and
shock/entropy closure are absent. A family-band assembly failure is surfaced
as a restart failure rather than a successful open-boundary handoff. This is
continued-chain bookkeeping evidence, not physical first-cell closure.
The planner wrapper now records each exact post-shock handoff as a separate
planning step for both the reusable prescribed-boundary mock and the
solver-generated chain reference, and the terminal composite emits a mixed-regime perimeter
request carrying the scalar shock seam without inferring geometry from the
open supersonic zone. The callback-owned closure gate now rejects a missing or
mismatched subsonic field before attachment. Both additions remain
research-lane contracts. The terminal-reflection-patch chain adapter also
records the exact outgoing ``C-`` handoff as it enters the next shock solve and
the canonical validation case ends at the verified normal-shock decision
without appending a synthetic cell. The first-cell composite now joins the
strip and reflection patch into a measurable closed supersonic topology with
explicit shock/ambient/centerline/outgoing-trace edges, while retaining the
non-production closure and promotion gates.
The composite also emits a typed `OPEN_PHYSICAL_CLOSURE` chain decision, so
the planner can stop at that unresolved boundary without treating it as a
physical endpoint or silently dropping the handoff.
The terminal-reflection-patch handoff is also auditable through the generic
planner as a one-step upstream-coupled research run; it records the exact
boundary before invoking the solver and cannot reuse the finite patch domain
for a later cell.
Each planner step also records a deterministic fingerprint of its complete
state/total-pressure handoff, and the generic chain rejects a boundary called a
`centerline-trace` unless its samples satisfy `y=0` and `theta=0`. These are
audit and fidelity-boundary checks; they do not promote the planner mock or
change the canonical MOC closure status.
It remains outside the public product lanes
until the solver-generated shock is coupled to the reflected upstream
state/pressure field, the next-cell shock fit is solved, and disjoint
measurement-space validation is accepted. The shared averaged-characteristic
interface now has zero residual; the separate direct lip-ray diagnostic
differs by 0.1405629941 m and is not promoted into the combined mesh.

The provider-comparison preflight is recorded in
[`provider_comparison_preflight_v1.json`](provider_comparison_preflight_v1.json).
It confirms that the two visual providers expose only
`core_radius_fraction` and `opacity_weight`, so the HOTWAKE Mach-disk operator
cannot be applied. The visual feature operator now has a branch-aware,
no-extrapolation comparator, but the 606-point corpus relation supplies no
explicit branch ID. The basic solver's centerline-compression endpoint proxy
is now labeled `centerline_compression_endpoint_proxy_m` and tracked separately
from provider outputs; it cannot satisfy the physical Mach-disk-position
requirement. The comparison remains blocked until a physical feature output
and branch crosswalk are available. It also keeps BSUV2, EMAP, and ALSI in their declared
sensor-space or band-integrated measurement spaces instead of comparing them
to the synthetic intrinsic signature table. The typed spectral comparison
boundary now blocks cross-space pairs before residual calculation, and the
signature lane records the local content digest for its synthetic table
fixture without presenting that digest as experimental source provenance. The gray
ray-transfer provider now passes the analytic local gate, while its same-unit
BSUV2 probe remains a no-overlap diagnostic pending provider-bound LOS/FOV and
source/path scenario binding. FPA remains an explicit downstream boundary with
no provider ID.

The exact next-input and acceptance requirements for the ten blocked
provider-bound comparisons are tracked in
[`provider_validation_acquisition_matrix_v1.md`](provider_validation_acquisition_matrix_v1.md).

The exact local execution is preserved in
[`product_lane_validation_v1.json`](product_lane_validation_v1.json): VIS and
SIG each pass their independent local contract/operator checks, optical passes
the analytic gray-transfer gate, the ray-to-signature adapter passes its
synthetic lineage checks, and FPA passes its explicit downstream boundary
operators without a provider.

The canonical cold-jet benchmark now has a separate component diagnostic in
[`cj_uej_component_validation_v1.json`](cj_uej_component_validation_v1.json).
It applies the corpus probe-line operator to the bounded shock-cell zones and
reports pressure, scalar-speed proxy, and Mach residuals with coverage and
digitization weighting. The adapter keeps the source's `p0/pa` nozzle pressure
ratio distinct from the derived choked-exit pressure and records its explicit
near-sonic and total-temperature assumptions. This is quantitative supporting
evidence only: the claim remains proposed/not accepted because the current
solver is one construction cell, has no physical shock-train termination, and
does not expose a local-field or validated VIS product.

The reduced-order shock-train component has its own evidence record in
[`shock_train_component_validation_v1.json`](shock_train_component_validation_v1.json).
It records the explicit closure seed, physical/safety termination behavior,
cell-fidelity counts, corpus feature context, and sensitivity sweep. The
calibration/validation split is blocked because the recovered archive contains
one benchmark case, which the machine-checked split contract keeps explicitly
unassigned rather than reusing as both calibration and validation. The solver
now exposes an explicit covariance-parameter order and a finite-difference
output-uncertainty diagnostic, but the engineering seed contains no calibrated
covariance artifact, so the uncertainty result is
`not-available-no-calibration-covariance`. The closure and the visual lane
therefore remain experimental and `not_accepted`. The report also runs the
internal `op.reduce.pressure-extrema-spacing` operator separately for minimum
and maximum phases. It pairs the overlapping prefix of observed same-phase
spacing with reduced-order cell lengths and carries axial digitization
uncertainty, but performs no origin fit or cell-center assignment; its result
is diagnostic-only and does not identify physical train cells.

The higher-fidelity CJ-UEJ MOC comparison is intentionally a separate record in
[`moc_cj_uej_component_validation_v1.json`](moc_cj_uej_component_validation_v1.json).
It does not reuse the reduced-order solver's zones or promote its residuals into
the visual lane.

The recovered corpus changes that sentence for data availability, not for
product acceptance. Its own gate registry reports VIS, SIG, and RAY T1
component evidence as `ready` and their T2 product evidence as
`partial_evidence`; all three T0 contract gates are `outside_corpus`, and the
T3 cross-product gate is `synthetic_only`. Those statuses describe the corpus
alignment layer. The repository now has deterministic spectral-array
sampling, peak-normalization, band integration, atmospheric path transfer,
LOS/FOV integration, and detector-bandpass helpers. These are generic
downstream operators validated on synthetic fixtures; provider-bound observer,
path, detector, source, and threshold assets plus accepted product-specific
measurement mappings are still required before any of the ten comparisons can
be accepted.

## Working branch

The active clean integration candidate is isolated on the dedicated
`work/washed-integral-visual` branch; `main` remains untouched. The historical
`integration/full-suite` branch and the original `feature/post-a1-implementation`
worktree remain intentionally separate. The bounded provider, solver-boundary,
validation, and downstream FPA changes recorded here are committed and pushed;
future higher-fidelity work must branch from an explicitly accepted lane rather
than mutate the basic provider in place. Remote PRs #5, #6, and #7 are merged
into remote `main`.

The branch checks are:

```bash
python3 -m pytest -q
python3 -m ruff check .
python3 scripts/check_pyright.py
```

The fidelity-specific local report is generated with:

```bash
python3 scripts/validate_product_lanes.py \
  --corpus /path/to/plume_validation_data_v8.zip \
  --alignment /path/to/plume_mvp_validation_alignment_v1.zip \
  --output product-lane-report.json

python3 scripts/validate_provider_comparisons.py \
  --corpus /path/to/plume_validation_data_v8.zip \
  --alignment /path/to/plume_mvp_validation_alignment_v1.zip \
  --output provider-comparison-preflight.json
```

This command currently passes the VIS provider/conformance cases and the
complete five-lane renderer-neutral Visualization bundle check, SIG table
interpolation and explicit LTE line-source cases, the synthetic
ray-to-signature operator checks, the deterministic FPA detector/ADC boundary,
and source-bound FPA view projection checks. Its report intentionally remains
`release_ready: false` until external measurement-operator comparisons and
product-specific gate acceptance are complete. The five-lane bundle check uses
repository-local contract fixtures; it is not external validation evidence.

The missing external archive is a release blocker, not a reason to weaken the
fidelity boundaries or synthesize replacement measurements.

The lane validator also checks the mission-time product-composition seam across
the three products at prescribed 0, 5, and 10 second states.  It verifies exact
source snapshot and pose lineage for Visualization, Signature angular
timeline/heat-map/query outputs, and FPA exposure, detector/ADC, and selected
pixel outputs.  This local composition check passes, while external trajectory,
observer, atmospheric, and detector comparisons remain pending; it does not
change the report's `release_ready: false` status.

The committed report and lane-release manifest were refreshed from the current
checkout.  The manifest now records the mission-time gate and the explicit
`visual.standardized_model_lanes` evidence source used for the washed-integral
matrix lane.  Because the Version 8 archive is not present in this checkout,
the current report records `external_corpus.status=not-provided`; no synthetic
data is used as a substitute, and external validation remains blocked.

The exact pushed candidate also passes the complete repository regression:
`1183 passed, 18 warnings` in 20:12.  The warnings are pre-existing legacy
compatibility and projected-area numerical warnings; they do not change the
remaining external-validation or canonical-closure gates.

The provider-comparison preflight now accepts and verifies the separately named
alignment archive through the intake manifest.  With no archive path supplied,
it records `alignment_archive.status=not-provided`; a missing or mismatched
archive remains an explicit release blocker and cannot be replaced by the
embedded alignment overlay.

Accepted provider-bound comparison evidence now also requires an explicit
`exhaust-plume.provider-bound-asset-manifest@1` plus an asset root.  The
preflight verifies the source, provider-output, and operator-manifest files
against the typed SHA-256 records and rejects missing, tampered, or escaping
paths.  This is an evidence-integrity gate only; it does not promote a
comparison or supply the missing provider observations.

## P2.2 joint-boundary solver checkpoint — 2026-09-08

The reflected-domain source march now exposes an opt-in solver-owned geometry
target mode.  It consumes the declared ambient target coordinates and flow
tangents only when the incoming C+ characteristic, boundary characteristic,
and pressure profile all close within tolerance; otherwise it returns a typed
geometry failure.  The default pressure-only consumer remains unchanged.

The focused alternating-source regression passes (`15` tests).  This is local
research evidence for the next closure seam, not canonical mixed-regime
validation: the compression-envelope law, production shock-cell fit gate,
provider-bound comparisons, and release manifest remain blocked.
