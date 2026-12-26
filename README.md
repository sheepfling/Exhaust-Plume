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

**How big is the full plume?** Start with the [size guide](docs/coverage/sizes.html).
Filter 2,910 steady operating settings by nozzle, gas, ambient pressure,
altitude and wind. Choose the minimum local exhaust fraction to read
regional dimensions and properties. The guide separates 1,966 mixing
endpoints, 267 open expansion windows and 677 unresolved turns.
Of the endpoints, 436 include repeated cells and 902 use a bulk
estimate with unresolved shocks.
[Download the size table](docs/coverage/plume_sizes_v1.csv) or
[inspect the geometry](docs/coverage/full.html).
The 1,871-case main sweep is supplemented by
[wind speeds in 1 m/s steps](docs/coverage/wind_limits.html)
and [additional choked nozzles](docs/coverage/sonic_bulk.html). [Overlay still air and wind](docs/coverage/full.html#T2-A2-G2-under-wind?pair=10)
or [download dimensions, gas mass and properties by region](docs/coverage/full_regions_v1.csv).
Inspect gas states inside the plume, the
width carrying 90% of exhaust flow and the distances to pressure decay,
temperature recovery and local dilution. Select a minimum local exhaust
fraction to measure its volume or export only that region. Set a custom
exit diameter and save a comparison across the selected conditions.
[Change the nozzle design](docs/full_plumes.md#change-the-nozzle-design)
with a throat area, area ratio, wall family and exit tangent.
The size guide uses the finest of [eight mixing grids](docs/coverage/size_checks_v1.csv).
Its boundaries track the 50%, 10%, 5% and 1% local exhaust levels.
Reproduce it with `--align-exhaust --mixing-resolution 128 1281`.
Check the [seven pressure trials](docs/coverage/pressure_limits.html)
before using a shock count. Add `--pressure-checks` to include any
missing atlas trials in a custom calculation. Use
[`--split-regions`](docs/full_plumes.md#inspect-individual-cells-in-3d)
to export closed cells and the surrounding mixing layer with a local
3D inspector.
For [choked converging nozzles](docs/coverage/sonic.html), compare three
short initial expansions with the original bulk adjustment. The
[spacing test](docs/validation/supplements/mercier_sonic_spacing_v1/README.md)
shows where the pressure cells are too short.
The [weak-jet explorer](docs/coverage/wind_limits.html) checks sharp bends
from 0 to 50 m/s. Where the sections fold, [compare conditional shapes](docs/coverage/bend_limits.html)
with three assumed minimum bend radii. In [thin air and vacuum](docs/coverage/expansion.html),
compare expansion at six fractions of exit density. Use the
[radial version](docs/coverage/angular.html) to inspect gas properties
from the axis to the rim and the [sonic comparison](docs/coverage/expansion_reference.html)
to see where the estimates differ from reference profiles. The [sizing guide](docs/full_plumes.md) explains
the conditions, limits and colored GLB exports. To
[run a new operating point](docs/full_plumes.md#run-a-new-operating-point),
add `--altitude-km 12.5 --crosswind -15 20` to the command below. Results are
exploratory. The [pressure comparison](docs/coverage/pressure.html)
shows where the repeated-cell approximation breaks down. The
[mixing comparison](docs/coverage/mixing.html) checks profiles of axial
velocity, temperature, density and jet width against two still-air surveys.
The [crosswind comparison](docs/coverage/crosswind.html) shows where
the modeled plume travels too far across the wind. Compare both
entrainment assumptions in the explorer before relying on a dimension.

```bash
exhaust-plume-visualize --full --config fixtures/products/visual_full_v1.json --output-dir full-output
```

**Explore the component studies offline.** Click inside a
[straight first cell](docs/coverage/regions.html) to read its state, or
rotate a [straight or washed integral plume](docs/coverage/washed.html)
and color its regions by temperature, pressure, Mach or density.
The second viewer pairs 27 pressure-matched exits in still air and
crosswind. Each integral region carries a uniform cross-sectional state.
Follow the [straight shock trains](docs/coverage/train.html) to inspect
cell boundaries, conservation and the modeled pressure-decay criterion.
Their attenuation is uncalibrated.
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
