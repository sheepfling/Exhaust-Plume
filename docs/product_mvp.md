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

### Full plume dimensions and fields

Pick a nozzle, atmosphere and wind in the [size guide](coverage/sizes.html).
Inspect the concentration regions, gas properties and bounds across cases.
Follow the selected point to the [detailed explorer](coverage/full.html).
[Compare still air and wind](coverage/full.html#T2-A2-G2-under-wind?pair=10)
at the same scale. **Gas by region** lists dimensions, volume, mass and
state ranges for the core, mixed layer, individual pressure cycles and
local exhaust fractions. **Save regions CSV** exports the selected case.
The CLI writes dimensions and nozzle-frame bounds for occupied regions to
`visual_full_regions.csv`. Add [`--split-regions`](full_plumes.md#inspect-individual-cells-in-3d)
to inspect the closed parts in 3D. Compare [eight mixing grids](full_plumes.md#how-sensitive-is-the-size-to-resolution)
and use `--align-exhaust --mixing-resolution 128 1281` for the guide's grid.
Check the [pressure limits](coverage/pressure_limits.html) before treating
a pressure endpoint as resolved.
Use **Save input JSON** for a solver run at the selected operating point.
**Set your own exit diameter** rescales the viewer at fixed area ratio
when flow limits permit. The CLI option `--exit-diameter 0.25` resizes
the input to a 0.25 m exit and recomputes the flow from the nozzle.
[Change the wall and discharge](full_plumes.md#change-the-nozzle-design)
with `--throat-area`, `--area-ratio`, `--nozzle-family` and `--lip-angle`.
Add `--altitude-km 12.5 --crosswind -15 20` to
[run a new operating point](full_plumes.md#run-a-new-operating-point) with
25 m/s of transverse wind.
The [sizing guide](full_plumes.md) explains the region geometry, gas properties,
definition of the endpoint, colored meshes and [pressure comparison](coverage/pressure.html).
Expand **Widths and volumes by local exhaust concentration** to inspect
the 1%, 5%, 10% and 50% regions. Use `--minimum-exhaust 0.10` for meshes of
the region containing at least 10% exhaust by mass.
The [choked-opening study](coverage/sonic.html) keeps three conditional
launches separate from the bulk estimates. Use
[`--sonic-start 0.002`](full_plumes.md#how-does-a-mach-1-opening-start-a-pressure-train)
for an underexpanded converging outlet in a continuum atmosphere.
If a turn is rejected, open the [wind sweep in 1 m/s steps](coverage/wind_limits.html)
to find a slower case with unique regions.
For [vacuum and thin air](coverage/expansion.html) use
`--ambient-pressure 0 --crosswind 0 0 --free-density-ratio 0.1` to
inspect an unmixed vacuum launch to one tenth of exit density or the
local flow limit. Its length depends on the chosen threshold. Add
`--angular-expansion` for [radial variation](coverage/angular.html) and
an independent pressure and rarefaction check at the rim. The full
study is a visualization workflow. It makes no radiation or detector claim.

```bash
exhaust-plume-visualize --full --config fixtures/products/visual_full_v1.json --channel temperature --sample-sr 2 0.02 --output-dir full-output
```

### Simple spatial regions

Open the [offline viewer](coverage/regions.html) locally. Click the plume
or enter downstream x and radius r in metres. The clean view returns one
piecewise-constant state inside the first cell, including its perimeter.
On an internal edge or vertex, the incident zone with the highest
`zone_priority` owns the point. Exterior queries return no state. The
raw comparison view shows the original polygons and disables sampling.

Run the bundled example to sample a point inside the former gap.

```bash
exhaust-plume-visualize --partition \
  --config fixtures/products/visual_regions_v1.json \
  --sample-xr 2.3 0.1 --output-dir partition-output
```

The example returns `cell-1-zone-6`, the pressure-equalization compression.
The optional `--sample-xr` writes the chosen zone or an explicit outside
result to `visual_partition_case.json`. The same directory contains
`visual_partition.html`, `visual_partition.csv` and `visual_partition.json`.
Read the partition once to query more points.

```python
from pathlib import Path
from exhaust_plume.products.region_partition import RegionPartition

path = Path("partition-output/visual_partition.json")
cell = RegionPartition.model_validate_json(path.read_bytes())
zone = cell.sample(2.3, 0.1)
if zone is not None:
    print(zone.zone_id, zone.mach, zone.static_pressure_Pa)
```

The `straight-first-cell-partition-v1` construction supports one steady
cell, two expansion characteristics and one compression characteristic.
It keeps the upstream fan states, computes the pressure-matching shock
and reflects it at its axis intercept. The reflected turn cancels the
incoming turn. Its intersection with the slipline fixes the terminal
station. Both this station and the final state can differ from the raw
solver. The geometry is exploratory. Conservation and experimental
validation remain separate. Matched cases, failed solves and unsupported
configurations produce no partition.

### Straight shock trains

Open the [offline train viewer](coverage/train.html). Select a nozzle,
choose a color field and click a cell to see its station indices,
pressure extrema, length, width and total-pressure loss. The pressure
colors use an inverse hyperbolic sine scale with separate ranges above
and below ambient. The section is sampled for display. The solver
checks every ring and axial step for decay. Choose **Save input JSON**
to reproduce the selected run or use the supplied case.

```bash
exhaust-plume-visualize --train \
  --config fixtures/products/visual_train_v1.json \
  --sample-xyz 2.3 0.06 0.08 --output-dir train-output
```

The example samples the second cell. The same point can be specified
by `--sample-xr 2.3 0.1`. The steady CLI accepts the same circular
off-design sources as the clean first-cell view. The `first_cell` block
checks source eligibility. The `march` block sets the independent train
budget, grid and relaxation. The solver recomputes the entire flow
from the nozzle. Cell 1 therefore has its own length and states.

| Output | Contents |
| --- | --- |
| `visual_train.html` | Offline preview. Omit with `--no-preview`. |
| `visual_train.json` | Inputs, exit state, model limits, optional point, stop reason, flux errors and cell statistics. |
| `visual_train.csv` | One row per complete cycle. Consecutive rows share their boundary station. |
| `visual_train.npz` | Full SI fields, ring radii, station coordinates and integrated flux histories. |

```python
import numpy as np

with np.load("train-output/visual_train.npz", allow_pickle=False) as flow:
    x = flow["x_m"]
    radii = flow["outer_radius_m"]  # [station, ring], from the axis outward
    pressure = flow["static_pressure_Pa"]
    axial_thrust = flow["axial_thrust_N"]  # [station], includes ambient force
```

For Python runs, pass a uniform `NozzleExitState`, ambient pressure in
Pa and `AnnularSettings(radial_relaxation=0.25, rings=64)` to
`exhaust_plume.models.shock_train.solve_annular_train`. Query the result
with `sample(x_m, r_m)` or `sample_xyz(x_m, y_m, z_m)`. The nearest
axial station supplies the state, with ties going downstream. The inner
ring owns a radial boundary and the downstream cell owns a shared
station. Exterior queries return `None`. The last partial cycle can have
valid samples with no complete cell index.

The example uses a **prescribed, uncalibrated** relaxation rate.
The pressure test requires every ring to stay within 1% of ambient
for two complete cycles. A local sonic limit or an exhausted budget
leaves `shock_train_end_x_m` empty. Check `stop` and `last_station_x_m`
before drawing the endpoint. No core or thermal end is assigned.
See the [model and controls](product_suite_master_plan_v1.md#what-limits-the-shock-train)
before interpreting the distance.

### Straight and washed integral regions

Open the [3D viewer](coverage/washed.html) locally. Rotate the plume, select
a region on the surface or profile and change the color quantity. At
matched pressure the local static pressure follows ambient pressure.
A single color is expected for that channel in a uniform atmosphere.

```bash
exhaust-plume-visualize --washed \
  --config fixtures/products/visual_washed_v1.json \
  --sample-xyz 4 1 0 --output-dir washed-output
```

The steady command writes the offline viewer `visual_washed.html`, the
typed partition `visual_washed.json`, station rows `visual_washed.csv`
and the input, identity and optional point result in `visual_washed_case.json`.
Set ambient velocity to `[0, 0, 0]` to see the straight limit. To reproduce
any study case, save its value from the [input collection](coverage/washed_inputs_v1.json)
as a single JSON object and pass that path to `--config`.

```python
from pathlib import Path
from exhaust_plume.products.washed_regions import WashedPartition

path = Path("washed-output/visual_washed.json")
plume = WashedPartition.model_validate_json(path.read_bytes())
zone = plume.sample_xyz(4, 1, 0)
if zone is not None:
    print(zone.zone_id, zone.static_temperature_K, zone.mach)
on_axis = plume.sample_sr(4, 0)
```

Both `--partition` and `--washed` support `--sample-xyz X Y Z` in metres.
Both Python partitions expose `sample_xyz` and return `None` outside.
In the straight first-cell frame the nozzle axis is +x and the radius
is `hypot(y, z)`. Integral coordinates use the source frame. The alternative
`sample_sr(s, r)` takes arc length and unsigned local radius.

The CLI uses uniform ambient conditions, prescribed entrainment and the
solver's 5% pressure-match tolerance. The coverage pairs start at exact
pressure match. To use an existing ideal-gas result, including one with
a different wind field, call `build_washed_partition(result, case_id=...,
frame_id=...)` from the same module. The adapter retains every native station
up to the domain limit or equilibrium. Failed solves, incomplete sweeps
and inconsistent states are rejected.

For `washed-integral-partition-v1`, interpolate the centers, radii and
unit velocity vectors linearly in arc length. Normalize the blended
direction to get the section normal. The two end disks cap the domain.
The nearest station supplies the whole disk's state, with the downstream
station owning a midpoint. Mach uses the bulk speed and the local ideal-gas
sound speed with `gamma = cp / (cp - R)`. These are exploratory bulk
values. The model resolves neither radial profiles nor curved shock waves.
Changing the chosen length or mixing rate changes the picture.

### Original solver regions

For the raw comparison, use the original region command.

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
shared interiors or prediction of total plume length. Use the separate
integral study above for pressure-matched swept regions.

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
