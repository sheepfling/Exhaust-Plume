# Model-to-signature bridge v1

The flow model and the signature product remain separate contracts. A flow
result containing temperature, pressure, or a visual envelope does not contain
spectral source radiance or optical depth. The bridge therefore requires an
explicit `GrayRadiationProfile` (homogeneous),
`SectionedGrayRadiationProfile` (one source/absorption spectrum per straight
support section), or `LineRadiationProfile` (an explicit LTE line source with
caller-owned optical depths). Every profile records the flow lane in
Signature provenance.

`GrayRadiationProfile.from_blackbody(...)` supplies an auditable thermal
continuum source using the SI Planck law and a caller-supplied gray
absorption spectrum. This is a physically grounded source-term primitive, not
a chemistry or line-by-line radiation model; its Signature output remains
gray-approximate and non-production until the corresponding source and
measurement validation gates are accepted.

`SectionedGrayRadiationProfile.from_blackbody(...)` applies the same explicit
Planck source construction at each axial support section. The transfer
provider splits each ray chord at the support-section planes and composes the
result in near-to-far ray order. It is still a piecewise-homogeneous gray
approximation: it does not infer temperature, species, or absorption from a
flow lane, and it does not enable curved-flow or planar-MOC transport.

`LineRadiationProfile` supplies the next physical source-term seam. It uses an
LTE Planck source and sums normalized wavelength-domain Voigt profiles from
explicit `SpectralLine` optical-depth primitives. `SpectralLine.from_thermal_width(...)`
can derive Doppler width from an explicitly supplied temperature and molecular
mass, but line populations, chemical composition, pressure broadening data,
and non-LTE effects remain caller-owned. The bridge labels this path
`radiation=spectral_engineering`; it remains non-production until source and
measurement validation gates pass.

`AxisymmetricRadialRadianceProfile` provides a bounded cross-section transfer
operator for radially tabulated spectral source per unit path length and
absorption. It computes exact annular chord lengths, composes near-side and
far-side shells in ray order, and returns line-of-sight spectral radiance,
background transmittance, optical depth, masks, axial station, and frame. This
matches the measurement-space distinction used by NASA-CR-68540's `N_r`
profiles: radial spectral radiance per unit radius is an input to the chord
measurement, not ordinary per-ray radiance or source radiant intensity. The
operator represents one axisymmetric plane; it does not model axial
variation, infer chemistry or opacity from flow, or qualify a source.
`absorption_coefficients_from_zone_emissivity` converts a finite-zone
emissivity using `alpha = -ln(1 - epsilon) / a` and returns the coefficients,
zone widths, validity mask, and operator identity together. Apply its mask to
the radial profile (combined with any source-profile mask); emissivity equal
to one is rejected when valid because it implies unbounded absorption for a
finite zone.

NASA-CR-68540's figures remain candidate-only. The report derives its radial
profiles from line-of-sight radiance and transmittance under local
thermodynamic-equilibrium and radial-symmetry assumptions, and warns that a
scan which omits the plume's zero-radiance outer zone cannot support a
meaningful inversion. See the [NASA source record and claim limits](validation/provider_validation_acquisition_matrix_v1.md#screened-source-nasa-cr-68540-radial-zone-radiometry-profiles).
No figure points or uncertainties are admitted yet, so this operator adds a
reusable forward measurement map without closing Signature validation.

## Lane matrix

These are explicit downstream Signature compositions over Visualization
sources. They do not add Signature capabilities to the source-flow providers,
and their output does not inherit the source lane's geometry accuracy as
radiation evidence.

| Flow lane | Required Signature composition | Local readiness | Claim ceiling and FPA boundary |
| --- | --- | --- | --- |
| `shock-cell-basic-v1` | Straight support plus caller-owned gray or LTE line profile | Ready with profile | Gray-approximate or caller-bound spectral engineering only; no production Signature or FPA source claim |
| `shock-cell-reduced-order-v1` | Straight support plus caller-owned gray or LTE line profile | Ready with profile | Engineering Signature only; scaled downstream geometry and calibration remain visible; no production Signature or FPA source claim |
| `straight-integral-v1` | Straight support plus caller-owned gray or LTE line profile | Ready with profile | Supporting/reference integral Signature only; no production Signature or FPA source claim |
| `washed-integral-v1` | Curved support plus explicit profile through the path-aware curved ray provider | Ready with profile | Curved gray or caller-bound spectral engineering only; no production Signature or FPA source claim |
| `planar-moc-primitives-v1` | Retained planar cells plus per-cell gray profile and explicit extrusion depth | Ready only with aligned planar profile | Research-only planar-slice Signature; the comparison envelope is not 3-D geometry and is not an FPA source |

All five compositions return the canonical
`plume.signature.spectral-radiant-intensity@1` through
`evaluate_model_signature` when their lane-specific profile and support
contracts pass. Gray profiles declare `radiation=gray_approximate`; caller-
bound LTE line profiles declare `radiation=spectral_engineering`. These
results declare `derivation=adapted` and
`production_claim_allowed=false`. The planar path remains a 2-D slice.
None of these Signature outputs is a resolved ray-radiance product or an FPA
input. FPA requires a separate eligible ray-transfer result and its own
optics, detector, and held-out observation gates.

## Table-backed Signature lookup

`SignatureTableDefinition` stores source spectral radiant intensity on an
explicit wavelength grid and an axisymmetric direction-cosine grid, with an
optional caller-supplied time axis. The declared interpolation policy applies
to each axis; the default provider rejects requests outside the table domain.
Its output is unresolved spectral radiant intensity in `W sr⁻¹ m⁻¹`, not
resolved spectral radiance.

An optional time axis interpolates the supplied table slices. It does not
derive engine depletion, throttle, chemistry, altitude, or atmospheric
conditions. Those state changes must select or resolve data through the
mission-state callbacks and retain their own provenance. Source position and
attitude belong to the snapshot/mission state; intrinsic radiant intensity
does not receive range loss. A sensor-space radiance query requires an
explicit ray-transfer and atmospheric-path chain, and FPA requires that
eligible resolved input plus calibrated camera and detector operators.

## Required handoff

```python
from exhaust_plume.products import (
  GrayRadiationProfile,
  ModelSignatureSampling,
  evaluate_model_signature,
)

signature = evaluate_model_signature(
  standardized_flow_visualization,
  GrayRadiationProfile(
    wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
    source_function_w_sr_m=(2.0, 3.0, 4.0),
    absorption_coefficient_per_m=(0.5, 1.0, 1.5),
    profile_id='caller-owned-gray-profile-v1',
  ),
  sampling=ModelSignatureSampling(
    source_to_observer_directions=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    transverse_sample_count=33,
  ),
)
```

For a prescribed axial thermal profile, use the sectioned form and provide
exactly one row per adjacent support-center pair:

```python
from exhaust_plume.products import SectionedGrayRadiationProfile

sectioned_profile = SectionedGrayRadiationProfile.from_blackbody(
  wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
  temperatures_K=(2200.0, 2050.0, 1900.0),
  absorption_coefficient_per_m_by_section=(
    (0.4, 0.5, 0.6),
    (0.35, 0.45, 0.55),
    (0.3, 0.4, 0.5),
  ),
  profile_id='caller-owned-sectioned-gray-profile-v1',
)
```

For an explicit LTE line source, provide the line optical-depth primitives
and use the same transport entry point:

```python
from exhaust_plume.products import LineRadiationProfile, SpectralLine

line_profile = LineRadiationProfile(
  wavelengths_m=(1.0e-6, 2.0e-6, 3.0e-6),
  lines=(SpectralLine.from_thermal_width(
    center_wavelength_m=2.0e-6,
    integrated_optical_depth_m=4.0e-7,
    temperature_K=1_200.0,
    molecular_mass_kg=4.65e-26,
    label='caller-owned-line-v1',
  ),),
  source_temperature_K=1_200.0,
  path_length_m=1.0,
  profile_id='caller-owned-lte-line-profile-v1',
)
```

This profile is a source/opacity model, not a chemistry solver. Its line
strength and pressure-broadening inputs must be supplied and versioned by the
caller; the provider does not infer them from plume temperature or geometry.

The optical profile is caller-owned and is never inferred from the flow
channels. Straight variable-radius supports use the existing conservative
piecewise-capsule intersection policy. A sectioned profile is restricted to a
straight support and is split by axial section planes. Curved integral
compositions use path-aware curved transport with an explicit optical profile.
Planar MOC compositions require a `PlanarMocGrayRadiationProfile` aligned to
the retained field cells and an explicit extrusion depth. Unsupported
combinations raise `ModelSignatureBlockedError`. Both compositions remain
research or engineering studies without production or FPA eligibility.

Atmospheric transmission is a separate, caller-owned measurement operator. Use
`AtmosphericPathLayer` and `compose_atmospheric_path_layers` when a path must
be represented as explicit near-observer-to-far-source homogeneous layers;
`apply_atmospheric_path_layers` then combines the source spectrum with the
composed transmittance and path radiance. Layer source functions and absorption
coefficients must be supplied in the measurement space. The operator does not
infer altitude-dependent temperature, composition, scattering, or chemistry,
and therefore does not raise the Signature product's physical or production
claim ceiling.

`assess_model_signature_readiness` exposes the same decision without running
the solver, which lets product orchestration display a blocked lane rather
than silently substituting a lower-fidelity geometry.

## Mission-time evaluation

`evaluate_model_signature` accepts an explicit `time_s`, `source_pose`,
`dynamic_state`, and `ambient_state`; time and pose are retained in immutable
snapshot metadata, while the dynamic and ambient mappings are retained in its
state digests. Those fields do not alter a static flow result by themselves.
A time-varying booster must resolve a new flow visualization and optical
profile for its declared condition.

`MissionTimeline` provides the shared composition seam. The timeline is a
bounded, prescribed schedule of `MissionState` nodes. It linearly interpolates
position, attitude, geopotential altitude, throttle, and remaining propellant
mass, and every named numeric value in `continuous_state`. Continuous-state
keys must match across all schedule nodes; sampled values are included in the
dynamic-state fingerprint. Discrete operating-point IDs plus the
`dynamic_state` and `ambient_state` context mappings are held from the lower
node. Resolver callbacks use the sampled controls to construct the applicable
flow, chemistry, optics, and atmosphere state; the timeline does not infer
those physics. A `MissionCursor` has `advance_by` and `advance_to`, but each
returns a new cursor, so old snapshots remain reproducible.

`MissionVisualizationEvaluator` emits the canonical visual product for all
five lanes. `MissionProductEvaluator` builds on it and returns that visual
product plus a signature when the lane is transport-ready. For planar-MOC
samples, it returns the visual product and a typed blocked signature assessment
rather than fabricating a straight-ray result. Curved integral samples use the
separate gray path provider, but remain approximate and non-production.

Signature flow, optical, and optional atmospheric-path inputs are returned as
one `MissionSignatureInputs` bundle. The bundle carries a digest of the exact
mission state used to resolve those inputs. Both mission Signature evaluators
reject a bundle from another time, pose, dynamic state, or ambient state, and
retain the accepted input-state digest in Signature provenance. The combined
`MissionProductEvaluator` also passes its exact standardized visualization to
the resolver and checks that the bundle uses that same visualization.

```python
from exhaust_plume.api.v1 import Pose
from exhaust_plume.products import (
  MissionProductEvaluator,
  MissionSignatureInputs,
  MissionState,
  MissionTimeline,
  MissionVisualizationEvaluator,
)

timeline = MissionTimeline((
  MissionState(
    time_s=0.0,
    source_pose=Pose(
      frame_id='world', translation_m=(0.0, 0.0, 0.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
    geopotential_altitude_m=0.0,
    throttle_fraction=1.0,
    remaining_propellant_mass_kg=8_000.0,
    continuous_state={
      'chamber_pressure_Pa': 3.0e6,
      'oxidizer_mass_fraction': 0.72,
    },
  ),
  MissionState(
    time_s=1.0,
    source_pose=Pose(
      frame_id='world', translation_m=(0.0, 0.0, 100.0),
      rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
    ),
    geopotential_altitude_m=100.0,
    throttle_fraction=0.95,
    remaining_propellant_mass_kg=7_990.0,
    continuous_state={
      'chamber_pressure_Pa': 1.5e6,
      'oxidizer_mass_fraction': 0.65,
    },
  ),
))

visualization_evaluator = MissionVisualizationEvaluator(
  timeline=timeline,
  visualization_at=flow_visualization_for_state,
  request=visual_sectioned_tube_request,
)
products = MissionProductEvaluator(
  visualization_evaluator=visualization_evaluator,
  signature_inputs_at=lambda state, visualization: MissionSignatureInputs.for_state(
    state,
    visualization=visualization,
    optical_profile=optical_profile_for_state(state),
  ),
)
sample_at_t = products.sample_at(0.0)
visual_at_t = sample_at_t.visual_product
signature_at_t = products.signature_at(0.0)  # raises a typed block if unavailable
next_sample = products.evaluate_cursor(timeline.cursor_at().advance_by(0.5))
```

The evaluator returns the canonical far-field **spectral radiant-intensity**
product, not local spectral radiance or an FPA image. The source pose makes
the mission location and attitude explicit in the snapshot; the current
orthographic integration directions remain in the plume-local support frame.
The resolver callbacks are intentionally caller-owned: they are where a
trajectory/atmosphere model, throttle-to-nozzle closure, propellant depletion
model, chemistry model, and optical-property source must be connected and
validated. The bundle digest verifies which mission state the resolver binds
to its inputs; it does not verify their physical correctness. No such physics
is inferred by the schedule adapter.

`MissionSignatureEvaluator.query_at(...)` is the arbitrary-time point-query
seam. It first resolves the prescribed mission state and asks `inputs_at` for
a state-bound flow, optical, and optional atmospheric-path bundle, then selects
one direction and wavelength from the resulting Signature. It therefore
supports a moving or throttling vehicle without interpolating neighboring
Signature values. The returned query retains the exact result ID, status,
validity, uncertainty, and spectral radiant-intensity units.

## Mission-time resolved ray radiance

`MissionRayTransferEvaluator` exposes wavelength-resolved spectral radiance
without requiring a camera or detector composition. Its caller-owned
`ray_transfer_at` resolver is invoked for each requested mission state and
returns the exact `SpectralRayTransferRequest`/`SpectralRayTransferResult`
pair. The adapter verifies the request digest, frame, mission time, source
pose, dynamic-state digest, ambient-state digest, and matrix dimensions before
returning a sample.

`evaluate_request_at(time_s=..., request=...)` evaluates a caller-selected ray
and wavelength grid at an in-range mission time. Configure
`ray_transfer_for_request_at(state, request)` when the provider must execute
that new grid. If it is omitted, the evaluator reuses `ray_transfer_at(state)`
only when its request is canonically identical to the explicit request;
otherwise it raises an error instead of relabeling a result from another
grid. Both paths bind the returned result to the exact mission state and
request.

`query_at(time_s=..., ray_index=..., wavelength_index=...)` resolves a fresh
state, including interpolated trajectory fields declared by
`MissionTimeline`, then selects an exact ray and wavelength. It preserves the
ray origin, direction, interval, source position, transmittance, optional
optical depth, hit, status, and result identity. It does not interpolate
radiance between mission times or rays. Invalid-ray wire placeholders are
returned as `None` in the query so zero placeholder radiance is not mistaken
for a physical zero. Each query carries the source result ID, request digest,
snapshot ID, full mission-state digest, and dynamic/ambient snapshot digests.
A `MissionRayTransferTimeline` holds exact sampled times on one wavelength
axis and ray-index layout; the caller must preserve ray-index meaning across
resolver calls because the request contract has no separate ray identifier.

This remains resolved ray radiance, distinct from the far-field spectral
radiant intensity above. It can feed the separate FPA composition below;
adding this query seam does not qualify the source physics.

## Mission-time FPA composition

`MissionFpaEvaluator` is the separate downstream composition seam for a
time-varying ray-transfer result. Its `ray_transfer_at` callback returns the
exact `SpectralRayTransferRequest` and its provider
`SpectralRayTransferResult` for the requested `MissionState`; the pixel
geometry callback receives that request and binds its ray-to-pixel ordering
to the request digest. The adapter checks the request/result digest, frame,
and sample dimensions before integrating. Detector response, exposure, and
optional ADC policy are supplied by their own callbacks. It also requires the
ray snapshot time and source pose to exactly match the timeline sample, then runs
`integrate_spectral_ray_result_to_fpa` and optionally
`digitize_expected_electrons`. `sample_at` returns the source-bound
`FpaVisualizationInput`, while `project_at` resolves the renderer-neutral FPA
view.

For an explicitly posed ideal pinhole camera, the geometry callback can use
`build_pinhole_fpa_ray_grid`. It emits one ray through each pixel center from
the caller-supplied `FpaCameraPose`, focal length, pixel pitch, and principal
point, and binds the pixel order to the exact ray-request digest. The camera
frame convention is +x right, +y up, +z forward; the local ray is proportional
to `((column + 0.5 - cx) * pitch_x, (cy - row - 0.5) * pitch_y, focal_length)`.
This is the inverse of the declared distortion-free pinhole projection model
([OpenCV camera model](https://docs.opencv.org/3.4.10/d9/d0c/group__calib3d.html)).

For a camera with calibrated radial and tangential lens distortion, use
`build_brown_conrady_fpa_ray_grid` with `FpaBrownConradyDistortion`. The
versioned Brown-Conrady mapping inverts each pixel center with a damped Newton
solve, rejects a singular or folded local Jacobian, and fails if the solution
leaves the declared normalized calibration radius. The coefficients remain
attached to `FpaCameraOptics`; their canonical calibration digest is retained
through pixel geometry, expected image, digitized output, and FPA view schema
`plume.visualization.fpa-view@5`. FPA view specs can bind the exact expected
image, seeded detector realization, and sampled digitization digests in addition
to the upstream ray result. Generated rays remain bound to the exact
request digest. This is a mapping implementation, not evidence that a
particular lens has been calibrated or validated. Both mappers require
collection quadrature weights from the caller and do not infer aperture
etendue, vignetting, or detector response.

The downstream FPA view can display deterministic expectations and explicitly
seeded synthetic noise/digitization samples. Raw photo-plus-dark charge,
full-well-stored charge, measured electron samples, detector saturation, and
ADC rail clipping remain separate quantities with exact image/sample
lineage. These synthetic samples do not infer calibrated detector behavior,
detection decisions, or measured counts, and they do not turn the FPA boundary
into a public plume provider. The far-field Signature result and the ray
transfer consumed by the FPA remain separate products with separate claim
ceilings.
