# Visualization evaluation plan v1

The [master roadmap](product_suite_master_plan_v1.md) puts the
[simple spatial region viewer](coverage/regions.html) first. Verify raw
polygons against their source. Check the derived single-cell geometry
for paired edges, exact area coverage, unique point ownership and
exterior rejection. Preserve the distinction in exports and labels. Independent comparisons
below are still required for physical acceptance.

## Purpose

The visualization surface is an evaluation and debugging tool for the public
exhaust-plume contracts. It is not a new physics product and it must not turn
an exploratory display into a validated geometry, radiation, ray, or detector
claim.

The current strict `exhaust_plume.api.ProductResult` union contains four
independent product families:

1. `plume.visual.sectioned-tube@1` — oriented sectioned-tube geometry;
2. `plume.signature.spectral-radiant-intensity@1` — unresolved spectral
   radiant intensity;
3. `plume.optical.spectral-ray-transfer@1` — resolved ray source radiance and
   background transmittance;
4. `plume.engineering.flux-section@1` — engineering flux handoff data.

Visualization covers both this compatibility result union and the canonical
`exhaust_plume.api.v1` request/result contracts. These are separate adapter
surfaces: canonical Signature and ray results need their exact requests to
recover direction/wavelength axes and ray geometry. The request digest in
result metadata is the binding check. FPA remains a downstream typed input,
not a fifth plume provider.

Focal-plane visualization is a downstream lane. It requires an explicit
camera/optics/detector operator result and must not be synthesized from a
visual tube or a signature table.

### Contract surfaces and adapter coverage

| Surface | Current adapter | Coverage rule | Remaining gate |
| --- | --- | --- | --- |
| Compatibility `ProductResult` union | `exhaust_plume.api.visualization` | Four declared families: sectioned tube, spectral radiant intensity, spectral ray transfer, and engineering flux section. The sectioned-tube adapter includes arbitrary plane cuts through its deterministic display mesh, with declared channels interpolated over the same triangles and nulls preserved. Signature grids and exact-direction line projections preserve the provider's uncertainty payload verbatim; consumers use the exact direction index and declared uncertainty schema without adapter-side inference. | Complete the API-to-view matrix and held-out geometry/feature comparisons. A compatibility slice is a display-mesh cut, not a physical flow-field slice. |
| Canonical v1 products | `exhaust_plume.api.visualization_v1` plus `exhaust_plume.products.workflow_v1_gallery` | Exact request/result pairs for sectioned-tube geometry, Signature, and ray transfer. Verify the metadata request digest; preserve the immutable public request, declared axes, masks, source context, and ray fields. The exact request stays in source context through derived views, including settings not projected into samples such as operating point, partial-result policy, and ray quality profile. Sectioned-tube geometry has source-bound XY/XZ/YZ orthographic projections and arbitrary plane cuts through its deterministic display mesh; cut contours carry section channels interpolated on those mesh triangles. Signature has exact-direction spectra, nonuniform-wavelength heatmaps, and a direction-sphere view over exact 3D samples. Ray transfer has requested-ray interval views and separate source-radiance, transmittance, and optional optical-depth heatmaps. The static gallery exports the exact request/result payload, a view specification, CSV samples, and per-artifact SHA-256 digests. Known standardized section-channel units are carried through mesh, station, and plane-slice views. The sectioned-tube summary and optional visual bounds remain attached through adapted data, meshes, projections, and slices; the adapter also checks that bounds presence matches `include_visual_bounds`. | Complete the API-to-view field audit and keep renderer regressions in the product check set; held-out geometry, Signature, and ray accuracy remain separate acceptance gates. Standard channel IDs define their units (`1` or `rad`). Custom unit metadata is not part of the frozen v1 wire result and therefore remains unspecified in canonical views; the five-lane evaluation bundles retain their unit-bearing channel metadata. |
| Mission-time ray-transfer samples | `MissionRayTransferEvaluator`, `MissionRayTransferTimeline`, and `render_mission_ray_transfer_gallery` | Exact request/result samples are bound to each mission state. Ray geometry may change over time; wavelength and frame axes remain compatible, and the caller preserves ray-index meaning. The gallery emits exact-snapshot XY/XZ/YZ ray projections and separate radiance/transmittance/optional optical-depth spectra, a masked time-by-ray heatmap, XY/XZ/YZ source-position samples in their declared frame, and hashed CSV/JSON/HTML artifacts. | Keep ray-index mapping explicit; do not interpolate across mission time or ray slots or infer a frame transform. Renderer regressions remain in the product check set; physical ray-transfer acceptance remains separate. |
| Axisymmetric rotational MOC open nozzle field | `visualize_axisymmetric_rotational_field` and `render_axisymmetric_rotational_field_gallery` | Source-bound exact x–r fronts, marched nodes, geometry-only cells, axis boundary state, thermodynamic values when supplied, local compatibility/entropy residuals, and the full source-result digest. Offers equal-scale meridional geometry and exact-node axial traces with selectable state/residual quantities; exports offline HTML, JSON, and CSV with artifact hashes. | Keep the symmetry-axis state as boundary data outside the singular `1/r` update. The view is a planar meridional research section; it does not revolve the mesh, infer cell-center values, establish plume closure, or enable production claims. |
| Planar rotational MOC open source strip | `visualize_moc_rotational_source_strip` and `render_moc_rotational_source_strip_gallery` | Exact solved nodes and local residuals, shock/ambient/characteristic paths, open-cell polygons, ambient interpolation brackets, and source-result digest. Offers x–y spatial and axial-node-trace views with selectable Mach, flow angle, entropy, and residual channels; exports offline HTML, JSON, and CSV with artifact hashes. Cells carry geometry only; no cell-center values or axisymmetric envelope are inferred. | Keep the view research-only with physical closure false and production claims disabled. It visualizes a pressure-matched open strip, not an independently closed plume or a production shock-cell solution. |
| FPA downstream result | `exhaust_plume.validation.fpa_visualization` and FPA workflow modules | Consume an explicit FPA pixel result and source-bound ray identity; view specs bind the exact image and optional seeded noise/digitization samples; pixel values remain band-integrated unless a spectral pixel cube is declared. | Camera/detector observation intake and held-out pixel-space comparison. |
| Typed spatial capability payload `AxisymmetricZoneField` | `api.spatial_visualization.visualize_axisymmetric_zone_field` returns exact x-r zone polygons, zone IDs, cell indices, phases, scalar channels with units, axis definition, provider fidelity/applicability, provenance, termination, and snapshot/content digests. | `render_axisymmetric_zone_field_gallery` shows pressure, temperature, density, and Mach in separate equal-scale x-r panels and writes source-bound JSON/CSV plus hashed artifacts. The combined spatial-capability adapter/gallery and canonical API selection passes (`27 passed`); the rendered sample was visually inspected. The legacy tube adapter remains a separate maximum-radius envelope view. | Held-out provider geometry/feature comparisons remain open. Keep the x-r plane distinct; do not revolve polygons or infer a 3-D field. |
| Typed supporting capabilities `SpatialSupport` and `ProjectedAreaCapability` | `visualize_spatial_support` exposes the exact provider-declared 3-D AABB, support definition, extent, and conservative declaration through XY/XZ/YZ projections. `visualize_projected_area` exposes the declared area and closed-zone count as numeric data. Both views bind capability payload and snapshot identity, fidelity, applicability, provenance, and termination where supplied. | `render_spatial_support_gallery` plots the three exact AABB projections; `render_projected_area_gallery` presents numeric metadata only. JSON/CSV/image outputs are source-bound and hashed. Provider conservatism remains a provider declaration, not a view-validated fact. Support and area previews were visually inspected. | Held-out support/area comparisons remain open. Do not infer a plume surface from an AABB or infer shape from projected area. |
| Capability registry entries with identity only and no concrete result payload | No generic visualization adapter | Registry membership alone does not supply samples, units, masks, or axes. | Add a view only alongside a declared typed result payload and its contract-specific validation. |

### Typed spatial capability views — 2026-12-10

The three concrete typed spatial payloads now have direct snapshot-bound
renderer-neutral views and galleries. `AxisymmetricZoneField` retains exact
x-r polygons and scalar channels; `SpatialSupport` projects its exact AABB to
XY/XZ/YZ and labels conservatism as provider-declared; `ProjectedAreaCapability`
retains only area and closed-zone count. The galleries export hashed,
source-bound JSON/CSV and PNG artifacts. The combined focused adapter/gallery
and canonical API selection passes (`27 passed`); Ruff passes and Pyright
reports zero diagnostics. All three sample images were visually inspected.
This closes local adapter coverage for these payloads, not held-out geometry
or feature acceptance. The legacy sectioned-tube adapter remains a separate
sampled maximum-radius envelope; no view implies revolution into a 3-D field.

Capability registry entries that contain identity without a concrete result
payload remain outside this adapter set. Add a view for such a capability
only alongside its typed samples, units, masks, axes, and contract-specific
validation.

### Public contract field-preservation audit — 2026-11-17

The current compatibility `ProductResult` union and canonical v1
request/result pairs have been checked against their renderer-neutral
adapters. Each declared payload field has a corresponding view field or is
retained in exact source context; this is API conformance evidence, not
physical-product acceptance.

| Contract family | Fields retained by the view | Evidence and boundary |
| --- | --- | --- |
| Compatibility sectioned tube | Envelope context; section geometry and frame; feature-channel IDs, semantics, units, associations, components, values/masks; support definition. | Geometry, line-data, mesh, and plane-slice adapters. Plane slices interpolate over the display mesh and do not reconstruct a physical flow field. |
| Compatibility Signature | Envelope context; exact direction and wavelength axes; radiant-intensity samples; validity; provider-defined uncertainty metadata. Exact-direction lines retain the complete uncertainty payload and direction index without guessing its schema. | Grid/line adapters. Numeric uncertainty is rendered only for the gallery's explicitly recognized aligned schema. |
| Compatibility ray transfer | Envelope context; ray IDs, origins, directions, wavelength axis, source radiance, background transmittance, validity, item status, and aggregate `next_page_token`. | Line and aggregate adapters. Source radiance, transmittance, validity, and status remain separate fields. |
| Compatibility flux section | Envelope context; time, section frame and pose, normal, area, mass flow, momentum flux, energy flow, species flows, pressure values/residual, second moment, provenance, applicability, and uncertainty. | Flux glyph adapter. It retains engineering handoff data without turning it into plume geometry. |
| Canonical v1 sectioned tube | Exact request and result metadata; sampled sections, requested channels, standardized units where the channel defines one, summary, and optional visual bounds. Custom channel units are absent from the frozen wire result and remain unspecified. | Request-bound visualization, orthographic projections, mesh, and plane slices. Geometry remains a tessellated display interpretation. |
| Canonical v1 Signature | Exact request and result metadata; directions, wavelengths, intensity, validity, direction statuses, and supplied absolute standard uncertainty. | Grid, exact-direction spectra, and exact sampled-direction wavelength slices. No angular interpolation or binning is implied. |
| Canonical v1 ray transfer | Exact request and result metadata; ray geometry and intervals, wavelengths, source radiance, transmittance, validity, ray status, hit, optional optical depth, and optional returned intersection intervals. | Request-bound ray lines and exact-wavelength slices. Intersections are retained only when supplied and must lie inside the exact request interval. |

The focused compatibility and canonical Visualization API/gallery selection
passes (`93 passed`, 2026-11-17). The broader current renderer selection also
passes (`107 passed`), covering compatibility and canonical galleries, the
five-lane model gallery, Signature/ray timelines, and the FPA gallery. This is
local adapter and renderer evidence; held-out geometry/features and external
Signature, ray, and pixel acceptance remain separate gates. FPA is not a
member of either plume-result union and retains its own downstream pixel
contract and observation gate.

### Renderer/view coverage audit — 2026-11-17

| Result family | Renderer-neutral surface | Rendered view families | Regression coverage | Acceptance still open |
| --- | --- | --- | --- | --- |
| Compatibility sectioned tube | `api.visualization` tube projection and mesh/slice adapters | 3-D mesh, orthographic views, stations/channels, arbitrary display-mesh cuts, masks, bounds, quality diagnostics | `tests/src/api/test_visualization.py`, `tests/src/products/test_visualization_gallery.py` | Held-out geometry, physical features, and across-provider comparison |
| Compatibility spectral radiant intensity | Signature grid and exact-direction projection | Wavelength spectra, direction-by-wavelength heatmaps, uncertainty, linked exact selections | Same compatibility adapter/gallery selection; `tests/src/products/test_signature_timeline.py` | Provider-bound spectral/angular/time comparisons |
| Compatibility spectral ray transfer | Ray-line, aggregate, and exact-wavelength projections | Ray geometry, source radiance, transmittance, optional optical depth/intersections, masks/status | Compatibility gallery selection; `tests/src/products/test_ray_transfer_gallery.py` | Physical path/radiance comparisons against eligible measurements |
| Compatibility engineering flux section | Flux glyph projection | Section pose, momentum and second moment, mass/energy/species/pressure values, uncertainty | Compatibility adapter/gallery selection | Provider-specific engineering-flux validation |
| Canonical v1 sectioned tube, Signature, and ray transfer | `api.visualization_v1` exact request/result adapters | Tube orthographic and plane cuts; exact Signature direction/wavelength slices; exact ray wavelength slices and transfer fields | `tests/src/api/test_standard_visualization.py`, `tests/src/products/test_workflow_v1_gallery.py` | Held-out geometry, spectral, and ray acceptance; no implicit interpolation |
| Five computational solver lanes | `StandardizedModelVisualization` and model-gallery set | Per-lane geometry, orthographic/station/channel, field/path overlays, lane metadata and artifact hashes | `tests/src/products/test_model_gallery.py` | Provider-specific external evidence; research and approximate lanes retain their ceilings |
| Cross-product comparisons | `products.workflow_comparison` | Same-domain overlays and diagnostics for the four compatibility result families; mismatched domains remain blocked | `tests/src/validation/test_visual_comparisons.py` | Comparison reports are diagnostic only and do not constitute measurement acceptance |
| Mission-time Signature and ray transfer | Exact-sample timeline projections and galleries | Angular/time heatmaps, selected exact-time views, source pose, ray geometry and spectral panels. The mission Signature gallery also binds altitude, throttle, propellant, operating point, and caller-owned dynamic/ambient state to each exact Signature result. | `tests/src/products/test_signature_timeline.py`, `tests/src/products/test_mission_timeline.py`, `tests/src/products/test_ray_transfer_gallery.py` | Held-out temporal/angular/ray evidence; no temporal or ray-slot interpolation. Mission telemetry is caller-provided state, not a vehicle-dynamics or plume-physics solver. |
| Planar rotational MOC open source strip | `visualize_moc_rotational_source_strip` and offline gallery | x–y cells and fronts, exact-node parameter coloring, axial sample trace, source-bracket inspector, local residuals, source digest | `tests/src/products/test_moc_rotational_visualization.py` | `3 passed`; renderer data is research-only and does not establish physical closure or production shock-cell eligibility |
| Axisymmetric rotational MOC open nozzle field | `visualize_axisymmetric_rotational_field` and offline gallery | Equal-scale x–r meridional field, exact source and marched fronts, exact thermodynamic solver nodes, geometry-only cells, separately retained axis boundary state, local residuals | `tests/src/products/test_moc_axisymmetric_visualization.py` | `3 passed`; reference numerical and research-only, with no axis reflection, global closure, or production claim |
| Downstream FPA | Exact image/sample-bound FPA spec and projection | Expected and seeded sample arrays, detector response, validity, full-well mask, deterministic/sample ADC masks, interactive pixel inspector | `tests/src/products/test_fpa_gallery.py`, FPA selections recorded in `fpa_sample_visualization_validation_v1.json` | Camera/detector calibration and measured held-out pixel/count observations |

The current cross-surface regression command is:

```bash
PYTHONPATH=.:src pytest -q \
  tests/src/api/test_visualization.py \
  tests/src/api/test_standard_visualization.py \
  tests/src/products/test_visualization_gallery.py \
  tests/src/products/test_workflow_v1_gallery.py \
  tests/src/products/test_model_visualization.py \
  tests/src/products/test_model_gallery.py \
  tests/src/products/test_signature_timeline.py \
  tests/src/products/test_ray_transfer_gallery.py \
  tests/src/products/test_fpa_gallery.py \
  tests/src/validation/test_visual_comparisons.py
```

The observed result was `134 passed` in 33.08 seconds. This closes the current
contract-to-renderer software audit for the listed result families, not the
product-level or physical validation gates above.

The mission-time ray-transfer gallery is implemented through
`render_mission_ray_transfer_gallery` and exported from
`exhaust_plume.products`. Its exact-time selector links each sample's ray
geometry and spectral panels; the shared heatmap uses exact sample slots and
masks invalid values. The source trajectory and ray geometry retain separate
frame labels. CSV and source JSON preserve query lineage, while every emitted
view, data file, and HTML selector is recorded with a SHA-256 digest. A
representative artifact set was rendered and visually inspected. The focused
gallery plus mission-timeline selection passes (`43 passed`); Ruff and Pyright
are clean. These are local renderer and query-contract checks only. The
gallery remains diagnostic, and held-out physical ray-transfer acceptance is
still open.

The canonical sectioned-tube gallery renders a default midpoint cut
perpendicular to the local centerline direction and accepts additional exact
planes through `plane_slices`. Pass an empty sequence to omit plane cuts.
Each cut exports a contour image, point CSV with output-frame and plane-local
coordinates plus aligned channels, and per-channel color views when channels
are declared. The canonical view settings record each normalized plane,
origin, source frame/time, interpolation interpretation, and channel units;
the artifact manifest hashes every output. These are piecewise-linear
display-mesh views, not physical flow-field slices.

The planar rotational-MOC source-strip gallery consumes the typed open-strip
result directly. It plots the solver's exact characteristic nodes over the
retained cell polygons and exact shock, ambient-companion, and interior-front
paths. The x–y spatial view preserves equal physical scale; the axial sample
trace can select Mach, flow angle,
entropy over R, and retained local residuals. Ambient interpolation brackets
are visible in the offline gallery and remain in its JSON export; the CSV
contains only solved nodes. Cell polygons have no cell-center values, and the
view makes no axisymmetric or physical-closure claim. HTML, JSON, and CSV are
bound to the source-result digest and carry SHA-256 artifact records.

The axisymmetric rotational-MOC gallery consumes the typed nozzle-startline
field directly. It shows exact solver fronts, node states, and open-cell
polygons in an equal-scale meridional x–r view, with an exact-node trace for
the selected state or residual. The source profile digest and full result
payload are retained and hashed. The nozzle-axis state is displayed separately
as boundary data because the cylindrical compatibility update is singular at
`r=0`; it is not inserted as a solved mesh node. The gallery does not revolve
the section into a 3-D plume or infer values inside cell polygons. It remains
research-only until ambient matching, reflection, global conservation, and
independent source validation are established.

## Shared evaluation contract

Every view must retain and display:

- capability ID and schema version;
- provider, model lineage, model fidelity, validation level, and derivation;
- frame ID, time, snapshot/result identity, and content digest;
- applicability, result status, warnings, and validity masks;
- physical units and coordinate conventions;
- the exact view settings used to create the display.

Invalid or unavailable samples remain masked or gapped. They must not be
silently converted to zero. Display scaling, wavelength-unit conversion,
logarithmic axes, colormaps, downsampling, camera settings, and selected
indices are view settings, not changes to the source result.

## Product view matrix

### Sectioned-tube visual geometry

- 3-D overview of the tessellated tube with frame and support labels;
- XY/XZ/YZ orthographic projections;
- axial centerline and semi-axis plots;
- station selector with ellipse, tangent, normals, radii, and feature values;
- one plot per declared feature channel, including component and association;
- arbitrary plane cuts through the tessellated display mesh, with each
  contour's section channels interpolated over those same mesh triangles and
  aligned point-for-point with its geometry. This is a display-mesh
  interpolation, not a cut through a physical flow field;
- the compatibility `ProductResult` adapter likewise exposes an arbitrary
  plane cut, preserving source frame/time/context and masking any interpolated
  channel point whose contributing mesh values are null;
- the canonical static gallery renders its default midpoint cross-section and
  any caller-supplied arbitrary planes as contour and channel views, with
  exact plane settings and point samples included in the hashed manifest;
- mesh quality diagnostics: finite vertices, face indices, ring resolution,
  bounds, orientation, and degenerate-face checks;
- side-by-side overlays for separate fidelity lanes, with provenance kept
  visible for each result.
- canonical v1 XY/XZ/YZ orthographic projections of each declared section
  ring, with section-station channels and source lineage retained. These are
  display projections, not physical plane cuts; contract-defined units remain
  attached to their source stations. Custom-channel units are unavailable in
  the frozen canonical v1 result and stay unspecified rather than inferred.

Shock diamonds, Mach disks, plume regions, and physical plume endpoints are
shown only when explicitly represented by a declared channel or a separate
spatial/region contract. They are never inferred from a display mesh.

### Spectral radiant intensity

- wavelength spectrum for each selected direction;
- wavelength-by-direction heatmap with masked invalid samples;
- heatmap columns positioned on the declared wavelength grid, preserving
  nonuniform spacing on linear or logarithmic axes; singleton wavelength
  requests display as points without implying a sampled interval;
- direction-unit-sphere view colored by a selected wavelength;
- uncertainty band or uncertainty heatmap when uncertainty is supplied;
- direction table showing the exact 3-D unit vector and status;
- sampled angular-time heatmap for a compatible collection of exact
  request/result pairs, with an explicit display binning policy and no angular
  or temporal interpolation;
- linked exact-direction intensity trace and declared source-pose trajectory
  for compatible time samples, with invalid samples masked;
- wavelength selector and direction selector with linked updates;
- same-axis comparison between independent providers or tables only when
  wavelength and direction domains match.
- exact sampled-direction spectrum and fixed-wavelength values over the
  request's exact 3D directions, preserving status, masks, and supplied
  uncertainty. Do not assign scalar angles, interpolate, or bin directions
  unless a separate view specification declares that transformation.

The contract does not necessarily provide a scalar angular coordinate. The
viewer must use direction index or the exact 3-D direction unless a declared
axis makes a direction cosine meaningful.

### Spectral ray transfer

- 3-D ray-origin/direction bundle view with an explicit display length;
- per-ray source-radiance spectrum;
- separate background-transmittance spectrum;
- ray-by-wavelength heatmaps for each returned field;
- ray table with ID, origin, direction, status, and valid-sample count;
- selected-ray inspector with all source, transmittance, and mask values;
- intersection/path overlays only when the selected contract returns those
  intervals.
- one exact wavelength selected across the requested ray bundle, retaining
  source radiance, background transmittance, validity, status, hit, optical
  depth, and intersection data as separate fields.

The viewer must not infer hit/miss or optical depth from zero radiance or unit
transmittance when those fields are absent from the result.

### Engineering flux section

- section pose and normal glyph;
- momentum-flux vector and scalar magnitude;
- cross-section second-moment ellipse;
- mass-flow, energy-flow, pressure, ambient-pressure, and residual cards;
- species mass-flow bars or stacked bars;
- uncertainty and applicability display;
- ordered section/time plots only when an explicit collection wrapper supplies
  a common axis and shared lineage.

### Downstream focal-plane lane

The downstream boundary is explicit through
`exhaust_plume.validation.fpa_visualization` and the FPA workflow modules. It
consumes an explicit `FpaPixelImage` plus a source-bound ray identity; it does
not add FPA to the public provider capability union. FPA also conforms to the
shared renderer-neutral dispatcher through
`extract_canonical_visualization_data(inputs, fpa_view_spec=spec)`. The
returned `CanonicalFpaVisualizationData` retains the exact view spec and its
digest alongside the renderer projection. Every layer declares its quantity,
unit, axes, and layer-aligned validity mask; pixel layers and the detector
wavelength response curve use separate axis declarations. The pixel image
stores detector-electron quantities; the incoming per-ray spectral-radiance
matrix is not retained as a pixel spectral-radiance cube. The evaluation
surface includes:

- expected-electron image;
- detector spectral response and bandpass view;
- exposure/time-integration view;
- expected ADC image and deterministic digitization settings;
- invalid-pixel mask, noise policy, and camera/optics identity.

The version 4 `FpaVisualizationSpec` and version 5 `FpaViewProjection` retain
operator lineage, exact image and optional sample digests, masks, and the
selected pixel. Their pixel signals are explicitly band-integrated over the
recorded `wavelengths_m` input grid; selecting a wavelength cannot imply a
per-wavelength pixel value. Detector response remains a separate spectral
curve. `render_fpa_gallery` writes static PNG/CSV/JSON artifacts with SHA-256
entries, and `write_interactive_fpa_gallery` writes a standalone no-network
explorer with linked layer/pixel controls and view-spec export. Both can show
seeded synthetic raw charge, full-well-stored charge, sampled electrons,
detector saturation, sampled ADC counts, and ADC rail clipping as separate
layers. Declared camera metadata is limited to image-plane coordinates; the
view does not infer ray directions, hit masks, optical depth, calibrated noise
laws, detections, or measured counts.

Use `load_fpa_gallery_manifest` to reopen a saved static gallery.
`verify_fpa_gallery_artifacts` checks the exported file inventory and hashes.
`verify_fpa_gallery_source` compares the saved lineage and view identities
with a supplied FPA input. These checks establish artifact integrity and
source consistency. They do not establish detector calibration or physical
validation.

The Version 8 source archive and the separate product-alignment archive are
now recovered and verified by their content digests; the intake report also
records all internal checksums as valid. The corpus remains source-centric and
contains no camera, detector, pixel-image, or FPA observation member. The
regenerated readiness report
[`fpa_visualization_readiness_v1.json`](validation/fpa_visualization_readiness_v1.json)
therefore reports `blocked-pending-fpa-measurement`, with both archives
verified and no accepted external claim. Its detector-pixel-count operator
still needs a dedicated observation dataset and required camera/detector
metadata. Archive redistribution and alignment-metadata rights review also
remain open.

This lane is downstream composition. It does not create an FPA provider or a
measured-image claim by itself.

### Five computational model lanes

The model-facing visualization seam is now standardized by
`StandardizedModelVisualization` in
`exhaust_plume.products.model_visualization`. It adapts the fast basic
shock-cell, calibrated reduced-order shock-train, straight top-hat integral,
curved/washed integral, and planar-MOC/reflected-domain lanes to the common
sectioned-tube display. It also retains unit-bearing channels, optional region
polygons, named boundary paths, and lane-specific fidelity/promotion metadata.

The supporting `plume.visual.model-lane@1` capability carries that full
bundle alongside the canonical sectioned-tube result, binding both to the
same provider, request, frame, and snapshot. All five lane adapters now emit
this source-bound result through the common lifecycle. Each view remains
conditional on the fields and geometry returned by its source; the bundle
does not fill missing channels or infer physical structure.

| Fidelity lane | Provider data retained | Canonical Visualization coverage |
| --- | --- | --- |
| Basic shock-cell | Solved zones, flow states, support bounds, reference area, and declared angle/region data | Source-bound model-lane bundle and common gallery; exact zone polygons and declared fields; a matched-flow result without finite zones has no region field; exploratory/unverified ceiling |
| Reduced-order shock train | Calibrated train result, cell metrics, and declared zones/channels | Source-bound model-lane bundle and common gallery; retained zones or metric-derived core envelopes are labeled as calibrated cells, with claim limits visible |
| Straight top-hat integral | Integral result with retained states, channels, paths, and generated display interval polygons | Dedicated straight-integral provider and common gallery; polygon temperature/pressure are endpoint arithmetic-mean display estimates, while section channels retain selected source-state values |
| Curved/washed integral | Solved curved stations, centerline, and returned channels/paths | Source-bound model-lane bundle and common gallery; curved geometry is preserved; no polygon field is retained for radial slice or region-map values |
| Planar MOC/reflected-domain | Retained cells, cell-associated flow samples, residual fields where present, and boundary paths | Source-bound model-lane bundle and common gallery; per-cell sample semantics and research-only ceiling remain explicit |

The five-lane gallery-set fixture verifies one independent bundle and
per-lane artifact manifest. Five provider parity modules compare provider
results with the exact standardizer bundle, including sections, channels,
fields, paths, diagnostics, and claims. The renderer reports unavailable
views when a lane does not retain the needed field. This closes local
provider-to-adapter and gallery coverage; agreement with independent physical
observations remains a separate open gate.

The planar-MOC bundle's inner tube is generated from the same visual request;
its nested result digest, output frame, claims, provider identity, and snapshot
are checked against the outer bundle result. This preserves the 2-D field and
does not reinterpret its illustrative projected envelope as an axisymmetric
solution.

The standard model gallery accepts the public MOC result directly, exports
that exact result beside its renderer bundle, and binds the view spec to both
the renderer-bundle and source-result digests. Its default field panel selects
the first declared physical field channel; explicit selections remain
available. A rendered MOC cell/Mach panel and the illustrative overview were
visually reviewed. They retain the research label and do not establish
provider-observation agreement or physical acceptance.

The planar-MOC result is shown as retained 2-D field cells and boundaries plus
an explicitly illustrative projected envelope. The MOC provider now exposes
the retained bundle through the supporting model-lane capability; this does
not authorize a production claim. See
[`model_visualization_standard_v1.md`](model_visualization_standard_v1.md) for
the lane matrix and required views.

The retained source-point Prandtl--Meyer expansion fan also has a dedicated
`standardize_moc_expansion_fan_visualization` adapter into the same planar-MOC
bundle and gallery. It preserves each triangular fan sector with explicit
region labels and cell-centroid Mach, flow angle, static and total pressure,
density, temperature, and velocity channels. The caller supplies total
temperature and gas constant because the fan's characteristic state does not
carry absolute temperature. The view retains both characteristic-compatibility
and direct-ray centerline constructions plus the two retained rays that bound
the displayed fan sectors. Its
sectioned tube is an illustrative envelope around the 2-D fan cells; the
adapter labels the fan open and keeps global closure and production claims
false. A bundle digest binds the complete fan view, while canonical product
evaluation still receives its caller-owned source snapshot metadata.

## Interaction model

The first implementation should support linked, deterministic selections:

- visual station ↔ cross-section, frame triad, channels, and local geometry;
- signature direction ↔ spectrum and uncertainty;
- signature wavelength ↔ direction-sphere map;
- ray ID ↔ 3-D ray, spectrum, transmittance, and status;
- flux section ↔ vector, ellipse, species, and residual panels;
- snapshot/time selection only for a compatible collection of results;
- fidelity/provider comparison as separate results, never a merged product.

Each view can export a reproducible `VisualizationSpec` containing the source
result identity, selected slices, axis scales, display units, masks,
colormaps, camera, mesh resolution, and renderer settings. Exported PNG/SVG,
CSV, JSON, or mesh files must carry the source identity and view spec.

## Implementation layers

1. **Contract adapters** — convert public results to renderer-neutral grids,
   lines, glyphs, paths, and meshes. This is the current
   `exhaust_plume.api.visualization` compatibility layer plus the canonical
   `exhaust_plume.api.visualization_v1` request/result adapter.
2. **View-state primitives** — typed view specifications, selections, axis
   policies, validity policies, metadata panels, and deterministic defaults.
3. **Static renderers** — testable Matplotlib/JSON/mesh outputs for fixtures
   and reports.
4. **Interactive gallery** — linked selectors and inspectors using only the
   view-state and adapter layers.
5. **Comparison and validation** — aligned overlays, residual views, and
   contract/operator checks with explicit lineage.

No renderer should import solver-private zones, flow states, meshes, or
provider configuration objects.

## Implementation status

The current implementation has completed the renderer-neutral and static
evaluation layers for the four strict `ProductResult` families:

- `exhaust_plume.api.visualization` now exposes typed, selection-resolved
  projections for visual stations/channels, signature directions/wavelengths,
  ray IDs/wavelengths, and flux species. Each projector rejects populated
  selection fields that belong to another product family, so serialized view
  state cannot silently contain selectors that the renderer ignores.
- `exhaust_plume.api.visualization_v1` adapts canonical sectioned-tube,
  Signature, and spectral ray-transfer request/result pairs. It checks the
  result metadata's request digest, carries claims/applicability/provenance and
  snapshot identity, binds Signature directions and wavelengths to the exact
  request, and binds ray origins/directions/intervals to the exact ray request.
  For sectioned-tube geometry, it rejects a result that omits requested visual
  bounds or returns them when `include_visual_bounds` is false.
  Invalid numeric samples stay masked. It preserves declared hit, optical-depth,
  and intersection fields without assigning provider ray IDs or inferring
  missing path data. Arbitrary plane slices now carry section channels through
  the deterministic display mesh, with interpolated values aligned to contour
  points and contract-known units preserved. These sampled fields are still
  display interpolation, not a physical flow-field slice. The geometry mesh is
  derived from declared sections and does not add shock-diamond or region labels.
  Summary values and optional visual bounds also survive adaptation, mesh
  construction, orthographic projection, and arbitrary plane slicing. The
  public Signature and ray visualization records also validate their axes,
  masks, sample shapes, and frame/time fields against the exact request in
  source context, preventing reconstructed views from relabeling samples with
  unrelated request provenance.
  The canonical v1 adapter module (`17 passed`), public v1 contracts (`7`), and
  Visualization/model galleries (`53`) pass; Ruff, Pyright, and
  `git diff --check` pass on this packet.
- `exhaust_plume.products.workflow_v1_gallery` now renders the canonical v1
  request/result families directly: sectioned-tube overview and XY/XZ/YZ
  projections, exact-direction Signature spectra/heatmaps/direction samples,
  and ray-query intervals with separate source-radiance, transmittance, and
  optional optical-depth views. It exports the exact request/result payload,
  view settings, sample CSVs, source identity, and per-artifact SHA-256
  digests. Invalid samples remain masked, singleton wavelengths are points,
  and the ray geometry depicts requested query intervals only. Static exports
  select a headless Matplotlib backend. The focused canonical gallery and
  adapter selection passes (`24 passed`); Ruff and Pyright pass. This closes
  renderer support for the three current canonical v1 result families, not
  held-out physical accuracy or the complete field-by-field view audit. An
  expanded regression selection including the compatibility visualization
  gallery passes (`60 passed`).
- `exhaust_plume.products.workflow_gallery` provides optional Matplotlib
  galleries for overview/projection/channel/mesh-QA, spectra/heatmap/direction
  sphere, ray bundle/source/transmittance/heatmaps, and flux vectors/scalars/
  second-moment/species views.
- Signature and ray-transfer heatmaps position columns at the actual wavelength
  coordinates, including nonuniform grids and logarithmic display axes.
  Midpoint cell edges support multi-sample grids; one-wavelength results use
  point markers instead of implying a bandwidth that the result does not
  declare. Linear-axis endpoint cells are clipped at zero wavelength rather
  than extending into negative values. Invalid source and uncertainty values
  remain masked.
- Each gallery writes `visualization_spec.json` and `gallery_manifest.json`
  with source identity, fidelity, validation, applicability, provenance,
  warnings, masks/policies, selections, artifact paths, and SHA-256 digests.
  `verify_gallery_artifacts` checks the files beside the manifest against
  the recorded digests and rejects paths outside that directory. The digests
  detect changes to files when the manifest itself is trusted.
- `exhaust_plume.products.workflow_interactive` writes an optional standalone,
  no-network HTML gallery with linked selectors for station/channel,
  direction/wavelength, ray/wavelength, or species. The page can export the
  current selection as a source-bound view-state JSON file. The
  `plume.visualization.interactive-spec-export@1` payload keeps the exact
  hashed base `view_spec` unchanged and stores the live `current_selection`
  separately. `resolve_interactive_spec_export` verifies the source identity
  and base digest, applies the selection through the typed `ViewSelection`
  contract, and checks that selection against the result before returning a
  new spec with its own digest. This avoids pairing a changed selection with
  the digest of an older spec. The ray view highlights origin/direction
  display segments only; its display length does not imply a physical path or
  intersection.
- `exhaust_plume.products.workflow_comparison` provides same-axis, same-frame
  diagnostics for all four standard product families, retaining both source
  lineages and validity counts. Mismatched domains are reported as blocked;
  the output is explicitly not validation evidence. Its optional static
  renderer emits an aligned overlay PNG beside the JSON report.
- `exhaust_plume.products.workflow_model_gallery` provides a separate
  bundle-bound static gallery for the five computational model lanes. It
  writes the complete standardized bundle, a deterministic model view spec,
  3-D overview, orthographic/station views, section-channel plots, and
  explicitly retained field/path overlays. Per-artifact SHA-256 digests are
  recorded for every JSON and PNG in both lane and five-lane manifests. The
  bundle digest, claim ceiling, diagnostics, and warnings travel with the
  artifacts; rendering cannot promote a research or approximate lane.
- `render_model_visualization_gallery_set` wraps those per-lane galleries into
  an exact five-lane acceptance set. Each lane remains in its own directory
  with its own bundle/spec digest and claim metadata; the top-level manifest
  proves lane completeness without creating a merged physical result.
- The strict ray contract still has no hit mask, optical depth, or intersection
  interval. The gallery records that limitation and does not infer it from
  zero radiance or unit transmittance. The strict visual contract likewise does
  not acquire shock-diamond or plume-region claims from tessellation.
- The basic shock-cell adapter now preserves explicit source-region labels and
  the legacy solver's declared oblique-shock/flow-turn angles when converting
  closed zones. They are emitted as polygon-aligned metadata and masked scalar
  channels in radians; the adapter does not infer angles or shock strength
  from display geometry.
- `exhaust_plume.products.signature_timeline` now joins compatible exact
  signature request/result pairs into renderer-neutral sampled angular maps,
  direction traces, and source-pose trajectories. It retains the request axes,
  forbids changing grids and temporal interpolation, and represents missing or
  invalid bins as masked values rather than zeros.
- `render_signature_timeline_gallery` now also emits a self-contained,
  no-network HTML time scrubber. Each slider position selects one exact sample
  and links its angular-bin heatmap, source pose in its own frame, validity
  counts, and result ID. The pose panel labels its x-z projection explicitly;
  the heatmap labels radiometric units and leaves empty bins visibly masked.
- `exhaust_plume.contracts.visualization` now adapts canonical v1 visual,
  Signature, and spectral ray-transfer results, plus axisymmetric zone,
  conservative support, and projected-area capabilities. Signature and ray
  views require their exact request/result pair because those result contracts
  intentionally omit their direction/ray axes; masks, statuses, intervals,
  uncertainty, and source lineage remain intact.

## Shared API result coverage audit (2026-11-13)

This matrix separates registered result contracts from renderer support and
keeps unimplemented capability identities visible. Static and interactive
refer to local evaluation surfaces; neither implies physical or measurement
validation.

| Public result or input family | Required binding | Renderer-neutral and rendered views | Current surface / remaining audit |
| --- | --- | --- | --- |
| `VisualSectionedTubeResult` (`plume.visual.sectioned-tube@1`) | Exact visual result metadata | Tube overview, orthographic projections, station inspector, declared channel plots, mesh QA; static and linked interactive gallery | Regions and shock features must be returned as declared data; never inferred from tessellation |
| `SpectralRadiantIntensityResult` (`plume.signature.spectral-radiant-intensity@1`) | Exact `SpectralSignatureRequest` plus result | Spectrum, wavelength/direction heatmap, direction sphere, uncertainty and masks; static and linked interactive gallery | No invented scalar angle; time maps use compatible exact samples and do not interpolate |
| `SpectralRayTransferResult` and canonical `CanonicalSpectralRayTransferData` (`plume.optical.spectral-ray-transfer@1`) | Exact `SpectralRayTransferRequest` plus result; canonical adapter verifies request digest and frame | Compatibility result: ray bundle and linked source-radiance/transmittance views. Canonical v1: exact requested `t_min`/`t_max` projections, separate source-radiance/transmittance spectra and fields, provider-supplied absolute-standard-uncertainty error bars/field, masked samples, and exact source export; static and linked interactive gallery | Compatibility result does not add uncertainty to its frozen DTO. Canonical v1 makes absent estimates explicit and does not infer hit masks, path intervals, or uncertainty. Canonical route browser interaction and provider-bound path/radiance comparison remain open |
| `PlumeFluxSectionResult` (legacy compatibility witness) | Exact single-section result and envelope | Section pose, flux vector/scalar, second moment, species, residuals; legacy static and linked interactive gallery | Does not define a station collection or authorize a series view |
| `EngineeringFluxSectionResult` (`plume.engineering.flux-section@1`) | Exact request/result digest, source snapshot time, output frame, centerline reference, ordered requested arc-length stations, and per-station status/sampling method | Source-bound station scatter plots plus a linked interactive quantity/station inspector for mass flow, species flow, vector components and magnitude, stagnation-enthalpy flux, pressure, pressure residual, second moments, area, and radius; exact status/field CSV and JSON exports | Uses requested stations only, with no interpolated display points. Failed rows remain blank; uncertainty payload is preserved without interpreting arbitrary producer fields. Provider evaluation and measurement validation remain pending |
| `SpatialSupportResult` / `SpatialSupport` (`plume.spatial.support@1`) | Exact result metadata when available; payload-only adapter marks lineage unavailable | Declared support bounds in three orthographic views, characteristic extent, conservativeness; static gallery | No inferred plume geometry or flow; payload-only DTO has no provider/snapshot provenance |
| `ProjectedAreaResult` / `ProjectedAreaCapability` (`plume.spatial.projected-area@1`) | Exact result metadata when available; payload-only adapter marks lineage unavailable | Declared area scalar and closed-zone count; static gallery | No shape, viewing direction, radiance, or detector-image inference |
| `AxisymmetricZoneFieldResult` / `AxisymmetricZoneField` / `AxisymmetricZone` (`plume.spatial.axisymmetric-zone-field@1`) | Exact result metadata for result form; raw field form has only its declared fields | Separate axial/radial views for declared pressure, temperature, density, Mach, phase, and optional declared angles; JSON/CSV; static and linked interactive gallery with exact polygon/zone selection and quantity/phase selector | Bound view spec and source/data digests; selected-zone inspector and exact JSON/CSV exports. Raw payloads explicitly have no source provenance. No 3-D revolution, between-zone interpolation, or inferred regions. Focused renderer checks pass; browser runtime remains open |
| `ModelLaneVisualizationResult` (`plume.visual.model-lane@1`) | Exact provider/request/snapshot bundle | Five independent fidelity galleries with declared geometry, fields, regions, paths, axial profiles, masks, and diagnostics; time views consume exact mission snapshots | Per-lane views are conditional on retained data; no cross-lane promotion or source-field inference |
| `FpaVisualizationInput` (downstream operator result, not a primary plume provider) | Exact `FpaVisualizationSpec` bound to the complete input digest, including a pixel image bound to its exact source result | Pixel layers, detector spectral response, exposure, IFOV/FOV, declared PSF kernel/scope/edge policy, and digitization views; static and standalone interactive gallery | Missing/mismatched source-image or optics binding is rejected; invalid PSF support remains masked; no inferred camera rays, optical depth, detections, noise realization, or measured counts |
| `plume.spatial.local-field@1` (`SpatialLocalFieldResult`) | Ordered `(x, r, 0)` points in the exact result frame, composite `<percent-encoded-field_id>/<percent-encoded-channel_id>` IDs, exact request digest, source-result/snapshot lineage; each channel declares semantic, unit, sampling method, per-point status, and optional source uncertainty | Equal-scale selectable XY/XZ/YZ exact-point maps, field selector, click or exact-point selector, per-point status/uncertainty inspector, point/status JSON and CSV; digest-bound static and linked interactive galleries | Containing-cell values are available for basic shock-cell, reduced-order shock-train, straight-integral, and planar-MOC results with retained polygons; no interpolation or extrapolation. Off-plane, unsupported, ambiguous, and missing samples fail closed or retain explicit statuses. Curved/washed integral has no cell field and does not advertise this capability. Provider measurement validation remains pending; manifest keeps `release_supported: false` |
| `plume.image.spectral-radiance@1` (`SpectralRadianceImageResult`) | Exact ray request/result and pixel-geometry digests; per-pixel source radiance, separate background transmittance, validity, and wavelength axes | Source-radiance and transmittance maps at a selected wavelength; validity map; separate selected-pixel radiance and transmittance spectra; exact JSON/CSV; source-bound static gallery and linked interactive pixel/wavelength viewer | Implemented for exact pixel row/column coordinates; the shared canonical dispatcher passes the exact result to its digest-bound renderer. Invalid values remain masked and export blank in CSV. Pixel indices do not imply angles or physical coordinates. Provider sampling and measurement validation remain open. FPA views consume the downstream detector input; detector electrons are not source radiance |

## VIZ-2 API/view conformance audit (2026-11-14)

The audit matched every public result/input row above to its actual renderer
entry point and focused software regression. It found one dispatch gap:
axisymmetric zones had a dedicated renderer and canonical adapter, but the
shared static dispatchers did not route the source-bound result or canonical
DTO. `render_product_gallery` and `render_capability_gallery` now route both
forms to the digest-bound zone gallery.

| API/view family | Renderer path covered | Focused software evidence |
| --- | --- | --- |
| Sectioned-tube, Signature intensity, ray transfer, and legacy flux section | `render_product_gallery`; `write_interactive_product_gallery` for linked views | `tests/src/products/test_visualization_gallery.py`; Signature query and time behavior in `test_signature_mvp.py` and `test_signature_timeline.py` |
| Engineering flux section series | `render_product_gallery`; `write_interactive_product_gallery` | `tests/src/products/test_engineering_flux_section_gallery.py` |
| Spatial support and projected area | `render_product_gallery` / `render_capability_gallery` | `tests/src/products/test_visualization_gallery.py` |
| Axisymmetric zone field | `render_product_gallery` / `render_capability_gallery`; `write_interactive_product_gallery` | `tests/src/products/test_zone_gallery.py`; `test_axisymmetric_zone_interactive_gallery.py` |
| Five independent model lanes | `render_model_visualization_gallery` and gallery-set dispatcher | `tests/src/products/test_model_gallery.py`; `test_model_visualization.py` |
| Downstream FPA input | `render_fpa_gallery`; `write_interactive_fpa_gallery`; canonical Visualization extraction with exact FPA spec | `tests/src/products/test_fpa_gallery.py`; `tests/src/validation/test_fpa_visualization.py` |
| Spatial local field | `render_product_gallery`; `write_interactive_product_gallery` | `tests/src/products/test_spatial_local_field_gallery.py` |
| Spectral radiance image | `render_product_gallery`; `write_interactive_product_gallery` | `tests/src/products/test_spectral_radiance_image_gallery.py` |

The focused cross-family selection passes **113 tests**. Ruff passes, the
canonical registry-to-matrix checker reports 10 IDs exactly once, and
`git diff --check` passes. A local Chromium 140 run opened the standalone zone
and local-field galleries: zone click and keyboard selection, phase selection,
JSON/CSV/view-spec downloads, invalid local-field masking/status, point
selection, and view-spec download all worked with zero page errors. Screenshot
review corrected a duplicate polygon in the inspector and an overlapping
radial-axis label. This browser check covers representative galleries only.
Provider measurement agreement remains separate and unproven.

The `CapabilityId` enum also names helper categories without independent
typed request/result contracts, including `centerline-tube-field`,
`local-flow-state`, `optical-medium`, `scene-radiance-renderer`, and
`uncertainty`. They are explicitly outside the supported standard renderer
input surface at this revision; reconsider them if standalone typed contracts
are added.

The distinct model gallery standardizes the five solver lanes through
`StandardizedModelVisualization`; its field polygons, region labels, named
paths, and claim metadata remain source-declared. The source-point expansion
fan uses an explicit adapter into the planar-MOC lane and remains
research-only. Signature timeline views consume exact compatible
request/result samples and do not interpolate between them. These are
renderer and contract capabilities, not physical validation evidence.

The canonical axisymmetric-zone capability has static and linked interactive
renderers for `AxisymmetricZoneFieldResult`, `AxisymmetricZoneField`, one
`AxisymmetricZone`, and the canonical renderer-neutral projection.
`render_product_gallery` and `render_capability_gallery` both route supported
zone data to `render_axisymmetric_zone_gallery`. It emits
separate axial/radial views for pressure, temperature, density, Mach, and the
declared phase categories, plus exact JSON/CSV zone data and digest-bound view
metadata. The linked view selects a declared physical quantity or phase and
an exact polygon/zone, and exports the exact embedded zone values. It retains
geometry status and the axis definition. The gallery
does not revolve the supplied 2-D zones into 3-D, interpolate between zones,
or invent provider/source provenance absent from the contract. Three focused
renderer-specific tests pass, and the scalar and phase views were visually
reviewed. Direct static renderers now cover both remaining capability
payloads: support is shown as three orthographic projections of its declared
AABB, with zero-width dimensions rendered as lines or points without added
thickness, while projected area is shown only as a scalar plus closed-zone
count. Canonical adapters accept matching `CanonicalVisualizationSourceContext`
metadata; the view spec binds the separate payload and source-context digests,
and the manifest records provider, result, snapshot, frame, time, and
provenance. Payload-only legacy calls explicitly mark lineage unavailable.
The public source-bound `SpatialSupportResult` and `ProjectedAreaResult`
contracts now register versioned schemas and deterministic fixtures. The
canonical basic shock-cell provider evaluates both through the shared
snapshot lifecycle; exact request, snapshot, time, output frame, and provider
lineage remain attached. Support is explicitly limited to the solver's x-r
section embedded at z=0, and reference area is identified as the nozzle-exit
disk rather than a view-dependent projection. Result claims remain
engineering-approximate with radiation not applicable. Canonical visualization
dispatch consumes the results directly; payload-only legacy inputs remain
lineage incomplete. The focused contract, asset-generation, API-import,
provider, and gallery suites pass (`67 passed`), Ruff passes, and
`git diff --check` passes. The all-provider/fidelity view audit and
provider-feature acceptance remain open.

The five-lane gallery integration renders the overview, projections, channels,
fields, field uncertainty, and diagnostics/claims views for representative
result fixtures from every declared lane. The manifest preserves each
independent bundle digest and non-production claim ceiling. The test passes
(`1 passed` in `21.02 s`); Ruff and `git diff --check` pass. Its reduced-order,
curved, and planar-MOC inputs are locally constructed fixtures, so this does
not prove provider-output completeness or external feature agreement.

The 2026-11-13 focused dispatch/gallery check passes **39 tests** across the
public v1 contracts, standardized model visualization, FPA visualization, and
expansion-fan gallery; Ruff passes. The expansion-fan gallery test now selects
Matplotlib's noninteractive Agg backend itself, so the suite also passes
without an environment override on macOS. The full gate remains open for the
exhaustive per-view/per-lane acceptance review, browser-driven interaction,
and provider-bound geometry/feature comparisons.

The linked ray-transfer gallery now renders its declared 3-D ray origins and
directions in XY, XZ, and YZ projections with equal metric scale. The selected
ray is highlighted in all three views, while source-radiance and
background-transmittance plots stay separate and linked to that ray. The
focused gallery regression passes and the embedded JavaScript passes
`node --check`; this closes the orthographic-view slice only. Browser
interaction and provider-bound ray-path comparisons remain open.

The basic shock-cell zone-field capability now has a source-bound v1 result
carrying the exact snapshot metadata and the solver's retained polygons,
labels, scalar states, and optional shock/turn angles. Its canonical gallery
preserves lineage in the manifest and data payload, exports region labels and
angle values/missingness to CSV, groups the phase view by declared region
type, and renders an angle panel only when that angle is supplied. The canonical
provider matches the raw-result adapter field-by-field. Matched-flow
snapshots fail closed for this capability because they contain no finite
zones. The focused contract/provider/gallery suite passes (`32 passed`), and
the strengthened provider-to-gallery lineage/CSV regression passes (`1
passed`); Ruff and `git diff --check` pass. This is basic-lane software
conformance evidence; generated phase and angle panels were visually checked.
It is not provider-observation or physical validation. The
remaining provider/fidelity matrix and observation comparisons stay open.

## Mission-time model Visualization gallery

`write_interactive_model_visualization_timeline_gallery` writes one
standardized static model gallery per exact `MissionVisualizationTimeline`
sample and a standalone no-network page with a discrete sample selector.
Each selection shows the overview, projections, channels, fields,
axial-slices, regions, field-uncertainty, and diagnostics/claims views, plus
the exact source pose, altitude, throttle, remaining propellant, ambient
state, and continuous operating controls. The manifest records every sample's
result and snapshot identity, model bundle and view-spec digests, frames,
retained sectioned-tube arc-length extent, maximum section semiaxis, and
relative artifact paths. Spatial plot bounds are computed over all exact
samples and reused in each per-sample view, so geometry does not autoscale
independently as time changes. Caller-supplied bounds must enclose all
rendered bundle geometry.

The linked geometry chart plots the two retained display-geometry measures
against geopotential altitude only when all samples declare altitude;
otherwise it uses mission time for every point. Points represent exact
evaluated samples, are not connected or interpolated, and update the selected
sample when activated by pointer or keyboard. The values are not validated
physical plume boundaries. The chart does not apply source pose to the local
geometry because the output-frame child relationship is not declared.

The selector never interpolates visual geometry or field channels. Geometry
stays in its declared Visualization output frame; the source pose remains
metadata and is not applied again. The source-trajectory table labels the
source-pose frame separately from the geometry/output frames. Focused gallery
coverage passes for exact sample times, changing mission state, retained
lineage, all declared static views, and relative artifact existence. The
combined timeline/model-gallery suite passes (11 tests), Ruff passes, the
inline JavaScript passes `node --check`, and a Node DOM-shim smoke advances the
selector through both exact samples. Static image review exposed and corrected
crowded 3D overview labels: the shared gallery now uses a horizontal color
scale and a sparse z-axis tick locator while preserving physical bounds and
aspect ratio. This is evaluation tooling and does not create physical,
provider-validation, or production evidence. At this checkpoint, sandboxed
Playwright launches with Chromium, Firefox, and WebKit terminated before a
page could load (Chromium reported a denied Mach-port bootstrap and `SIGTRAP`);
browser interaction was unverified at that time. A later offline Chromium run
with the approved host-browser execution path is recorded below.

The 2026-11-14 geometry-chart update adds an exact-sample series for retained
sectioned-tube extent and maximum semiaxis, selected-point highlighting, and
the altitude-to-time fallback. The complete focused mission-timeline module
passes (33 tests); Ruff and Python compilation pass. This confirms local
contract/rendering behavior only; provider-observation agreement, physical
boundary validity, and real-browser interaction remain separate gates. The
generated page's inline JavaScript passes `node --check`; a Node DOM-shim smoke
confirms both metric series render, activating a sample selects its exact
time, and both corresponding markers receive the selected highlight.

## Signature trajectory and time-series explorer

The Signature evaluation surface needs to show how angular emission changes
over a sampled mission timeline, while making clear which source sample is
being inspected. `write_interactive_signature_timeline_gallery` is exported
from `exhaust_plume.products`. The current static review uses a deterministic
two-sample fixture with valid, invalid-only, mixed-validity, and unsampled
angular bins plus declared uncertainty. Invalid-bearing bins are hatched,
unsampled bins remain blank, valid samples determine the shared color scale,
and the direction trace keeps invalid times as gaps. The renderer exports
per-bin direction membership and uncertainty to
`signature_timeline_heatmap_cells.csv`; point error bars preserve uncertainty
when it is declared at only one sample. The original exact-sample frames at
`t=0` and `t=2 s` also confirm the source-position projection, units, and
lineage.

Its acceptance contract is:

- Select only an exact timeline sample, wavelength, and sampled direction;
  never interpolate a Signature result between times or directions.
- Show a binned angular heat map for the selected exact sample and a separate
  exact-direction trace over the retained timeline samples. Label both axes,
  units, frame IDs, binning, and the selected sample.
- Keep one color range across times for the selected wavelength so temporal
  comparisons remain meaningful. Distinguish empty, invalid, and valid bins;
  do not turn invalid samples into zero intensity.
- Show the source position and its frame with the exact result, snapshot,
  provider, and model-lineage identities. Carry validity and any declared
  standard uncertainty into the view and its exported manifest/spec.
- Label the plotted quantity as source spectral radiant intensity
  (`W sr⁻¹ m⁻¹`). The view does not apply atmosphere, ray transfer, optics,
  detector response, or a radiance measurement operator, and it is not
  validation evidence.
- Export a deterministic view-spec JSON that records the selected exact
  sample, wavelength, direction, frames, source identities, binning, and
  no-interpolation guardrail.

The implementation is publicly exported; 11 focused Signature timeline
tests pass, covering masks, uncertainty, lineage, units, and view-spec
metadata. The per-bin CSV uses explicit LF line endings and has a regression
that rejects platform-dependent CRLF output. The original two-sample
table-provider HTML still passes `node
--check`, and its exact-sample preview remains at
`/private/tmp/signature-timeline-review.html`. The static mask/uncertainty
review artifacts are in `/private/tmp/signature_timeline_mask_review/`.
Visual inspection confirms invalid-only and mixed bins are hatched, unsampled
bins remain blank, the shared color scale is retained, invalid trace samples
are gaps, and isolated declared uncertainty appears as point error bars.
At this checkpoint, browser-driven selector changes and view-spec export were
unverified because sandboxed headless Chrome/Chromium exited with `SIGABRT`.
The later offline Chromium audit below now exercises exact sample, wavelength,
direction, mixed-validity bins, uncertainty, and export. These remain synthetic
review artifacts, not physical or validation evidence. Any unsupported axis
or missing uncertainty remains absent or masked; it must not be filled from a
neighboring sample.

The FPA boundary, renderer-neutral projections, static gallery, interactive
explorer, and validation-readiness checker are implemented. Remaining FPA work
is measurement-data intake and comparison once a camera/optics/detector
observation contract is supplied. The canonical ray-to-FPA adapter now
requires the exact `SpectralRayTransferRequest` with its result, checks the
request digest, frame, wavelength/ray dimensions, and pixel-map request digest,
and carries that request identity into the FPA source and image. Mission-time
FPA evaluation passes the same request to the geometry resolver so each
pixel-to-ray mapping is tied to its own time-sampled ray bundle. This closes a
local lineage gap; it does not provide camera/detector observations or external
pixel-space acceptance. Numeric uncertainty rendering is
capability-bounded: Signature spectra and engineering-flux scalars/species
have explicit schemas, while expected FPA noise variance remains distinct
from a measured uncertainty distribution. Sectioned-tube and ray contracts
currently expose no numeric uncertainty schema, so the gallery retains their
metadata without inventing error bars. Validation datasets must still enter
through their declared measurement-space/operator contracts; a gallery cannot
promote a diagnostic overlay into validation evidence.

The static FPA gallery renders expected electrons, dark electrons, expected
noise variance, and (when available) deterministic ADC counts alongside
optional seeded sample layers, validity masks, detector full-well saturation,
deterministic and sampled ADC clipping, and detector-response metadata. The
noise-variance view remains the expected-uncertainty field; it is distinct from
the supplied seeded sample. Sampled outputs are synthetic engineering data,
not calibrated observations. The FPA view contract and sample artifacts pass
local tests, while held-out pixel/count acceptance remains blocked because the
recovered corpus contains no FPA observations.

The standard Signature gallery also accepts the explicit aligned numeric
uncertainty schema `absolute_standard_uncertainty_W_sr_m` (with a lowercase
`w` compatibility spelling), renders a masked uncertainty heatmap, and
rejects shape or validity-mask mismatches. Free-form uncertainty metadata
continues to be recorded without being interpreted as numeric error bars.

The engineering flux gallery recognizes the opt-in metadata schema
`plume.engineering.flux-section.uncertainty@1`. Its
`absolute_standard_uncertainty` map can declare standard uncertainties for
`area_m2`, `mass_flow_kgps`, `total_energy_flow_W`, `pressure_Pa`,
`ambient_pressure_Pa`, `pressure_match_relative_residual`, and selected
`species_mass_flows_kgps` by species ID. Declared scalar and species values
appear as error bars and in the `absolute_standard_uncertainty` column of
`flux_values.csv`. The gallery rejects non-finite, negative, malformed, or
unknown values under this recognized schema. Unversioned or unknown metadata
remains visible in the manifest but is not interpreted as numeric uncertainty.
This first schema does not describe momentum-vector or second-moment
uncertainty, and no uncertainty is inferred for the sectioned-tube or ray
contracts when those contracts do not provide a declared numeric field.

Standardized model-lane bundles likewise accept optional source-declared
absolute uncertainty for station channels and polygon-field channels. The
model gallery preserves per-sample missingness and renders only available
station uncertainty as a masked display band; it does not infer a confidence
level, fill missing values, or promote the lane's claim ceiling.

The model-lane gallery also writes a source-bound `model.station-inspector`
JSON artifact for the selected station. It carries the exact section pose,
radii, declared channel values and uncertainties, selected path identities,
bundle/view-spec digests, and claim ceiling so downstream renderers do not
need to recover physical parameters from pixels.

## Milestones and exit gates

### M0 — Shared foundation

- persist `VisualizationSpec` and common metadata/validity types;
- define stable selection and display-unit policies;
- round-trip view specs deterministically;
- reject incompatible result/frame/capability selections.

### M1 — Visual geometry gallery

- implement overview, projections, station inspector, channel panels, and
  arbitrary plane slices, and mesh QA;
- verify ring geometry, frame orientation, bounds, finite values, and channel
  alignment;
- render the prescribed, basic shock-cell, and reduced-order fixtures with
  explicit fidelity labels.

### M2 — Signature gallery

- implement spectra, heatmaps, direction-sphere view, uncertainty, masks, and
  exact-axis comparison;
- verify wavelength ordering, direction identity, validity propagation, and
  no accidental angular-coordinate assumptions.

### M3 — Ray-transfer gallery

- implement ray bundle, per-ray spectra, separate transmittance, heatmaps, and
  status tables;
- verify source/transmittance separation, invalid-ray behavior, frame identity,
  and no inferred path claims.

### M4 — Flux/support gallery

- implement section glyphs, vectors, second-moment ellipses, species bars, and
  residual cards;
- add collection wrappers only after a public multi-section/time contract is
  available;
- audit provider and capability coverage across all five fidelity lanes;
  add source-bound views only for exact retained outputs and document each
  lane's unsupported states and claim ceiling.

### M5 — Comparison and downstream composition

- add lineage-aware overlays and residual plots;
- add ray-to-signature consistency views only through the declared operator;
- add the explicit downstream FPA result contract, deterministic views, and
  no-inference guardrails;
- add provider-bound FPA comparison only after camera/detector measurement
  data and the external measurement operator are available.

### M6 — Release evidence

- golden fixture renders and deterministic view-spec snapshots;
- invalid/masked-data interaction tests;
- frame/unit/axis labeling checks;
- product-specific and cross-product validation reports;
- documented performance ceilings for the fast visual lane;
- explicit statement of unsupported views and fidelity limits.

## Non-negotiable guardrails

- A visual tube is not a spectral source, ray field, or detector image.
- A signature table is not geometry or atmosphere-corrected radiance.
- A ray-transfer result is not an FPA result without camera and detector
  operators.
- Higher-fidelity comparisons never mutate or retrain the basic lane.
- A display can expose a claim; it cannot create a claim absent from the
  result contract and validation evidence.

## Spectral-radiance image gallery increment (2026-11-14)

`render_product_gallery` and `write_interactive_product_gallery` now accept
`SpectralRadianceImageResult`. The static gallery renders separate source
radiance and background-transmittance maps, a validity map, and separate
selected-pixel spectra for each quantity. It exports an exact result JSON,
per-pixel/per-wavelength CSV, and a digest-bound view spec. Invalid pixels
remain visibly masked and their CSV radiance/transmittance cells are blank;
their declared status remains in the exports.

The standalone linked viewer selects source radiance, transmittance, or
validity, and allows wavelength and pixel selection by controls or by clicking
the image. Raster display uses nearest source pixels. Axes identify zero-based
pixel row and column; they do not imply angular or physical coordinates. The
result and request lineage remain visible, and FPA detector outputs remain a
separate contract.

The synthetic fixture gallery was visually inspected. Image, generic gallery,
and local-field regressions pass (`28 passed`); Ruff passes and the embedded
viewer script passes `node --check`. These checks verify software behavior
only. Provider-output parity and measurement-space validation remain open.

## API-by-view regression sweep (2026-11-14)

The focused cross-family selection passes **109 tests** across the standard
product galleries, spectral-radiance images, local-field and zone galleries,
five-lane model visualization, FPA views, mission-time visualization, Signature
timeline maps, and FPA visualization contracts. It exercises the current
static and linked-gallery dispatch paths and exact state/request bindings in
these suites. The spectral-radiance image case now enters through
`extract_canonical_visualization_data` before the standard gallery dispatcher.

This is local software and fixture evidence. It does not establish runtime
browser interaction quality, provider-output parity for every model lane,
external observation agreement, or physical validity. Curved-lane spatial
fields remain unsupported because the retained result has no cell polygons;
engineering-flux contract resolution and the broader provider/fidelity
acceptance matrix remain open.

## Canonical API matrix synchronization (2026-11-14)

Added `scripts/check_visualization_api_coverage.py` to compare the canonical
public capability registry with the API-by-view matrix above. Running
`python3 scripts/check_visualization_api_coverage.py` reports that all 10
registered capability IDs appear exactly once, with no stale or unknown IDs.
This closes the registry-to-matrix bookkeeping check. It does not establish
that each renderer covers every retained field, that all five providers emit
comparable data, that browser interactions work, or that any view agrees with
physical observations. Those implementation and validation gates remain open.

## Engineering-flux interactive station explorer (2026-11-14)

`write_interactive_product_gallery` now accepts the canonical
`EngineeringFluxSectionResult` and its result-bound
`EngineeringFluxSectionGallerySpec`. The standalone no-network viewer selects
a declared quantity and one exact requested station, plots values against
centerline arc length, and shows the selected sample's status, sampling method,
position, tangent, section quantities, species, uncertainty, and source
lineage. It includes momentum components, advective and pressure-thrust
components, second-moment entries, and separate stagnation-enthalpy and legacy
total-energy quantities. Failed samples and absent species remain null gaps;
the viewer performs no interpolation.

The focused engineering-flux gallery selection passes (`4 passed`), Ruff
passes, and the generated inline JavaScript passes `node --check`. This is
local contract and renderer evidence. Browser-driven interaction and
provider/measurement acceptance remain separate gates.

## Spatial local-field interactive point explorer (2026-11-14)

`write_interactive_product_gallery` now accepts a source-bound
`SpatialLocalFieldResult` with its digest-bound `SpatialLocalFieldGallerySpec`.
The standalone viewer selects among declared channels and allowed XY/XZ/YZ
projections, plots exact query points at equal metric scale, and lets users
select a point from the control or by clicking its marker. The inspector keeps
the frame, coordinates, value, status, sampling method, and optional
uncertainty together. Failed or unavailable samples use a separate neutral
marker and remain null; no connecting surface, interpolation, path, or time
axis is inferred.

The focused local-field gallery selection passes (`4 passed`), Ruff passes,
and the generated inline JavaScript passes `node --check`. This is local
contract and renderer evidence; browser-driven interaction and provider
measurement acceptance remain open.

## Exact-zone inspector and responsive-layout increment (2026-11-14)

The interactive axisymmetric-zone gallery now shows a compact selected-zone
summary for the chosen quantity, cell, declared region and phase, geometry
status, pressure, temperature, density, Mach, and supplied shock/turn angles.
Exact polygon vertices remain available in a collapsed inspector, while the
existing JSON and CSV exports retain the complete data. The selection summary
announces updates to assistive technology, and long source digests wrap on
narrow screens.

The current 11-module Visualization gallery/timeline regression selection
passes (`132 passed`); the focused zone gallery selection passes (`4 passed`).
Chromium verified quantity and exact-zone controls, keyboard polygon
selection, JSON download, and desktop/mobile layouts with zero page errors and
no horizontal overflow at a 390-pixel viewport. Ruff, the canonical API
coverage checker (10 IDs exactly once), and staged/unstaged whitespace checks
pass. This closes one interactive UI slice; provider agreement, physical
feature acceptance, and external measurement validation remain open.

## Chromium interaction audit across interactive product galleries (2026-11-15)

Headless Chromium exercised three standalone galleries generated from their
contract-test fixtures. The radiance-image view rendered its default source
radiance layer, changed to the validity layer and second wavelength, selected
an invalid pixel, exposed its `invalid_sample` status and mask, and exported a
view spec bound to the exact selected pixel and source digest. The FPA gallery
changed detector layer, pixel column, and wavelength and exported the matching
selection. The engineering-flux gallery changed quantity and selected an
invalid requested station; the inspector preserved the null section and
`interpolation_performed=false`, and the export retained that exact station
and quantity.

The browser audit found two radiance-image defects. The layer identifier
`source_spectral_radiance` did not map to the retained payload field
`source_spectral_radiance_W_m2_sr_m`, raising a JavaScript exception on the
default view. The shared export handler also assumed a nested `source.frame`
although this result carries `source.output_frame_id`. Both paths now handle
the declared payloads, and the image regression checks cover the field mapping
and frame fallback.

All three galleries completed with no page errors, console errors, failed
requests, or external network requests. Their focused Python selection passes
(`13 passed`); Ruff and syntax compilation pass for the changed renderer and
regression. This is local interaction, export, and contract evidence. Browser
coverage alone does not establish provider agreement or external measurement
validation; those acceptance gates remain open.

The same offline browser run also exercised the Signature angular timeline,
mission-time gallery, ray-transfer gallery, standard sectioned-tube,
radiant-intensity, and legacy flux galleries, and the spatial local-field
inspector. It selected the exact `t=2 s` angular sample and wavelength, exposed
a mixed valid/invalid bin with its valid-sample uncertainty, showed the
exact-direction trace with one valid sample out of two, and exported
`temporal_interpolation=false`. Mission-chart clicks selected the exact
`t=10 s` and `t=0 s` samples and loaded eight static views for the selected
state. Ray selection and wavelength updated the linked views and exact source
export. The standard tube, radiant-intensity, and flux pages changed their
station/channel, direction/wavelength, and species selections and exported
matching view specs. The local-field inspector selected an
`outside_applicability` point, preserving its null value and uncertainty,
frame, and no-interpolation status in the inspector and export.

These seven additional pages also completed with zero page errors, console
errors, failed requests, or external network requests. Together with the
radiance-image, FPA, and engineering-flux checks above and the earlier
axisymmetric-zone browser check, the current evidence covers the identified
interactive product surfaces. It does not close the five-lane retained-field
audit, provider geometry/feature comparisons, or any physical measurement
validation.

## Five-lane retained-field and view audit (2026-11-15)

The five provider parity modules and representative standardizer/gallery
checks pass (**30 passed**). Together they compare each provider result with
its lane bundle and exercise the independent five-lane gallery manifests,
per-lane view artifacts, and masked MOC field values. Ruff, Python syntax
compilation, staged/unstaged `git diff --check`, and the 10-ID canonical
Visualization coverage check pass.

The audit records each lane's actual field/path availability and value
association. Straight-integral polygon temperature and pressure are now
identified as endpoint-mean display estimates; exact selected state samples
remain in section channels. MOC profiles preserve cell-sample semantics,
curved-integral profiles report missing polygon fields, and basic/reduced
lanes retain their conditional region/envelope limits. The gallery labels
polygon value association without implying all values are zone-constant.

This closes local five-lane API/view and provider-to-adapter parity coverage.
It does not establish independent observation agreement, physical field
validity, or release readiness; those gates remain open in the product-suite
roadmap.

## Canonical v1 ray-transfer gallery and uncertainty (2026-11-15)

`CanonicalSpectralRayTransferData` now dispatches through both standard gallery
entry points. The static gallery renders the exact requested ray interval in
XY/XZ/YZ views, separate radiance and transmittance plots/maps, and an
uncertainty view/error bars only for explicitly supplied valid samples. The
interactive payload retains the same request/result binding, interval
endpoints, masks, and uncertainty values. CSV and JSON exports distinguish a
provider that supplied no uncertainty matrix from a supplied matrix with no
estimate for a particular sample.

The canonical gallery, public contract, and existing visualization selection
passes (**39 passed**); Ruff and `node --check` pass, and static ray geometry
and spectra were visually inspected. Browser-driven interaction/export for
this new canonical route and provider-bound physical comparison remain open.
