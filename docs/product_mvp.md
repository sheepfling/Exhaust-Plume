# Product MVP guide

This guide covers local workflows and the downstream Focal-Plane Array (FPA)
boundary on the versioned contracts. The
[master plan](product_suite_master_plan_v1.md) tracks acceptance for all three
products. The latest full offline diagnostic passed the package smoke and
static checks, but pytest recorded 336 failures and 10 errors. External
acceptance remains open for each product. See the
[completion ledger](product_suite_completion_plan_v1.md) for the run scope.
The repository's `docs/validation/PRODUCT_LANE_STATUS.md` records lane boundaries.

## Visualization

### Simple spatial regions

Open the [offline viewer](coverage/regions.html) locally to inspect the sweep.
Select a region or table row to see its state and exact vertices. Download
the nozzle input for a case to rerun it, or use the bundled example.

```bash
exhaust-plume-visualize --regions \
  --config fixtures/products/visual_regions_v1.json \
  --output-dir region-output
```

From a checkout with dependencies installed, you can also run
`PYTHONPATH=src python3 -m exhaust_plume.products.visual_cli` with the
same options.

Supply one raw `NozzleValidityCase` with geometry, total state, ambient
conditions, gas and solver settings. Choose a fresh output directory.
The example gives six regions in the first cell. Its last two regions share
some space, so values there depend on the selected zone.

- `visual_regions.html` is an offline interactive gallery. Use
  `--no-preview` for data only. Neither path requires the plotting extra.
- `visual_regions.json` preserves the typed axisymmetric zone field. Each
  polygon contains ordered [x, r] vertices in metres, measured downstream
  from the nozzle exit and radially from the axis. States include Mach,
  pressure in Pa, temperature in K and density in kg/m³.
- `visual_regions.csv` contains one row per region, its properties and
  the polygon as JSON. Zone numbers can skip discarded regions.
- `visual_regions_case.json` records the input, solver assessment, result
  and snapshot IDs, digests and overlapping zone pairs.

Matched pressure, failed solves and missing regions cause a nonzero exit.
The command leaves existing exports untouched. These exploratory
polygons can have gaps and overlaps. They provide no unique state in
shared interiors or prediction of total plume length. The curved example
currently supplies a centerline and sections.

### Sectioned tube

`exhaust-plume-visualize` consumes a wrapped or raw straight visual definition:

```bash
exhaust-plume-visualize \
  --config fixtures/products/visual_asset_v1.json \
  --channel core_radius_fraction \
  --no-preview \
  --output-dir visual-output
```

The command writes the JSON and mesh files below. With the `plot` extra
installed, omit `--no-preview` to also write the PNG.

- `visual_result.json`: validated sectioned-tube result with claims,
  applicability, snapshot metadata, and provenance;
- `visual_mesh.json`: deterministic vertices, faces, bounds, and section
  channels;
- `visual_mesh.obj`: simple renderer-neutral mesh interchange;
- `visual_preview.png`: optional static preview when the `plot` extra is
  installed.

The simple straight solver can be connected through
`visual_definition_from_shock_cells` or `evaluate_shock_cell_visual`. The
adapter constructs an engineering-approximate axisymmetric envelope from
finite x/r zone geometry. It is a display product, not a conservative mesh or
a physical plume-end model.

The analytical provider is available through the same lifecycle. This example
constructs a uniform exit and ambient state and requests a bounded visual.

```python
from exhaust_plume import (
    AmbientInput,
    CaloricallyPerfectGas,
    NozzleExitInput,
    Pose,
    StraightAnalyticalDefinition,
    StraightAnalyticalOperatingState,
    StraightAnalyticalProvider,
    VISUAL_SECTIONED_TUBE_V1,
    VisualSampling,
    VisualSectionedTubeRequest,
    derive_ambient_state,
    derive_uniform_nozzle_exit,
)

gas = CaloricallyPerfectGas.dry_air(gamma=1.4)
exit_state = derive_uniform_nozzle_exit(
    NozzleExitInput(mach=2.0, total_pressure_Pa=800000.0,
                    total_temperature_K=1000.0, exit_radius_m=1.0),
    gas,
)
ambient_state = derive_ambient_state(
    AmbientInput(pressure_Pa=100000.0, temperature_K=288.0), gas,
)
request = VisualSectionedTubeRequest(
    output_frame_id="source-local",
    sampling=VisualSampling(maximum_section_count=16, maximum_axial_extent_m=8.0),
)
session = StraightAnalyticalProvider().create_session(
    definition=StraightAnalyticalDefinition(nozzle_radius_m=1.0),
)
try:
    snapshot = session.snapshot(
        StraightAnalyticalOperatingState(nozzle_exit=exit_state, ambient=ambient_state),
        source_pose=Pose(
            frame_id="world",
            translation_m=(0.0, 0.0, 0.0),
            rotation_xyzw=(0.0, 0.0, 0.0, 1.0),
        ),
    )
    result = snapshot.evaluate(VISUAL_SECTIONED_TUBE_V1, request)
finally:
    session.close()
```

The analytical provider advertises only
`plume.visual.sectioned-tube@1`. Matched flow requires
`VisualSampling.maximum_axial_extent_m`; it returns a constant-radius tube
over that explicitly requested domain. Mild underexpanded and mild attached
overexpanded cases adapt the finite first-cell construction into the same
sectioned-tube result. The output is engineering-approximate and marginal at
the construction boundary; the solver does not claim a complete plume,
mixing, chemistry, radiation, signature, or ray-transfer solution.

## Signature

`exhaust-plume-signature` consumes a wrapped or raw signature table and a
request:

```bash
exhaust-plume-signature \
  --asset fixtures/products/signature_asset_v1.json \
  --request fixtures/products/signature_request_v1.json \
  --no-plots \
  --output-dir signature-output
```

The command writes the JSON and CSV files below. With the `plot` extra
installed, omit `--no-plots` to also write the PNG files.

- `signature_result.json`: wavelength-resolved directional intensity with
  status, validity, uncertainty, claims, applicability, and provenance;
- `signature_result.csv`: one row per direction and wavelength;
- `signature_spectrum.png`: intensity versus wavelength;
- `signature_angular.png`: angular cuts at selected wavelengths;
- `signature_heatmap.png`: wavelength-by-direction-cosine view.

The table is axisymmetric in direction cosine about its declared axis. Each
asset declares its interpolation policy: wavelength supports `linear`,
`log-linear`, `nearest`, or `exact-only`; direction cosine supports `linear`,
`nearest`, or `exact-only`. A table may also declare time nodes with
`linear`, `nearest`, or `exact-only` selection. Static tables ignore snapshot
time; time-varying tables require the prescribed-transient claim, for example:

Here `log-linear` interpolates the logarithm of the stored value against the
axis coordinate and therefore requires strictly positive bracketing values.

```bash
exhaust-plume-signature \
  --asset fixtures/products/signature_time_asset_v1.json \
  --request fixtures/products/signature_time_request_v1.json \
  --time-s 0.5 \
  --time-model prescribed_transient \
  --no-plots
```

The default extrapolation policy rejects wavelength, angular, and temporal
requests outside the declared domains. Explicit `--allow-extrapolation`
marks the result marginal and emits a warning. Exact-only policies still
reject non-node requests even when extrapolation is enabled.

Signature assets may declare an `operating_point_id` plus source total pressure,
source total temperature, and ambient pressure metadata. A request can bind to
that operating-point identifier; a mismatch is rejected. Loaded files receive
a content SHA-256 in result provenance, alongside the coordinate convention,
interpolation policies, extrapolation policy, and validity domains. This is
provenance and coverage metadata, not a pressure interpolation model.

The transient fixture demonstrates a separate low-ambient-pressure operating
point (`0.01 Pa`) as a tabulated case. It is not a rarefied/atomistic transport
model or a physical claim about exact vacuum behavior.

This MVP consumes supplied table values. It does not generate spectral values
from thermodynamic state, perform radiation transport, apply atmospheric or
optical effects, or model an imaging detector.

The separate `exhaust-plume-validate` command runs the declared nozzle/plume
validity matrix. It is the current gate for varied throat areas, area ratios,
gamma/temperature points, and finite atmospheric-to-near-vacuum ambient
pressures. Its results do not elevate the visual or signature claims to
validated physics.

The first-MVP regression fixture uses the physically explicit relation
`p0/pe = (1 + (gamma-1) Me^2/2)^(gamma/(gamma-1))` to generate matched,
mild-underexpanded, mild-overexpanded, and strong-overexpanded cases. Legacy
total-pressure examples remain regression anchors and are not silently
reclassified as new validation fixtures.

## Verification boundary

Both commands are deterministic and package with the core library. PNG output
uses the optional plotting dependency; JSON/CSV/OBJ output does not. These
commands cover the straight visual and lookup-backed Signature workflows.
The CLIs stage generated files before publishing them to the output directory.
An export or plotting failure leaves existing files untouched. Publication uses
atomic replacement per file and attempts to restore prior files if replacement
fails. If rollback also fails, the error identifies the retained backup
directory. Unrelated files are preserved.
Separate APIs provide ray-transfer and downstream detector composition with
explicit source and calibration requirements. Local synthetic checks do not
establish measured FPA acceptance or globally coupled physical-flow closure.
See the [master roadmap](product_suite_master_plan_v1.md) for the
current product gates and supported fidelity boundaries.

## Focal-Plane Array

FPA is a downstream Python workflow. The package does not expose a separate
FPA console command or advertise a validated FPA provider. The
[visualization evaluation plan](visualization_evaluation_plan_v1.md) describes
the available local gallery views and their evidence limits. Inputs must carry
resolved radiance and explicit source and detector context. Synthetic gallery
results demonstrate software composition only. Measured image acceptance
remains open.
