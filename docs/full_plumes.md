# Size and properties of a full plume

[Explore plumes](coverage/full.html) ·
[Overlay still air and wind](coverage/full.html#T2-A2-G2-under-wind?pair=10) ·
[Gas by region](coverage/full_regions_v1.csv) · [Dimensions and gas ranges](coverage/full_plumes_v1.csv) ·
[Sonic exits](coverage/sonic.html) · [Conditional trains](coverage/sonic_v1.csv) ·
[Change one input](coverage/full_sensitivity_v1.csv) · [Pressure comparison](coverage/pressure.html) ·
[Mixing comparison](coverage/mixing.html) · [Wind comparison](coverage/crosswind.html) ·
[Weak jets in wind](coverage/wind_limits.html) · [Conditional bends](coverage/bend_limits.html) ·
[Thin air and vacuum](coverage/expansion.html) ·
[Density windows](coverage/expansion_v1.csv) ·
[Radial expansion](coverage/angular.html) ·
[Sonic free-jet comparison](coverage/expansion_reference.html) ·
[Coverage matrix](coverage/index.html)

## What is the size?

Pick a nozzle and an atmosphere. Choose **Compare still air and wind**
to superimpose both plumes at the same scale. Switch from the complete
envelope to the core or a local exhaust concentration. Select a member of
the pair to inspect its gas states. A missing or rejected turn stays
unavailable. An uncoupled expansion gives no crosswind prediction.
**Path length** follows the center of the plume. **Axial reach** and
**drift** locate its last center relative to the exit. **Width** is a
diameter measured perpendicular to the path. Expand **Outer bounds** for
the box that contains the whole swept shape, including the tilted rims.
The dotted line encloses 90% of the original exhaust mass flow. Compare
its diameter, the 99% diameter and the full outer diameter to see how
much of the shape comes from dilute gas near the edge.

Pressure waves can fade while fast, hot or diluted exhaust extends far
downstream. Decide which effect matters before using a dimension. The
atlas and example end after the pure core has disappeared, when **every
ring** stays at or below 1% exhaust by mass, within 10 K of ambient
temperature and 20 m/s of ambient velocity. These are adjustable modeling choices. They do not
define visibility, safety, detectability or an abrupt physical boundary.

| Distance or size | [Still air](coverage/full.html#T2-A2-G2-under-still) | [50 m/s transverse wind](coverage/full.html#T2-A2-G2-under-wind) |
| --- | ---: | ---: |
| Pressure decay at 64 rings | 9.31 m | 8.46 m |
| Whole-section exhaust fraction of 10% | 18.7 m | 11.9 m |
| Whole-section exhaust fraction of 5% | 37.3 m | 18.2 m |
| Every ring within 10 K of ambient | 179.7 m | 66.1 m |
| Every ring within 20 m/s of the surrounding air | 203.1 m | 41.6 m |
| Whole-section exhaust fraction of 1% | 186.1 m | 67.9 m |
| **Full path to all three limits** | **368.5 m** | **157.0 m** |
| Axial reach of tip center | 368.5 m | 49.2 m |
| Drift of tip center | 0 m | 138.4 m |
| Maximum diameter carrying 90% of the exhaust | 68.2 m | 24.6 m |
| Maximum diameter carrying 99% of the exhaust | 96.1 m | 28.2 m |
| Maximum outer diameter | 136.0 m | 29.6 m |

This example has a 0.339 m circular exit, 0.01 m² throat, area ratio 9,
reservoir at 2.0265 MPa and 800 K, and dry air at 14.45 kPa and 300 K.
Both primary runs count 14 cycles. Across 32, 64, 96, 128 and 192 rings
the counts are 14, 14, 15, 15 and 16. Decay occurs at 9.31–10.01 m
in still air and 8.46–9.04 m in wind. The
crosswind case extends to x = 63.9 m and y = 140.0 m when the rim is
included. Its regions span 156.2–404.8 K and 6.66–20.83 kPa. Peak Mach
is 4.54. The last section is 0.505% exhaust by mass on average when the
most concentrated ring reaches 1%. Requiring 0.5% in every ring extends
the path to 409.8 m.

### How much space contains appreciable exhaust?

Choose a minimum **local** mass fraction in **Region for outline and GLB**.
The shaded exterior remains available for point inspection. The colored
outline and downloaded meshes show gas at or above the selected level.
These concentrations define nested volumes. Their sum would count
the inner gas more than once. A 10% region means that at least one tenth
of the gas mass at each included point originated in the nozzle.

| Minimum local exhaust | Still length | Still max width | Still volume | Wind length | Wind max width | Wind volume |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50% | 9.31 m | 0.61 m | 1.22 m³ | 8.46 m | 0.61 m | 1.02 m³ |
| 10% | 37.1 m | 3.14 m | 155 m³ | 18.1 m | 3.12 m | 63.8 m³ |
| 5% | 74.4 m | 6.04 m | 1,148 m³ | 28.8 m | 5.54 m | 323 m³ |
| 1% | 368.5 m | 29.25 m | 132,321 m³ | 157.0 m | 15.28 m | 16,907 m³ |

For the wind example, the maximum diameter carrying **90% of the exhaust
flow** is 24.6 m. The maximum diameter of the region containing **at least
1% exhaust locally** is 15.3 m. Those maxima can occur at different
locations. The first integrates exhaust flux from the axis outwards.
The second selects a set of gas states by local composition.

### How much gas is inside each region?

In **Gas by region** select a row and use **Locate in section** to
inspect it. **Save regions CSV** downloads the current case. The
[combined table](coverage/full_regions_v1.csv) includes every retained
volume in the main atlas. At 10% local exhaust the example above gives

| Inside the 10% outline | Still air | Wind at 50 m/s |
| --- | ---: | ---: |
| Gas mass | 21.87 kg | 8.93 kg |
| Exhaust mass within that gas | 3.30 kg | 1.50 kg |
| Volume mean static temperature | 358.3 K | 361.4 K |
| Static temperature range | 156.2–403.4 K | 156.2–404.8 K |

These masses describe the gas present at one instant in a steady flow.
For example, the 10% region in wind contains about 1.50 kg of exhaust
and 7.43 kg of entrained air. A mass flow rate would have units of kg/s.
Compare this with 57,787 m³ for the entire wind envelope, most of it
dilute gas near ambient conditions. The choice of boundary matters.

| Row in `part` | How to use it |
| --- | --- |
| `retained` | The complete modeled volume or the finite window for an expansion |
| `core`, `layer` | Add the two to recover the total. Empty regions have no row. |
| `cell` | Unmixed gas between consecutive cycle boundaries. The mixing layer runs past the cells. |
| `band` | Add the bands to recover the total. `at_least` is inclusive and `below` exclusive. An empty upper bound includes pure exhaust. |
| `minimum` | All gas at or above the stated fraction. Compare with the matching outline or GLB. These rows overlap. |

The start and end are path distances. Tip coordinates give the center of
the corresponding cross section. The widest diameter spans the outside
of the region, including any hole. The volume and masses exclude holes.
For temperature, pressure, density, speed, Mach and exhaust fraction,
the three columns are the lowest value, the volume-weighted mean and the
highest value on occupied rings. The exhaust mass integrates density
times local fraction over the same volume.

The [integration](../src/exhaust_plume/products/plume_inventory.py)
splits each chord at the midpoint where the sample owner changes. It
integrates the interpolated annuli with the same swept-disk weights used
for the full shape. If a layer has zero area at one end, the occupied
end supplies its gas state. Adjacent cells split a shared station at
the interface. `core_volume_m3` and `layer_volume_m3` in the NPZ retain
those contributions by native station and ring, summed over adjacent
segments. The core array is absent if the model has no core. A single section has no volume or inventory table. Resizing
all lengths by the same factor scales the masses and volumes by its cube.

### How sensitive is the size to resolution?

With 128 mixed rings and 1,281 requested tail stations in place of 32
and 161, the 1% widths were 27.87 m and 14.90 m. The respective volumes
were 131,374 and 16,722 m³. The profile resolution affects the largest
width more than the integrated volume in this example. The
[sensitivity table](coverage/full_sensitivity_v1.csv) varies these settings
one at a time.

**Wind is a major uncertainty.** In this example the earlier transverse
coefficient of 0.30 gives a 491.2 m path. The updated choice of 1.00 gives
157.0 m. Both reach the same dilution and almost identical final width.
The assumed rate of air intake changes where this happens. In the
[sensitivity runs](coverage/full_sensitivity_v1.csv), coefficients of
0.15, 0.60 and 1.50 give paths of 928, 256 and 106 m. These comparisons
measure sensitivity to assumptions. They supply no probabilities.

**Use these as exploratory estimates.** The cold-air pressure comparison
misses some peaks and misplaces others. The path, entrainment, dilution,
thermal field and dimensions have no independent qualification. The
model omits buoyancy, stratification, chemistry, condensation and time
dependence. A span over one tenth of an atmospheric scale height or
a temperature below 100 K triggers a caution. The chosen flags are
screening aids and cannot establish validity below either limit.

## What was calculated?

| Result | What you can inspect | How to read the limits |
| --- | --- | --- |
| Repeated cells | Pressure and gas state in concentric core rings, the mixed layer and the tail | Every tested grid reached pressure decay. Counts and locations can vary by grid. |
| Matched or subsonic | A pressure-matched discharge and mixing region | The assumed exit generates no external pressure train. A matched inclined exit can still generate waves. |
| Bulk estimate | Approximate pressure adjustment and downstream mixing | The exit is sonic or a wave calculation stopped early. Cell count and shock end are unknown. |
| Expansion window | Unmixed rings over the retained distance | Ambient coupling is unsupported. Length, width and volume refer to this window alone. |
| Rejected turn | Input and nozzle discharge only | The sections may overlap under strong crossflow. No plume size, field or mesh is offered. |
| Truncated calculation | Retained part of a strict solve or a user-limited run | The requested endpoint has not been established. Check the stop reason and separate cell history. |

Of 1,871 attempts, 466 reach pressure decay on all five grids. Another
293 start with a matched or subsonic discharge, and 820 supply a bulk
estimate with unresolved shocks. Together these give 1,579 modeled
endpoints. There are 267 launch windows and 25 rejected sweeps.

Of the 466 repeated trains, 224 are straight and 242 are curved. Their
64-ring counts range from 4 to 20. In 360 runs the number of cycles
varies across the five grids. The two finest grids agree on count in
388 runs. The median range in decay distance is 3.1% of the primary
length. The [largest range](coverage/full.html#npr-roundM136-3-still)
is 40.3%. This spread measures numerical sensitivity only.

Adding the 128 and 192 ring checks withdrew 100 pressure endpoints.
For example, [the 30 km setting](coverage/full.html#alt-round-30km-wind)
gave 19, 20 and 20 cycles at 32, 64 and 96 rings. Both finer grids
reach the axial sonic guard during the first cell. The revised field
uses a bulk pressure estimate. Its local properties and concentration
regions can change even when the distant mixing endpoint stays fixed.

The [operating table](coverage/full_plumes_v1.csv) includes every run,
including failures of the pressure calculation. Blank distances and cell
counts mean unavailable. A value of zero in the cell count means the
selected discharge model produces no external cells. The temperature,
pressure, Mach, density, speed and mass fraction ranges include occupied
regions only. Each positive-pressure source has a matching wind input.
In a rarefied ambient the wind is recorded as uncoupled. Vacuum has only
one entry for each source. The [master table](product_suite_master_plan_v1.md#one-fixed-nozzle-across-altitude)
shows an altitude track for a fixed nozzle and reservoir.

- The pressure sweep uses 101,325, 10,000, 100, 1 and 0.01 Pa at 300 K,
  three design exit-to-ambient ratios (0.85, 1, 1.2), and exact vacuum.
  Fixed ratios change the ambient pressure when the nozzle changes.
- The altitude sweep uses the project atmosphere table at 0, 5, 10, 15,
  20, 25, 30, 40, 50, 60, 70 and 80 km geopotential altitude. Pressure
  and temperature vary between runs. Each run holds them uniform.
- Sixteen designs on the altitude track cross exit-to-throat area ratios
  4, 9, 25 and 64 with a parallel exit, 7.5° and 15° cones, and a bell.
  The 64:1 bell uses a separate high-expansion contour. Throat area is
  0.01 m², total pressure 2.0265 MPa, total temperature 800 K and γ = 1.4.
  Four more parallel designs have area ratios 1.094, 1.275, 1.6875 and
  2.041, selected for Mach 1.36, 1.63, 2 and 2.22 in ideal expansion.
  A circular converging outlet with area ratio 1 completes the 21 designs.
- The [reservoir sweep](coverage/full.html#npr-roundM200-8-wind) uses
  all nine round designs in air at 101,325 Pa and 300 K. The total
  pressure is 1.02, 1.1, 1.25, 1.5, 2, 3, 5, 8, 12, 30, 60 or 100 times
  ambient. Wind inputs are 0, 1, 5 and 50 m/s. This sweep includes weak
  unchoked discharges. For slow internal-shock exits the sweep check
  rejects 21 turns at 50 m/s and four at 5 m/s. The 1 m/s field is
  available for all 108 reservoir inputs.
- The broader pressure sweep also uses 0.001 and 0.1 m² throats. The
  original parallel exits cross three area ratios and three paired gas
  settings (γ and total temperature). Contour coverage is narrower at
  the outer scales. The explorer offers only computed combinations.
  The controls do not interpolate between operating points.

The nozzle is circular. Throat, exit area and the tangent at the lip
determine the launch. A cone and a bell with identical areas and lip
directions are indistinguishable in this approximation. Wall boundary
layers, separation, individual injectors, rectangular exits, clusters,
plugs and moving nozzles need other models.

## How does a Mach 1 opening start a pressure train?

The model of a converging nozzle has a uniform sonic exit when choked.
At Mach 1 the axial pressure equations cannot be marched directly. The
main atlas uses a separate bulk adjustment for 78 of these cases. The
[sonic study](coverage/sonic.html) compares the original estimate with
a small initial expansion and a conditional pressure calculation.

| Distinct operating points | All grids reach decay | Grids disagree | Sonic stop on every grid |
| --- | ---: | ---: | ---: |
| 78 from the original atlas | 10 | 0 | 68 |
| 52 additional pressure and wind combinations | 12 | 20 | 20 |
| **130 total** | **22** | **20** | **88** |

The new points add 13 reservoir ratios from 2.2 to 4.8 in steps of 0.2,
skipping the existing 3.0. Each has still air and winds of 1, 5 and 50 m/s.
Three expansion settings give [390 fields](coverage/sonic_v1.csv) and
[6,072 region records](coverage/sonic_regions_v1.csv). Seven straight
and 15 wind cases reach decay at all three settings and all five wave
resolutions. These count once each. All results remain exploratory.
The occurrence of a sonic stop does not establish the absence of shocks.

[Compare the 3:1 pressure case](coverage/sonic.html#npr-sonic-3-wind-sonic0.002?pair=all)
with an exit diameter of 0.1128 m, reservoir temperature of 800 K and
ambient air at 101,325 Pa and 300 K. The model gives 20–21 cycles.
In still air the pressure end spans 1.416–1.456 m. With a 50 m/s wind
it spans 1.065–1.091 m. The two full paths are 70.23 m and 35.63 m
and their maximum widths are 25.82 m and 4.339 m. In wind the tip center
is 6.86 m downstream and 33.61 m downwind. The wave model changes the
core. Final dilution follows the same entrainment relation in the bulk
control, so matching endpoint dimensions do not validate the cells.

**How to reproduce it.** Select a bulk case marked as a choked opening
in the [main atlas](coverage/full.html#npr-sonic-3-wind) and save its
input JSON. In the CLI add `--sonic-start 0.002` to the full-plume
command. In Python use `case.with_sonic_start(.002)`. Saving an input
directly from the sonic study already includes the selected option.

```sh
exhaust-plume-visualize --full --config npr-sonic-3-wind.json \
  --sonic-start 0.002 --channel pressure --output-dir sonic-example
```

The parameter is the drop in log density. The comparison uses 0.001,
0.002 and 0.004, about 0.10%, 0.20% and 0.40% loss of density. It retains
the Mach 1 disk and eight expanding sections. The assumed isentropic
radial profile conserves nozzle mass, net thrust including the pressure
term and total enthalpy. Each ring keeps its mass coordinate. The last
section supplies the supersonic march. Its reconstructed radii and
states must agree at the shared station. Any axial distance and step
limits include the entrance interval. The first cycle starts at the
nozzle and includes its pressure departure.

This approximation leaves the transonic details unresolved. In
**Resolution check** inspect the handoff and total-pressure diagnostics.
Mass-weighted total pressure fell across every completed reference cycle.
The largest spurious rise on any one ring above inlet total pressure
was 0.0013% among trains reaching decay and 0.033% across all attempts.
Relative section flux errors were bounded by 1e-11 in this sweep.

The [independent spacing comparison](validation/supplements/mercier_sonic_spacing_v1/README.md)
matches nine experimental settings. Four reached the measured third
or fourth cycle on all numerical settings. Their mixed-plume spacing
was short by 5.43% on average. The other five have no common comparison.
The observations lie outside the numerical span for each of the four.
Keep the initial expansion optional and the main bulk controls intact.

## How big is a vacuum plume?

Choose how far the **density** must fall relative to the exit. The gas
remains 100% exhaust in this model. There is no mixed tail or final
plume length in a vacuum. Temperature, pressure and density decrease
as each stream expands. Very low temperatures break the assumptions
of this ideal gas model. The farthest rows show its mathematical trend.

For the [same 0.339 m nozzle in vacuum](coverage/expansion.html#T2-A2-G2-vacuum-still-rho0.1),
these are cross sections of the uniform expansion model. Width measures
the entire section. This approximation has a sharp edge and a single
temperature across each disk. Gas direction varies by ring.

| Fraction of exit density | Distance | Width | Temperature | Pressure | Mach |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 90% | 0.125 m | 0.356 m | 197 K | 15.0 kPa | 3.91 |
| 50% | 0.364 m | 0.476 m | 156 K | 6.57 kPa | 4.55 |
| 10% | 0.993 m | 1.055 m | 81.7 K | 690 Pa | 6.63 |
| 1% | 2.89 m | 3.32 m | 32.5 K | 27.5 Pa | 10.86 |
| 0.1% | 8.40 m | 10.48 m | 13.0 K | 1.09 Pa | 17.43 |
| 0.01% | 25.29 m | 33.11 m | 5.16 K | 0.0436 Pa | 27.76 |

The [density table](coverage/expansion_v1.csv) covers 55 vacuum and
106 thin-air sources. The paired wind cases in the main atlas share
their still-air launch here because the model has no rarefied wind
coupling. Of 966 requests, 890 reach the chosen density. The other 76
reach ambient pressure first. Those rows show the actual stop and leave
the distance to the requested density blank. Temperatures in 587 windows
drop below 100 K. These limits apply to each window independently.

To change the target, use `case.with_density_window(0.1)` or run

```bash
exhaust-plume-visualize --full --config fixtures/products/visual_full_v1.json \
  --ambient-pressure 0 --crosswind 0 0 --free-density-ratio 0.1 \
  --channel density --output-dir vacuum-example
```

Set the pressure and wind together. A vacuum has no ambient flow.
The density ratio must lie strictly between zero and one. The solver
rejects this option for a continuum ambient. Check the stop in the
JSON before treating the tip as a density crossing.

### Radial expansion

Use the [radial viewer](coverage/angular.html#T2-A2-G2-vacuum-still-rho0.5-angular)
to compare the center, outer rings and the limiting streamline. Change
between the two window models at the same nozzle and density. The
radial version is experimental. It uses the **axis** for the requested
density and the **entire section** for the pressure and rarefaction
limits. No new operating conditions are counted.

For the same 0.339 m exit as above, 50% density on the axis occurs at
0.462 m. The diameter at half that section's centerline density is
0.419 m. A 0.645 m disk carries 90% of exhaust mass flow and the outer
diameter is 1.727 m. The last quantity includes a tenuous fringe.
Requesting 10% instead reaches the edge Knudsen limit at 1.047 m
while 15.46% of the exit density remains on the axis. There is no
supported 10% distance in that calculation. The uniform and radial
models can disagree strongly even when both conserve flux.

In the [sonic example](coverage/angular.html#T2-sonic-G2-vacuum-still-rho0.1-angular)
the exit is 0.113 m in diameter. At 10% density on the axis the distance
is 0.145 m and the full width is 1.226 m. Only 0.192 m is above half
the local centerline density. The 90% and 99% transport widths are
0.585 m and 1.063 m. The axis is at 265 K and the last ring at 31 K.
Such low ideal temperatures are a serious limitation.

| Radial stop | Thin air | Vacuum | Total |
| --- | ---: | ---: | ---: |
| Requested density on the axis | 123 | 136 | 259 |
| Ambient pressure reached | 393 | 0 | 393 |
| Local Knudsen limit | 120 | 194 | 314 |

These are **966 requests** at the same 161 launches and six ratios.
The [results table](coverage/angular_v1.csv) gives the earliest stop,
the condition at the edge, the centerline properties and the outermost
ring state. In 192 requests the available window is shorter than 1% of
the exit diameter. Those tiny lengths show where the model loses the
rim almost immediately. They cannot be used as estimates of total
plume length. Temperatures in 902 windows fall below 100 K.

Use `case.with_angular_expansion()` in Python or run

```bash
exhaust-plume-visualize --full --config fixtures/products/visual_full_v1.json \
  --ambient-pressure 0 --crosswind 0 0 --angular-expansion \
  --free-density-ratio 0.5 --channel density --output-dir radial-vacuum
```

The viewer retains all 64 ring boundaries. Click the plume or move
the sliders to inspect the state. The CLI saves double-precision
coordinates, pressure, temperature, Mach, density and velocity in the
NPZ file. The additional `edge_guard_*` columns in the NPZ and CSV
screen the continuum assumption at the rim. A finite annulus owns
the state there. The limiting streamline adds no gas or second owner.

## Where does a weak plume fold?

Use the [wind explorer](coverage/wind_limits.html) or the
[wind sweep table](coverage/wind_limits_v1.csv) when a slow discharge
turns too sharply to produce unique regions. The 21 affected pressure
and nozzle settings have an internal-shock estimate and a subsonic exit.
Select a speed with the slider or jump to the highest verified speed.
At a rejected point, only the inputs, discharge and turn diagnostic
are available.

For example, [area ratio 9 at 1.25 times ambient pressure](coverage/wind_limits.html#npr-round-1.25-w27)
gives a unique plume through 27 m/s. At 28 m/s only the densest station
grid certifies the turn. At 29 m/s the sections fold downstream and at
50 m/s they fold at the exit. These are **limits of circular geometry**
in this model. The real jet can have a different cross section.

Each source was solved at every integer wind speed from 0 to 50 m/s
with 161, 641 and 1,281 requested tail stations. Additional stations
mark threshold crossings. Of 1,071 attempts, 394 give a field on all
three grids. There are 587 folds at the exit, 89 farther along the jet
and one grid-sensitive turn. Speeds are individual samples. The
highest passing speed does not establish an exact continuous limit.
The study repeats 84 cases from the main atlas. Its other 987 runs
add 335 usable fields. The main numbers exclude this supplement.

The [calculation](../scripts/coverage_turns.py) checks both the local
bend and the separation of the entire sweep. For centerline curvature κ
and inward offset r in a normal disk, the local volume factor is
1 − κr. The shape starts to fold when κR reaches unity at its rim R.
With b the entrained mass divided by source mass and j the thrust per
unit source flow, the tangent angle is arctan(bW/j), where W is wind
speed. Its derivative gives κ = jW (db/ds) / (j² + b²W²). Each sampled
station uses the derivative from the trajectory equations.

At a pressure-matched subsonic exit, define z = (ρₐ/ρₑ)(W/j)².
Then (πκR/2)² = (παf₀)² z + C² z², using initial development f₀,
shear coefficient α and crosswind coefficient C. The positive root
at κR = 1 gives the reported exit limit. It cannot rule out a fold
farther downstream. The viewer also requires the separate global disk
check at every tested station count.

### Can I still draw the weak jet?

Open [conditional bends](coverage/bend_limits.html) from a rejected
wind case. Select a minimum bend radius of 1.05, 1.25 or 2 times the
largest plume radius so far. Choose **Zoom to the bend** to see what
this changes near the nozzle. The rest of the plume can be hundreds
of metres long, even when most of the turning occurs in the first metre.
The [sensitivity table](coverage/bend_limits_v1.csv) includes all three
assumptions and station counts. The original sweep still has no field.

Each shape assumes that air enters the jet more slowly through sharp
turns. The air mass, vector momentum, energy, local gas states and ring
areas at a given dilution are unchanged. Only the lengths and centers
between successive disks change. In the reference development coordinate
let Δs be one interval and θ its change in direction. For a minimum
multiple k of the largest radius R encountered through that interval,
use the larger of Δs and 2kR tan(θ/2). The angle factor bounds rotation
of the interpolated disk normal. Scale the center displacement by the
same ratio as the length, then accumulate all displacements. Extra
stations resolve rapid initial turns. Independent checks still enforce
global disk separation and section conservation. A spatial limit is
applied to the resulting physical arc.

The model has no enclosing nozzle wall or mounting plate. The outer
rim can extend upstream of the exit plane despite unique regions.
Out of 677 settings this happens for 677 at 1.05 radii, 80 at 1.25
and none at 2, with identical counts at each grid. We therefore open
the viewer at **2 radii**. That choice can reduce the local air uptake
per metre to 0.32% of the reference rate. The [weakest example](coverage/bend_limits.html#npr-round64-1.02-wind-bend2.0)
illustrates why the control is a geometric assumption. There is no
calibration for the new entrainment rate. Do not infer a physical
clearance, wall attachment or safe distance from this geometry.

To run a separate conditional case, save the original wind input
and use `--minimum-bend-radii` with `--full`, or use
`case.with_bend_limit(2.)`. This option requires a pressure-matched
subsonic outlet in a continuum crosswind. For example, with a
9:1 area ratio and a reservoir pressure of 1.02 times ambient, run

```bash
exhaust-plume-visualize --full --config fixtures/products/visual_full_v1.json \
  --ambient-pressure 101325 --total-pressure 103351.5 --crosswind 50 0 \
  --minimum-bend-radii 2 --channel exhaust --output-dir weak-jet
```

## Use a different exit diameter

Select a nozzle and choose **Set your own exit diameter**. Enter the new
exit diameter in metres and apply it. The viewer resizes the throat and
wall at fixed area ratio. It holds that **throat area** as you change
conditions or switch designs. The exit diameter changes if the selected
area ratio changes. **Reset size** returns to the sampled geometry.

Expand **Compare all nozzles and atmospheres** and use **Save map CSV**
to save all quantities for the displayed design set, including the custom
scale. The calculation column separates solver runs from similarity
estimates. A window has a retained size and a blank full length. A
rejected turn or a case marked **Rerun** has no field. The CSV links
at the top of the page always refer to the original study.

At fixed area ratio, wall slopes, gas, reservoir, atmosphere and wind,
the ideal model marches in nozzle radii or diameters. For a factor
λ in exit diameter, lengths multiply by λ, volumes by λ³, and mass flow,
thrust and energy flow by λ². Pressure, temperature, density, speed,
Mach, mass fractions and cell counts transfer at the same normalized
position. Knudsen numbers divide by λ. The code rechecks the atmospheric
scale height warning. The similarity estimate assumes unchanged mixing
coefficients and discharge physics, including any omissions in the
original model. It provides no additional validation or sampled cases.

For example, the 50 m/s case above at an exit diameter of **0.25 m**
has a throat area of 0.005454 m². A fresh solve gives 14 cycles ending
at 6.25 m, a path of 115.93 m, and a maximum width of 21.86 m. The
10% region ends at 13.36 m. The corresponding browser estimate agrees
within 1 mm for these lengths.

The viewer withholds rescaled geometry if the ambient crosses the
continuum screen, the local core approaches that limit, the earlier
window ended on local Knudsen number, or an absolute distance limit or
partial solution prevents transfer. **Save input JSON** still gives
the resized nozzle. Use that file with the command below for a fresh
calculation. From an original JSON file, `--exit-diameter 0.25` also
resizes the nozzle and runs the solver. In Python use
`solve_full_plume(case.with_exit_diameter(0.25))`. Fixed distance
cutoffs in the input remain in metres.

## Run a new operating point

Use **Save input JSON** to choose a nozzle and reference settings. With
the package installed, replace the example input below with that file.
The command recomputes the discharge, pressure waves, wind coupling and
gas states, even at conditions between the samples in the tables.

```bash
exhaust-plume-visualize --full \
  --config fixtures/products/visual_full_v1.json \
  --exit-diameter 0.25 --altitude-km 12.5 --crosswind -15 20 \
  --minimum-exhaust 0.10 --channel mach --output-dir altitude-output
```

This example uses 25 m/s of wind directed toward negative y and
positive z. With the reference reservoir and area ratio, the computed
tip is (40.89, −34.64, 46.19) m. The centerline is 77.68 m long.
The pressure train ends between 4.48 and 4.98 m on the five grids
after 9–11 cycles. The GLB contains the 10% region, 13.95 m long and
at most 1.86 m wide. The station table and arrays still cover 77.68 m.

| Option | Meaning |
| --- | --- |
| `--altitude-km 12.5` | Use uniform dry air from the atmosphere table at a geopotential altitude from 0 to 84.852 km. |
| `--ambient-pressure 20000 --ambient-temperature 245` | Set pressure in Pa and temperature in K directly. Either can be changed alone. This preserves the ambient gas in the file. |
| `--crosswind -15 20` | Set signed y and z components in m/s. Use `--crosswind 0 0` for still air. |
| `--total-pressure 1800000 --total-temperature 900` | Set reservoir total pressure in Pa and total temperature in K. Either can be changed alone. |

Choose altitude or explicit ambient conditions. The reservoir pressure
must exceed ambient. For a vacuum use `--ambient-pressure 0 --crosswind 0 0`.
Unchanged inputs retain their values in the file. The result records the
effective configuration and its digest. In Python use
`case.with_conditions(altitude_km=12.5, crosswind_mps=(-15., 20.))`
before calling `solve_full_plume`. The two wind components are transverse
to the nozzle axis. Each calculation assumes one uniform atmosphere
throughout the plume.

## Get colored geometry and native gas states

Open [the explorer](coverage/full.html) locally. Expand **Compare all
nozzles and atmospheres** to map a size or property, then select a case.
The light and dark colors show the range for the current map. The links
retain the throat, gas and wind settings. Select **Shock train**
to zoom, click the pressure strip to inspect a cell, or use the sliders
to probe the section. Compare other nozzles or atmospheres in the table.
In the 885 coupled wind cases expand **Wind sensitivity** to compare
dimensions with the previous coefficient. The CSV stores those results in
the `control_*` columns. **Save alternate input JSON** reproduces the
alternative with the CLI. Use **Save input JSON** for the selected run.
Substitute the file path in this command. The
[example](../fixtures/products/visual_full_v1.json) is the wind case above.

```bash
exhaust-plume-visualize --full \
  --config fixtures/products/visual_full_v1.json \
  --sample-sr 2 0.02 --channel temperature --output-dir full-output
```

To save the part containing at least 10% exhaust, add
`--minimum-exhaust 0.10`. This option accepts fractions in (0, 1]. It
limits the two GLB meshes and the initial preview selection. The JSON,
station table and arrays keep the entire retained plume, including the
four standard concentration levels plus any requested custom level.
The point query also uses the full plume.

Use `--sample-xyz x y z` for nozzle coordinates or `--sample-sr s r`
for path distance and radius in metres. Choose a fresh output directory.
With the CLI installed, the command produces the following files.

| File | Contents |
| --- | --- |
| `visual_full.json` | Inputs and digest, discharge, limits, cycle and grid evidence, native extrema, flux checks, requested point and dimensions |
| `visual_full.csv` | Native stations with center, tangent, radii, 90% and 99% exhaust radii and axis and rim states |
| `visual_full_regions.csv` | Dimensions, mass and gas properties by region and cell for positive volumes |
| `visual_full.npz` | Native sections, rings and volumes in SI units, readable with NumPy and `allow_pickle=False` |
| `visual_full.glb` | Closed outer surface with vertex colors |
| `visual_full_cutaway.glb` | Closed half plume exposing the center and rings |
| `visual_full.html` | Standalone interactive preview, omitted with `--no-preview` |

Use `temperature`, `pressure`, `density`, `mach`, `speed` or `exhaust`
for `--channel`. The standalone preview opens on the same quantity as the
meshes. Vary `--ring-segments` between 8 and 512. The meshes use
metres and the nozzle frame, with +x along the initial jet and the origin
at the exit center. The browser projects the path into the plane of the
nozzle axis and the wind. Its color scale is local to the selected case.
Meshes and the browser sample the native solution. Interpolated colors
can blur a discontinuity. Use native data for quantitative work.

```python
from pathlib import Path
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.full_regions import (
    FullPlumeCase, dimensions, sample_sr, sample_xyz, solve_full_plume,
)

case = FullPlumeCase.model_validate_json(
    Path("fixtures/products/visual_full_v1.json").read_bytes()
)
flow = solve_full_plume(case)
print(flow.core.route, flow.stop, flow.shock_end_m, flow.end_m)
print(dimensions(flow.sections))
print(sample_sr(flow, 2.0, 0.02))
print(sample_xyz(flow, 2.0, 0.02, 0.0))
region, = concentration_regions(flow, (0.10,))
print(region.summary(), region.radius_at(2.0))
```

Stations are ordered by distance along the centerline. In the NPZ,
`center_m`, `tangent` and `radius_m` locate the outer disk at each
`arc_m`. A positive `core_radius_m` encloses the concentric rings
whose outer edges are in `core_outer_radius_m`. The core arrays can
end before the station table. A positive `layer_mass_flow_kgps`
indicates a layer from the core edge to the outer rim. An empty
layer has no thermodynamic state. The `core_*` gas fields use station
and ring indices. The `mixed_*` fields give local states and outer radii
by station and mixed-ring index. Pressure there is ambient. `layer_*`
gives the equivalent bulk quantities per station. Use
`exhaust_90_radius_m` and `exhaust_99_radius_m` for exhaust transport.
The edge at each share is calculated from cumulative exhaust flow,
interpolating in area inside a constant-state ring.

For the [concentration regions](../src/exhaust_plume/products/plume_concentration.py),
`concentration_fractions` specifies the columns in
`concentration_radius_m` at native stations. Within each chord interpolate
linearly from the initial radius to `concentration_upstream_mid_radius_m`
on the first half, then from `concentration_downstream_mid_radius_m`
to the final radius on the second half. Each midpoint array has one fewer
row than the station array. At the shared midplane use the downstream
value. Zero means an empty slice. For each occupied slice the region
extends from the axis through the indicated radius. The CSV reports
station values. Use the NPZ for the steps between stations.

A ring belongs to a region at equality, with a 32-ulp allowance on the
mass fraction for threshold roundoff. The last position and largest
diameter include one-sided limits. The region volume integrates the
circular area times center displacement projected on the local normal,
using four Gauss points per half chord. The contribution of the turning
plane cancels over each centered disk. By construction the volume only
covers the retained segment. In a vacuum the entire unmixed launch
window passes all concentration tests, with no implied mixing endpoint.

The GLBs join neighboring disks and smooth radius steps over 4% of the
station spacing. They use a flat cap at an abrupt terminal step and a
single vertex at a vanishing core. The metadata give the represented
length and the native volume separately. Polygonal cross sections slightly
underestimate area. Use the native arrays for volume and ownership.

Point queries interpolate the swept geometry. State comes from the
nearer occupied station, with a downstream tie. A shared radial edge
belongs to the inner ring, the external rim is closed and an exterior
point returns `None`. The axis and end caps are included. Shared cell
stations are stored once. Cartesian inversion uses the separating
section planes. A linear bound first checks every turn. If that bound
is inconclusive, a second check bounds each pair of interpolated disks
using the coefficients of a quadratic in the later chord coordinate.
A failed certificate stops the solve before any geometry is exported.
The last sampled drop
below Mach 1 on the centerline is bracketed by native stations in the
nozzle frame. The 20 m/s comparison uses the ambient frame.

## How the approximation works

### Launch and pressure waves

The [source](../src/exhaust_plume/models/plume/full_source.py) applies
the ideal area–Mach relation. For an inclined lip the velocity slope
varies linearly with radius and the projected exit area sets the design
Mach number. The mass-weighted axial velocity contributes to thrust
along with pressure thrust. The ideal normal shock at a parallel exit
provides a back-pressure screen for internal shocks. An internal-shock
estimate carries choked flow into a subsonic, pressure-matched exit. An
unchoked exit uses the isentropic subsonic relation. For the underlying
relations see NASA's [isentropic flow](https://www.grc.nasa.gov/www/k-12/airplane/isentrop.html)
and [normal shock](https://www.grc.nasa.gov/www/k-12/airplane/normal.html) summaries.

A converging outlet uses `geometry.family = "circular-convergent"` and
the throat as the exit. Above the critical back pressure the exit is
subsonic. At or below it the exit is sonic. Thrust includes the difference
between exit and ambient pressures times the actual exit area. The axial
supersonic march is singular at Mach 1. For a sonic outlet the model
can start mixing at matched pressure, give a bulk approximation for
underexpansion, or retain just the unmixed expansion in a strict run.
The [conditional launch](#how-does-a-mach-1-opening-start-a-pressure-train)
is a separate option.

The [core calculation](../src/exhaust_plume/models/plume/full_core.py)
runs a conservative annular march. Adjacent cells share the entire
profile. Radial motion reverses and returns to its original sense to
complete a cycle. The full reference profile must stay within 1% of
ambient pressure for two consecutive cycles. The default case uses
64 rings and checks 32, 96, 128 and 192 independently. Radial relaxation of
0.25 per acoustic transit is prescribed. The cycle count emerges from
the march and depends on this parameter, numerical diffusion and grid
resolution. The example's 64-cell cap, 75,000-step cap, axial sonic guard and
loss of a physical state never certify dissipation. Invalid trial updates
are retried with a shorter step up to 12 times. The retained mass,
impulse, energy and cell history change only on acceptance.

The explorer explicitly enables `unresolved_envelope`. When a grid
hits a sonic or nonphysical state this permits a separate bulk estimate.
An expanding bulk source uses an isentropic family constrained by mass,
energy and net thrust. Overexpanded flow uses a smooth pressure adjustment
over an estimated first compression distance. Neither construction locates
a Mach disk or supplies a resolved wave count. Set this option to
`false` for strict runs, and specify `verification_rings` for an independent
grid check. A directly constructed case defaults to just the primary grid.

### Mixing and turning

The [trajectory model](../src/exhaust_plume/models/plume/full_plume.py)
carries mass, exhaust mass, net momentum and total enthalpy. For nozzle
mass flow m, net axial thrust F, source specific enthalpy h₀, entrained
mass flow bm and transverse wind W, the section totals are

- mass flow m(1 + b) and exhaust mass flow m,
- net momentum flow F along the nozzle plus bm W,
- energy flow m h₀ + bm (cpₐ Tₐ + |W|²/2).

The section normal follows net momentum. The pure core radius is scaled
by (1 + b) raised to the negative erosion exponent, normally 1. Wave
distances contract with this factor. A smooth taper transfers the remaining
core over the final weak cycles or the bulk recovery. Squared radius scaling
sets the pure-core flux fraction. The pressure-matched layer carries the
remaining exhaust, imported gas, momentum and total enthalpy.

The [radial profile](../src/exhaust_plume/models/plume/full_profile.py)
uses cumulative mixed-layer mass as the radial coordinate. If the layer
mean exhaust fraction is μ and the edge-to-peak ratio is ε, the peak is
min(1, 2μ/(1 + ε)). A central plateau at unity, when needed, precedes
a linear decline to ε times the peak. The example uses ε = 0.01 and
32 concentration levels. Trapezoidal mass weights include the plateau.
At each level the projection of incoming momentum on the tangent sets
the speed, with a common multiplier enforcing the layer momentum while
the pure core turns. Local enthalpy gives the temperature after kinetic
energy is subtracted. Pressure and composition give density. Mass flow
divided by density and normal speed determines ring area.

Use `profile.local_limits: false` in the JSON input to stop on equivalent
bulk values. Set `profile` to `null` or omit it to use one uniform layer.
These choices give a different meaning to the reported endpoint. The
radial version finds final crossings of the speed and temperature bands
from polynomial roots on both sides of the plateau transition. It checks
the native rings after complete core transfer. Thresholds are independent
of the number of stations used to draw the tail.

Entrainment uses a pressure-matched equivalent radius and density for the
whole section. The shear and transverse contributions combine by root sum
of squares. The shear coefficient is 0.06 and grows from 10% of its final
value over a six-equivalent-diameter exponential scale. The transverse
mass intake per metre is the coefficient times the equivalent diameter,
ambient density and magnitude of the wind component normal to the axis.
The atlas and example explicitly use a coefficient of 1.00. A case
that omits this setting keeps the earlier API default of 0.30. The
model assumes circular profiles and no azimuthal shock distortion. Temperature can rise before it falls as kinetic energy
becomes heat. The endpoint uses the final crossing of either thermal limit,
the velocity threshold, the exhaust threshold and complete core transfer.

The native section audit subtracts ambient imports before comparing with
the source. A relative error above 1e-7 stops the solve. Published bounds
are rounded up to at least 1e-11 for reproducibility. Passing this check
shows balance of the modeled section fluxes. It cannot establish physical
accuracy, correct shock topology or realistic spreading rates.

### Low ambient density

A hard-sphere mean free path divided by exit diameter screens the ambient.
The example collision diameter is 3.7 × 10⁻¹⁰ m and the chosen Knudsen
limit is 0.01. Vacuum or an ambient above that limit gives an unmixed
expansion window for a sonic or supersonic expanding source. The first relevant
pressure, density or local continuum limit bounds the window. The default
density limit is 0.0001 of the exit density. Ambient entrainment, wind
and an eventual endpoint remain unknown. A kinetic transition, a chosen
observable and a detection threshold would be needed for a different
low-density extent claim.

The local check uses temperature, pressure and the expanding diameter.
If the jet is already beyond the limit at discharge the calculation is
rejected. Otherwise a bracketed root in log density locates a crossing
independently of the requested observation distance. Retaining only the
last station before a crossing would shift the result when that distance
changes. In a [NASA vacuum experiment, case 6](https://ntrs.nasa.gov/api/citations/19930015569/downloads/19930015569.pdf),
the ideal nitrogen exit gives Kn ≈ 0.0277. This exceeds the 0.01 limit.
The regression uses tables 2-1, 4-1 and 4-2 of CR-191112, a 20° cone,
3.18 mm throat, 31.8 mm exit, 6,420 Pa and 700 K reservoir, 0.032 Pa
ambient, γ = 1.4 and the example collision diameter. It tests exclusion
of the case. We made no comparison with its pressure probes.

#### Check the uniform expansion calculation

The primary calculation has 64 rings and 97 stations. Repeats use
128 and 193, then 256 and 385. For the 612 parallel-exit windows a
second calculation integrates over the launch area analytically.
Let k be the ratio of radial to axial velocity at the rim, b = √(1 + k²)
and B = (2/3)(b² + b + 1)/(b + 1). For speed V, density ρ and pressure
difference Δp relative to ambient, the integrated axial impulse per unit
mass flow is 2V/(b + 1) + Δp B/(ρ V). Equate it to the exit value.
The area ratio is B times the exit mass flux density divided by ρ V.
Integrate dR/k in the square root of log density drop with 64-point
Gauss quadrature to obtain distance.

Across the 966 rows the largest relative change in length was below
0.009% and in diameter below 0.0007%. This tests internal consistency.
It tells us little about whether the plume is uniform across its width.

#### Angular assumption and edge check

Write z for squared launch radius in exit-radius units and use the
ideal-gas terminal speed V∞ from stagnation enthalpy. Assume that
mass per unit solid angle varies as cos(θ) raised to the power a−1.
Bound the forward cone by the turning angle of a planar Prandtl–Meyer
expansion from the lip. When the fan would turn through 90°, use its
first downstream axial sonic point. This is a prescribed angular
limit for an axisymmetric approximation. A real jet can flow beyond
it. Choose a so that terminal mean axial velocity equals the absolute
nozzle impulse divided by mass flow. Integrate the cosine over each
ring's mass interval.

A trial ring wall has squared radius z(1 + 2Lt) + t² tan²(θ), with
L the lip slope and t a dimensionless expansion parameter. At the exit
the wall slopes agree with the launch. Far away the surfaces approach
the selected angles. Normal area and mass conservation set the local
isentropic Mach number. Solve for the forward rate dt/dx so that the
sum of axial momentum and pressure thrust, relative to ambient, equals
nozzle thrust. Integrate dx/dt to obtain distance. This closes one
section balance and approximates radial spreading. It does not solve
the full radial momentum equation or the kinetic transition.

Use a launch mesh concentrated near the rim. Also evaluate the
derivative of squared radius with respect to mass at the edge of the
continuous angular distribution. That independent limit avoids tying
the pressure and Knudsen stops to the mass carried by the outermost
ring. In 2,898 calculations at 64, 128 and 256 rings, all three grids
agree on the stop for every request. The largest relative differences
from the 64-ring length and outer diameter are under 0.85% and 0.18%
respectively. Widths measured at a density threshold depend on which
rings qualify. The choice of the limiting angle can dominate the
outer dimensions even with a fine mesh.

The [sonic comparison](coverage/expansion_reference.html) separates
a characteristics fit from 40 measured probe locations. The angular
model reduced half-density width error on the fit and radial Mach
error on the measurements. It was developed after seeing these data.
See the [source, protocol and numerical results](validation/supplements/ashkenas_sherman_free_expansion_v1/README.md).
Check other nozzles and pressure ratios independently before treating
a width as a physical prediction.

### Evidence and remaining work

The [pressure screen](coverage/pressure.html) uses seven Mach 2 settings
from [Norum and Seiner, NASA TM-84521](https://ntrs.nasa.gov/citations/19820025274).
Three reach pressure decay on all grids. At β = 2 the first prominent
pressure maximum lies near its measured position, but its amplitude is
low and all seven comparable peak spacings are too short. The
[protocol and results](validation/supplements/nasa_tm_84521_mach2_series_v1/README.md)
record exactly which observations were scored.

The [mixing screen](coverage/mixing.html) compares both profiles with
[Eggers and THX5 surveys](validation/supplements/full_plume_mixing_v1/README.md).
The radial solution reduces the root mean square error in all ten channels.
In THX5 the speed error drops from 111.3 to 30.6 m/s and the temperature
error from 23.4 to 12.1 K. Large local errors remain. Neither experiment
tests curved plumes, the remote 1% limit or the low-density window.

The [two wind comparisons](coverage/crosswind.html) cover 61 readings.
With the projected width the position error in the measurement plane
fell from 7.73 to 2.16 diameters RMS on [16 subsonic cases](validation/supplements/nasa_tp_1506_crosswind_v1/README.md).
On the [separate sonic experiment](validation/supplements/nasa_tm_20210024918_trajectory_v1/README.md)
penetration error fell from 26.07 to 10.66 diameters RMS. The axis still
penetrates too far on average. Fifteen measured locations lie outside
the estimated rim. The comparisons favor one entrainment assumption
over another. They do not establish absolute accuracy or verify the
distant mixing thresholds. The [roadmap](product_suite_master_plan_v1.md)
tracks the outstanding numerical, experimental and operating-range work.
