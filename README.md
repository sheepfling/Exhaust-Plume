# Exhaust-Plume

A modular compressible exhaust-plume study suite with three product boundaries
identified in the [product map](docs/README.md#product-map).

- **Visualization** provides renderer-neutral geometry and field views for
  supported model lanes. Views retain fidelity and source metadata.
- **Signature** exposes spectral radiant intensity queries and separate
  resolved ray-transfer compositions. Available providers have distinct
  assumptions and validation limits.
- **Focal-Plane Array** composes eligible resolved radiance with downstream
  camera, detector, and digitization operators. Calibrated external acceptance
  remains open.

## How big is the full plume?

Start with the [sizing overview](docs/coverage/overview.html). It
compares straight and wind-bent plumes, shows the pressure end
beside the mixing end and reports gas properties for the region
you pick. On the **Operating map** select any of 21 nozzles and
21 atmospheres. Switch from cell count to size, temperature,
pressure, Mach or speed. Save a dimensioned SVG or a CSV. The
[reading guide](docs/full_plumes.md#what-is-the-size) explains
the symbols, caution filter and experimental options.

Open the [straight and curved plume comparison](docs/coverage/pairs.html).
Choose a circular nozzle and an atmosphere. **Compare all 21 nozzles**
shows the [size and gas grid](docs/full_plumes.md#compare-a-range-of-nozzles-and-atmospheres).
Select any value to open its plume. The drawing overlays still
air and a 50 m/s wind, starting with the region containing at least
10% exhaust by mass. Choose **Whole** for the dilute plume. Open
[Space occupied](docs/full_plumes.md#how-much-space-does-a-curved-plume-occupy)
to see both edges of the gas along each coordinate axis. Choose
**See pressure cells** where available, then select a bar for that
cycle’s dimensions, temperature, pressure and Mach. Enter an **exit
diameter in metres** to estimate the size of both plumes at fixed
area ratio. The [sizing notes](docs/full_plumes.md#use-a-different-exit-diameter)
explain when to run the solver again. **Run this setting and save the
full gas field** gives a JSON input and command for each available
wind, including the selected diameter.

[Compare three wind directions in 3D](docs/coverage/wind_models.html).
Pick the vehicle and ground wind speeds, then turn the models together.
Choose a temperature, pressure or Mach color scale and save a GLB of
each solid or cutaway. An open cut marks the last modeled section.
[Use your own nozzle or wind speeds](docs/full_plumes.md#rotate-the-same-plume-in-three-wind-directions)
with the same comparison.

[Set the wind and vehicle speed](docs/coverage/rear_wind.html).
The map shows where the 10% gas region ends before the forward
cut and where the pressure trials reach decay. For a vehicle at
30 m/s, wind from behind at 20, 30 and 80 m/s gives +10, 0 and
−50 m/s along the exhaust. Open the [moving vehicle study](docs/coverage/vehicle_standard.html)
or the [same nozzles with additional pressure trains](docs/coverage/vehicle_combined.html)
to see the geometry, download colored GLBs and compare the gas
properties. The [guide](docs/full_plumes.md#moving-vehicle-across-the-sizing-guide)
explains the 2,936 complete fields, 369 open cuts and 16 withheld
fields in each comparison. Another 72 expansion windows have
no wind response.

[Inspect returning gas](docs/coverage/gas_return.html#cutaway) for
13 subsonic settings where air overtakes the vehicle by 50 m/s.
Measure either an exhaust fraction or a temperature rise. Export
local gas properties and colored geometry. These experimental results
[have separate limits](docs/validation/supplements/opposed_gas_v1/README.md).

[See a returning jet](docs/coverage/return_flow.html) in a separate
cold-water comparison. Follow the advancing and returning dye in
one pressure field and download the threshold volume. The measured
width errors leave hot exhaust under direct opposition unresolved.

[Air from ahead or behind](docs/coverage/counterflow.html#round-9-0/under/50/2/50)
compares opposing and following air at 10, 25, 50 or 100 m/s with
zero axial wind. Repeat the comparison with 50 m/s across the jet.
For an aft-facing nozzle, a headwind follows the exhaust. A
tailwind opposes it only if the air overtakes the vehicle. Use
velocity relative to the nozzle. A **+** after a size means the region still reaches
the last section. In the [size overview](docs/coverage/overview.html#alongAxis),
**Air from ahead or behind** compares the same gas level across
three winds. Select **None** across the jet to see the opposing
speed at which the forward cut meets that level.
[Compare the same settings in all three winds](docs/coverage/overview.html#mapwind/-25/0/2/end_m/cut/compare/filtered).
The same 43 unflagged settings have a closed 10% region for
all six winds below. The table gives the median path of gas with
at least 10% exhaust by mass.

| Air across the nozzle | Against at 25 m/s | Zero axial wind | Following at 25 m/s |
| --- | ---: | ---: | ---: |
| None | 29.50 m | 33.88 m | 37.95 m |
| 50 m/s | 13.82 m | 16.43 m | 19.38 m |

At 50 m/s directly against the exhaust, all 49 standard pressure
trains reach decay, yet the 10% gas still reaches the cut in all
369 coupled settings. The [comparison guide](docs/full_plumes.md#compare-the-same-nozzles-in-three-winds)
explains the filter, the two downloads and the symbols.

The [model and measurements](docs/full_plumes.md#air-blowing-back-toward-the-nozzle)
explain the limit for directly opposing air.
The [water-jet comparison](docs/coverage/counter_profiles.html) shows
why the model can overstate the concentration even before the cut.
At four labelled sections, [predicted widths](docs/coverage/counter_profiles.html#opposedWidths)
average 61% below the 20% dye measurements.

For a single data table, [download the wind comparison](docs/coverage/wind_sizes_v1.csv).
It includes the pressure endpoint, retained and final lengths,
widths, gas states and coordinate bounds for each wind. Use
[the column guide](docs/full_plumes.md#read-the-wind-comparison-table)
to distinguish completed plumes, open cuts and failed turns.
Filter `compare_at_25_mps` to `True` for the table above.

For a moving nozzle, [enter air and vehicle velocities](docs/coverage/overview.html#velocity)
in m/s. The guide subtracts nozzle velocity along all three axes.
An aft-facing engine moving forward at 30 m/s still sees air
following its exhaust at 10 m/s in a 20 m/s tailwind. See the
[command and sign convention](docs/full_plumes.md#air-speed-when-the-nozzle-is-moving)
for `--air-velocity` and `--nozzle-velocity`.

You can also [enter the ground wind and vehicle speed](docs/coverage/overview.html#from/round-9-0/under/30/100/120/2)
or use [`--wind-from 100 120 --vehicle-speed 30`](docs/full_plumes.md#change-the-wind-direction-at-a-fixed-ground-speed).
The [direction sweep](docs/coverage/wind_angles.html) holds the
wind speed fixed as you turn it from ahead (0°) to across (90°)
to behind (180°). See the 10% exhaust contour, pressure-cell
boundaries and whole-plume dimensions for the selected direction.
Each available field includes gas properties and 3D downloads.
You can also [sweep your own nozzle and wind speeds](docs/full_plumes.md#sweep-your-own-nozzle-and-wind-speeds)
and [compare nozzle geometries and atmospheres](docs/full_plumes.md#compare-the-same-wind-across-nozzles-and-atmospheres)
for the same wind.

Try [air from ahead](docs/coverage/overview.html#velocity/ahead)
or [air from behind](docs/coverage/overview.html#velocity/behind).
Choose **Inspect this speed** for a straight jet. The slider
updates cell boundaries and the chosen exhaust contour. Click the
gas after the core to read temperature, pressure, density, Mach,
speed and exhaust fraction at that point. See the
[straight wind calculation](docs/full_plumes.md#straight-wind-between-the-listed-speeds)
for its limits and numerical checks.

With both opposing and transverse air, [follow the plume through
the turn](docs/coverage/turnback.html#round-9-0/under/25/0/1)
when its disks stay separate. The [worked example](docs/full_plumes.md#when-the-plume-turns-back-in-crosswind)
shows how to generate the returning path with `--allow-turn`.
The free plume excludes recirculation and contact with the vehicle.
Choose [Inspect in 3D](docs/full_plumes.md#inspect-the-gas-in-three-dimensions)
to export colored GLBs and inspect the gas in each complete or partial cell.

[Compare four winds](docs/coverage/coflow.html#round-9-0/under/2/3?model=standard&range=end_m&air=all&cut=2&change=absolute&omit=1)
shows how changes along and across the axis affect the same set of
nozzles and atmospheres. The [size and gas tables](docs/full_plumes.md#what-does-a-change-of-wind-do-to-the-size)
compare the 10% region with the whole plume.

[Compare gas by region](docs/coverage/pairs.html#round-9-0/under/0.1?sections=exhaust-bands&property=volume_mean_temperature_K)
puts the straight and curved sections on a common length and color
scale. Choose a property to see the concentration bands or
[pressure cells](docs/coverage/pairs.html#round-9-0/under/0.1?sections=pressure-cells&property=peak_departure).
Save a vector drawing or the gas values for each region.

Use [local gas regions](docs/coverage/local.html) to find the
supersonic, hot, cold or compressed gas. The side section keeps
cavities and gaps. Each selection gives width, volume, gas and
exhaust mass, and the [last position along the path](docs/full_plumes.md#which-gas-meets-a-local-condition).
[Compare local gas in headwinds and tailwinds](docs/full_plumes.md#locate-gas-pockets-in-headwinds-and-tailwinds)
to see which pockets close before the forward cut. Save the gas
measurements for each direction and a colored GLB of the selected gas.
Use `--output build/local-winds.zip` with `scripts.coverage_pockets`
to get the viewer, every occupied solid, nozzle inputs and both
measurement tables at once.

For the [4∶1 nozzle at sea-level pressure](docs/coverage/pairs.html#round-4-0/pa-101325/0.1?pressure=mixed),
switch between **Standard** and **Experimental pressure**. The latter
allows a small region of subsonic flow before continuing the pressure
cycles. Check [where the method works](docs/mixed_pressure.md) and how
it compares with measurements before using its gas properties.

See [how supply temperature changes plume size](docs/coverage/supply.html).
Compare 500, 800 and 1,500 K at the same pressure. In 55 of 79
settings without warnings, hotter gas has a shorter 10% exhaust
region and a longer dilute tail in both winds.

For a choked converging nozzle, [compare the direct Mach 1 inlet](docs/coverage/sonic_face.html)
with three assumed expansions. The [38 mm example](docs/validation/supplements/sonic_face_v1/README.md#reading-a-38-mm-example)
shows how far the mixed gas continues beyond the pressure cells.

Choose **Inspect in 3D** to rotate the plume and read the gas properties
of each region. Switch between exhaust bands, the core and layer, or the
pressure cells alone. Color by temperature, pressure, Mach or another
quantity. Both winds share a color scale. **Save full GLB** exports the
selected set of solids. **Save 3D page** keeps the interactive model.

[Include all nine gas and temperature settings](docs/full_plumes.md#use-the-guide-without-a-connection)
in one comparison, or open the [size guide](docs/coverage/sizes.html).
Select a nozzle, atmosphere, wind and exhaust fraction. **Compare
nozzle designs in still air and wind** holds the atmosphere and supply
fixed and shows both values for each design. **See all shapes together**
overlays straight and curved plumes at a common scale. Save the drawings
and gas values together as an SVG.
[Explore the gas and geometry](docs/coverage/gas.html) to inspect individual
cells, color the regions by temperature, pressure or Mach and save a GLB.
The [regional CSV](docs/coverage/plume_estimates_v1.csv) gives dimensions,
gas inventories and local property ranges.

For example, take a 9∶1 parallel nozzle with a 0.339 m exit. Its reservoir
is at 2.0265 MPa and 800 K, γ is 1.4, and ambient pressure is 14.45 kPa
at 300 K. Path follows the plume. Width is its largest perpendicular
diameter. Temperatures are volume means.

| Setting | Pressure cells end | 10% region, path × width | 10% mean | Whole plume, path × width |
| --- | ---: | ---: | ---: | ---: |
| [Still air](docs/coverage/sizes.html#T2-A2-G2-under-still?min=10) | 9.31–10.01 m | 36.92 × 2.94 m | 358 K | 368.45 × 135.74 m |
| [50 m/s wind](docs/coverage/sizes.html#T2-A2-G2-under-wind?min=10) | 8.46–9.04 m | 18.09 × 2.90 m | 361 K | 156.98 × 29.60 m |

The pressure range spans ten numerical trials, all reaching decay in
14–16 cycles. The 10% region contains at least 10% exhaust by mass.
The much larger whole plume extends until every ring is at most 1%
exhaust, within 10 K of ambient and within 20 m/s of the wind.
These are model estimates. None defines visibility or a safety boundary.

### What the model covers

[Across 9,732 settings](docs/product_suite_master_plan_v1.md#current-coverage),
7,826 reach the mixing endpoint. Of these, **956 have repeated pressure
cells** on all ten trials, 916 need no external train and 5,954 use
bulk pressure adjustment with no reliable count. The [three finest grids](docs/coverage/fine_pressure_v1.csv)
ruled out 1,038 of the original 1,994 candidate trains. The guide gives
initial expansion only for 1,221 settings and withholds size for 685
turns where sections could overlap.

In two low-speed straight jets, the computed 10% lengths exceeded
experimental fits by 79–85%. Use the [measurement comparisons](docs/full_plumes.md#what-is-the-size)
when interpreting the dimensions.

- [Compare 21 designs](docs/coverage/gas.html) across pressure and altitude,
  three temperatures and three heat capacity ratios. The [other settings](docs/coverage/shapes.html)
  include additional nozzle sizes, reservoir pressures and wind speeds.
- Inspect [pressure trials](docs/coverage/pressure_limits.html),
  [conditional sonic starts](docs/coverage/sonic_shapes.html) and
  [conditional bends](docs/coverage/turn_shapes.html). In
  [thin air and vacuum](docs/coverage/expansion.html), select a density
  threshold and compare the [radial profile](docs/coverage/angular.html).
- Check the measurements of [pressure and cell spacing](docs/coverage/shrinkage.html),
  [measured widths and gas properties](docs/coverage/thx5.html),
  [off-design pressure measurements](docs/coverage/mixed.html),
  [mass and speed](docs/coverage/round_jets.html),
  [mixing](docs/coverage/mixing.html) and [dilution in wind](docs/coverage/wind_dilution.html).
  The model carries concentrated gas too far in the low-speed comparisons.
- Use the [coverage matrix](docs/product_suite_master_plan_v1.md) to
  distinguish solved settings, numerical stops and untested conditions.

### Run another nozzle or atmosphere

[Change the nozzle](docs/full_plumes.md#change-the-nozzle-design),
[set the operating conditions](docs/full_plumes.md#run-a-new-operating-point)
or use an input saved by either the comparison or the size guide.
This command uses 128 aligned rings, four concentration levels and ten pressure
trials. It writes closed regions, a 3D inspector and the detailed gas field.

```bash
exhaust-plume-visualize --full --config fixtures/products/visual_full_v1.json \
  --align-exhaust --mixing-resolution 128 1281 --extended-pressure-checks \
  --summary --split-regions --channel temperature --output-dir full-output
```

[Pack the standalone guide](docs/full_plumes.md#use-the-guide-without-a-connection)
to take the sizes, comparisons and 3D regions offline. [Export structured
geometry](docs/full_plumes.md#use-the-geometry-in-another-viewer) for one
case or all settings as JSON with circular sections, gas and cell boundaries.
The ZIP also has a CSV row per region, including every resolved cell.
Use its three spans for the box enclosing the gas in nozzle coordinates.

**Explore the component studies offline.** Click inside a
[straight first cell](docs/coverage/regions.html) to read its state, or
rotate a [straight or washed integral plume](docs/coverage/washed.html)
and color its regions by temperature, pressure, Mach or density.
The second viewer pairs 27 pressure-matched exits in still air and
crosswind. Each integral region carries a uniform cross-sectional state.
Follow the [straight shock trains](docs/coverage/train.html) to inspect
cell boundaries, conservation and the modeled pressure-decay criterion.
Their attenuation is uncalibrated. For a supersonic discharge that
slows below axial Mach one in a small region, try the
[conditional pressure calculation](docs/mixed_pressure.md).
See the [visualization guide](docs/product_mvp.md#simple-spatial-regions)
for point queries, exports and limits.

```bash
exhaust-plume-visualize --partition --config fixtures/products/visual_regions_v1.json --sample-xr 2.3 0.1 --output-dir partition-output
exhaust-plume-visualize --train --config fixtures/products/visual_train_v1.json --sample-xr 2.3 0.1 --output-dir train-output
exhaust-plume-visualize --washed --config fixtures/products/visual_washed_v1.json --sample-xyz 4 1 0 --output-dir washed-output
```

The [coverage matrix and master roadmap](docs/product_suite_master_plan_v1.md)
tracks what works, what is blocked and what to test next for each product.
[Open the interactive matrix locally](docs/coverage/index.html) or inspect the
[operating groups](docs/coverage/matrix_v1.csv) and
[individual cases](docs/coverage/probes_v1.csv). External validation is open
for all three products.

It contains the zone solver, expansion-fan and oblique-shock relations, nozzle/motor parameter helpers, projected-area calculations, plotting runner, and plume tests.

## Scope

- Underexpanded and overexpanded plume zone construction.
- Prandtl–Meyer expansion fans.
- Isentropic flow relations.
- Normal and oblique shock relations.
- Nozzle area/Mach and motor-parameter helpers.
- 2D zone geometry, revolved 3D meshes, and projected areas.
- Provider/session/snapshot contracts and a straight analytical spatial provider.
- Generic versioned visual, unresolved spectral, and resolved ray-transfer
  interface contracts, with schemas, fixtures, and a prescribed visual
  contract provider.
- A straight parametric visual provider and a neutral table-backed directional
  spectral lookup provider.
- MVP workflows for visual mesh/OBJ/PNG export and signature-table
  JSON/CSV/PNG lookup reporting.
- Explicit equivalent-area circular throat/exit geometry, choked-flow
  consistency checks, and a reproducible validity matrix spanning finite
  atmospheric-to-near-vacuum ambient pressures.

## Model contract

The model uses SI units internally: pressure in pascals, temperature in kelvin, density in kg/m³, and length in meters. Legacy flow-state angle fields and wrappers remain in degrees; new shock-validity and geometry APIs use radians. New nozzle and ambient construction requires an explicit gas object; the legacy total-condition wrapper retains an explicit dry-air compatibility assumption.

The plume geometry is a method-of-characteristics-style study model with ideal-gas, isentropic, expansion-fan, and oblique-shock relations. It is intended for exploratory engineering studies, not certification analysis. Very low or very high Mach numbers and extreme pressure ratios remain known failure regions.

The governing equations and conservation checks are summarized in [`docs/mathematical_model.tex`](docs/mathematical_model.tex).

### Simulation inputs

The core `calculatePlumeZones` call requires the following finite scalar data:

| Input | Units | Constraint | Role |
| --- | --- | --- | --- |
| `nozzle_mach` | — | `> 1` | Supersonic exit Mach number |
| `nozzle_total_temperature` | K | `> 0` | Exit stagnation temperature |
| `nozzle_total_pressure` | Pa | `> 0` | Exit stagnation pressure |
| `nozzle_radius` | m | `> 0` | Exit radius for the 2-D geometry seed |
| `atmospheric_pressure` | Pa | `> 0` | Ambient pressure used for regime selection |
| `gamma` | — | `> 1` | Constant ratio of specific heats |
| `num_expansion_lines` | count | `>= 2` | Discrete expansion-fan resolution |
| `num_compression_lines` | count | `>= 1` | Discrete compression-wave resolution |
| `num_plumes` | count | `>= 1` | Number of construction passes appended |

The core solver has no defaults. The CLI supplies study defaults and derives
ambient pressure from geopotential altitude using the packaged layered standard
atmosphere model. `EngineParameters` is a separate textbook helper for mass
flow, throat-area, and exit-Mach calculations; it is not currently an alternate
input object for `calculatePlumeZones`.

### Solver flow

1. Convert total exit conditions to the static exit state with the isentropic
   relations. The regime uses `(p_exit - p_atmosphere) / p_atmosphere` and an
   explicit matched-flow tolerance.
2. For an underexpanded exit, calculate discrete Prandtl–Meyer expansion
   states, reflect their characteristic geometry across the centerline, then
   apply oblique compression waves toward ambient pressure.
3. For an overexpanded exit, prepend an oblique-shock pressure-equalization
   precursor and a centerline compression before applying the reflected
   construction.
4. Build 2-D zone polygons from validated forward-ray intersections. The
   reflected outer boundary remains a quadratic study approximation.
5. Return zone flow states, phase metadata, construction points, and the
   diagnostic boundary fit.

`ZoneType` describes the local relation (`Isentropic`, `ExpansionFan`, or
`ObliqueShock`); it is not a global regime or solver mode. The full equations,
phase definitions, coordinate convention, and limitations are in the LaTeX
model note.

### Outputs and scope

Each `ZoneResult` contains static flow properties, derived total properties,
`plume_index`, `group_number`, `group_index`, a phase label, `beta`/`theta`
angles in degrees, a `ZoneType`, and `coordinates.corners_ru` in the right/up
plane. The `details` mapping currently contains `points` labeled A–K and a
`plume_fit` diagnostic. Callers should check polygon coordinates for finite
values because some nonterminal compression subdivisions can still carry
placeholder geometry. New canonical results expose `cell_index` and omit
invalid polygons from the spatial provider.

For new code, construct explicit `NozzleExitState` and `AmbientState` objects
and call `solve_shock_cells(ShockCellSolveConfig(...))`. Matched flow returns
zero cells with `NO_PRESSURE_MISMATCH`; `max_cells=0` returns zero cells with a
construction-limit status. `ShockCellAnalyticalProvider` advertises only
`spatial-support`, `axisymmetric-zone-field`, and `projected-area`. Other
providers and compositions expose separate curved geometry, spectral, and
gray ray-transfer capabilities with their own fidelity limits. The
Signature lookup provider and caller-bound radiation studies do not establish
validated spectroscopy or chemistry. The
generic interface boundary is documented in
[`docs/interface_contracts_v1.md`](docs/interface_contracts_v1.md).
The product-level MVP workflow is documented in
[`docs/product_mvp.md`](docs/product_mvp.md).
The coordinated long-running completion and release plan is documented in
[`docs/product_suite_completion_plan_v1.md`](docs/product_suite_completion_plan_v1.md).
The finite study envelope and pressure/throat matrix are documented in
[`docs/validity_envelope.md`](docs/validity_envelope.md).

For an explicit throat/exit configuration, use `NozzleGeometry` with a
`ThroatConfiguration` and call `derive_nozzle_exit_from_geometry(...)`. The
active path supports circular equivalent areas and the supersonic branch. It
does not resolve nozzle wall contours, losses, separation, non-circular
sections, or rarefied flow.

The active plume model is constant-`gamma` ideal gas. It does not yet model
species composition, reactions, dissociation, vibrational energy, or
temperature-dependent specific heats. The broader thermodynamic helpers remain
available as reference material from the textbook work and are intentionally
not treated as all belonging to the active plume path.

### Plume termination and limitations

The current solver has no physical plume-end condition. It can continue
building plausible-looking adiabatic and isentropic regions because those local
relations do not model entrainment, diffusion, viscous dissipation, or mixing
with the ambient flow. The plume-count and line-count inputs control
construction resolution; they do not predict plume lifetime.

Provider results distinguish construction truncation from physical termination.
Available policies and their claim limits depend on the solver lane. Consult
the [fidelity matrix](docs/solver_fidelity_matrix_v1.json) before interpreting a
termination as physical. Physical termination policies may include

- A weak-wave cutoff based on pressure, Mach, turning-angle, and total-pressure
  changes.
- An ambient-equilibrium criterion with residual tolerances and persistence
  over distance.
- A finite axial or radial study domain reported explicitly as truncation.
- An entrainment/mixing model that exchanges mass, momentum, and energy with
  the ambient.
- A higher-fidelity downstream coupling model for viscous, turbulent, or
  multispecies effects.

The basic construction remains an engineering study utility. Production
physical-source admission and independent validation remain open.

### Product MVP workflows

The visual MVP loads a straight sectioned-tube definition, evaluates it through
the versioned snapshot lifecycle, and writes renderer-neutral result JSON,
triangle-mesh JSON, OBJ geometry, and an optional Matplotlib preview:

```bash
exhaust-plume-visualize \
  --config fixtures/products/visual_asset_v1.json \
  --output-dir visual-output
```

The simple straight solver can be adapted to the same visual contract through
`visual_definition_from_shock_cells` or `evaluate_shock_cell_visual`. That
adapter produces an engineering-approximate axisymmetric envelope and does not
claim conservative geometry or radiometric correctness.

The signature MVP loads a canonical table asset and request, evaluates the
asset-declared wavelength and direction-cosine policy, optionally interpolates
prescribed time slices, and writes JSON/CSV results plus spectrum, angular-cut,
and spectral/angular heatmap previews:

```bash
exhaust-plume-signature \
  --asset fixtures/products/signature_asset_v1.json \
  --request fixtures/products/signature_request_v1.json \
  --output-dir signature-output
```

Both commands use the optional `plot` extra for PNG previews. The signature
workflow is deliberately lookup-backed: it does not infer spectra from plume
thermodynamics, perform physical radiation transport, or model detector/FPA
effects. Out-of-domain lookup requests are rejected unless extrapolation is
explicitly enabled, and exact-only policies always require a stored node.

Run the declared geometry and pressure validation matrix with:

```bash
exhaust-plume-validate --output-dir validity-output
```

This produces machine-readable JSON and CSV reports. `outside` results are
expected for some near-vacuum or numerically difficult cases; they are part of
the applicability contract and are not converted into nominal geometry.

## Command-line use

Install the project and run the default study:

```bash
python -m pip install -e '.[plot]'
exhaust-plume --help
exhaust-plume --nozzle-mach 4.13 --nozzle-pressure-atm 69 --nozzle-temperature-K 2000
```

The runner prints the calculated zones. Add `--show-plots` when a graphical session is available.

## Python use

```python
from exhaust_plume import calculatePlumeZones

zones, details = calculatePlumeZones(
    nozzle_mach=4.13,
    nozzle_total_temperature=2000.0,
    nozzle_total_pressure=69.0 * 101325.0,
    nozzle_radius=1.0,
    atmospheric_pressure=101325.0,
    gamma=1.33,
    num_expansion_lines=2,
    num_compression_lines=1,
    num_plumes=1,
)
```

`zones` contains immutable flow-state results and their 2D geometry. `details` contains construction points and the fitted plume boundary used by the solver.

## Development

```bash
python -m pip install -e '.[dev]'
python -m scripts.ci
```

The CI entry point runs the tests, lane routing checks, Ruff, scope-marker
validation, Markdown linting, packet integrity, Pyright, public-asset checks,
product-lane validation, and an isolated wheel-install smoke test. Use
`python -m scripts.ci` before opening a pull request. Add `--fix` to
`scripts.check_scope_markers` or `scripts.check_rumdl` when applying their
safe formatting fixes. The full suite remains a release gate.

The core API and headless CLI exports use the dependencies listed under
`[project].dependencies`. Install the `plot` extra for optional PNG output.
Use `--no-preview` with `exhaust-plume-visualize` and `--no-plots` with
`exhaust-plume-signature` for headless exports. The scope-marker check runs
on Python 3.11 and newer and is skipped on Python 3.10.

Ruff checks the complete source and test tree. Pyright checks the release-facing
API, provider, product, radiation, and detector modules listed in
[`pyrightconfig.json`](pyrightconfig.json). The experimental MOC research tree
is intentionally governed by its numerical and conformance lanes until its
physical closure is accepted.

CI also installs the built wheel into a fresh virtual environment and runs `tests/installed_smoke.py` from outside the repository. That check discovers the installed package resources dynamically before exercising the public API and CLI help path.
