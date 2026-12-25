# Visualization evaluation plan v1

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

The downstream boundary is now explicit through
`exhaust_plume.validation.fpa_visualization` and the FPA workflow modules. It
consumes an explicit `FpaPixelImage` plus a source-bound ray identity; it does
not add FPA to the public provider capability union. The evaluation surface
includes:

- pixel-integrated radiance or expected-electron image;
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

The planar-MOC result is shown as retained 2-D field cells and boundaries plus
an explicitly illustrative projected envelope. This does not add a public MOC
provider or authorize a production claim. See
[`model_visualization_standard_v1.md`](model_visualization_standard_v1.md) for
the lane matrix and required views.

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
- add support/projected-area views when their public result contracts exist.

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
