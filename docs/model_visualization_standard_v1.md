# Five-lane model visualization standard v1

Status: active evaluation standard.

The visualization product is a way to inspect plume-model outputs. It is not a
new solver, a replacement for the three product contracts, or a validation
claim. Every model lane is adapted to the existing
`plume.visual.sectioned-tube@1` contract. The supporting
`plume.visual.model-lane@1` result carries the complete renderer-neutral
bundle, including retained fields and paths, beside the exact tube result.

## Standard bundle

`exhaust_plume.products.model_visualization` exposes
`StandardizedModelVisualization` and the adapter
`standardize_model_visualization(result)`. A bundle contains:

- an explicit lane ID and model version;
- the canonical oriented sectioned-tube definition;
- unit-bearing section channels;
- optional 2-D polygon fields for regions/cells;
- named 3-D paths for centerlines, shock boundaries, ambient boundaries, and
  other overlays;
- source status, applicability, diagnostics, warnings, and an explicit claim
  ceiling.

`render_model_visualization_gallery(bundle, output_dir)` is the static
evaluation entry point for this bundle shape. Its
`ModelVisualizationGallerySpec` is bound to the complete bundle digest and
selects a station, field/channel, and named paths without changing the source
bundle. The gallery emits JSON plus optional 3-D, orthographic, channel,
field/path, categorical region/label, per-field absolute-uncertainty, and
source-diagnostics/claims views. It also emits `model.axial-slices`: radial
profiles at the view-spec's configurable interior fractions of the selected
field's axial extent (default `0.25`, `0.5`, and `0.75`). Each sample is the
exact geometric intersection of a retained polygon and an axial station. The
profile uses that polygon's declared channel association and semantic, with
optional uncertainty and validity exported to a CSV bound to the bundle and
view-spec digests. Shared axial faces use half-open intervals, assigning the
face to the downstream polygon. The renderer does not interpolate between
polygons; adapter-derived values remain identified by their channel semantics.
A station with no intersecting polygon is called out in the image and export.
Region colors and labels come
only from the declared field data; repeated polygons with the same label share
one map annotation. Labels are placed when the selected field has at most 24
polygons and remain available in the exact bundle export otherwise.
Missing field values and uncertainty remain visibly unavailable, and the
uncertainty view does not infer a confidence level. The gallery does not create
a provider result or a validation claim. The claims view includes the exact
view settings and source/spec digests alongside applicability, warnings,
diagnostics, validation level, and promotion status.

`render_model_visualization_gallery_set(bundles, output_dir)` is the
five-lane acceptance entry point. It requires exactly one bundle for each
declared lane and writes one independent sub-gallery plus manifest per lane,
along with a top-level `model_gallery_set_manifest.json`. The top-level file is
navigation and completeness evidence only: it preserves each bundle digest,
view-spec digest, provenance, and claim ceiling and never merges model fields
or promotes a lower-fidelity lane.

`standardize_all_model_visualizations` requires exactly one result for each of
the five lane IDs. `evaluate_standardized_model_visualization` runs the
sectioned-tube definition through the existing canonical v1 provider path. The
model-lane capability is a separate supporting result so field and path data
do not get squeezed into the geometry-only tube channels. Its outer result
records the request digest, snapshot, output frame, provider lineage, bundle
digest, claim ceiling, and the nested tube result from the same request and
snapshot. It adds no solver or physical claim.

## Provider coverage

The static standardizer and gallery can adapt all five lane result shapes.
Provider lifecycle coverage is narrower and is tracked explicitly here:

| Lane | Canonical provider output | Retained field/path source | Current state |
| --- | --- | --- | --- |
| `shock-cell-basic-v1` | Sectioned tube, support, reference area, finite-zone field, and model-lane result when zones exist | Solved zones and flow states | Source-bound model-lane output is available for finite-zone results; matched flow explicitly has no region result |
| `shock-cell-reduced-order-v1` | Sectioned tube and model-lane result when cells exist | Retained calibrated `ShockTrainResult` | Source-bound model-lane output is available when cells exist; matched flow has no resolved-cell field and no resolved-MOC claim |
| `straight-integral-v1` | Dedicated sectioned-tube and model-lane provider for `IntegralStraightResult` | Retained states, flow channels, and paths; interval polygons are generated for display | Accepts an already-solved result with at least two strictly ordered states; polygon temperature/pressure are endpoint arithmetic-mean estimates, while section channels retain selected state values |
| `washed-integral-v1` | Sectioned tube and model-lane result | Retained `CurvedPlumeResult` stations and centerline | Source-bound model-lane output is available; no 2-D scalar field is retained for polygon slices, and the curved-integral claim ceiling remains unchanged |
| `planar-moc-primitives-v1` | Sectioned tube plus `plume.visual.model-lane@1` | Retained 2-D cell polygons, cell-associated scalar samples, residual data where supplied, and boundary paths | Source-bound bundle is available; its projected tube remains illustrative and research-only |

Each supporting model-lane result preserves the nested sectioned-tube result's
exact snapshot, requested frame, provider lineage, and visual request digest.
Basic and reduced-order snapshots expose the capability only when their
retained finite zones or cells can populate the lane result. Fixture-rendered
galleries remain separate from provider-backed coverage and from external
observation validation.

### Retained-data and view availability by lane

| Lane | Fields and paths carried into the gallery | Slice/map interpretation | Conditional or unavailable views |
| --- | --- | --- | --- |
| Basic shock-cell | Finite solved zone polygons; static temperature, pressure, density, Mach, region type/label, and declared shock/turn angles; no separate boundary path in the current adapter | Exact polygon intersections; zone values and missing angle values remain associated with their source zones | A matched-flow result with no finite zones has no region field. The 3-D tube and channel plots still describe the requested geometry result. |
| Reduced-order shock train | Retained cell zones when present; otherwise cell envelopes from start/end stations and effective core diameter; pressure and core Mach come from cell metrics; explicit centerline path | Zone/cell-associated values appear on the corresponding envelope; reduced-order cells remain labeled as calibrated approximations | Resolved shock paths and resolved downstream MOC structure are unavailable. |
| Straight integral | Selected retained states, flow and conservation channels, centerline and upper/lower paths; display interval polygons | Polygon temperature and pressure are endpoint arithmetic means over selected states, visibly identified as display estimates; exact selected source-state values remain on section channels | The polygon profile is a top-hat interval view, not an independently retained radial field. |
| Curved/washed integral | Retained curved stations and centerline; radius, mixture and flow channels, entrainment, curvature, and slenderness | Swept tube and station channels follow the curved source path | No 2-D polygon scalar field is retained, so polygon radial-slice and region-map values are unavailable. |
| Planar MOC | Retained planar cell polygons; cell-associated flow samples, solver residuals/masks where supplied, and named boundary/frontier paths | Polygon geometry is retained; flow samples are evaluated at the adapter's cell sample point and carry cell-sample semantics; unavailable samples stay masked | The linked sectioned tube is a comparison envelope; it does not turn the planar field into an axisymmetric solution. |

All five bundles support the common sectioned-tube overview, orthographic
projections, declared section-channel plots, station inspector, diagnostics,
and claim display. Field, slice, region, uncertainty, and named-path panels
render only the data present for that lane; an empty or masked panel is
reported as unavailable rather than populated from another lane or inferred
from the tube. The five-lane gallery test verifies independent per-lane
manifests and artifacts, while provider parity checks compare the exact
sections, channels, fields, paths, and claims with each lane's standardized
bundle.

`render_model_visualization_gallery` accepts this source-bound result directly.
It writes the public result beside the standardized renderer bundle, and its
view spec binds both the bundle digest and exact provider-result digest. When
no field selection is supplied, the deterministic default displays the first
retained field and its first declared channel; callers can still select any
other field/channel explicitly.

## Five lanes

| Lane | Common display | Extra view data | Claim ceiling |
| --- | --- | --- | --- |
| `shock-cell-basic-v1` | Opt-in exploratory fast straight sectioned tube with radius and flow channels | Finite axisymmetric zone polygons with region type/label, temperature, pressure, density, Mach, and declared shock/turn angles where the source provides them | Non-mainline engineering visualization; production claims disabled; no radiation or detector claim |
| `shock-cell-reduced-order-v1` | Sectioned tube across resolved and reduced-order cell stations | Cell/envelope polygons with pressure and Mach; calibration identity | Calibrated engineering approximation; downstream cells are not resolved MOC |
| `straight-integral-v1` | Straight top-hat tube with conserved-flow channels | Upper/lower boundaries and interval polygons | Supporting/reference integral display; endpoint is a requested domain limit |
| `washed-integral-v1` | Rotation-minimizing swept tube along the curved centerline | 3-D centerline path and curvature/entrainment/mixing channels | Curved integral supporting lane; no automatic spectral or ray-transfer claim |
| `planar-moc-primitives-v1` | Projected sectioned-tube envelope for linked comparison | Retained planar cell polygons plus shock, ambient, centerline, and incoming-frontier paths | Research/reference numerical display; production promotion remains blocked |

The last lane is deliberately two-part. The planar field is the source
geometry. The sectioned tube is only a comparison envelope so that a common
viewer can link the MOC result to the other four lanes. It must not be read as
an axisymmetric MOC solution.

## Required views

The standard viewer should provide the following linked views for every
bundle:

1. A 3-D sectioned-tube overview with frame, model lane, fidelity, and claim
   ceiling visible.
2. XY, XZ, and YZ centerline projections, with a station selector and local
   ellipse/frame inspector.
3. One axial line plot per declared section channel, including its unit and
   semantic description.
4. Radial profiles at multiple selectable axial stations when polygon fields
   are retained. Preserve polygon boundaries, masks, uncertainty, and the
   lane-declared value semantics without interpolating between polygon
   records. These profiles visualize cell/zone-associated values and do not
   imply a resolved radial flow field.
5. Region/cell polygons, when supplied, with a selectable scalar channel,
   source region labels, and an invalid-sample mask. A missing value remains
   missing; it is never drawn as zero. For the basic lane, declared
   oblique-shock and flow-turn angles are exposed in radians and remain
   masked for regions that do not provide them.
6. Named boundary-path overlays. For MOC, the shock boundary, ambient
   pressure boundary, centerline reflection, and incoming frontier must be
   independently togglable.
7. A diagnostics/claims panel showing source status, applicability, model
   fidelity, validation level, promotion gates, warnings, and the exact view
   settings.

The existing `VisualizationSpec` remains the source-bound view-state contract
for canonical product results. The five-lane gallery-set wrapper adds
navigation and per-lane panel selection around the bundle specs; it retains one
source digest and one provenance record per lane rather than merging results
into a new physical product.

## Validation gates

The adapter layer checks finite coordinates, positive section radii, monotone
arc length, channel alignment, polygon shape, field-channel alignment, and
JSON-safe diagnostics. Focused tests cover all five lanes, canonical result
evaluation, exact lane-set enforcement, MOC boundary retention, and masked
field values.

These checks validate visualization integrity only. They do not promote the
reduced-order or MOC lanes. The MOC bundle exposes the solver's production
gates, including canonical free-boundary, independent Euler, refinement, and
external-validation gates, without changing them.

A static gallery-set run from repository-local contract fixtures rendered all
five lane adapters into seven artifacts per lane. The field views selected a
default field/channel where available, and every lane retained
`production_claim_allowed=false`. This verifies gallery construction and
presentation only; the fixtures are not provider observations or physical
validation.

## Mission-time visualization

`MissionTimeline` turns declared trajectory and vehicle state into immutable
time samples. `MissionVisualizationEvaluator` resolves a standardized bundle
at each sample and emits the canonical `plume.visual.sectioned-tube@1`
product with `time_model=prescribed_transient`. Its snapshot preserves the
mission time, source pose, dynamic-state digest, and ambient-state digest.

The mission-timeline gallery also plots each exact sample's retained
sectioned-tube arc-length extent and maximum section semiaxis. It uses
geopotential altitude on the horizontal axis only when every sample provides
altitude; otherwise it uses mission time for the full series. Points are not
connected or interpolated, and selecting a point selects that exact evaluated
sample. These are measurements of retained display geometry, not validated
physical plume boundaries. The plot does not transform the geometry by source
pose; the output-frame contract must define that relationship before a
world-space plume view is meaningful.

This path applies to all five lanes. It does not claim that a static bundle
will change solely because its timestamp changed: the caller-owned
`visualization_at(state)` resolver must run or retrieve the appropriate flow
model for the scheduled altitude, throttle, nozzle condition, and chemistry
assumptions. The visual request's `output_frame_id` remains the bundle's local
support frame; source location and attitude are carried in snapshot metadata
for a renderer or downstream world-frame composition step.
