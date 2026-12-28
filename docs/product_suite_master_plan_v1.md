# Radiant Plume coverage matrix and master roadmap

[Size overview](coverage/overview.html) · [Wind direction](coverage/counterflow.html) ·
[Wind limits](coverage/rear_wind.html) · [Moving vehicle](coverage/index.html#vehicle) ·
[Returning gas](coverage/gas_return.html#cutaway) ·
[Return flow in water](coverage/return_flow.html#cutaway) ·
[Bearing and vehicle speed](coverage/wind_angles.html) · [Three winds in 3D](coverage/wind_models.html) ·
[Wind sizes and gas properties](coverage/wind_sizes_v1.csv) · [Alternative inlets](coverage/signed_inlets.html) ·
[Turn in crosswind](coverage/turnback.html) ·
[Size guide](coverage/sizes.html) · [Local gas regions](coverage/local.html) · [Nozzles, gas and atmosphere](coverage/gas.html) ·
[Supply temperature](coverage/supply.html) ·
[More nozzle sizes and winds](coverage/shapes.html) · [Choked openings](coverage/sonic_shapes.html) ·
[Nozzle attachment](coverage/attachment.html) ·
[Direct Mach 1 inlet](coverage/sonic_face.html) · [Sharp turns](coverage/turn_shapes.html) · [Pressure model comparison](coverage/pressure_adjustment_v1.csv) ·
[Mixing limits](coverage/mixing_limits_v1.csv) · [Air intake](coverage/shear_sensitivity_v1.csv) ·
[Measured widths and gas properties](coverage/thx5.html) ·
[Off-design pressure measurements](coverage/mixed.html) ·
[Pressure away from the axis](coverage/radial.html) ·
[Pressure in the mixing layer](coverage/pressure_transfer.html) ·
[Velocity and concentration profiles](coverage/scalar_profiles.html) ·
[Radial damping](coverage/relaxation.html) · [Beyond 64 cells](coverage/pressure_tail.html) · [Undamped trains](coverage/undamped.html) ·
[Mass flow and speed checks](coverage/round_jets.html) · [Full plume explorer](coverage/full.html) ·
[Pressure limits](coverage/pressure_limits.html) ·
[Supplemental conditions](coverage/additional_plumes_v1.csv) ·
[Supplemental regions](coverage/additional_regions_v1.csv) ·
[Choked controls](coverage/sonic_bulk.html) ·
[Plume dimensions and gas properties](coverage/full_plumes_v1.csv) ·
[Gas by region](coverage/full_regions_v1.csv) ·
[Sonic exit comparison](coverage/sonic.html) ·
[Conditional train data](coverage/sonic_v1.csv) ·
[Gas in sonic cases](coverage/sonic_regions_v1.csv) ·
[Pressure comparison](coverage/pressure.html) ·
[Velocity, temperature and width](coverage/mixing.html) ·
[Turning in wind](coverage/crosswind.html) · [Dilution in wind](coverage/wind_dilution.html) ·
[Weak jets in wind](coverage/wind_limits.html) ·
[Wind limits and fold locations](coverage/wind_limits_v1.csv) ·
[Conditional bends](coverage/bend_limits.html) ·
[Bend sensitivity](coverage/bend_limits_v1.csv) ·
[Thin air and vacuum](coverage/expansion.html) ·
[Density windows](coverage/expansion_v1.csv) ·
[Radial variation](coverage/angular.html) ·
[Axis, rim and edge checks](coverage/angular_v1.csv) ·
[Sonic free-jet comparison](coverage/expansion_reference.html) ·
[Sizing guide](full_plumes.md) ·
[Straight first cells](coverage/regions.html) ·
[Shock trains](coverage/train.html) ·
[Conservation and stops](coverage/train_march_v1.csv) ·
[Straight and washed integral regions](coverage/washed.html) ·
[Clean polygons](coverage/regions_partition_v1.csv) ·
[Raw polygons](coverage/regions_v1.csv) ·
[Open the interactive matrix](coverage/index.html) ·
[All operating groups](coverage/matrix_v1.csv) ·
[Individual cases](coverage/probes_v1.csv) ·
[First-cell and conservation checks](coverage/first_cell_v1.csv) ·
[Reflected cell balances](coverage/reflected_balance_v1.csv) ·
[Shock-train handoffs](coverage/train_handoffs_v1.csv) ·
[Decay thresholds](coverage/train_cutoffs_v1.csv) ·
[Scope, evidence and gates](coverage/plan_v1.json)

Use this matrix to select work and decide what is finished. It supersedes
the older execution queues. The [integration record](product_suite_candidate_reconciliation_v1.md)
tracks branch history. The [completion ledger](product_suite_completion_plan_v1.md)
holds experiment results, including failed attempts.

## First goal — How big is the plume and what is in it?

Open the [sizing overview](coverage/overview.html) for the 21 by 21
operating map. The top panel reports the pressure endpoint, the
selected gas region and the final mixing endpoint together. A zero
means no external train. A question mark leaves the count unresolved.
A diagonal arrow marks an open expansion. Switch the map to a size or
gas property, then select a square for the two outlines at one scale.
**Map CSV** keeps every setting, including the reason a value is absent.

Use [your own nozzle and wind](full_plumes.md#compare-your-nozzle-in-still-air-and-wind)
with `--full --compare-still`. The offline view measures both
geometries on the same scale. For the 25 cm exit at 12.5 km, the
10% exhaust region reaches 21.12 m in still air and 13.95 m in a
25 m/s crosswind. The full paths to the mixing thresholds reach
209.22 m and 77.68 m. The pressure cells end within 5.15 m in both.
These three lengths answer different sizing questions.

For an aft-facing nozzle, **a headwind travels with the exhaust**.
A tailwind opposes it only when its component along the vehicle's
motion is faster than the vehicle. In the
[direction sweep](coverage/wind_angles.html#round-9-0/under/30/100/120/2/turn/end_m/gas)
hold the ground wind speed constant and turn it from the nose
to the tail. Select [three directions on one scale](coverage/wind_angles.html#round-9-0/under/30/100/120/2/turn/end_m/gas/three)
to see the section widths, pressure distances, temperature and Mach number. [Enter wind and vehicle speeds](coverage/overview.html#from/round-9-0/under/30/100/120/2)
or [use the CLI](full_plumes.md#change-the-wind-direction-at-a-fixed-ground-speed).
For the 9∶1 jet with 100 m/s wind from 120° and 30 m/s vehicle
speed, the pressure cycles end at 7.22 m and the 10% gas at 12.50 m.
The dilute gas turns back after 33.34 m and reaches the mixing
limits at 187.18 m. At 180° the model retains 13.18 m of forward
gas and leaves the rest unresolved. The [custom sweep](full_plumes.md#sweep-your-own-nozzle-and-wind-speeds)
uses the same checks for other full-plume inputs and speeds.
[Compare settings](full_plumes.md#compare-the-same-wind-across-nozzles-and-atmospheres)
keeps the same wind, exhaust threshold and turn option while
varying the nozzle, diameter, altitude or pressure. It reports
vacuum, rarefied gas and interrupted pressure calculations as
stationary windows. Their final plume lengths remain open.
Custom results stay separate from the fixed matrix.

For a **moving vehicle across all 441 settings**, choose the
[standard pressure model](coverage/vehicle_standard.html) or
[include extra trains](coverage/vehicle_combined.html). Choose
a nozzle and atmosphere, then compare ahead, across and behind
at 20, 30 and 80 m/s of ground wind. With an aft nozzle moving
at 30 m/s, air from behind at those speeds follows the exhaust at
10 m/s, cancels to still air and opposes the exhaust at 50 m/s.
At 80 m/s the reference 9∶1 jet has a 55.49 m path with at least
10% exhaust from ahead and 17.03 m from the side. From behind it
still contains 10% gas at the 18.21 m cut. Its full length is unknown.

[Change the wind and vehicle speed](coverage/rear_wind.html).
For the same 9∶1 nozzle at 30 m/s, a rear wind of 58.55 m/s puts
the 10% contour at the cut. The first pressure grid loses its
endpoint at 129.56 m/s. The [method and examples](full_plumes.md#moving-vehicle-across-the-sizing-guide)
separate these model limits from the eleven solved axial velocities.
The [vehicle matrix](coverage/index.html#vehicle) separates completed
paths, cuts, withheld fields and cell balances by operating group.

Use the [three linked models](coverage/wind_models.html) to compare
a given nozzle and atmosphere at one speed. Rotate any one of them
to turn all three. Choose a gas property to color the volumes on a
shared scale or switch from the exhaust bands to individual cells.
[Export the same comparison](full_plumes.md#rotate-the-same-plume-in-three-wind-directions)
for a custom sweep.

The [216 comparisons](validation/supplements/wind_angles_v1/README.md#ahead-across-and-behind)
cover 72 wind and vehicle settings in each of the three principal
directions. With wind from behind, 18 reach the full mixing limits
and another 15 close the 10% region. In 39 cases the calculation
stops with this region still open. Three of the 48 pressure trains
in tailwinds stop before decay. All three have a stationary nozzle
and 100 m/s opposing air.

For [air from ahead or behind](coverage/counterflow.html#round-9-0/under/50/2/50),
compare the same outlet at zero axial wind and both axial signs.
Select 0 or 50 m/s across the jet. All velocities refer to air in
the nozzle frame. The forward cut under opposing wind leaves the
ultimate plume size open. The [opposing-air matrix](coverage/index.html#opposed)
marks interrupted pressure trains and early cuts at tight bends.
With transverse wind, [continue through the turn](coverage/turnback.html#round-9-0/under/25/0/1)
when the mixed plume can double back without intersecting itself.

**How often does a tailwind hide the end of the plume?** In the
[standard wind comparison](coverage/wind_sizes_v1.csv), 369 nozzle
and atmosphere settings have a mixing model. All 369 reach the
mixing limit with air moving along the exhaust at each of the four
tested speeds. In direct opposition the model follows only the
advancing branch. At 50 m/s all 49 standard pressure trains reach
decay on all ten trials, yet none of the 369 fields closes the
10% gas region. A complete shock train can leave a long plume
unaccounted for. The [closure counts](full_plumes.md#read-the-wind-comparison-table)
distinguish gas cutoff from pressure decay.

The [three-wind map](coverage/overview.html#mapwind/-25/0/2/end_m/cut/compare/filtered)
compares the same settings with air against, still and following.
At ±25 m/s, 254 settings close at 10% in all three winds. Excluding
the flagged settings leaves 43. Their median 10% paths are 29.50,
33.88 and 37.95 m. Adding 50 m/s of crosswind to those same 43
settings shortens the medians to 13.82, 16.43 and 19.38 m. In
each setting the 10% plume gets longer and narrower as air changes
from opposing to following. The [six wind comparison](full_plumes.md#compare-the-same-nozzles-in-three-winds)
keeps the same geometry and atmosphere in all six calculations.

For the **whole plume** [with 50 m/s across the jet](coverage/overview.html#mapwind/-25/50/0/end_m/turn/compare/filtered),
110 unflagged settings close at the final mixing thresholds in
all three winds. The [comparison rules](full_plumes.md#compare-the-same-nozzles-in-three-winds)
keep the forward cut distinct from the end of a concentration region.

Start with the [straight and curved comparison](coverage/pairs.html).
Read dimensions and gas properties for 21 circular nozzles at a
common throat area of 0.01 m², reservoir pressure of 2.0265 MPa,
temperature of 800 K and γ of 1.4. It includes 420 pairs at two wind
speeds and 21 vacuum launches. Where a pressure train is available,
use the bars to inspect one cycle in both plumes. The [cell example](coverage/pairs.html#round-9-0/under/0.1/cells/14)
shows the last of two consecutive cycles below 1% of ambient. The
[standalone comparison](full_plumes.md#use-the-guide-without-a-connection)
includes all nine combinations of gas and supply temperature.

The [four-wind ranges](coverage/coflow.html#round-9-0/under/2/3?model=standard&range=end_m&air=all&cut=2&change=absolute&omit=1)
compare exactly the same settings across winds. With all three
caution filters applied, 53 settings spanning 13 designs remain.
The median 10% exhaust path is 19.07 m in still air and 8.60 m in
50 m/s crosswind. Maximum width at that cutoff has medians of 1.51
and 1.48 m. For the dilute envelope the corresponding paths are
187.92 and 82.50 m, and the widths are 69.13 and 14.16 m. Read
the [size and gas tables](full_plumes.md#what-does-a-change-of-wind-do-to-the-size)
for reach along each axis, volume, temperature, pressure and Mach.
These ranges describe the sample. The mixing limit is a choice.

**Save a dimensioned drawing.** Choose a [setting in four winds](coverage/coflow.html#round-9-0/under/2/3)
and open **Dimensioned drawing**. The four panels share one scale.
They mark pressure cycle ends and give the occupied spans, volume
and gas properties at each exhaust cutoff. In an open expansion
the drawing gives just the retained region. See
[how to read the drawing](full_plumes.md#save-one-size-drawing-for-all-four-winds).

**How far does the gas reach?** The [coordinate limits](full_plumes.md#how-much-space-does-a-curved-plume-occupy)
use the full sections of the numerical field. In the 9∶1 example the
whole plume in crosswind spans 63.86 m along the nozzle, 141.12 m
along the wind and 29.60 m out of plane. Its 10% region spans
17.08 m, 5.78 m and 2.90 m respectively. The [four wind vectors](coverage/coflow.html#round-9-0/under/0/1)
and the [nozzle grid](coverage/pairs.html#round-9-0/under/0?grid=span_y_m&flow=50)
compare these spans directly.

**Compare all 21 nozzles** crosses each design with 12 altitudes,
five fixed pressures, three relative pressures or six density targets
in vacuum. Compare still air and wind, or show the change in the
selected units. Each value opens its original pair. The [grid](full_plumes.md#compare-a-range-of-nozzles-and-atmospheres)
preserves the chosen exit diameter and flags a change of regime.
The [ranges by altitude](coverage/pairs.html#round-9-0/alt-20/0.1?grid=end_m&method=combined&flow=50&group=air)
give the number used, the median and both extremes. Choose **By nozzle**
to reverse the grouping or **Exclude flagged** to omit cautions.

[Combine available cells](coverage/pairs.html#round-9-0/alt-20/0.1?grid=complete_cells&method=combined&flow=50)
uses standard trains first. A triangle in the lower left marks an
experimental field used for a missing train. Crosswind differences
always use a common pressure model. The downloadable grid names
each method and keeps the original digests. These alternatives
count once per setting. Keep them outside the standard success count.

[Compare gas by region](coverage/pairs.html#round-9-0/under/0.1?sections=exhaust-bands&property=volume_mean_temperature_K)
shows two longitudinal sections with the same length and color scales.
Choose a gas property, then compare the disjoint bands, the core and
mixing layer, or the pressure cells alone. Save both drawings as SVG
or all selected regional properties as CSV. The sections and 3D solids
use the same tilted disks. See [reading a section](full_plumes.md#compare-the-gas-in-straight-and-curved-sections).

**Inspect in 3D** opens the same selection. Compare the two flows
on a common color scale. A threshold exports only its disjoint bands.
The core and layer view includes the whole plume. **Pressure cells only**
shows the unmixed core through the last weak cycle. The [GLB and offline
inspector](full_plumes.md#inspect-and-save-the-current-comparison-in-3d)
carry the sizing assumptions and the gas values for each solid.

For the wider [size guide](coverage/sizes.html), choose **Compare
nozzle designs in still air and wind** to hold air, throat area, gas
and reservoir conditions fixed. Select a concentration, a setting and
a measurement. Each row compares still air with a 50 m/s crosswind.
The table has 3,321 pairs, including open and withheld results.
Choose **See all shapes together** to draw the sections overlaid
at the same scale. Vary nozzle, altitude or pressure and save
an SVG sheet with path, width, temperature, pressure, Mach and the
cell count range. Open windows and folded turns have no full outline.
For an open launch, compare six fractions of the exit density.
The drawings and regional JSON keep the last supported station
separate from the requested crossing. The expanding gas is
straight in this calculation, including for a wind input.
For the 685 withheld turns and 376 unresolved sonic starts, the
structured export keeps three assumptions per case in
`conditional_models`. These 3,183 fields appear alongside the
separate calculations for a direct sonic inlet and a mixed-flow
pressure solution. Each alternative retains the original setting ID.
The preferred pressure results and the number of settings stay fixed.
Choose **Compare nozzles across atmospheres** to change pressure
across columns.
Select geopotential altitude, ambient pressure or reservoir pressure.
Choose a wind, an exhaust fraction and the quantity to compare.
Select any entry to see the gas, inspect the shape, download a
colored GLB or save the input for another run. A zero cell count
means no train is required by this model. An unresolved count stays
blank in the [regional table](coverage/plume_estimates_v1.csv).
[Export the disks and gas inventories](full_plumes.md#use-the-geometry-in-another-viewer)
for one setting or the whole guide. Use the archive’s `regions.csv`
for the preferred dimensions, gas, pressure cells and occupied spans
along all three axes. Keep `conditional_regions.csv` separate.

The 9,732 distinct inputs combine the main sweep, extra winds, choked
controls and independent gas variations. For each complete flow,
inspect the full envelope and the portions with at least 50%, 10%,
5% and 1% exhaust by mass. A 1% pressure threshold for cell decay
serves a different purpose from the 1% mass threshold for mixing.
Both distances appear beside the selected case.

To compare other winds, use the filters. **What changes with wind?** pairs
identical sources. Choose **Show the shape here** then **Keep as
reference** for a common scale across different sources. Change nozzle,
wind, altitude or gas, then inspect the dimensions and properties at
the same local exhaust cutoff. **Save pair CSV** retains both records.
Filter out very cold gas and long extrapolations
in uniform air for a narrower comparison. Expand the exit Mach and
speed line for static pressure, temperature, density, speed and mass
flow, even where a sharp turn defeats the geometry. Check when
the nozzle chokes, the internal shock reaches the exit and the
ambient Knudsen number exceeds the limit for mixing.

Use the [full plume explorer](coverage/full.html) to select a nozzle,
pressure, altitude or reservoir setting and wind speed. Expand the
nozzle comparison to map one quantity across all sampled combinations.
Use [Compare still air and wind](coverage/full.html#T2-A2-G2-under-wind?pair=10)
to put the same design on a common scale. Pick the outer envelope, the
unmixed core or a minimum local exhaust fraction. **Gas by region**
shows size, mass and the range of each property down to individual
pressure cycles. Check the x, y and z bounds of the occupied gas.
Compare [eight mixing grids](coverage/size_checks_v1.csv) at each
concentration, then [inspect the regions in 3D](full_plumes.md#inspect-individual-cells-in-3d)
with `--split-regions`. Set a custom exit diameter to compare the same design
at another size or [change the area ratio, family and exit tangent](full_plumes.md#change-the-nozzle-design).
Use **Save input JSON** and the [operating point options](full_plumes.md#run-a-new-operating-point)
to recompute the plume at other altitudes, pressures, temperatures and
transverse wind vectors.
Use **Save map CSV** to save the current comparison. The
[scaling limits](full_plumes.md#use-a-different-exit-diameter) explain
when a new solver run is required. Only original solver runs count
toward the coverage totals below.
Read path length, axial reach, drift, widest section and outer bounds.
Check the diameters transporting 90% and 99% of the exhaust mass flow.
Compare the 1% section average with the last ring to reach 1%.
Use **Widths and volumes by local exhaust concentration** for the regions
at or above 1%, 5%, 10% and 50% exhaust by mass. The concentration
selector controls the highlighted outline and both mesh downloads.
For a washed plume, expand **Wind sensitivity** to see how two
assumptions about air entering the plume change its dimensions.
Follow pressure, temperature, density, Mach, speed and exhaust mass fraction
from the exit through each resolved cell. Check [gas components and energy](full_plumes.md#what-gas-does-a-point-or-a-region-contain)
in the point inspector and regional inventory. The source fraction
distinguishes the nozzle stream even when both streams have the same
gas label. Compare distances to pressure
decay, thermal recovery, speed recovery and dilution. Choose a threshold
that fits the observation. There is no unique sharp edge to a real plume.

**WP2-F is the first product milestone.** Retain a single region owner at
each interior point, carry conservative fluxes through the core and mixed
layer, and report which part of a case is resolved. A numerical stop,
a bulk size estimate and a finite launch window have different meanings.
The [sizing guide](full_plumes.md) explains each and shows how to generate
the colored meshes, section tables and native region states.

**WP3-G · Separate temperature from the gas model.** The original
three pairs change both at once. The [controlled sweep](coverage/gas.html)
combines three reservoir temperatures (500, 800 and 1,500 K) with three
ratios of specific heats (1.2, 1.4 and 1.67) at each nozzle and atmosphere.
It holds molar mass, throat area (0.01 m²), reservoir pressure (2.0265 MPa),
air and nozzle dimensions fixed within each comparison. Each combination
has a discharge model, pressure checks where applicable and a spatial
ownership check. Of the 7,749 settings, 927 repeat existing controls.
Keep the controls out of additional totals and require agreement on
dimensions, pressure cells and regional gas before combining the runs.

**WP3-G · What sets the full plume length?** The [supply comparison](coverage/supply.html)
and [mixed inlet trials](coverage/mixed_temperatures_v1.csv)
hold the nozzle, ambient conditions, γ and reservoir pressure fixed. They cover 397 nozzle, atmosphere
and gas combinations at each of the three reservoir temperatures.
All 11,910 trial inputs are distinct. Of 397 combinations, 354 pass
at all three temperatures and 43 remain incomplete at all three.
Every accepted combination has the same number of pressure cycles
at the three temperatures on the 32-ring grid.

A stricter comparison also excludes low gas temperatures, overexpanded
exits and long paths through uniform air under **either** wind or
**any** of the three supplies. This leaves 79 combinations, split
55, 21 and 3 in order of increasing γ. Here are their medians.
Each column is summarized separately.
The 10% region is defined by local exhaust mass fraction. The last
column ends only when the dilution, temperature and relative speed
limits all hold.

| Air | Supply, K | Pressure end, m | 10% path, m | 10% width, m | Mean T in 10%, K | Mean Mach in 10% | Full path, m |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Still | 500 | 5.90 | 24.45 | 1.88 | 333 | 0.366 | 241.76 |
| Still | 800 | 5.44 | 19.64 | 1.61 | 394 | 0.434 | 191.45 |
| Still | 1,500 | 4.88 | 14.75 | 1.33 | 542 | 0.528 | 262.98 |
| Across 50 m/s | 500 | 5.01 | 10.92 | 1.83 | 334 | 0.423 | 113.80 |
| Across 50 m/s | 800 | 4.60 | 9.29 | 1.58 | 399 | 0.491 | 82.52 |
| Across 50 m/s | 1,500 | 4.08 | 7.46 | 1.32 | 554 | 0.584 | 128.01 |

From 500 to 1,500 K, the 10% path gets shorter and narrower
in every one of the 79 comparisons in both winds. The full path
gets longer in 55 of 79 under each wind. Keep the dilute boundary
separate when sizing the region that contains appreciable exhaust.

In all 79 cases under both winds, dilution to 1% sets the final
distance at 500 K and 800 K. At 1,500 K, temperature recovery
to within 10 K of ambient takes longer than dilution in 76 cases.
The 20 m/s speed limit is measured relative to the incoming air.
Each limit must hold across every ring for the rest of the field.
All lengths here are conditional on the model of mixing and
pressure decay.

**WP2-F · Diameter comparison.** Enter an exit diameter in the
[quick comparison](coverage/pairs.html#round-9-0/under/0.1?diameter=0.25)
or the size guide. Both preserve area ratio and wall slopes. Check the new
ambient and core mean free paths relative to the nozzle and core widths.
Withhold the estimate across the continuum limit or on a failed bend.
The guide saves the scaled input so the solver can recompute the flow.
At 0.25 m the wind case gives 115.93 m of path and 21.86 m maximum
width. Its 10% region ends at 13.36 m. At that diameter a check against fresh solves at nine
operating points covers 3,498 dimensions, masses, energies and gas
properties. It includes 60 pressure cells and six vacuum windows.
The largest relative difference in those exports is below 5 × 10⁻⁸.
The size guide and quick comparison both save a resized solver input.
In the quick comparison, open **Run this setting and save the full gas
field**. The CSV keeps the reference ID and digest so the original
calculation can be traced even after scaling.

### What is left?

**WP3-W · Determine the rest of a directly opposed plume.**
The [moving study](full_plumes.md#reproduce-the-moving-nozzle-study)
reports 2,936 mixing endpoints and 369 forward cuts in each pressure
treatment. For 16 more inputs the standard calculation yields no
field. Keep the [weak outlet assumptions](full_plumes.md#what-happens-if-the-air-overtakes-the-exhaust)
separate. Validate entrainment near equal velocities and the influence
of the vehicle before using those lengths. In a directly opposed wind,
resolve the pressure change near stagnation, the outward turn and the
returning gas. Require a single state at each location, balances for
both flow directions together and independent velocity, width and
dilution comparisons before assigning a final length. Continue to
report the 72 thin-air or vacuum windows without an atmospheric
mixing endpoint.

The [two-way water calculation](coverage/return_flow.html#cutaway) puts
opposing velocities on one pressure grid and audits volume, axial
momentum, dye and mechanical power. It offers one cell state at each
point in the fluid. Giving it a measured stopping point still leaves
42.7% mean absolute relative error across the six labelled widths
on the fine grid. See the [comparison and its limits](validation/supplements/opposed_return_v1/README.md).
Keep these water tests outside the hot-gas totals.

The [gas return study](coverage/gas_return.html#cutaway) starts at the
exit for the 13 pressure-matched subsonic discharges under a 50 m/s
opposing stream. Four distinct inlet conditions cover the 13 settings.
The [size table](validation/supplements/opposed_gas_v1/vehicle.csv)
reports forward reach, distance back past the exit and width at 10%
exhaust. Of 1,356 selections across the study, 741 close inside the
grid, 446 touch a boundary and 169 are empty. Keep the 369 forward
cuts in each pressure treatment unchanged. The [gas comparison](validation/supplements/opposed_gas_v1/README.md)
needs independent measurements of return velocity, dilution, temperature
and pressure on both sides of the turn. Supersonic opposition and the
vehicle wake remain unresolved.

**Pressure coverage in four winds.** The [reference map](coverage/coflow.html#round-9-0/under/2/3?model=combined&range=shock_end_m&air=all&cut=2&change=absolute&omit=0)
has 49 standard pressure trains. The [alternative pressure trials](validation/supplements/inlet_winds_v1/README.md#how-many-settings-have-pressure-cells)
add 183 settings across all four winds. Of 441 settings, 232 now
have a train in at least one model, 115 have a bulk adjustment only,
22 have a matched or subsonic discharge and 72 have only an opening
expansion. Within the 53 settings that pass all three caution filters,
12 have a standard train and 20 more have an experimental one.
Keep these counts separate from the number of cell regions or winds.

**WP3-T · Account for each reference setting.** Of 441 combinations
at γ = 1.4 and 800 K, 332 supersonic exits need a pressure adjustment
or a change of flow direction. Another 15 have an underexpanded sonic
exit. Nine are matched with an axial exit, 13 are subsonic at discharge
and 72 have only an open expansion. The latter cannot establish the
outer boundary of the plume. The [pressure tests](coverage/index.html#outer)
include all 207 supersonic and 14 choked exits outside the initial
pressure interval. The [14 choked exits](validation/supplements/sonic_extremes_v1/README.md)
all fail the initial checks. The 28 trials end at a sonic limit (13),
nonphysical volume (10), outlet failure (3) or iteration limit (2).
The other 112 trials remain unattempted. These cases have no supported
count. Only a flow model that excludes external shocks can give zero.

**Outer pressure range.** Across all 207 supersonic sources,
59 reach the decay criterion on all ten trials. Another 78 fail
one or both mandatory checks, 49 stop early on a later trial and
21 reach all ten with at least one failure. That gives 1,326
pressure calculations and 744 unattempted trials. Keep the bulk
estimates in place for unresolved cases.

A gradual inlet startup recovers 14 more sources. Continuing to
300,000 steps recovers another 24. The [last nine marches](validation/supplements/mixed_march_tail_v1/README.md)
need more than 300,000 steps. That gives **106 candidate trains**
across the 207 supersonic sources. Of the 106, 104 have a low
temperature warning and 88 of those also assume uniform air over
a long path. The other two require attached overexpanded flow in
a 25∶1 parallel or bell nozzle at 10 km.

Of these 106 candidates, 32 already have an exit temperature below
100 K. In 53 cases at least one pressure trial drops below 10 K.
The two groups can overlap. For example, the 64∶1 wide bell at 80 km
starts at 90.45 K and reaches 2.02 K on one trial. The 32-ring model
gives 20 cycles ending at 1,296 m in still air and 1,137 m in 50 m/s
crosswind. Increasing the startup from 40 to 100 steps per ring
on the two control grids preserves the count on each grid. The constant heat capacity calculation
cannot support a physical length prediction at these temperatures.

In the [64∶1 wide bell at 60 km](coverage/local.html#wide-64-3.85147/alt-60/exhaust/cross/outer),
the 32-ring entrance gives 19 cells to 274.81 m in still air and 246.85 m
in a 50 m/s crosswind. The two finest trials give 20 cells. Local exhaust
fraction stays at or above 10% somewhere in a section through 832.87 m
and 419.16 m respectively. Widths reach 69.40 m and 68.54 m. The modeled
minimum of 7.63 K and the long path through a uniform atmosphere make
these **illustrative calculations only**. A small balance error does
not establish the gas properties at those extremes.

**WP3-T · Separate startup failures from loss of pressure waves.**
In the [pressure ramp study](validation/supplements/mixed_ramp_v1/protocol.json),
use gradual relaxation only to initialize the inlet. Require the same
flux, stationarity and outlet checks at the actual ambient pressure.
After ten successful trials, repeat the 12 and 32 ring calculations
with a longer ramp. Require the same count on each repeated grid and
no more than 0.1% change in decay distance for either wind. At 5 km
the 25∶1 round nozzle passes four trials after startup changes, then
loses forward contact on the finer axial mesh. Retain its bulk estimate.

The [gradual starts](validation/supplements/mixed_ramp_v1/settings.csv)
cover 106 settings. Of 1,060 planned pressure trials, 613 ran and
486 reached the decay criterion. Fourteen settings passed every trial
and both [slower repeats](validation/supplements/mixed_ramp_v1/repeatability.csv).
For 39 settings testing stopped at one of the two initial controls.
Another 49 stopped on a later trial. Four reached all ten trials
with at least one failure.

For the [two-sided startup](validation/supplements/mixed_contact_v1/settings.csv),
122 of 192 attempted trials reached decay across 44 settings. None
passed the full set. A single grid can produce a train even when the
other grids cannot establish its length.

The [64∶1 parallel nozzle at 10 kPa](coverage/pairs.html#round-64-0/pa-10000/0.1?pressure=mixed)
passes all ten ramp trials and repeats its 12 and 32 ring counts under
the slower startup. There are 13–19 cycles across the trials. At 32
rings the 18th ends at 12.93 m in still air and 11.26 m in a 50 m/s
crosswind. The gas containing at least 10% exhaust lasts through
47.35 m and 21.94 m along the two paths. Maximum widths are 3.74 m
and 3.67 m. Treat this result as illustrative. The assumed full nozzle
has a 90 K exit and only 0.983 kPa of static pressure.

At 10 km a gradual startup also recovers the 25∶1 parallel nozzle.
Ten trials reach 14–19 cycles. Both repeated starts give the same
counts as before on their own grid. The 32-ring field has 18 cycles,
with 7.55 m of pressure waves in still air and 6.23 m in a 50 m/s
crosswind. The corresponding 10% regions reach 25.90 m and 11.31 m.
Static pressure at the exit is just 3.83 kPa against 26.44 kPa in
the surrounding air. Keep the overexpansion warning. The calculation
assumes discharge over the full exit.

At the same altitude and 0.564 m exit diameter, substitute a bell
with a 5.17° lip angle. The pressure in the first cycle now peaks at
156 kPa instead of 179 kPa. The first cycle ends at 0.63 m instead of
1.08 m in still air. At 32 rings the bell gives 19 cycles to 7.67 m
in still air and 6.31 m in crosswind. The 10% regions are almost
unchanged at 25.94 m and 11.31 m, up to 2.11 m and 2.07 m wide.
Both nozzle calculations assume attached overexpanded flow. The
difference of one cycle on this grid is smaller than the variation
across grids.

**WP2-F · Check for possible separation before using a size.**
The [nozzle comparison](coverage/attachment.html) retains all 9,732
cases and their original gas regions. For 163 still-air conditions both
design ratios lie in the selected range of the exit test in
[NASA TP-1207](https://ntrs.nasa.gov/citations/19780022611).
Of these, 91 are above the pressure limit and 72 show possible
separation. The latter have either bulk pressure adjustment (52) or
an ideal internal shock (20). A different wall correlation gives
28 possible separation sections in contoured nozzles. Eight overlap
the 72 and the other 20 lie beyond the exit test range.

For the [25∶1 bell at 5 km](coverage/attachment.html#alt-bell25-05km-still?min=10)
the candidate lies 42% of the way from throat to exit. At 10 km both
checks fall outside their ranges. The [paired dimensions](full_plumes.md#when-does-the-full-exit-area-become-questionable)
assume the full nozzle discharges. Require an independent exit
profile before qualifying these estimates. Do not transfer the
still-air classifications to a plume in wind.

**WP3-T · Locate the sonic stop before extending the inlet.** The
[last accepted stations](validation/supplements/mixed_extremes_v1/guard_stations.csv)
identify where the strictly supersonic march ran out of valid
states. In the [longer inlet study](validation/supplements/mixed_guard_v1/README.md)
use two transfer stations beyond that point. Check all six radial
grids at both positions, then check the buffer, the axial spacing
and the marching step. Stop after the mandatory coarse pair if
either fails. Report the positions and trial counts independently
of the original pressure screen.

At 5 km the Mach 2 round jet reaches the sonic limit at 4.64 exit
diameters on 32 rings. Moving the transfer to 6 and 7 diameters
gives 11 successful trials through 32 rings. With 48 rings the
6-diameter case completes one cycle and then reaches the sonic limit
at 10.06 diameters. That station lies on the undiluted reference
path. Keep the bulk estimate and withhold a cell count. For the
Mach 1.36 exit at the same altitude, both longer inlets lose a valid
volume on 12 rings.

Across [all seven candidates](validation/supplements/mixed_guard_v1/comparison.json)
35 of 42 trials reached the decay threshold. Two of those raised
a stagnation pressure warning. None of the seven passed the full
sequence. The [startup comparison](validation/supplements/mixed_guard_start_v1/protocol.json)
tests slower changes in the inlet for the five candidates that
encountered a contact reversal or a volume failure.

With a gradual startup, 20 of 24 attempts reach pressure decay.
The Mach 1.36 case at 5 km shows a local stagnation pressure gain
of 1.65% on both mandatory trials. The other four entries reach the
iteration limit at 16 or 24 rings. The [five decisions](validation/supplements/mixed_guard_start_v1/settings.csv)
therefore retain their bulk estimates with no pressure count.

Both 12-ring positions reach pressure decay for the Mach 1.36 nozzle
at 101,325 Pa. At 16 rings, the inlet iteration encounters a reversed
contact. The [repeat startup study](validation/supplements/mixed_guard_start_v1/README.md)
uses a pressure ramp and accepts only forward flow in the converged
field. Each earlier success must repeat at its original position
and resolution. At 5 km the Mach 1.63 nozzle triggers the local
stagnation pressure warning on 12 rings. That excludes both of
its long inlet runs from the startup study.

With the gradual startup, both long inlets at Mach 1.36 and 5 km
reach 19 cycles on 12 rings. The largest local stagnation pressure
gain is 1.65% in each case. Both exceed the 1% screen. Leave the
count out of the spatial product.

**WP3-T · Check the sign of the intermediate flow.** In the
[two-sided iteration](validation/supplements/mixed_contact_v1/protocol.json)
preserve the front and back states of a reversing contact during the
numerical iteration. Repeat both stationarity measurements using the
forward solver. Require forward flow in every volume and at every face,
including the entire supersonic transfer buffer. Test each stopped ramp
that encounters a reversing contact and keep every earlier attempt.
Only a repeatable field may supply sizes or pressure cells.

At 5 km, the 25∶1 parallel nozzle reaches decay on seven trials
with the two-sided iteration. The 32-ring check still fails because
a contact has no forward solution. The 5–11 completed cycles across
the first seven calculations do not establish an endpoint.

**WP3-T · Continue a train stopped by the step limit.** The
[extended march](validation/supplements/mixed_march_v1/protocol.json)
raises the accepted-step limit from 75,000 to 300,000 only for
unresolved launches that reached it. Repeat the same trial sequence.
Require the original number of completed cycles at step 75,000,
unchanged results for shorter runs, and two consecutive weak cycles
for decay. A step or cell limit leaves an unresolved train.
For a new input, [extend the numerical limits](full_plumes.md#adjust-the-operating-point)
with `--pressure-budget` and compare the earlier cycles.

Extending the step limit changed the outcome for 24 of the 36
launches. Nine stopped at 300,000 steps on the 64-ring calculation
alone. At that point these nine had completed 14 to 16 cycles on
that grid. The [second continuation](validation/supplements/mixed_march_tail_v1/README.md)
reproduces both checkpoints on all nine and reaches decay at 20 or
21 cycles in 365,911 to 429,149 steps. The resulting 18 still-air and
crosswind fields pass all 360 cell balances. They all contain gas
below 6 K. Keep their sizes in the experimental comparison.

Of 221 high-mismatch launches, 106 now give a conditional field.
Another 104 stop during screening. Of the 11 with incomplete
pressure evidence, ten reach an [axial sonic limit](validation/supplements/mixed_extremes_v1/guard_stations.csv)
before completing the first cycle on 64 rings. Their temperature
minima at that stop are 12.77–44.05 K, below the scope of the
longer inlet study. The 25∶1 slender cone at 10 km loses a valid
volume and the [restarted inlet](validation/supplements/mixed_restart_v1/README.md)
fails to reach stationarity. Additional downstream steps cannot
resolve these eleven stops. Keep the original pressure gaps.

The Mach 2.22 case at 100 Pa reaches 18 cycles on the smaller
marching step, up from 11 at step 75,000. The Mach 2 case at
40 km reaches 20 cycles on the 32-ring grid, up from 17. Finer
inlets still fail at 32 and 48 rings respectively. Neither result
is sufficient for a size estimate. The [inlet restart](validation/supplements/mixed_restart_v1/README.md)
retains both numerical budgets and requires agreement with every
earlier successful result on the same grid. Continue to withhold
any setting with an unresolved sonic or outlet limit.

The 64∶1 wide bell at 1 Pa completes 10 cycles in 75,000 steps
at 64 rings. With the same inlet it reaches 20 cycles and pressure
decay in 139,475 steps. All ten numerical trials reach decay, with
18–20 cycles. Both slower startup checks reproduce their counts.
At 32 rings the modeled pressure path is 1,325 m in still air
and 1,205 m in 50 m/s crosswind. The minimum gas temperature of
2.33 K illustrates why this is a numerical test only. The gas law
and uniform atmosphere do not establish a physical size here.

**WP3-T · Which pressure cells can be drawn?** Among 1,994
candidates, 1,602 reach decay through 384 rings, 1,384 through
512 and **956 through 1,024**. The latest check rules out 213
straight and 215 wind cases before the end of their first cycle.
Each resolution covers 330 distinct dimensionless launches.
Use a bulk pressure adjustment for the 1,038 unresolved settings.
Keep their failed trials and omit the count and decay distance.
Compare the rebuilt gas fields at each concentration with the
original seven-trial solution.

The final two grids give identical counts for 820 of the 956
retained trains. The largest change in count is one cycle. The
largest relative change in distance to decay is 9.807%.
The 9∶1 example completes 16 cycles on each of the three finer grids.
The overexpanded 4∶1 example `T1-A1-G1-over-still` reaches 16 cycles
at 384 rings and encounters the axial sonic limit at 512 and 1,024.
`T2-A1-G1-P1-still` fails only on the last trial.
Use `--extended-pressure-checks` to repeat all ten checks. The
64-ring field supplies the individual pressure regions. Keep its
whole history together and show the variation in count and distance
across the ten trials. An agreed count alone cannot validate spacing,
damping or the amplitude of each pressure peak.

**WP3-T · Measure the effect of the stopping rule.** All 956 retained
launches reach two complete cycles within 0.1% of ambient on the
extended 64-ring calculation. Compared with the standard 1% rule,
the median count rises from 17 to 24, and the median increase in
distance is 19.4%. Keep this numerical sensitivity separate from
measured attenuation. In the [guide](coverage/sizes.html#T2-A2-G2-under-wind?min=10), open
**How far do the pressure cells continue?** Compare the first run
of complete cycles meeting each of [seven pressure limits](coverage/decay_limits_v1.csv).
Retain the 64-ring history to three cycles within 0.1% of ambient
and verify the original cell boundaries and peak departures against
the regional exports. Check the [fully coupled pair](coverage/decay_coupled_v1.csv)
at each rule on all ten pressure trials. In this pair in a 50 m/s wind,
tightening the rule from 5% to 0.1% over two cycles moves the
50% exhaust boundary from 6.77 to 10.49 m. Its volume-mean
temperature drops from 331.2 to 329.5 K. The 10% boundary stays
at 18.09 m. The whole plume extends to 156.98 m at every rule.
The [full comparison](full_plumes.md#what-sets-the-last-pressure-cell)
distinguishes pressure decay from the dilution, speed and temperature
limits for the outer plume.
Measure the physical pressure and velocity decay before choosing a
different default.

**WP3-T · Test how pressure treatment affects size.** Freeze the
discharge, wind, gas, entrainment, 128 aligned mixing rings and 1,281
tail stations. At every seven-trial train, substitute the bulk
adjustment used for unresolved shocks. Separately, at every point
where the pressure trials disagree, compare the existing bulk field
with a 64-ring train only if this primary trial reaches decay. Keep
all failed comparisons and withhold the train from the guide there.
Compare length, maximum width, volume, gas inventory, mean temperature
and peak pressure and Mach at each of the five exhaust levels.
Report signed changes as bulk minus train, relative to the train.
Keep the two groups separate. This tests sensitivity within one
model and cannot establish an error bound for unmeasured flows.

**Historical 3D pilot through 512 rings.** A nine-nozzle slice covered 1,296 settings in still air
and a 50 m/s transverse wind. There are 989 mixing endpoints, 306 finite
expansion windows and one rejected turn. The initial 354 trains and
564 bulk estimates become 264 trains and 654 bulk estimates after
refinement. One partition divides the core and surrounding layer.
The resolved cores originally had 6,030 cells and retain 4,434. The
other partition has 4,945 disjoint concentration bands.
On 770 cases the 1% contour touches the terminal cap. Splitting the
outer band into closed halves preserves its tip and avoids joining
two surface patches at one vertex. Both partitions reconstruct the
whole drawing to within 2 × 10⁻¹⁴ relative volume. This is a check
on assembly. The simplified solids differ slightly from the original
circular volumes.

**WP3-T · Retain the current core contraction.** Of the
[20 measured pressure traces](coverage/shrinkage.html), eight reach
modeled decay on all trials and seven also pass the column filter.
Slower contraction improves two of those seven traces. It raises
all-column pressure error on the five added qualifying surveys.
[Early spacing](validation/supplements/core_shrinkage_v1/README.md)
improves from 5.43% to 2.42% mean absolute relative error on four
qualifying sonic settings. For the 9∶1 example at 64 rings, halving
the contraction exponent shifts pressure decay from 9.31 to 13.46 m
in still air and from 8.46 to 12.33 m in wind. The two primary
solutions still contain 14 cycles and retain the same mixing endpoints.
Pressure decay and final plume size need separate validation.

**Geometry checks for the gas comparison.** All concentration
surfaces, the core and each pressure cell use the same normal sections.
In the wider sweep, one band below 1% exhaust closes during compression
at x = 0.71548 m and reopens at 0.79712 m. Both pieces have closed
surfaces and retain distinct intervals in the GLB. Check every
partition and cutaway against the occupied volume before publishing.
In the 25∶1 round nozzle at a 3∶1 reservoir pressure ratio and
24 m/s wind, the full 1,291-section field passes the sweep check.
The first 147-section preview failed after shortening a bend. Restoring
intermediate stations gives a certified 279-section preview with
maximum rim error 0.0551% of the corresponding width. The exporter
repeats the separation check after coordinate quantization and
withholds a preview that cannot pass it.

The [mesh checks](coverage/mesh_checks_v1.json) cover the original
surveys, 1,038 replacements and all 3,183 assumed-start or bend
models. Of 324,404 closed surfaces checked, 202,552 belong to the
preferred guide and 63,898 to those alternatives. For each available partition and cutaway,
the relative difference from the assembled outer volume is at most
10⁻¹¹. Comparing the displayed triangles with the native circular
regions gives a maximum volume discrepancy below 0.477%. These tests
check geometry and assembly. Physical errors can be much larger.

**Thin air and vacuum.** At 648 straight launches, 3,522 of the
3,888 requested density levels are reached. Ambient pressure stops
366 requests first. In those cases keep the retained gas inventory
and leave the distance to the requested density blank. Flag 2,133
windows with ideal-gas temperatures below 100 K. These calculations
provide neither a wind response nor a terminal mixing distance.

**Other designs and operating points.** The original 1,983 settings
outside the controlled study have 1,192 mixing endpoints (158 trains
after fine checks, down from 212),
114 open windows and 677 rejected turns. Replay the exact guide inputs,
compare every dimension and gas quantity and link the 3D inspector
directly to the accepted rows. Include the weak wind sweeps and
retain the rejections.

**Sharp turns · How much does the assumed radius matter?** The
[bend alternatives](coverage/turn_shapes.html) cover 685 withheld
turns. Increasing the minimum bend radius from 1.05 to twice the
widest plume radius so far changes median path length by +0.058%
for the full envelope. In the 10% region, median path length changes
by +2.22% and median axial reach by +20.11%. These are medians of
paired changes. The maximum diameter stays fixed under this model.
The rim reaches behind the exit in 685, 80 and zero settings at
1.05, 1.25 and 2 radii, respectively. Hardware is absent. All 2,055
conditional cases passed four station and mixing checks each.
The geometry audit covered 36,990 solid and cutaway meshes.
Retain the original rejections and seek independent bend measurements.

**Choked openings · 376 settings.** The
[conditional geometry study](coverage/sonic_shapes.html) compares
three small starting expansions at each source with ten pressure
trials per start. The 11,280 trial results use 5,010 pressure
calculations shared across winds. The first seven recover all
390 earlier launch controls. Including the three finer grids,
24 settings (10 straight and 14 washed) reach decay on all 30
combinations. At [2.8∶1](coverage/sonic_shapes.html#npr-sonic-2.8-wind)
four settings lose the largest assumed expansion only at 1,024 rings.
At 24 settings the grids disagree for all three starts and at 324
every calculation hits the sonic limit. At the [3∶1 pressure ratio](coverage/sonic_shapes.html#npr-sonic-3-wind)
all four wind inputs lose their two previously successful starts.
The [conditional audit](coverage/sonic_balance_v1.csv) covers
1,610 handoffs in 1,690 cells across 80 trains. The largest flux
error reconstructed from the CSV is 8.71 × 10⁻⁸ relative.
Preserve all 376 original bulk estimates. Validate the transonic
launch before adopting an assumed expansion.

**WP3-T · Apply the discharge at the sonic face.** Of 30
choked sources with exit pressure above ambient and at most four
times ambient, 15 reach decay on all ten pressure trials with the
original 30,000 iteration budget. The [30 straight and 62 wind cases](coverage/index.html#inlet)
retain 15 straight and 29 curved fields with 19 or 20 cells.
Preserve all 92 bulk controls.
Use the [direct comparison](coverage/sonic_face.html) to inspect the
pressure cycles and gas in the same frame as the plume dimensions.
The [additional 38 mm examples](validation/supplements/sonic_face_v1/README.md)
have ten independent operating settings. The measured early spacing
is available at nine of them. Seven meet every pressure test.
The early cells are 5.26% too short with air uptake and 2.86% too
long before contraction on average. At pressure ratios 2.06 and
2.14 the finest trial reaches its original iteration limit.

The [longer iteration run](validation/supplements/sonic_face_v1/continuation_scores.json)
recovers both low-ratio measurements and eight of the guide sources.
At the same tolerances 23 of 30 guide sources now support 23 straight
and 41 wind estimates. All 10 cold-jet sources have a pressure solution.
On the nine measured settings the mean absolute spacing error is 4.17%
with the original contraction. At the [seven remaining guide ratios](validation/supplements/sonic_entrance_v1/README.md),
67 of 70 pressure trials reach decay with longer entrances. Ratios
3.8, 4, 4.2 and 4.4 qualify on all ten. This gives 27 of 30 controls
with at least one pressure solution. At 4.6 the finest trial reaches
a sonic limit at 3.73 exit diameters. At 4.8 and 5 the finest trial
fails at a contact during iteration. The [contact test](validation/supplements/sonic_contact_v1/README.md)
passes 20 of 26 trials. All four 64-ring runs exhaust the iteration
budget. At 48 rings the 4.8 case still loses contact and the 5 case
also runs out of iterations.

The [later transfer](validation/supplements/sonic_transfer_v1/README.md)
at 4.5 diameters gives 31 decays in 39 trials. Both 64-ring
startups at each of the three ratios hit the iteration limit. The
48-ring failures at 4.8 and 5 persist. Across 25 grids that reach
decay with both transfer positions, moving the transfer changes
the count by zero or one and the end distance by up to 3.38%.
The matrix retains 27 of 30 qualifying pressure sources. Keep
4.6, 4.8 and 5 open in all four winds.

**WP2-F · Local gas volumes in 3D.** The standard set covers 441
settings and 1,548 fields including 72 open expansions. The
[closed solids](full_plumes.md#rotate-and-save-local-gas-volumes)
cover 11,383 nonempty selections. Another 2,444 contain no gas
meeting the chosen condition. Checking the directed edges and
volume of 18,111 meshes gives a maximum volume discrepancy of
0.307% against the gas calculation. A pressure threshold can split
one continuous plume into separate pieces. Keep empty selections,
separate pieces and unfinished expansions distinct.

The full local guide adds 928 conditional fields on the same map.
The archive contains 18,588 occupied and 3,591 empty selections,
with 60,274 connected volumes. Its 2,476 fields include eight
from two longer cone studies. The coverage totals below exclude
those eight fields and their 382 volumes. The [surface check](full_plumes.md#rotate-and-save-local-gas-volumes)
found paired edges throughout. The largest difference between a
solid and its numerical volume is 0.311% after rounding.

**WP2-F · Measure the portion of the gas that matters.** In the
[local gas matrix](coverage/index.html#local), count occupied and
empty selections separately. Trace every condition to a solver input
and its existing roadmap group. Compare each entire field and each
10% exhaust volume against the established measurements before
using its local cuts. The [pressure example](coverage/local.html#round-9-0/under/pressure/still/standard)
has 14 cells. The gas more than 1% away from ambient pressure occupies
13 path intervals containing [23 connected volumes](coverage/pockets_v1.csv).
Count separate gas pockets even when their axial extents overlap.
Check each GLB solid for paired edges and compare the sum of pocket
volumes, gas masses and exhaust masses to the original selection.
The supersonic gas extends to 10.17 m. With a 50 m/s crosswind it
reaches 8.46 m. Preserve the holes, the intervals and the distinct
volumes of the mixing layer and core. Use [the selection criteria](full_plumes.md#which-gas-meets-a-local-condition)
to repeat a case at another limit. Test the tails against observations
before using a cutoff as a physical endpoint.

**WP2-F · Inspect the actual selected volume.** The [offline gas guide](full_plumes.md#rotate-and-save-local-gas-volumes)
carries each pocket boundary and six state variables. Build a portable
page for selected settings or an archive for the matrix. Preserve hollow
cores, separate pockets and empty selections. The five-setting test spans
17 fields, including open expansion and a pressure-matched control.
Among 148 selections, 39 are empty. The 264 closed solids in the other
109 selections agree with the annular volumes within 0.31%. Check all
settings before claiming the same accuracy across the guide.

**WP2-F · Which recovery limit sets the length?** For each mixing
endpoint, compare local exhaust fractions of 2%, 1% and 0.5%,
temperature differences of 20, 10 and 5 K and speeds relative to the
air of 40, 20 and 10 m/s. Keep the discharge, pressure treatment and
mixing law fixed. Evaluate all 27 combinations using the latest
of the three sustained recovery events after core transfer. Check
the original endpoint, use one owner per gas volume, preserve any
withheld shapes and compare with independent full runs. Recheck the
atmospheric scale warning for the new envelope. Retain the original
concentration surfaces and pressure trials in the guide.

**WP2-F · Thermal recovery corrected.** The last-crossing equation
now includes wind energy only for the entrained mass. In the 9∶1
example the 10 K recovery distance in wind is 65.93 m. The 20 m/s
distance is 41.63 m. The 1% limit sets the 156.98 m path. With a 2%
limit, changing the temperature tolerance from 10 K to 5 K extends the
path from 67.14 m to 155.58 m. [Compare the sizes](full_plumes.md#how-far-is-the-plume-if-i-change-the-cutoff).
Check the native gas both at the crossing and downstream, then repeat
the pressure and mixing surveys before counting the updated coverage.

**WP2-F · Do the velocity and composition have the same width?**
The [comparison of separate profiles](validation/supplements/scalar_profile_v1/protocol.json)
holds air intake, trajectory and pressure solution fixed. It changes
the distribution of composition across a disk while conserving the
two mass flows, momentum and energy. At 128 mixing rings the two
straight 10% gas lengths change from 83.80 and 85.80 exit diameters
to 71.43 and 73.12. These remain longer than the measured fits of
45.36 and 48.04. The 1.25% helium crossing moves from 1.525 m to
1.300 m against a fitted 0.671 m.

For the Stanford jet in crosswind, the predicted last 10% tracer
crossing moves from 24.97 to 21.09 diameters, near the observed
20.78 and 19.87. The width errors increase from 0.50 diameters in
each arrangement to 0.79 and 0.76. All three grids give this tradeoff.
The optical signal includes density. The local exhaust mass fraction
is a different quantity. Keep the original radial profile and include
this sensitivity in the uncertainty on regional sizes.

At 14.45 kPa the [four wind cases](coverage/scalar_profiles.html)
keep the same 14 pressure cycles on the reference grid. The 10%
exhaust region shortens by 9–17% and its maximum width increases by
1–2% with the broader concentration profile. This is a sensitivity
to one modeling choice. It gives no upper bound on error.

**Open · The 10% region extends too far in two slow straight jets.**
The [measured fits](validation/supplements/dowling_round_jets_v1/README.md)
give 45.36 and 48.04 exit diameters. The model gives 83.80 and 85.80.
An independent integration of its mixing equation confirms the
calculated lengths. [Increasing shear](coverage/mixing.html#dilution)
improves this comparison and worsens high-speed velocity errors.
Keep these results visible with the sizes. Check transport of jet gas
separately from the spreading of momentum. Test both in new data
before changing defaults. The distant 1% boundary remains unverified.

**WP2-F · How much does the rate of air intake matter?**
In the [cold round jets](coverage/round_jets.html), the model
underpredicts all 15 mass slopes and 16 centerline decay rates.
Changing the shear coefficient from 0.060 to 0.070 lowers the RMS
mass slope error from 0.0311 to 0.0131. The 0.075 setting gives the
smallest speed decay error. Both changes worsen the velocity fit in
the [two high-speed surveys](validation/supplements/zaman_round_jets_v1/README.md).
Keep 0.060 as the reference. Compare 0.070 and 0.075 on the same
pressure solutions. Report every changed pressure decay distance,
region, gas property and rejected shape. The [shear study](coverage/shear_sensitivity_v1.csv)
and the 27 mixing limits address different questions. The first
changes air uptake. The second locates different recovery events
on the original trajectory.

**WP3-W · Air blowing toward the nozzle.** Use air velocity in the
nozzle frame. For an aft-facing exhaust, flow from the nose follows
the plume. Air from behind opposes it only when it overtakes the vehicle. Compute
the forward portion of that jet [with or without crosswind](full_plumes.md#air-blowing-back-toward-the-nozzle).
Preserve the pressure history and the positions of complete cycles.
Keep the end of the forward calculation separate from the final
plume length and the returning branch.

The [wind comparison](coverage/counterflow.html#round-9-0/under/50/2/50)
requests nine signed axial velocities, with zero and 50 m/s transverse
air, at 441 operating points. This gives 7,938 requests. For 369
coupled settings, report the path, travel along the nozzle axis,
lateral displacement and gas properties at the same concentration.
Mark any contour touching the last section. Retain 72 rarefied or
vacuum settings without imposing wind entrainment.

With 50 m/s directly against the 9∶1 underexpanded jet, the primary
grid gives 14 cycles through 9.07 m. At 18.21 m the mean forward
speed reaches 50 m/s and the 10% contour still intersects the last
disk. A momentum extrapolation gives 28.10 m to zero axial impulse.
At 100 m/s against the exhaust, none of the 49 reference pressure
trains reach decay on all ten grids. Thirteen still do on the
primary grid.

With 50 m/s across and 50 m/s against, the same nozzle has 14 cycles
through 8.09 m. End the field at the last usable disk at 9.98 m,
before tight curvature permits more than one gas state at a point.
A transverse stream supplies lateral impulse, so the vector impulse
never reaches zero. The [matrix](coverage/index.html#opposed) counts
the early cuts separately and keeps the ten pressure checks visible.
The furthest center projects 5.58 m into that wind. The upstream
edge of the 10% region reaches 7.31 m when the tilted disk radii
are included.

All 369 coupled jets stop for geometry at this wind vector. Of the
49 supported pressure trains, 48 reach decay on all checks. The
[9∶1 nozzle at 20 km](coverage/counterflow.html#round-9-0/alt-20/50/2/50)
retains 18 of 19 primary cycles and stops at 13.45 m. Only the
32-ring check reaches decay. At −100 m/s with 50 m/s crosswind
all 490 pressure endpoints are withheld.

[Inspect the cut faces in 3D](full_plumes.md#inspect-the-gas-in-three-dimensions).
The 6,642 computed fields contain 14,377 completed cycles and 86
partial core segments across the 18 air vectors. The 93 cuts that
fall between native sections at the speed limit include 85 unfinished
trains and eight bulk estimates. The other unfinished train stops
at a tight bend. Each partial segment retains its gas properties
without contributing another cycle.

The 3D downloads use the same boundaries as the section drawing.
A test against the integrated gas volumes found 104 fields with
at least one mesh more than 0.5% off. Refining 166 fields at a
0.45% threshold retains thin shells near the cut. The new
[mesh check](coverage/counterflow_meshes_v1.json) verifies
119,234 meshes including 27,162 shared faces. Gas properties
come from the native disks.

The straight momentum extrapolation overshoots all 21 comparable
[cold axis measurements](validation/supplements/bernero_counterflow_v1/README.md).
It is longer than four of seven [visible wakes](validation/supplements/margason_counterflow_v1/README.md).
These measurements describe different boundaries. Neither fixes
the full shape. Resolve upstream feedback, the turn, the returning
gas and possible impingement before assigning a final length.

The [velocity and dye check](coverage/counter_profiles.html) tests
the interior of the forward field. It covers 397 readings in four
round water jets, including data on the return side. The default
calculation retains too much dye on the axis. Of 138 concentration
readings fully inside the comparison region, 88 fall below the
[model minimum](validation/supplements/tsunoda_counterflow_v1/README.md)
even with allowances for reading both axes. A more complete model
must account for the mass in both directions, reproduce axial
velocity and dilution together, and retain a single state at each
point. Changing the shear development alone cannot meet this gate.

Check [opposed width](coverage/counter_profiles.html#opposedWidths)
as well as concentration on the axis. In a second water study the
forward model gives 20% diameters 61% below the readings on average
at four labelled sections. All four lower reading bounds exceed the
largest diameter the existing profile permits. Two exceed even the
[bound for arbitrary concentration profiles](validation/supplements/takei_width_v1/README.md)
under the current velocity rule. Compare time-averaged coverage,
including wandering of the jet and returning tracer, before treating
a computed contour as a physical width.

For a moving nozzle, [subtract its velocity from air velocity](coverage/overview.html#velocity)
in common axes. [Vary the axial speed](coverage/overview.html#velocity/slower)
to move the cell boundaries and sample local gas after the core.
The [straight calculation](full_plumes.md#straight-wind-between-the-listed-speeds)
covers all 369 coupled settings with zero relative crosswind.
The [comparison](coverage/axial_balance_v1.json) covers 3,321 fields,
16,605 gas lengths and 7,334 complete cycles. All cell counts agree.
The 36 cuts through an active core precede the first omitted disk.
Each differs by less than 0.0057% from the last retained disk.
At [three speeds between presets](coverage/axial_profiles_v1.json)
the full solver and the guide also agree on all 2,478 cycle ends.
At 7,749 downstream sections the largest radial difference is
0.00029% of the outer radius. See [the comparison method](full_plumes.md#straight-wind-between-the-listed-speeds)
for how the gas properties are paired.
For arbitrary crosswind the displayed command computes a new
field. Preserve the input with both velocity vectors.

For direct opposition, [compute the speed at each cut](full_plumes.md#will-the-forward-calculation-include-a-whole-region).
On the 369 continuum settings the [10% limit](coverage/opposing_limits_v1.csv)
ranges from 2.64 to 31.49 m/s. At 10 m/s against the jet the
forward model includes the end of 349 of these regions. At
25 m/s it includes 254. At 50 and 100 m/s it includes none.
The [first pressure grid](coverage/opposing_pressure_limits_v1.csv)
loses its endpoint at 83.19 to 99.71 m/s across the 49 trains.
These results apply to the chosen reporting speed. The unsteady
wake and upstream feedback still need separate evidence.

**WP3-W · Inspect local gas in wind from ahead and behind.**
The [moving nozzle example](full_plumes.md#locate-gas-pockets-in-headwinds-and-tailwinds)
compares calm air and three wind directions using the same vehicle and
ground wind speeds. In the four fields, 29 of 36 selections have gas
in 137 connected volumes. Maximum mesh volume error is below 0.296%.
Use the `.zip` output for all 29 GLBs, the input cases and the
measurements of each connected pocket, including its own cut flag.
In the 80 m/s tailwind a pocket at or above 400 K closes at 14.64 m.
The 10% gas region remains open at the forward cut of 18.21 m. Keep
the turning gas, wake and full length under direct opposition open.

**WP3-W · Test both directions with a resolved inlet.** The
[protocol](validation/supplements/signed_inlets_v1/protocol.json)
keeps the four existing controls, repeats both transverse settings
at each of nine signed axial speeds and tries four turns separately.
Preserve the full trial range only if every trial reaches decay.

The [232 alternatives](validation/supplements/signed_inlets_v1/README.md)
yield 4,640 fields in 5,104 attempts. The other 464 would turn too
early or overlap. All 81,093 completed cycles share their terminal
disk with the next interval when one exists. The largest relative
handoff error in the four balances is below 10⁻¹⁰. Pressure decay
occurs on every trial for 4,140 fields. Another 22 have only partial
agreement. Of 478 early cuts, 475 have gas in a partial cell and
three end on a cell face. None of those cuts establishes decay.
The [solid and cutaway checks](coverage/signed_inlet_meshes_v1.json)
cover 18,560 exports. The largest relative volume error is 0.45%
after rounding. These checks measure how closely the meshes follow
the calculated regions.

In the overexpanded round 4∶1 example at 101,325 Pa, the standard
pressure calculation supplies a bulk adjustment. The experimental
32-ring field in still air has 16 pressure cells ending at 3.79 m
and a 15.26 m path to 10% exhaust by mass. At 50 m/s following
those distances increase to 3.90 m and 19.30 m. At 50 m/s against
the exhaust, all 16 cells fit in 3.69 m. Gas above 10% still reaches
the forward cut at 6.69 m. At 100 m/s against, only 15 complete
cells fit and pressure decay is unresolved. These numbers assume
attached discharge, no transverse flow and the same reference
pressure history in every wind.

**WP3-W · Follow the turn in combined wind.** The [turn viewer](coverage/turnback.html#round-9-0/under/25/0/1)
and [run records](coverage/turnback_cases_v1.csv) use 50 m/s
transverse air at the same 441 operating points. Of 1,476
coupled attempts, 718 keep a unique geometry through reversal
and reach all three local mixing limits. At 10 m/s against the
jet this includes 361 of 369 settings. At 25 m/s it includes 357.
Only the subsonic outlets lose coverage at these two speeds.
All 98 pressure trains reach decay on each of ten pressure grids.
The other 620 completed fields consist of 596 bulk starts, 18
pressure-matched outlets and six subsonic outlets. Withhold the
pressure count for the bulk starts.

At 50 m/s against and across the jet, all 369 would risk assigning
more than one state at a point. At 100 m/s against, 335 fail that
check, 22 would turn before the pressure core finished transferring
and 12 risk reverse flow in a ring. Preserve the forward cut for
these calculations. Keep the 72 expansion and vacuum settings
uncoupled in each sweep.

In the [9∶1 example](full_plumes.md#when-the-plume-turns-back-in-crosswind),
25 m/s against the jet gives a 15.23 m path at 10% exhaust.
The center reaches 16.10 m along the axis and then turns back.
The edge reaches 23.79 m. The path to the dilute limit is 155.39 m.
The [4,428 mixing runs](coverage/turnback_resolution_v1.csv) agree
on all 1,476 decisions. The [mesh check](coverage/turnback_meshes_v1.json)
reads all 2,872 exported binaries for these turns. Maximum solid
volume error is below 0.35%. In the [photograph check](validation/supplements/margason_counterflow_v1/README.md#through-the-turn)
only two of eight oblique jets admit a complete calculation. Their
modeled gas edge reaches past the spray in both cases.

These results describe free advection in uniform air. The next
physical test needs gas concentration, velocity and the upstream
reach of a turning jet under the same conditions. A water spray
outline alone cannot supply this check.

**WP3-W · Following and oblique air.** The 9,732-setting guide
uses zero axial wind. The [new flow option](full_plumes.md#air-moving-along-the-nozzle-axis)
allows downstream air with either transverse component. Compare
50 m/s along the axis with and without 50 m/s transverse wind at
the 369 coupled settings of the reference supply. Keep all 72 open
launches separate. Preserve the pressure decision at each source
and recompute the trajectory, pressure endpoints, air uptake and
regional inventories. Check each transfer, concentration boundary
and stopping condition. Count this work separately from the guide.

The [Sandia jet](validation/supplements/sandia_coflow_v1/README.md)
at 9.2 m/s coflow crosses 50% mass fraction at 15.88 exit diameters.
The calculation gives 25.94. The 10% width is too small at 15 and
30 diameters and too large at 50. The data stop before the 10%
centerline crossing. Raising the intake rate improves the six
measurable widths together but worsens the jet-seeded axial speed
comparison. Carry the bias forward. The two reported Dowling air
speeds also fail to account for the excessive dilution lengths.

**WP2-F · Check dilute gas independently of velocity.** The
[6.12 mm helium jet](validation/supplements/helium_jet_v1/README.md)
reaches 1.25% mass fraction at 0.671 m in the measured fit versus
1.525 m in the model. Four grids and four shear choices retain the
same width for speed and composition. The reported concentration
width is 19% larger. Allow different profiles while preserving the
four balances, then check both widths and the two centerline values.
The survey stops short of the 1% crossing. Keep that distance open.

**WP3-W · The wind model carries concentrated gas too far.**
The [Stanford comparison](coverage/wind_dilution.html) includes 197
trajectory markers, 123 tracer readings and 24 widths. The peak
tracer signal reaches 10% at 24.97 exit diameters in the model.
The observed crossings are 20.78 for the flush pipe and 19.87 for
the projecting pipe. All four grids give the same 10% prediction
to two decimals. Increasing wind uptake from 1 to 1.5 improves
the tracer RMS error but more than triples the width error for
the projecting pipe. [Keep the defaults](validation/supplements/su_mungal_crosswind_v1/README.md).
Resolve the near-field concentration plateau and the unequal wake
and outer widths before fitting either. A single experiment at low
speed cannot qualify the high-speed plumes or the 1% boundary.

**WP2-F and WP3-T · Check speed, heat and pressure separately.**
The [thirteen NASA Glenn settings](coverage/thx5.html#2003/velocity_width_D)
add two nozzle designs and a range of supply temperatures to the
earlier Mach 2 measurement check. On the ten additional matched
settings, the RMS errors in full width at half speed and in radius
at half the local temperature rise are 0.348 and 0.082 exit diameters,
respectively. The average speed error on the axis is −48.07 m/s.
Use the separate [measurement ranges and counts](validation/supplements/nasa_thx5_survey_v1/README.md).
These observations reach at most 24 diameters in the selected data.
The modeled 10% gas boundary is beyond 58 diameters in every case.

At [1404](coverage/thx5.html#1404/axis_K) eight pressure trials reach
18–19 cells but the 512-ring calculation stops before one cycle.
At [1664](coverage/thx5.html#1664/pressure_ratio) the measured compression
and later oscillations are absent from the bulk field. All nine pressure
marches reach the axial sonic guard before a complete cell. Retain both
as bulk calculations. The [22 short replays](validation/supplements/nasa_thx5_survey_v1/README.md#where-does-the-supersonic-calculation-break-down)
isolate the loss of axial Mach near the centerline at 1404 and
in an interior ring at 1664. Both persist at 1,024 rings.

**WP3-T · Crossing an internal subsonic pocket.** The
[experimental mixed-flow calculation](mixed_pressure.md) closes the local
gas equations and conserves the three section fluxes in a 12-ring
test near 1664. It retains the same disk at the start of the downstream
march, continues the open cycle and checks each later boundary in
still air and wind. Putting the handoff within the pocket fails the
outlet check. The [regression cases](../tests/src/models/shock_train/test_mixed_start.py)
also include a tilted lip and a truncated run. Keep these trials
outside the main counts while testing sensitivity to the handoff,
outlet and grid. Check the first compression, subsequent oscillations
and hot radius against the existing observations. Treat numerical
decay and physical dissipation as separate questions.

The [comparison with the two measured jets](coverage/mixed.html#1664/pressure_ratio/radial-64//1/near)
keeps all 24 attempts at each point. At 1664 the 64-ring start
reaches axial Mach 0.669 and recovers to at least 1.118 through
the outlet. The first Raman pressure peak is estimated at 1.67 times ambient.
The calculated peak at that position is 1.81. The pressure RMS error
falls from 0.205 to 0.097 times ambient while centerline speed RMS
error rises from 57 to 96 m/s. At 1404 all 24 attempts reach decay
and pressure RMS error rises from 0.310 to 0.320 on the finest grid.
Keep the [region sizes and errors](validation/supplements/mixed_start_v1/README.md)
together. The still-air data end well before either 10% boundary.

The [registered comparison](validation/supplements/mixed_start_v1/protocol.json)
covers 125 supersonic launches with exit pressure from one quarter
to four times ambient, excluding pressure-matched parallel outlets.
At the same 800 K supply the [two other gas settings](validation/supplements/mixed_supplies_v1/README.md)
contribute 136 launches apiece. Repeat the [temperature study](validation/supplements/mixed_temperatures_v1/README.md)
at 500 and 1,500 K. Across all temperatures this gives 2,382 wind
cases, including 1,734 standard bulk estimates and 648 numerical
trains. All 794 groups of three match the same nozzle, gas, wind
and atmosphere. Use the physical inputs to identify the 14 settings
with an earlier case name.
Compare pressure and cell spacing at all four contraction rates
on the [twenty NASA traces](validation/supplements/mixed_tm84521_v1/README.md).
All ten trials reach decay at 18 of 20 settings, up from eight.
At the default exponent, RMS pressure error over the full traces
is 0.236 times ambient. RMS spacing error is 0.330 exit diameters
over 42 intervals. There are 21 extra and three missed peaks. Keep
these estimates conditional. The earlier pressure comparison and
the first seven measured cold jets were available when this follow-up
was designed.

**WP3-T · Check the strength of late pressure waves.** Across the
20 scored traverses in the [off-axis comparison](coverage/radial.html)
the root mean square pressure error is 10.22% of ambient. Weight
each traverse equally across the 2,396 samples. For the second half
of each curve the root mean square of the individual standard
deviations is 5.44% of ambient in the measurements and 0.84% in
the model. In the first half it is 12.79% and 6.16% respectively.
Weak modeled fluctuations can make the shock train appear to end early.

The [relaxation comparison](validation/supplements/relaxation_tm84521_v1/README.md)
changes only the coefficient opposing radial velocity at each of
two resolutions. All 200 trials are complete. No launch passed all four rates.
Of the 50 zero-rate trials, 28 reached the 64-cycle limit, 13
encountered a sonic limit, seven stopped at contact and two failed
the outlet check. Retain the [empty comparison](validation/supplements/relaxation_tm84521_v1/paired.csv).

The [supplementary comparison](validation/supplements/relaxation_tm84521_v1/positive_rates.csv)
selects the 15 launches that passed all ten earlier checks and
all six trials with positive rates. This choice follows inspection
of the failures. On 64 rings the three median pressure lengths are
22.28 D, 15.35 D and 11.09 D at rates 0.125, 0.25 and 0.5. The
median cycle counts are 34, 19 and 11. The root mean square errors
across 19 traverses are 9.57%, 9.60% and 9.76% of ambient. Even
at 0.125 the second-half pressure variation is 1.50% against
5.12% measured. Keep the reference coefficient at 0.25. The
pressure amplitude and the distance to the 1% cutoff need
independent checks.

With no imposed damping the 32-ring Mach 2, β = 1.85 trial hits
the 64-cell limit. Its peak pressure departure is 18.52% of ambient.
The [extended calculation](validation/supplements/cell_limit_tm84521_v1/README.md)
matches all 19,200 prior gas and geometry stations exactly. By
cycle 256 the departure has fallen to 5.80%. With further extension,
cycles 564 and 565 both stay within 1%, at 129.97 D along the
plume at the end of the second cycle. The maximum relative flux
error over 170,283 stations is 1.71 × 10⁻¹¹ or less. Keep the
[long histories](coverage/pressure_tail.html) separate from the
paired survey statistics. Numerical decay can depend on the grid.

At cycle 64 the finer grid of 64 rings reaches 42.85 D along
the path with a 32.60% peak pressure departure. The coarser grid
reaches 42.83 D with 18.52%. Similar lengths for a given number
of cycles can mask a large difference in the remaining amplitude.
At cycle 256 the 64-ring calculation still has a 19.51% peak
departure at 87.21 D. At cycle 1,024 it is 5.94%. The first
qualifying pair is cycles 2,260 and 2,261 at 260.75 D. The
largest discharge balance error is 1.57 × 10⁻¹² or less over
1,362,531 stations. The relative change in mass flow, axial thrust
and energy flow between successive cycle outlets stays below
2 × 10⁻¹⁵ on both grids. Doubling the radial resolution roughly
quadruples the cycle count and doubles the path to the threshold.
This case passes the conservation test but fails grid convergence.
Keep zero damping out of the sizing estimates.

Across [all 28 undamped runs that reached the cap](coverage/undamped.html),
the longer march reaches the two-cycle threshold in every case.
Two give local pressure warnings. Of the 26 remaining endpoints,
ten pairs cover both 32 and 64 rings. The median ratio of counts
is 4.000 and the median ratio of distances is 2.005 on doubling
the radial resolution. All 35,978 cycles pass the transfer audit.
Keep the 22 earlier sonic, contact and outlet stops separate.
The [full comparison](validation/supplements/cell_limit_tm84521_v1/README.md#every-original-64-cycle-stop-without-radial-damping)
reports the limits of this test.

**WP3-T · Test pressure away from the axis.** Compare
[29 radial offsets](validation/supplements/radial_tm84521_v1/protocol.json)
across 25 launch conditions using all ten inlet trials. At radii of
0.23 to 0.55 exit diameters the probe can cross a moving core wall.
Sample the actual local owner. Report both the pressure error and the
difference between the measured and predicted radial pressure changes
where a centerline survey is available. A trace ending partway through
a train gives no measured endpoint.

The [off-axis check](coverage/radial.html) scores 20 of the 29
traces after all ten trials. Nine traces have incomplete pressure
solutions. Over 2,396 columns the root mean square error in pressure
relative to ambient is 0.102 with equal weight per trace. Using the
axis in place of the local gas gives 0.164. On 18 traces with a
measured centerline, the error in the radial pressure difference
is 0.244.

At a 5% threshold, the model misses 422 observed departures in
883 core samples. Another 937 occur in the shear layer and 92 in
fully mixed gas. All 1,029 of the latter are missed because the
calculation assigns ambient pressure to mixed gas. A misplaced
boundary can change which samples receive that pressure. The
next pressure check must distinguish the effect of the boundary
from the treatment of pressure in the layer, while retaining the
mass, impulse and energy of each section.

The [material transfer comparison](validation/supplements/transport_tm84521_v1/protocol.json)
keeps the amount of unmixed exhaust and the trajectory fixed. It
compares shrinking every pure streamtube with removing the outside
ones first. In the second experiment, the released gas carries its
share of the axial pressure force into the layer. Recompute the
velocities, temperature, density and radii and audit every disk.
Check all three treatments at the 20 usable off-axis traverses
on 16, 32 and 64 rings.

The [pressure transfer results](coverage/pressure_transfer.html)
cover 20 usable off-axis traverses at 16, 32 and 64 rings. All 144
section audits pass. On 64 rings, carrying pressure into the layer
reduces the missed 5% departures from 1,438 to 1,229 of 2,396 positions.
The local pressure error rises from 0.10165 to 0.10260 relative to
ambient. Neither alternative wins on all grids and nozzle families.
Keep the original pressure treatment and test the phase and amplitude
of individual pressure cycles independently.

For the [Mach 2 survey at β = 1.34](coverage/radial.html#M2-1.34-0.25/1/local/35),
the probe passes a quarter of a diameter from the axis. The last
prediction more than 5% from ambient occurs at five exit diameters.
The measured pressure still exceeds this departure at ten diameters,
the last available sample. Keep this discrepancy visible when sizing
the repeated cells. All ten pressure trials can pass while the local
pressure amplitude decays too fast.

Run six radial grids and four changes to the calculation at each launch.
Require agreement on decay and check both winds independently before
using any of the conditional geometry. The first 48-ring check on
the 4∶1 parallel jet at 101,325 Pa continued oscillating near the
outer boundary for 30,000 iterations. Starting the safeguarded
acceleration even when that oscillation persists brought the residual
below 10⁻⁸. The revised solver also passed the 16-ring check on the
25∶1 cone at 20 km. Inspect the [4∶1 case](coverage/pairs.html#round-4-0/pa-101325/0.1?pressure=mixed)
in both winds. Switch to **Standard** to see how the choice changes
the result. The experimental field stays separate in the
[comparison table](coverage/mixed_comparison_v1.csv) and
[archive](full_plumes.md#use-the-geometry-in-another-viewer).

Of the 125 reference launches at γ = 1.4, 123 pass all ten trials
and both winds. The [size ranges](mixed_pressure.md#how-far-does-the-reference-sweep-extend)
cover 4,184 cells and 3,938 transfers with every cell balance below
9.37 × 10⁻¹¹. The 9∶1 cone at 10 kPa and 4∶1 cone at 10 km hit
the axial sonic limit before the first cycle on at least one grid.
Keep those fields on bulk pressure. Among the 246 conditional plumes,
156 add a train to a standard bulk estimate. For the other 90 the
pressure endpoint changes by up to 7.98%. The 10% path changes by
less than 0.001% across the 246. Air uptake is common to both methods.

**Work next on the largest limits to sizing.** The
[pressure limit study](coverage/pressure_limits.html) identifies
209 sources with decay on all seven trials and 197 stopped by the
axial sonic guard on every trial. The first five grids disagree for
134 sources, a further 15 lose their endpoint on the extra trials
and one encounters a nonphysical state on a coarse grid. Verify the
mixed subsonic and supersonic region before extending these cases. The [seven pressure comparisons](coverage/pressure.html)
show that meeting the decay criterion still leaves errors in spacing and
amplitude. [Two still-air comparisons](coverage/mixing.html) favor the
radial mixing profile. Width still changes with refinement.
[Two crosswind comparisons](coverage/crosswind.html) favor the full
projected width for entrainment. Resolve the remaining penetration
bias and the distinct width and concentration errors in wind.
Test the revised model against a separate velocity ratio. Keep rarefied sections open until the change of flow model and
the observation limit can be justified.

### Separate component views

Open the [offline viewer](coverage/regions.html) and click inside the plume
or enter downstream distance x and radius r in metres. Each point inside
the outline returns one zone with Mach, pressure, temperature and density.
At a shared edge or vertex, the last incident zone in the table owns the
point. Exterior points return no state. Choose **Raw solver polygons** to
compare the original model. See the [MVP guide](product_mvp.md) for the
command line and Python interface.

**WP2-R passes locally on the mapped cases.** This first delivery covers
one exploratory cell for a straight circular nozzle with two expansion
characteristics and one compression characteristic. The clean construction
reflects the final shock at a single point on the axis. This changes the
end station and reflected state. The raw field, tube, conservation checks
and downstream products retain their original meaning.

**Pressure-matched exits have a separate region view.** In the
[3D viewer](coverage/washed.html), pick a nozzle case, switch between
still air and crosswind and select any band to read its bulk state.
Both products support Cartesian point queries in metres. The first-cell
polygons revolve around the x axis. The integral model follows the
actual path traced by the solver.

**WP3-T now carries a straight train through multiple cells.** Open the
[train viewer](coverage/train.html) to inspect pressure, temperature,
Mach and density. The annular solver starts at the nozzle and conserves
the complete section flux through each handoff. Its first oscillation
can end at a different location from the polygon display. The original
display outlet still fails the uniform-disk audit.

**Check each coupled handoff (WP3-T).** The
[per-cell audit](full_plumes.md#does-each-cell-conserve-mass-momentum-and-energy)
integrates each shared disk from its native ring states in both the
core and the layer. It subtracts the air added between disks, including
its momentum vector and energy. These checks also cover curved plumes.
Read `cell_balances` in the per-case JSON to trace the transfer from the
core into the layer. The [train ledger](coverage/train_balance_v1.csv)
checks the exported sections independently. Match all 1,994 candidate
trains to their original seven pressure trials. The original controls
contain 35,014 cells and 33,020 internal handoffs. There are 15,898
cells and 14,942 transfers in the retained 471 straight and 485 curved
trains. Require a shared section at every transfer, correct air uptake
and recovery of each core inventory by summing the cells. Keep the local
stagnation-pressure diagnostic separate from net conservation. The
native relative flux imbalance is bounded by 10⁻¹¹ on all retained
trials. Reconstructing fluxes from the rounded tables gives an error
below 9.31 × 10⁻⁸. Local reference stagnation pressure still exceeds
reservoir pressure by up to 0.033% on the retained trains.

**Keep the reflected branch through a boundary update (WP3-R).**
In the separate planar research calculation, a new solve could
discard the inward compression selected by the source calculation.
The boundary update, target search, pressure correction and state
profile now retain the source side and profile choice. Both fresh
candidates in the target search retain the inward side. The
conservative interface iteration and the subsonic inlet can still
fail their own checks. The independent interface audit checks each
sample location. At a pinned endpoint it reads the post-shock trace,
including the zero-strength limit. At a moving interior sample it
compares the mass, normal and tangential momentum and energy fluxes
on the moving face. A successful audit can still report a flux
imbalance. This study does not supply the guide’s cells.

For the coupled field, sum signed fluxes on each physical surface
before normalizing the four balances. Count only movement applied to
an accepted front. Reapply the original law without the trial shape
or shortened step to test for a fixed point. A near-front regression
passes the independent check on its final allowed step. The default
interior probe still fails the energy balance. Preserve that failure
when reporting the separately prescribed subsonic outlet tests.

**Verify wave attenuation (WP3-T).** The
[analytic test](validation/supplements/annular_modes_v1/README.md)
covers [38 weak waves](coverage/annular_modes_v1.csv). The 13 damped
single modes stop on the predicted cycle. All 12 undamped controls
reach the cap with decay unconfirmed. At Mach 2 a uniform exit needs
14 cycles on the four finest trials where the single mode takes eight.
Retain whole-section checks and calibrate the relaxation separately.

**Qualify the stopping distance (WP3-T).** The full plume checks each
supersonic launch at 32, 64, 96, 128, 192 and 256 rings with a second
192-ring march at half the step factor. Only candidates that also pass
384, 512 and 1,024 rings get a train in the size guide. See [pressure limits](coverage/pressure_limits.html)
for the last supported section, limiting ring and planar lip check. Use the range of
cycle counts and distances when all grids reach decay. In the example,
14–16 cycles end at 9.31–10.01 m in still air or 8.46–9.04 m in wind.
At 30 km the checks at 128 rings and above reach the axial sonic guard before the
first cycle ends. Only a bulk size remains. At β = 2 the
[pressure measurements](coverage/pressure.html#2.00) show short
predicted spacing even at 192 rings.
Resolve the mixed regime or bracket its boundary before
claiming core loss. Calibrate attenuation with independent pressure
profiles and test on held-out cases. Keep the separate reflected shock
jump checks (WP3-R) open.

**Start at a choked opening (WP3-T).** The
[conditional pressure calculation](coverage/sonic.html) covers all 78
sonic-exit controls plus 52 new pressure and wind settings. The original
estimates retain their status. At 18 of these 130 settings, six straight
and 12 swept, all three starts and all seven pressure trials give 20–22
cycles. At four settings the answer depends on the initial expansion.
At 20 the trials disagree at each start and at 88 all reach the sonic guard.
The [early spacing comparison](validation/supplements/mercier_sonic_spacing_v1/README.md)
gives a common prediction at four of nine experimental settings, short
by 5.43% on average. Verify the transonic region and the assumed core
shrinkage before promoting this option.

**Qualify turning and dilution (WP3-W and WP3-P).** The full model
entrains ambient gas from the lip and explicitly transfers core fluxes
into a common pressure-matched layer. Test these approximations against
independent observations, especially for off-design exits. The earlier
first-cell polygons and integral tubes remain separate controls.

**For weak jets, check the [wind limits](coverage/wind_limits.html).**
All 21 sources that fail at 50 m/s have usable lower speeds. Among
1,071 settings checked at 161, 641 and 1,281 tail stations, 394 support
unique sections, 587 fold at the exit, 89 fold later and one depends on
station spacing. The highest verified integer speeds range from 3 to
44 m/s. The [example at 27 m/s](coverage/wind_limits.html#npr-round-1.25-w27)
shows how to find a nearby usable field. The supplement repeats 84
settings in the main table and adds 335 usable fields in 987 new
settings. A rejected turn supplies no dimensions or mesh.

**For a conditional drawing**, open the [minimum bend study](coverage/bend_limits.html).
Each of the 677 original withheld settings has three alternative shapes that
limit local air uptake. All pass the geometry and balance checks on
three grids. The two-radius setting keeps the rim downstream of the
exit plane within the bounds tolerance. The other two can extend
upstream. See the [size sensitivity](coverage/bend_limits_v1.csv)
and [assumptions](full_plumes.md#can-i-still-draw-the-weak-jet).
These scenarios add no independent operating points or unrestricted
fields. Measure the near-exit velocity and shape at low momentum ratios
before using the results for prediction.

**Choose a density in [thin air or vacuum](coverage/expansion.html) (WP3-V).**
The 267 original launch windows reduce to 161 sources when uncoupled wind
partners are counted once. At six density levels, 890 requests reach
the chosen density and 76 reach ambient pressure first. A separate
angular integral checks 612 of the section sizes. At the
[0.339 m vacuum exit](coverage/expansion.html#T2-A2-G2-vacuum-still-rho0.1)
the uniform calculation gives a 1.055 m diameter at 0.993 m downstream
when density falls to 10% of the exit value. Gas remains unmixed.
Keep the [limits on this estimate](full_plumes.md#how-big-is-a-vacuum-plume)
with any dimension. The six views of a source add no operating points.

**Check the [radial alternative](coverage/angular.html) before using a
vacuum dimension.** Of the same 966 requests, 259 reach the chosen
centerline density, 393 reach ambient pressure first and 314 hit the
local Knudsen limit. All three grids agree on the limiting event.
The [sonic comparison](coverage/expansion_reference.html) shows why the
shape matters. The angular assumption reduces the RMS half-density
width error from 134% to 8.54% against a characteristics fit. Radial
Mach error falls from 18.2% to 4.35% across 40 probe locations.
These data informed development. Check a separate experiment and test
the angular support before extending the claim. The two models and
their [limitations](full_plumes.md#radial-expansion) remain visible.

Across the main study and the wind sweep, 2,858 distinct settings
give 1,914 modeled mixing endpoints, 267 launch windows and 677
settings without verified geometry. The sonic study adds 52 settings
with mixing endpoints. These **2,910 prior settings** give
**1,966 modeled mixing endpoints**. Of these, 436 have repeated pressure
cells, 628 have no external pressure train and 902 use bulk adjustment.
The separate sonic study supplies candidate pressure trains for 18 of
those 902 across all launch choices. Repeated grids, launch assumptions,
bend alternatives and density windows add no new operating settings.

WP2 retains independent visualization checks. Signature and FPA follow
with separate acceptance decisions. The first-cell and conservation
failures remain visible below and still limit the physical claims.

## Current coverage

<!-- coverage:start -->

Screening baseline `5f72ea2b` · 2026-12-28

**3,276 planning groups · 10 original shock groups · 216 original shock points · 0 products externally accepted.**

The original shock study covers steady, straight, equivalent circular nozzles with constant gamma. The integral comparisons below reuse its matched exits.

| Product | Straight | Curved / washed | Product work |
| --- | --- | --- | --- |
| Visualization | Full plume estimates | Washed plume estimates | WP2-F |
| Signature | Synthetic optics | Diagnostic optics | WP4 |
| Focal-plane array | Synthetic detector | Synthetic detector | WP5 |

### First goal · Full plume size and gas properties

**7,826 of 9,732 distinct settings reach the chosen end of mixing.** The three columns after Endpoints show how the model treats their pressure waves.
Resolved trains reach decay on all ten pressure trials. Zero means an external train is
unnecessary at a matched or subsonic exit. Bulk retains a size estimate with no cell count.
The last two columns have no full size. Windows show only initial expansion. Withheld
turns fail the unique-section check. Wind rows include the auxiliary weak-jet sweeps.

| Atmosphere | Inputs | Endpoints | Trains | Zero | Bulk | Windows | Withheld |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Still · ≥100 kPa | 671 | 671 | 55 | 183 | 433 | 0 | 0 |
| Still · 1–<100 kPa | 1,809 | 1,809 | 273 | 69 | 1,467 | 0 | 0 |
| Still · 10–<1,000 Pa | 851 | 851 | 116 | 3 | 732 | 0 | 0 |
| Still · 0.1–<10 Pa | 595 | 310 | 27 | 0 | 283 | 285 | 0 |
| Still · 0–<0.1 Pa (positive) | 217 | 0 | 0 | 0 | 0 | 217 | 0 |
| Still · Exact vacuum | 217 | 0 | 0 | 0 | 0 | 217 | 0 |
| **Still** | 4,360 | 3,641 | 471 | 255 | 2,915 | 719 | 0 |
| Wind · ≥100 kPa | 1,900 | 1,215 | 69 | 589 | 557 | 0 | 685 |
| Wind · 1–<100 kPa | 1,809 | 1,809 | 273 | 69 | 1,467 | 0 | 0 |
| Wind · 10–<1,000 Pa | 851 | 851 | 116 | 3 | 732 | 0 | 0 |
| Wind · 0.1–<10 Pa | 595 | 310 | 27 | 0 | 283 | 285 | 0 |
| Wind · 0–<0.1 Pa (positive) | 217 | 0 | 0 | 0 | 0 | 217 | 0 |
| **Wind** | 5,372 | 4,185 | 485 | 661 | 3,039 | 502 | 685 |
| **All** | 9,732 | 7,826 | 956 | 916 | 5,954 | 1,221 | 685 |

Bulk estimates include 2,442 settings at the axial sonic guard, 3,136 with competing pressure
results and 376 with an unresolved choked start. No transverse flow is prescribed in vacuum. A
wind input in rarefied gas does not yield a curved mixing calculation.

#### Example on the size guide grid

The 9∶1 parallel nozzle has a 0.01 m² throat and a reservoir at 2.0265 MPa and 800 K.
Here γ = 1.4 and the ambient gas is at 14.45 kPa and 300 K. Path and width follow
the occupied gas on 128 rings aligned with the concentration boundaries. Gas values are
volume means. The rows are nested regions and their masses must not be added together.

| Air | Local exhaust | Path (m) | Width (m) | Volume (m³) | Exhaust (kg) | T (K) | p (kPa) | Mach | Speed (m/s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Still](coverage/sizes.html#T2-A2-G2-under-still) | Whole | 368.45 | 135.742 | 1,780,049.80 | 958.3 | 301.6 | 14.45 | 0.01026 | 3.592 |
| [Still](coverage/sizes.html#T2-A2-G2-under-still?min=50) | ≥ 50% | 9.31 | 0.564 | 1.23 | 0.1535 | 331.7 | 14.45 | 2.272 | 775.6 |
| [Still](coverage/sizes.html#T2-A2-G2-under-still?min=10) | ≥ 10% | 36.92 | 2.944 | 153.84 | 3.276 | 358.4 | 14.45 | 0.4405 | 167.6 |
| [Still](coverage/sizes.html#T2-A2-G2-under-still?min=5) | ≥ 5% | 73.76 | 5.680 | 1,139.76 | 12.96 | 333.5 | 14.45 | 0.2281 | 84.1 |
| [Still](coverage/sizes.html#T2-A2-G2-under-still?min=1) | ≥ 1% | 368.45 | 27.367 | 131,289.24 | 322.7 | 307.4 | 14.45 | 0.0472 | 16.64 |
| [50 m/s](coverage/sizes.html#T2-A2-G2-under-wind) | Whole | 156.98 | 29.603 | 57,788.50 | 79.98 | 304.2 | 14.45 | 0.1452 | 50.8 |
| [50 m/s](coverage/sizes.html#T2-A2-G2-under-wind?min=50) | ≥ 50% | 8.46 | 0.565 | 1.03 | 0.1302 | 330.1 | 14.46 | 2.296 | 781.5 |
| [50 m/s](coverage/sizes.html#T2-A2-G2-under-wind?min=10) | ≥ 10% | 18.09 | 2.899 | 63.69 | 1.496 | 361.4 | 14.45 | 0.4953 | 188.7 |
| [50 m/s](coverage/sizes.html#T2-A2-G2-under-wind?min=5) | ≥ 5% | 28.69 | 5.262 | 321.27 | 4.066 | 336.6 | 14.45 | 0.283 | 104.8 |
| [50 m/s](coverage/sizes.html#T2-A2-G2-under-wind?min=1) | ≥ 1% | 156.98 | 14.763 | 16,712.41 | 45.45 | 308.2 | 14.45 | 0.1505 | 53.03 |

The first study below retains its original 32-ring regions for comparison. Use the [size
guide](coverage/sizes.html) for the aligned regions and [regional
data](coverage/plume_estimates_v1.csv) for the full ranges, drift and axial reach.

#### Which trains survive further pressure refinement?

The [fine-grid audit](coverage/fine_pressure_v1.csv) repeats the pressure march at 384, 512 and 1,024 rings
where the seven trials through 256 rings all reached decay. A valid distance requires
two entire cycles within 1% of ambient in every ring on every trial. Each column below
retains only the settings that passed all preceding checks. The last column counts
cases that passed through 512 rings and then stopped before one complete cell.

| Wind | Seven trials | Through 384 | Through 512 | Through 1,024 | New first-cell stops |
| --- | ---: | ---: | ---: | ---: | ---: |
| Still air | 988 | 792 | 684 | 471 | 213 |
| Crosswind | 1,006 | 810 | 700 | 485 | 215 |
| All | 1,994 | 1,602 | 1,384 | 956 | 428 |

Of the 1,994 candidate trains, 1,038 lose support on further refinement.
On the 1,024-ring grid alone, 1,038 hit the axial sonic guard and
0 lose a physical state. This includes earlier failures.
A bulk estimate supplies size without a shock count for every disputed train.
Numerical agreement cannot establish the attenuation coefficient or rate of core contraction.

Compare only the trains that pass all ten tests. Each path change is the absolute
difference in pressure decay distance divided by the distance on the coarser grid.
The 64-ring run supplies the displayed field. The comparison includes both winds.

| Rings | Same cell count | Largest count difference | Median path change | Largest path change |
| --- | ---: | ---: | ---: | ---: |
| 64 to 512 | 364 of 956 | 3 | 2.855% | 53.064% |
| 384 to 512 | 886 of 956 | 2 | <0.001% | 8.193% |
| 64 to 1024 | 336 of 956 | 4 | 2.897% | 68.075% |
| 512 to 1024 | 820 of 956 | 1 | <0.001% | 9.807% |

The guide shows the full ten-trial range. Each exported cell belongs to the 64-ring field.
The spread measures numerical sensitivity. It does not bound error against measurements.

#### What changes when a candidate train loses support?

For these 1,038 settings the [preferred estimate](coverage/plume_estimates_v1.csv) replaces
the [seven-trial train](coverage/plume_sizes_v1.csv) with a bulk adjustment. Each entry gives the
median and maximum absolute percentage change from that train. Each pair uses the same wind,
discharge and mixing grid. Temperature is the volume mean. Peaks are over the indicated gas.

| Local exhaust | Path | Width | Volume | Exhaust mass | Temperature | Peak pressure | Peak Mach |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Whole plume | 0.00% / 0.00% | 0.00% / 0.00% | <0.01% / <0.01% | <0.01% / <0.01% | <0.01% / <0.01% | 52.88% / 97.22% | 32.45% / 83.50% |
| ≥ 50% | 39.04% / 55.46% | 6.94% / 9.43% | 12.21% / 23.02% | 2.87% / 5.97% | 3.55% / 12.14% | 52.88% / 97.22% | 32.45% / 83.50% |
| ≥ 10% | 0.00% / <0.01% | <0.01% / 0.01% | 0.05% / 0.24% | 0.25% / 0.57% | 0.06% / 0.44% | 52.88% / 97.22% | 32.45% / 83.50% |
| ≥ 5% | 0.00% / 0.00% | <0.01% / <0.01% | 0.04% / 0.10% | 0.04% / 0.12% | 0.01% / 0.14% | 52.88% / 97.22% | 32.45% / 83.50% |
| ≥ 1% | 0.00% / <0.01% | <0.01% / <0.01% | <0.01% / <0.01% | <0.01% / <0.01% | <0.01% / <0.01% | 52.88% / 97.22% | 32.45% / 83.50% |

Open **What changes without the cells?** in the [size guide](coverage/sizes.html)
to compare the two predictions at one setting.

### How much does the pressure cutoff change the train?

The guide requires a pressure departure of at most 1% in every ring for two complete cycles.
For the 956 settings that meet this criterion on ten trials, extend the 64-ring
reference to test seven ways of declaring decay. The table gives medians over the settings
that reach each limit. Each percentage compares the same setting with its guide value.

| All rings within | Consecutive cycles | Reached | Cells | Path (m) | Change |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5.0% | 2 | 956 | 12 | 17.2 | -15.9% |
| 2.0% | 2 | 956 | 15 | 19.4 | -6.3% |
| 1.0% | 1 | 956 | 16 | 19.7 | -3.1% |
| 1.0% | 2 | 956 | 17 | 20.4 | +0.0% |
| 1.0% | 3 | 956 | 18 | 21 | +2.9% |
| 0.5% | 2 | 956 | 19 | 21.7 | +6.3% |
| 0.1% | 2 | 956 | 24 | 24.4 | +19.4% |

The alternative distances use the same attenuation, grid and entrainment. They
measure sensitivity to a stopping rule. The guide keeps its original cells, gas fields and
mixing endpoints. See the [extended cycles](coverage/decay_cycles_v1.csv) and
[results by setting](coverage/decay_limits_v1.csv).

#### Where does the experimental pressure model give a train?

These 1191 launches in still air and 50 m/s crosswind are a subset of the size guide.
The [comparison](coverage/mixed_comparison_v1.csv) keeps both calculations at the same operating point.
The standard count above stays unchanged. The column *From bulk* counts experimental fields
where the standard treatment gives only a bulk size. Each field uses 32 pressure rings.
The cell and endpoint ranges include all ten experimental pressure trials.

| Shape | Inputs | Fields | From bulk | Withheld | Cells per train | Pressure end, m |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Straight | 1191 | 1062 | 741 | 129 | 2–20 | 0.353–128 |
| Washed | 1191 | 1062 | 741 | 129 | 2–20 | 0.296–116 |

The [reference balances](coverage/mixed_handoffs_v1.csv), [other gases at 800 K](validation/supplements/mixed_supplies_v1/handoffs.csv)
and [other temperatures](validation/supplements/mixed_temperatures_v1/handoffs.csv) cover 36,006 experimental cells and
33,882 internal transfers. The largest reported gas or balance error bound is 3.15e-10.
At 10% exhaust, the largest changes relative to the standard field are 3.99e-05% in path,
0.000409% in width, 127% in peak Mach and
0.45% in volume mean temperature.
Both use the same air uptake and pressure loss assumptions. Agreement cannot validate the mixing length.
See the [individual trials](coverage/mixed_trials_v1.csv), [gas regions](coverage/mixed_regions_v1.csv)
and [measured pressures and widths](coverage/mixed.html). The additional gases have a
separate [trial and region record](validation/supplements/mixed_supplies_v1/README.md).

#### What changes when the reservoir gets hotter?

The [supply guide](coverage/supply.html) and [temperature table](coverage/mixed_temperatures_v1.csv) match nozzle, atmosphere,
gas and wind at 500, 800 and 1,500 K. The last columns give the median percentage change from
500 to 1,500 K among settings with an experimental field at all three temperatures. Width is
the maximum diameter normal to the curved or straight path. The gas columns use a 10% cutoff.

| γ | Shape | Matched | All three | Same count | Pressure end | Gas path | Gas width |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.2 | Straight | 136 | 121 | 121 | -17.6% | -39.7% | -27.3% |
| 1.2 | Washed | 136 | 121 | 121 | -19.1% | -32.0% | -25.5% |
| 1.4 | Straight | 125 | 123 | 123 | -17.7% | -40.4% | -32.0% |
| 1.4 | Washed | 125 | 123 | 123 | -18.1% | -30.3% | -30.2% |
| 1.67 | Straight | 136 | 110 | 110 | -17.7% | -40.8% | -34.7% |
| 1.67 | Washed | 136 | 110 | 110 | -17.4% | -29.5% | -32.7% |

Exit Mach and pressure ratio are unchanged in this perfect gas experiment. The inlet fluxes,
wind response, physical pressure length and mixed gas properties are recalculated at each supply.

#### Does solving more of the first cycle restore the two cone calculations?

The [longer entrance check](validation/supplements/mixed_cones_v1/README.md) repeats both cone failures
at two later transfers from the two-dimensional inlet to the downstream solver. The two settings
are diagnostics chosen after the original sweep. They add no coverage credit.

| Cone | Trials to decay | Cells across trials | Still path to decay | 50 m/s path to decay |
| --- | ---: | ---: | ---: | ---: |
| [9∶1 at 10 kPa](coverage/local.html#cone-9-15/pa-10000/pressure/still/extended) | 15 / 15 | 16–19 | 13.18 m | 11.77 m |
| [4∶1 at 10 km](coverage/local.html#cone-4-15/alt-10/pressure/still/extended) | 15 / 15 | 17–19 | 7.75 m | 6.56 m |

Paths use the 32-ring solution at the first of the two transfers. The exhaust extends farther.

#### How far outside the moderate pressure range can the calculation continue?

The [outer pressure study](validation/supplements/mixed_extremes_v1/README.md) covers the other
207 supersonic continuum launches that need a pressure adjustment at γ = 1.4 and 800 K.
The [direct inlet study](validation/supplements/sonic_extremes_v1/README.md) adds 14 choked exits.
The actual exit pressure is below ¼ or above 4 times ambient. Each launch has a nominal
and a delayed inlet test. Each subsequent trial requires every earlier check to pass.
Of 2,210 planned trials, 1,354 ran across [supersonic](validation/supplements/mixed_extremes_v1/settings.csv)
and [choked](validation/supplements/sonic_extremes_v1/settings.csv) controls
and 856 remained unattempted. The same pressure solution drives both wind calculations.

The table counts original attempts once per launch. The two required checks always run.
A stop at trial ten leaves a complete history and no supported pressure train.

| Exit | Trials run | Failed at 1 or 2 | Failed at 3–9 | Failed at 10 | Passed all ten |
| --- | ---: | ---: | ---: | ---: | ---: |
| Supersonic | 1,326 | 78 | 49 | 21 | 59 |
| Sonic | 28 | 14 | 0 | 0 | 0 |

The four outcome columns count launches. A failure at both initial checks counts once.

The [startup study](validation/supplements/mixed_ramp_v1/README.md) repeated 106 inlets after numerical stops.
It ran 613 more trials and 28 slower starts.
The forward ramp added 14 still-air fields. After a reversing contact,
the [two-sided iteration](validation/supplements/mixed_contact_v1/README.md) tested 44 of these launches again.
This required 192 trials and 0 slower starts.
It added 0 more still-air fields. Both starts must reproduce the count and endpoints on two grids.
The original attempts stay in the record. Each physical launch has one row per wind.

The [longer march](validation/supplements/mixed_march_v1/README.md) repeated 36 launches
after a step limit. Of 356 pressure trials and
48 slower starts, 24 launches supplied a new still-air field.
The limit increased from 75,000 to 300,000 accepted steps. The decay test and 64-cycle limit stayed fixed.

The [inlet restart](validation/supplements/mixed_restart_v1/README.md) covers 19 unresolved launches.
The run includes 141 trials, 3
slower starts and 258 comparisons with earlier results.
0 more still-air fields qualify.

The [64-ring continuation](validation/supplements/mixed_march_tail_v1/README.md) repeats
9 launches with a 900,000-step ceiling. Of 90 pressure trials
and 18 slower starts, 9 more
launches have a still-air field. Both previous step limits are checked.

| Pressure mismatch | Launches | All ten pass | Still fields | Curved fields | From bulk |
| --- | ---: | ---: | ---: | ---: | ---: |
| Overexpanded | 40 | 10 | 10 | 10 | 20 |
| Underexpanded | 167 | 96 | 96 | 96 | 184 |
| Choked | 14 | 0 | 0 | 0 | 0 |

First reasons for stopping by launch include 47 `axial-sonic-limit`, 46 `invalid-volume`, 10 `outlet-check`, 8 `contact`, 3 `step-limit`, 1 `iteration-limit`.

These are alternate pressure calculations at existing settings. A stop leaves the physical cell count unknown.

#### How much of a choked plume can we resolve from the nozzle face?

The [direct inlet comparison](coverage/sonic_face.html) starts at Mach 1 with no prescribed expansion.
These controls already have a bulk size in the guide. They have exit pressure above ambient and at most
four times ambient. The [table](coverage/sonic_face_v1.csv) also gives the three assumed expansions.
Use the [matrix](coverage/index.html#inlet) to find these tests by nozzle and atmosphere.

| Shape | Inputs | Fields | Withheld | Cells per train | Pressure end, m |
| --- | ---: | ---: | ---: | ---: | ---: |
| Straight | 30 | 15 | 15 | 13–21 | 0.243–3.31 |
| Washed | 62 | 29 | 33 | 13–21 | 0.183–2.41 |

This adds 860 experimental cells with 816 interior handoffs to inspect.
Ranges span all ten pressure checks for admitted fields. Missing fields keep the original bulk estimate.
Separately, 7 of 9 cold-jet settings with measurements
meet the [conditions for comparing early spacing](validation/supplements/sonic_face_v1/README.md).
Those measurements do not test wind, late pressure decay or full plume dimensions.

The [60,000-iteration repeat](coverage/sonic_continuation_v1.csv) covers 20 existing guide cases.
It gives 20 additional fields with 330 cycles.
The separate cold-jet comparison now admits 9 of 9 measured settings.
The [longer entrance](coverage/sonic_entrance_v1.csv) gives 16 of 28 more fields.
These add 320 cycles. Across all three calculations,
80 of 92 guide controls have a direct Mach 1 result.
Of these, 0 fields use the
[two-sided startup](validation/supplements/sonic_contact_v1/README.md) with repeatability checks.
Another 0 fields use the
[4.5 diameter handoff](validation/supplements/sonic_transfer_v1/README.md).
Count each setting once. Transferring to downstream marching at a different point changes the calculation.

#### What changes in a following stream?

The [four-way comparison](coverage/coflow.html) keeps the reference supply at 800 K, 2,026,500 Pa and γ = 1.4.
It covers 21 nozzle designs and 21 atmospheric settings. The [matrix](coverage/index.html#coflow) counts only
the additional flows at 50 m/s along the nozzle axis. The two corresponding controls use zero axial air speed.
All four [region sizes and gas properties](coverage/coflow_sizes_v1.csv) use the same 369 coupled sources.
The other 72 settings show only the initial expansion in thin air or vacuum.

| Additional stream | Inputs | Trains | Bulk | No train needed | Median 10% path change | 10% width change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Along only | 369 | 49 | 298 | 22 | +23.7% | -13.4% |
| Along and across | 369 | 49 | 298 | 22 | +38.0% | -13.0% |

The added air changes advection and entrainment. Reference pressure cycles retain their original amplitudes.
There are 1,652 [cells](coverage/coflow_handoffs_v1.csv) with 1,554 shared internal faces.
The [pressure trials](coverage/coflow_pressure_v1.csv) report the distance to decay for each coupled path.
A bulk estimate withholds the cell count. The [recovery distances](coverage/coflow_cases_v1.csv) separate
the final Mach 1 crossing from thermal, velocity and concentration limits. The [regional inventory](coverage/coflow_regions_v1.csv)
includes both partitions. Add one partition at a time. The [Sandia comparison](validation/supplements/sandia_coflow_v1/README.md)
shows excess centerline concentration and a change in sign of the width error. Longer tails are unverified.

#### How far does exhaust travel against the air?

For an aft-facing nozzle, a headwind on the vehicle travels **with** the exhaust. A relative wind from behind the
vehicle travels **against** it. The [axial comparison](coverage/counterflow.html) includes both directions and
zero axial wind at every reference setting, with and without 50 m/s of crosswind. Choose a source in
the [opposing-air matrix](coverage/index.html#opposed) to compare size, gas properties and cycle boundaries.

| Crosswind | Opposing speed | Early geometric cuts | Forward regions | 10% contour closed | 10% still open | Primary decay | All ten grids | Complete primary cycles | Bulk |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 m/s | 10 m/s | 0 | 369 | 349 | 20 | 49 | 49 | 826 | 298 |
| 0 m/s | 25 m/s | 0 | 369 | 254 | 115 | 49 | 49 | 826 | 298 |
| 0 m/s | 50 m/s | 0 | 369 | 0 | 369 | 49 | 49 | 826 | 298 |
| 0 m/s | 100 m/s | 0 | 369 | 0 | 369 | 13 | 0 | 726 | 298 |
| 50 m/s | 10 m/s | 8 | 369 | 349 | 20 | 49 | 49 | 826 | 298 |
| 50 m/s | 25 m/s | 12 | 369 | 254 | 115 | 49 | 49 | 826 | 298 |
| 50 m/s | 50 m/s | 369 | 369 | 0 | 369 | 48 | 48 | 825 | 298 |
| 50 m/s | 100 m/s | 0 | 369 | 0 | 369 | 0 | 0 | 436 | 298 |

The [forward portions](coverage/counterflow_cases_v1.csv) stop by the section where mean axial speed equals opposing
speed. Open means the [10% region](coverage/counterflow_regions_v1.csv) still touches the last section. Even a
closed contour describes the forward branch only. An [interrupted train](coverage/counterflow_handoffs_v1.csv)
retains whole pressure cycles and has no reported shock endpoint. Bulk rows have no resolved cycle count.
Matched and subsonic cases have no external train in this model. Open expansions and vacuum retain no wind coupling.

The [combined wind](coverage/counterflow.html#round-9-0/under/50/2/50) can turn the jet too sharply to retain
unique sections. In those cases the solver stops early and rechecks the remaining gas. The crosswind contributes
lateral momentum. There is no zero of the vector impulse to report.

Without crosswind, in the [pressure checks](coverage/counterflow_pressure_v1.csv) every one of the 49 trains reaches decay on all
ten grids against 10, 25 and 50 m/s. Against 100 m/s, 29 trains have no grid that reaches decay before
the cut, and 20 have between one and nine. The 13 primary endpoints in that row lack a complete numerical
range. Any one of the ten trials that ends beyond the forward cut prevents reporting that range.

For [four other jets](coverage/counter_profiles.html), the default model retains too much tracer on the axis.
Of 138 concentration readings fully inside the comparison interval, 88 lie below the lowest value the model
allows there. Changing how rapidly the jet takes in opposing water can move the cut but cannot reduce this
minimum. The [check](validation/supplements/tsunoda_counterflow_v1/README.md) uses water in a channel.
At four labelled [cross sections](coverage/counter_profiles.html#opposedWidths) in other water jets,
calculated 20% dye widths average 61% low. The observed widths all exceed the maximum width the model permits before the cut.

The formal zero of forward impulse lay farther downstream than the measured mean stagnation point at all 21
comparable [cold-jet observations](validation/supplements/bernero_counterflow_v1/README.md). The median absolute
difference was 22.1%. Even the earlier speed cut exceeded two measurements. In a
separate [photographic study](validation/supplements/margason_counterflow_v1/README.md), the momentum distance
was longer than four visible wakes and shorter than three. Keep the observations separate. Pressure feedback,
recirculation and wake geometry remain open issues. The forward field has no final length in opposing air.

Use **Inspect in 3D** for [colored wind regions](full_plumes.md#inspect-the-gas-in-three-dimensions). The files
keep the 86 partial segments separate from the 14,377 complete cycles across all winds. The
[binary mesh checks](coverage/counterflow_meshes_v1.json) compare both partitions with the solver volumes.

With 50 m/s across the jet, the only primary train interrupted at −50 m/s is the
[round 9∶1 at 20 km](coverage/counterflow.html#round-9-0/alt-20/50/2/50). At −100 m/s no trial reaches
decay before its cut. The [eight angled jets](validation/supplements/margason_counterflow_v1/oblique_comparison.csv)
show why the last center and the upstream edge are different measurements. In panel 15c the retained gas
reaches 3.29 diameters upstream and the photographed water spray reaches about six.

#### Can crosswind carry the jet past its furthest axial reach?

With 50 m/s across the jet, [follow the turn](coverage/turnback.html#round-9-0/under/25/0/1) separately
from the forward comparison. The transverse momentum remains positive even when the axial component
passes through zero. Keep an endpoint only after pressure transfer, section separation and the local
mixing checks. A truly head-on stream has no such continuation. This free plume excludes obstacles,
recirculating wakes and pressure feedback.

| Against exhaust | Mixing endpoints | Overlap risk | Active core | Reverse flow risk in a ring |
| --- | ---: | ---: | ---: | ---: |
| 10 m/s | 361 | 8 | 0 | 0 |
| 25 m/s | 357 | 12 | 0 | 0 |
| 50 m/s | 0 | 369 | 0 | 0 |
| 100 m/s | 0 | 335 | 22 | 12 |

[Cases](coverage/turnback_cases_v1.csv) · [Gas regions](coverage/turnback_regions_v1.csv) ·
[Cell balances](coverage/turnback_handoffs_v1.csv) · [Pressure tests](coverage/turnback_pressure_v1.csv) ·
[Layer resolutions](coverage/turnback_resolution_v1.csv) · [Mesh checks](coverage/turnback_meshes_v1.json)

#### How much of each alternative pressure train fits?

The [signed inlet study](coverage/signed_inlets.html) repeats all 18 winds at 232 settings with a
conditional pressure inlet. Compare the same 32-ring train with and without axial wind. The trial range
requires all 10 checks, or all 15 for the extended inlet. The added column counts complete trial sets
where the standard calculation gives a bulk estimate. These rows supplement the standard counts.
The [gas table](validation/supplements/signed_inlets_v1/regions.csv) preserves each cell and any
unfinished interval at the cut. Join it to [each wind](validation/supplements/signed_inlets_v1/cases.csv)
using the input digest. A failed turn has no gas rows.

| Across (m/s) | Against (m/s) | Settings | 10% closed before cut | Primary decay | All checks | Added | Turns to mixing limits |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 10 | 232 | 232 | 232 | 232 | 183 | — |
| 0 | 25 | 232 | 207 | 232 | 232 | 183 | — |
| 0 | 50 | 232 | 0 | 232 | 232 | 183 | — |
| 0 | 100 | 232 | 0 | 28 | 21 | 7 | — |
| 50 | 10 | 232 | 232 | 232 | 232 | 183 | 232 |
| 50 | 25 | 232 | 207 | 232 | 232 | 183 | 232 |
| 50 | 50 | 232 | 0 | 190 | 175 | 126 | 0 |
| 50 | 100 | 232 | 0 | 0 | 0 | 0 | 0 |

The turn is a separate calculation. The other columns describe the forward portion.
A missing decay distance means that the field ended first. No backward wake is drawn in direct opposition.

#### Wind from ahead, across and behind a moving nozzle

The [direction sweep](coverage/wind_angles.html) holds the wind speed above ground fixed and changes its
bearing from 0° at the nose to 180° at the tail. The axial component relative to the nozzle equals the
vehicle speed plus wind speed times the cosine of the bearing. Only a negative result opposes the jet.

The sweep uses 9 nozzle and atmosphere settings. The round 9∶1 underexpanded case uses 1° steps,
the others 5°. The 4∶1 sea-level case uses the experimental pressure inlet. Each bearing counts once.
A permitted turn takes precedence. A forward cut can still contain the entire 10% region. Held means
no usable section pair. The last column counts primary trains with all numerical checks through decay.

| Vehicle (m/s) | Wind (m/s) | Bearings | Mixing limits | Forward only | Held | Closed at 10% | Turns accepted / tried | All checks / trains |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 25 | 477 | 346 | 131 | 0 | 456 | 103 / 225 | 366 / 366 |
| 0 | 30 | 477 | 345 | 132 | 0 | 410 | 102 / 225 | 366 / 366 |
| 0 | 50 | 477 | 341 | 136 | 0 | 341 | 98 / 225 | 366 / 366 |
| 0 | 100 | 477 | 321 | 141 | 15 | 321 | 86 / 225 | 258 / 366 |
| 30 | 25 | 477 | 477 | 0 | 0 | 477 | 0 / 0 | 366 / 366 |
| 30 | 30 | 477 | 477 | 0 | 0 | 477 | 0 / 0 | 366 / 366 |
| 30 | 50 | 477 | 413 | 64 | 0 | 470 | 78 / 133 | 366 / 366 |
| 30 | 100 | 477 | 348 | 105 | 24 | 348 | 84 / 184 | 364 / 366 |

An accepted extension can finish mixing before the center turns. Counts describe the sampled angles only.
The free plume ignores body contact, wake flow and recirculation. See the
[calculation and control checks](validation/supplements/wind_angles_v1/README.md).

#### Moving nozzle across the full 21 × 21 guide

The vehicle travels at 30 m/s. Compare the [standard guide](coverage/vehicle_standard.html) with
[additional pressure trains](coverage/vehicle_combined.html). The second view replaces a bulk estimate only
where a conditional inlet gives a train. Each row counts 369 wind inputs once. Another 72 settings have
expansion windows only. The two guides are alternatives and their counts must stay separate.

| Ground wind, m/s | From | Axial, m/s | Across, m/s | Mixing ends | Forward cuts | No field | Closed 10% | Checked trains, standard / combined |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 20 | ahead | 50 | 0 | 369 | 0 | 0 | 369 | 49 / 232 |
| 20 | across | 30 | 20 | 369 | 0 | 0 | 369 | 49 / 232 |
| 20 | behind | 10 | 0 | 369 | 0 | 0 | 369 | 49 / 232 |
| 30 | ahead | 60 | 0 | 369 | 0 | 0 | 369 | 49 / 232 |
| 30 | across | 30 | 30 | 369 | 0 | 0 | 369 | 49 / 232 |
| 30 | behind | 0 | 0 | 369 | 0 | 0 | 369 | 49 / 232 |
| 80 | ahead | 110 | 0 | 361 | 0 | 8 | 361 | 49 / 232 |
| 80 | across | 30 | 80 | 361 | 0 | 8 | 361 | 49 / 232 |
| 80 | behind | -50 | 0 | 0 | 369 | 0 | 0 | 49 / 232 |

| Pressure treatment | Complete cells | Largest transfer error | Largest flow error | Largest gas error |
| --- | ---: | ---: | ---: | ---: |
| Standard | 7,434 | 1e-11 | 1e-11 | 1e-11 |
| Combined | 38,232 | 8.629401e-11 | 1.4408892e-10 | 1e-11 |

Errors are relative bounds. Transfers compare the two faces of each pressure cell, including the mixed layer.
The flow check covers the retained plume. The gas check verifies the occupied states. Neither measures experimental accuracy.
The [speed map](coverage/rear_wind.html) compares the cut to both the pressure and concentration boundaries.
Checked trains reach decay on every pressure trial before any forward cut. Full-length and
10% lengths remain empty at unresolved endpoints. Compare [standard sizes](coverage/vehicle_standard_v1.csv),
[combined sizes](coverage/vehicle_combined_v1.csv) and the separate [weak-jet sensitivity runs](coverage/vehicle_limits_v1.csv).
The [method and limitations](full_plumes.md#moving-vehicle-across-the-sizing-guide) explain the retained gas.

#### Direct opposition in water

The [two-way comparison](coverage/return_flow.html) includes 187 dye fields and 935 selections.
Of these, 270 still cross a boundary. The [mesh test](validation/supplements/opposed_return_v1/mesh_checks.json)
checks 1,870 full and half solids. The pressure calculation covers both flow directions.
The [cold measurements](validation/supplements/opposed_return_v1/README.md) remain outside the gas counts.

At fixed effective Re = 64 the calculation overshoots 21 of 22 measured stopping positions.
On the fine grid with a prescribed penetration, 2 of 6 labelled 20% contours vanish.
Mean absolute relative width error is 42.7%. Keep the hot-gas return open under WP3-W.

#### Where do local gas conditions hold?

The [gas sections](coverage/local.html) cover the 21 designs and 21 atmospheric settings at 800 K and γ = 1.4.
There are 1,548 standard fields, including the last retained window in thin air or vacuum.
An additional 492 moderate and 424 large pressure mismatch solutions
and 4 direct Mach 1 fields show the effect of changing the pressure calculation.
These choices reuse the same nozzle and atmospheric settings. The extended cone views are
listed separately above and excluded from all counts here. The [wind comparison](validation/supplements/inlet_winds_v1/README.md)
tests both additional wind vectors for every retained experimental pressure solution.

Of 22,107 [local selections](coverage/local_v1.csv), 18,526 include gas with positive volume.
In 2,491 the gas occupies more than one stretch of the path. A missing interval adds no volume.
The [pocket table](coverage/pockets_v1.csv) has 59,892 connected volumes across the selections.
In 3,515 selections there is more than one pocket. Two pockets may overlap in axial extent.
An empty selection can be a valid result. Vacuum has no relative pressure or temperature comparison.
Check the modeled pressures before interpreting an absence of high pressure gas in a bulk field.

### How large are the modeled plumes?

[Compare sizes and gas properties](coverage/sizes.html) · [Operating points by region](coverage/plume_estimates_v1.csv)

Across 9,732 distinct settings there are 956 repeated trains. On the 64-ring grid they contain
15,898 complete pressure cycles, from 4 to 20 per train. Counts change across the ten trials for
804 trains. All ten reach the pressure threshold in every train listed here.

The table covers 7,826 endpoints, including 5,954 bulk estimates with unresolved shocks. Each
entry gives the minimum, median and maximum over the sampled conditions, in metres. The still
and wind populations have different operating points. Use paired rows in the size guide to
isolate wind.

| Wind | Region | Runs | Path to last section (m) | Maximum width (m) |
| --- | --- | ---: | ---: | ---: |
| Still | Whole plume | 3,641 | 19.39 / 607 / 166,216 | 7.111 / 223.8 / 61,163 |
| Still | ≥ 50% exhaust | 3,641 | 0.4585 / 12.39 / 3,421 | 0.0396 / 1.01 / 254.3 |
| Still | ≥ 10% exhaust | 3,641 | 2.025 / 56.62 / 16,749 | 0.1562 / 4.589 / 1,288 |
| Still | ≥ 5% exhaust | 3,641 | 3.955 / 112.8 / 33,357 | 0.2985 / 8.856 / 2,520 |
| Still | ≥ 1% exhaust | 3,641 | 19.39 / 560.7 / 166,216 | 1.434 / 41.88 / 12,297 |
| Crosswind | Whole plume | 4,185 | 10.93 / 268.8 / 74,782 | 0.9956 / 36.64 / 12,312 |
| Crosswind | ≥ 50% exhaust | 4,185 | 0.1476 / 6.991 / 2,681 | 0.03965 / 0.9202 / 254.6 |
| Crosswind | ≥ 10% exhaust | 4,185 | 0.6054 / 20.8 / 7,757 | 0.1424 / 3.504 / 1,260 |
| Crosswind | ≥ 5% exhaust | 4,185 | 1.259 / 37.37 / 12,577 | 0.2225 / 6.159 / 2,275 |
| Crosswind | ≥ 1% exhaust | 4,185 | 10.93 / 240.7 / 74,782 | 0.5051 / 17.46 / 6,157 |

The guide uses 128 mixed rings with boundaries at all four exhaust fractions and 1,281 requested
tail stations. The gas study shows these aligned measurements. The original geometry viewer
retains its 32-ring mixing profile. The original study uses seven pressure trials. The guide
also requires three finer trials for trains. The guide preserves all open windows and rejected
turns outside the size ranges. These are sample ranges under chosen mixing limits. They carry no
probability or qualification claim.

#### What changes with nozzle geometry or altitude?

Each pair shows **still air / 50 m/s wind**. The reservoir is at 2.0265 MPa and 800 K, γ is 1.4
and the throat is 0.01 m². Whole is the path to all three mixing limits. The other columns
describe gas containing at least 10% exhaust by mass. Width is the greatest diameter normal to
the path. Temperature is a volume mean. Select either 10% size for the gas ranges and geometry.
The cell column spans all ten trials when supported.

**Hold air at 101,325 Pa and 300 K.** Each row changes the exit geometry. At 64∶1 the internal shock model gives a subsonic exit. It makes these contours equivalent at discharge.

| Nozzle | Exit Ø (m) | Whole (m) | 10% path × width (m) | 10% T (K) | 10% peak Mach | Cells |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Converging | 0.1128 | 158.7 / 73.22 | [16.27 × 1.272](coverage/sizes.html#T2-sonic-G2-P1-still?min=10) / [6.882 × 1.239](coverage/sizes.html#T2-sonic-G2-P1-wind?min=10) | 366.5 / 372.3 | 2.6 / 2.6 | Bulk |
| Parallel · 1.094∶1 | 0.118 | 156.6 / 71.62 | [16.03 × 1.255](coverage/sizes.html#T2-roundM136-G2-P1-still?min=10) / [6.889 × 1.224](coverage/sizes.html#T2-roundM136-G2-P1-wind?min=10) | 365.8 / 371.3 | 2.6 / 2.6 | Bulk |
| Parallel · 1.275∶1 | 0.1274 | 154.1 / 69.77 | [15.75 × 1.235](coverage/sizes.html#T2-roundM163-G2-P1-still?min=10) / [6.895 × 1.206](coverage/sizes.html#T2-roundM163-G2-P1-wind?min=10) | 364.9 / 370.2 | 2.6 / 2.6 | Bulk |
| Parallel · 1.6875∶1 | 0.1466 | 151.2 / 67.66 | [15.41 × 1.211](coverage/sizes.html#T2-roundM200-G2-P1-still?min=10) / [6.899 × 1.185](coverage/sizes.html#T2-roundM200-G2-P1-wind?min=10) | 363.8 / 368.7 | 2.6 / 2.6 | Bulk |
| Parallel · 2.0409∶1 | 0.1612 | 150 / 66.83 | [15.28 × 1.201](coverage/sizes.html#T2-roundM222-G2-P1-still?min=10) / [6.899 × 1.176](coverage/sizes.html#T2-roundM222-G2-P1-wind?min=10) | 363.4 / 368.1 | 2.6 / 2.6 | Bulk |
| Parallel · 4∶1 | 0.2257 | 149.9 / 66.75 | [15.26 × 1.201](coverage/sizes.html#T2-A1-G2-P1-still?min=10) / [6.899 × 1.176](coverage/sizes.html#T2-A1-G2-P1-wind?min=10) | 363.3 / 368.0 | 2.94 / 2.94 | Bulk |
| Bell · 4∶1 | 0.2257 | 150.1 / 66.87 | [15.28 × 1.202](coverage/sizes.html#T2-bell4-G2-P1-still?min=10) / [6.899 × 1.177](coverage/sizes.html#T2-bell4-G2-P1-wind?min=10) | 363.4 / 368.0 | 2.94 / 2.94 | Bulk |
| Cone 7.5° · 4∶1 | 0.2257 | 150.3 / 67 | [15.3 × 1.204](coverage/sizes.html#T2-slender-G2-P1-still?min=10) / [6.899 × 1.178](coverage/sizes.html#T2-slender-G2-P1-wind?min=10) | 363.4 / 368.1 | 2.94 / 2.94 | Bulk |
| Cone 15° · 4∶1 | 0.2257 | 151.3 / 67.77 | [15.43 × 1.212](coverage/sizes.html#T2-cone-G2-P1-still?min=10) / [6.899 × 1.186](coverage/sizes.html#T2-cone-G2-P1-wind?min=10) | 363.9 / 368.7 | 2.92 / 2.92 | Bulk |
| Parallel · 9∶1 | 0.3385 | 160.6 / 74.71 | [16.49 × 1.288](coverage/sizes.html#geometry-2-pressure-1-still?min=10) / [6.875 × 1.252](coverage/sizes.html#geometry-2-pressure-1-wind?min=10) | 367.0 / 372.7 | 3.81 / 3.81 | Bulk |
| Bell · 9∶1 | 0.3385 | 160.8 / 74.88 | [16.52 × 1.29](coverage/sizes.html#T2-bell-G2-P1-still?min=10) / [6.874 × 1.254](coverage/sizes.html#T2-bell-G2-P1-wind?min=10) | 367.0 / 372.8 | 3.8 / 3.8 | Bulk |
| Cone 7.5° · 9∶1 | 0.3385 | 161 / 75.07 | [16.55 × 1.292](coverage/sizes.html#T2-slender9-G2-P1-still?min=10) / [6.873 × 1.256](coverage/sizes.html#T2-slender9-G2-P1-wind?min=10) | 367.1 / 372.9 | 3.8 / 3.8 | Bulk |
| Cone 15° · 9∶1 | 0.3385 | 162.5 / 76.17 | [16.7 × 1.303](coverage/sizes.html#T2-cone9-G2-P1-still?min=10) / [6.867 × 1.265](coverage/sizes.html#T2-cone9-G2-P1-wind?min=10) | 367.6 / 373.4 | 3.79 / 3.79 | Bulk |
| Parallel · 25∶1 | 0.5642 | 261.3 / 181 | [27.37 × 2.106](coverage/sizes.html#T2-A3-G2-P1-still?min=10) / [7.343 × 1.784](coverage/sizes.html#T2-A3-G2-P1-wind?min=10) | 379.1 / 383.0 | 5 / 5 | Bulk |
| Bell · 25∶1 | 0.5642 | 262.3 / 182.3 | [27.48 × 2.114](coverage/sizes.html#T2-bell25-G2-P1-still?min=10) / [7.361 × 1.787](coverage/sizes.html#T2-bell25-G2-P1-wind?min=10) | 379.1 / 383.0 | 5 / 5 | Bulk |
| Cone 7.5° · 25∶1 | 0.5642 | 263.4 / 183.8 | [27.59 × 2.123](coverage/sizes.html#T2-slender25-G2-P1-still?min=10) / [7.381 × 1.791](coverage/sizes.html#T2-slender25-G2-P1-wind?min=10) | 379.2 / 383.0 | 4.99 / 4.99 | Bulk |
| Cone 15° · 25∶1 | 0.5642 | 270 / 192.8 | [28.29 × 2.176](coverage/sizes.html#T2-cone25-G2-P1-still?min=10) / [7.509 × 1.813](coverage/sizes.html#T2-cone25-G2-P1-wind?min=10) | 379.4 / 383.0 | 4.98 / 4.98 | Bulk |
| Parallel · 64∶1 | 0.9027 | 460.1 / 548.7 | [48.32 × 3.712](coverage/sizes.html#T2-round64-G2-P1-still?min=10) / [14.92 × 2.099](coverage/sizes.html#T2-round64-G2-P1-wind?min=10) | 381.9 / 384.4 | 0.18 / 0.18 | 0 |
| Wide bell · 64∶1 | 0.9027 | 460.1 / 548.7 | [48.32 × 3.712](coverage/sizes.html#T2-wide-G2-P1-still?min=10) / [14.92 × 2.099](coverage/sizes.html#T2-wide-G2-P1-wind?min=10) | 381.9 / 384.4 | 0.18 / 0.18 | 0 |
| Cone 7.5° · 64∶1 | 0.9027 | 460.1 / 548.7 | [48.32 × 3.712](coverage/sizes.html#T2-slender64-G2-P1-still?min=10) / [14.92 × 2.099](coverage/sizes.html#T2-slender64-G2-P1-wind?min=10) | 381.9 / 384.4 | 0.18 / 0.18 | 0 |
| Cone 15° · 64∶1 | 0.9027 | 460.1 / 548.7 | [48.32 × 3.712](coverage/sizes.html#T2-cone64-G2-P1-still?min=10) / [14.92 × 2.099](coverage/sizes.html#T2-cone64-G2-P1-wind?min=10) | 381.9 / 384.4 | 0.18 / 0.18 | 0 |

**Hold the parallel 9∶1 nozzle fixed.** The local standard atmosphere sets both air temperature and pressure at each geopotential altitude. Each row is a separate uniform-air calculation.

| Altitude | Air (Pa) | Whole (m) | 10% path × width (m) | 10% T (K) | 10% peak Mach | Cells |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 km | 101,325 | 157.4 / 73.15 | [16.19 × 1.269](coverage/sizes.html#alt-round-00km-still?min=10) / [6.708 × 1.234](coverage/sizes.html#alt-round-00km-wind?min=10) | 357.1 / 363.1 | 3.81 / 3.81 | Bulk |
| 5 km | 54,020 | 187 / 82.21 | [19.09 × 1.531](coverage/sizes.html#alt-round-05km-still?min=10) / [8.598 × 1.501](coverage/sizes.html#alt-round-05km-wind?min=10) | 325.3 / 330.4 | 3.81 / 3.81 | Bulk |
| 10 km | 26,436 | 239.4 / 102.2 | [24.3 × 1.998](coverage/sizes.html#alt-round-10km-still?min=10) / [11.32 × 1.966](coverage/sizes.html#alt-round-10km-wind?min=10) | 295.1 / 300.0 | 3.81 / 3.81 | Bulk |
| 15 km | 12,045 | 342.1 / 144.2 | [34.53 × 2.867](coverage/sizes.html#alt-round-15km-still?min=10) / [16.43 × 2.825](coverage/sizes.html#alt-round-15km-wind?min=10) | 287.9 / 292.2 | 5.25 / 5.25 | 16–17 |
| 20 km cold | 5,475 | 502.6 / 210.8 | [50.56 × 4.211](coverage/sizes.html#alt-round-20km-still?min=10) / [24.3 × 4.151](coverage/sizes.html#alt-round-20km-wind?min=10) | 287.1 / 291.2 | 7.96 / 7.96 | 18–19 |
| 25 km scale | 2,511 | 747.4 / 313 | [75.02 × 6.238](coverage/sizes.html#alt-round-25km-still?min=10) / [36.31 × 6.151](coverage/sizes.html#alt-round-25km-wind?min=10) | 291.2 / 295.3 | 5.37 / 5.37 | Bulk |
| 30 km cold scale | 1,172 | 1,104 / 462.2 | [110.7 × 9.183](coverage/sizes.html#alt-round-30km-still?min=10) / [53.81 × 9.055](coverage/sizes.html#alt-round-30km-wind?min=10) | 295.3 / 299.2 | 6.09 / 6.09 | Bulk |
| 40 km cold scale | 277.5 | 2,384 / 1,000 | [238.3 × 19.52](coverage/sizes.html#alt-round-40km-still?min=10) / [117.2 × 19.25](coverage/sizes.html#alt-round-40km-wind?min=10) | 315.7 / 319.2 | 7.65 / 7.65 | Bulk |
| 50 km cold scale | 75.94 | 4,730 / 1,988 | [472 × 38.31](coverage/sizes.html#alt-round-50km-still?min=10) / [233.7 × 37.77](coverage/sizes.html#alt-round-50km-wind?min=10) | 332.2 / 335.4 | 9.33 / 9.33 | Bulk |
| 60 km cold scale | 20.31 | 8,712 / 3,652 | [871 × 71.56](coverage/sizes.html#alt-round-60km-still?min=10) / [427.5 × 70.56](coverage/sizes.html#alt-round-60km-wind?min=10) | 310.9 / 314.6 | 11.4 / 11.4 | Bulk |
| 70 km cold scale | 4.634 | 17,172 / 7,174 | [1,722 × 143.8](coverage/sizes.html#alt-round-70km-still?min=10) / [834.8 × 141.8](coverage/sizes.html#alt-round-70km-wind?min=10) | 287.4 / 291.5 | 14.1 / 14.1 | Bulk |
| 80 km | 0.8863 | — / — | [Open](coverage/sizes.html#alt-round-80km-still) / [Open](coverage/sizes.html#alt-round-80km-wind) | — / — | — / — | Open |

Bulk means unresolved pressure waves. Zero means no external train. Open shows only initial
expansion. Cold flags gas below 100 K. Scale flags a size greater than 10% of the local
atmospheric scale height. Either flag calls for caution with both the dimensions and the gas
properties.

#### Same nozzle and atmosphere at two wind speeds

Among 3,992 settings without either model caution, 1,573 pairs have both still air and a 50 m/s
crosswind. In 1,181 pairs the near field is a bulk estimate. Each percentage compares wind with
still air for the same source, then takes the median over sources. The temperature columns give
medians of volume-weighted means.

| Local exhaust | Path in wind / still | Width in wind / still | Volume in wind / still | Still (K) | Wind (K) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Whole plume | 45.5% | 19.6% | 2.9% | 300.6 | 301.7 |
| ≥ 50% | 72.3% | 100.1% | 73.3% | 455.4 | 452.8 |
| ≥ 10% | 44.6% | 98.0% | 37.6% | 362.7 | 367.0 |
| ≥ 5% | 37.0% | 90.7% | 26.0% | 326.3 | 331.1 |
| ≥ 1% | 44.1% | 50.7% | 11.9% | 304.9 | 305.5 |

The filters exclude runs with gas below 100 K or a length or width greater than 10% of the local
scale height. The pairs use the same entrainment assumptions. Varying the crosswind coefficient
alone can change the size substantially.

#### Separate the effects of temperature and heat capacity

[Compare nozzles, atmospheres and gases](coverage/gas.html) · [Seven-trial runs](coverage/gas_cases_v1.csv) · [Original regions](coverage/gas_regions_v1.csv) · [Original trials](coverage/gas_pressure_v1.csv)

The controlled comparison has 7,749 settings. It adds 6,822 to the guide and repeats 927
existing controls. At each nozzle and atmosphere it varies the ratio of specific heats and
reservoir temperature independently. Throat area is 0.01 m², reservoir pressure is 2.0265 MPa
and molar mass is 28.9647 g/mol. The three nozzle-relative back pressures use the ideal exit at
γ = 1.4 for all nine combinations.

Of these settings, 798 show repeated cells, 334 require no external train and 5,502 use a bulk adjustment. There are 1,107 launch windows and 8 turns without a single-valued field.

For a like-for-like comparison, keep a nozzle and atmosphere only when all nine gas settings
reach a mixing endpoint in both winds and pass both temperature and scale screens. Each entry is
a median over this same set of pairs. Sizes and volume means refer to the region with at least
10% local exhaust. The train column counts individual runs, including both winds.

| γ | Reservoir (K) | Pairs | Path still / wind (m) | Width still / wind (m) | Mean T still / wind (K) | Trains |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.2 | 500 | 56 | 19.05 / 7.73 | 1.46 / 1.404 | 336.9 / 338.8 | 22 |
| 1.2 | 800 | 56 | 15.34 / 6.551 | 1.252 / 1.224 | 402.1 / 408.9 | 22 |
| 1.2 | 1,500 | 56 | 11.57 / 5.232 | 1.065 / 1.052 | 564.3 / 579.6 | 22 |
| 1.4 | 500 | 56 | 19.74 / 8.06 | 1.49 / 1.429 | 321.2 / 322 | 16 |
| 1.4 | 800 | 56 | 15.86 / 6.899 | 1.245 / 1.213 | 361.8 / 365.9 | 16 |
| 1.4 | 1,500 | 56 | 11.91 / 5.614 | 1.015 / 1.002 | 462.3 / 476.8 | 16 |
| 1.67 | 500 | 56 | 20.6 / 8.359 | 1.552 / 1.483 | 314.6 / 314.9 | 4 |
| 1.67 | 800 | 56 | 16.52 / 7.186 | 1.278 / 1.243 | 344 / 346.8 | 4 |
| 1.67 | 1,500 | 56 | 12.35 / 5.894 | 1.016 / 1.002 | 416.3 / 425.6 | 4 |

A change in γ can change the discharge branch or the pressure regime. These are constant-property gas comparisons with the same ambient gas. They do not simulate reacting exhaust.

### Seven-trial controls and sensitivity studies

The following three comparisons freeze the pressure treatment at seven trials to isolate each assumption.
For a train lost on refinement the guide uses the [replacement regions](coverage/refined_regions_v1.csv),
[recovery events](coverage/refined_mixing_v1.csv) and [air intake trials](coverage/refined_shear_v1.csv).
The [original survey](coverage/plume_sizes_v1.csv) retains its inputs and outcomes for comparison.

#### How much does the chosen endpoint matter?

The [recovery table](coverage/mixing_limits_v1.csv) has nine recovery events at each of 7,826
settings. Choose the last of three events to combine the exhaust, temperature and speed limits.
All 27 combinations use the same pressure treatment and one extended mixing calculation.
All extensions passed the numerical checks.

Each percentage is the median of per-setting ratios to the usual endpoint at 1%, 10 K and 20 m/s.
Widths are maxima across the entire retained plume. The table includes runs flagged for cold gas
or uniform-atmosphere extrapolation. These distances depend on the mixing model.

| Air | Exhaust | Temperature | Speed | Settings | Path | Width | Volume |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Still | 2.0% | 20 K | 40 m/s | 3,641 | 50.0% | 50.1% | 12.6% |
| Still | 1.0% | 10 K | 20 m/s | 3,641 | 100.0% | 100.0% | 100.0% |
| Still | 0.5% | 5 K | 10 m/s | 3,641 | 200.0% | 199.9% | 798.2% |
| Crosswind | 2.0% | 20 K | 40 m/s | 4,185 | 41.2% | 70.7% | 18.2% |
| Crosswind | 1.0% | 10 K | 20 m/s | 4,185 | 100.0% | 100.0% | 100.0% |
| Crosswind | 0.5% | 5 K | 10 m/s | 4,185 | 266.1% | 141.2% | 561.0% |

At the usual endpoint the last criterion is exhaust in 6,342, temperature in 1,484. Ties use the recorded precision. These alternatives add no new operating points.

#### How much does the rate of air intake matter?

Change only the shear coefficient from 0.060. The reference pressure march stays fixed.
Its distance along the mixed plume may change. The [rate comparison](coverage/round_jets.html)
shows why mass flow and velocity support different choices. This test measures sensitivity.
It cannot establish error bounds or calibrate hot jets.

Each change is the median of paired changes at the original operating points. The [full comparison](coverage/shear_sensitivity_v1.csv) includes all five regions and withheld turns.

| Air | Coefficient | Pairs | Withheld | Whole path | Whole width | ≥ 10% path | ≥ 10% width | ≥ 10% volume |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Still | 0.070 | 3,641 | 0 | -14.20% | +0.00% | -13.35% | +0.00% | -13.94% |
| Still | 0.075 | 3,641 | 0 | -19.88% | +0.00% | -18.69% | +0.00% | -19.50% |
| Wind | 0.070 | 4,185 | 0 | -0.37% | +0.00% | -3.55% | +0.00% | -2.42% |
| Wind | 0.075 | 4,185 | 0 | -0.54% | +0.00% | -5.23% | +0.00% | -3.63% |

#### How much do the pressure cells change the size?

[Compare both fields](coverage/pressure_adjustment_v1.csv) at the same discharge and wind,
with 128 aligned mixing rings and 1,281 tail stations. Each column gives the median of
100 × (bulk − train) / train. The temperature is the volume mean.
Peaks are over the indicated region. Each wind counts as a separate case.

**All seven trials reach decay** · 1,994 of 1,994 settings compared.

| Local exhaust | Path | Max width | Volume | Exhaust mass | Temperature | Peak pressure | Peak Mach |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Whole plume | ≈ 0% | ≈ 0% | ≈ 0% | ≈ 0% | ≈ 0% | -41.01% | -26.29% |
| ≥ 50% | -37.04% | +6.89% | +12.72% | +2.94% | +3.05% | -41.01% | -26.29% |
| ≥ 10% | ≈ 0% | ≈ 0% | -0.03% | +0.22% | +0.05% | -41.01% | -26.29% |
| ≥ 5% | ≈ 0% | ≈ 0% | -0.04% | +0.03% | +0.01% | -41.01% | -26.29% |
| ≥ 1% | ≈ 0% | ≈ 0% | ≈ 0% | ≈ 0% | ≈ 0% | -41.01% | -26.29% |

The largest absolute changes in whole path and width are 0.000% and 0.000%. For gas with ≥ 50% exhaust the path change ranges from -55.46% to +0.00%.

**Grids disagree** · 1,322 of 2,098 settings compared.

| Local exhaust | Path | Max width | Volume | Exhaust mass | Temperature | Peak pressure | Peak Mach |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Whole plume | ≈ 0% | ≈ 0% | ≈ 0% | ≈ 0% | ≈ 0% | -32.03% | -36.56% |
| ≥ 50% | -39.88% | +5.97% | +9.81% | +2.98% | +5.34% | -32.03% | -36.56% |
| ≥ 10% | ≈ 0% | ≈ 0% | -0.04% | +0.27% | +0.11% | -32.03% | -36.56% |
| ≥ 5% | ≈ 0% | ≈ 0% | -0.05% | +0.05% | +0.02% | -32.03% | -36.56% |
| ≥ 1% | ≈ 0% | ≈ 0% | ≈ 0% | ≈ 0% | ≈ 0% | -32.03% | -36.56% |

The largest absolute changes in whole path and width are 0.000% and 0.000%. For gas with ≥ 50% exhaust the path change ranges from -57.47% to +0.00%.

After transfer of the pure core, both fields use the same entrainment law, discharge and
event thresholds. When dilution controls the endpoint, similar final lengths follow from that choice.
For grid disagreement, only cases where the 64-ring trial reaches decay permit a comparison.
The original bulk decision stands. Neither comparison determines the error in real gas.

### Original sweep · Full plume dimensions and local gas properties

[Compare nozzles and atmospheres](coverage/full.html) · [Operating data](coverage/full_plumes_v1.csv) · [Size guide](coverage/sizes.html) · [Compare still air and wind](coverage/full.html#T2-A2-G2-under-wind?pair=10) · [Gas by region](coverage/full_regions_v1.csv) · [Sensitivity](coverage/full_sensitivity_v1.csv) · [Methods and limits](full_plumes.md)

**1,871 runs in 94 planning groups.** 436 reach pressure decay after repeated cells. 70 have
matched axial exits. Of the 223 usable subsonic exits, 54 are unchoked and 169 follow a modeled
internal shock. 850 have a separate bulk estimate with unresolved shocks. 267 only show a launch
window. 25 turns fail the unique-section check.

| Nozzle | Requested shape | Runs | Repeated cells | No external cells | Bulk estimate | Open window | Rejected |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Round exit | straight | 531 | 115 | 96 | 218 | 102 | 0 |
| Round exit | curved | 712 | 133 | 175 | 312 | 67 | 25 |
| Conical | straight | 204 | 47 | 6 | 115 | 36 | 0 |
| Conical | curved | 192 | 47 | 6 | 115 | 24 | 0 |
| Short bell | straight | 81 | 26 | 0 | 39 | 16 | 0 |
| Short bell | curved | 76 | 26 | 0 | 39 | 11 | 0 |
| Wide bell | straight | 39 | 21 | 5 | 6 | 7 | 0 |
| Wide bell | curved | 36 | 21 | 5 | 6 | 4 | 0 |

All seven pressure trials reach decay in the repeated-cell column. In 364 of those runs the
count changes with resolution. In 312 additional runs the grids disagree about reaching decay.
In 460 the axial sonic guard stops the march. Both groups stay in the bulk column. Failed trial
steps are retried at reduced spacing and counted per grid. The remaining 78 bulk runs start at a
choked circular opening and use a separate expansion.

Refinement withdraws 130 pressure endpoints that the first three grids would have reported. This
includes 30 that passed the first five. See the [pressure limits](coverage/pressure_limits.html)
for the 192-ring half-step and 256-ring checks. Of 436 surviving runs, 396 agree on count
between the 192 and 256 ring grids at the original step factor. The median spread in end
distance across all seven trials is 3.2% of the 64-ring length. The largest spread is
[58.2%](coverage/full.html#npr-roundM136-3-still). In 2 runs at least one grid stops on a
nonphysical state. Candidate lengths and failed grids remain in the operating data. The observed
range measures mesh sensitivity. It does not bound the physical error.

Each positive-pressure case pairs still air and a 50 m/s crosswind. The sea-level reservoir
study adds 1 and 5 m/s. In a rarefied atmosphere the wind row retains the straight launch only.
A vacuum has no wind partner. A window reports its retained length and width without a plume
endpoint.

**1,579 modeled endpoints** include the bulk estimates. After core transfer every mixed ring
must meet all three limits of 1% exhaust by mass, 10 K absolute temperature difference and 20
m/s speed relative to ambient. 418 of these estimates exceed a tenth of one atmospheric scale
height in length or diameter. Of the runs with endpoints, 536 have ideal-gas temperatures below
100 K. These warnings can overlap. The model omits stratification and phase changes.

| Example | Cells | Shock end | Thermal and speed limits | Mean 1% | Full path | Axial reach | Drift | Max 90% flow width | Max outer width |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [straight](coverage/full.html#T2-A2-G2-under-still) | 14 | 9.31 m | 203.08 m | 186.11 m | 368.45 m | 368.45 m | 0.00 m | 68.15 m | 135.99 m |
| [curved](coverage/full.html#T2-A2-G2-under-wind) | 14 | 8.46 m | 65.93 m | 67.89 m | 156.98 m | 49.16 m | 138.39 m | 24.60 m | 29.60 m |

The example uses a 0.01 m² throat, an area ratio of 9, γ = 1.4 and a 2.0265 MPa, 800 K
reservoir. The ambient is 14.45 kPa at 300 K. Distances to thresholds follow the curved or
straight axis.

#### Size at a specified concentration on the original 32-ring grid

These widths and volumes include only the rings containing at least the stated percentage of
exhaust by mass. Distance is the last occupied position along the path. The single broad rim
also includes more dilute gas.

| Minimum local exhaust | Still path | Still width | Still volume | 50 m/s path | Wind width | Wind volume |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50% | 9.31 m | 0.61 m | 1.22 m³ | 8.46 m | 0.61 m | 1.02 m³ |
| 10% | 37.10 m | 3.14 m | 155.29 m³ | 18.09 m | 3.12 m | 63.85 m³ |
| 5% | 74.43 m | 6.04 m | 1,148.37 m³ | 28.83 m | 5.54 m | 323.14 m³ |
| 1% | 368.45 m | 29.25 m | 132,321.40 m³ | 156.98 m | 15.28 m | 16,906.73 m³ |

The [wind-tunnel comparisons](coverage/crosswind.html) support using the projected width for
crosswind entrainment. The axis still penetrates too far on average. In 885 paired runs the
explorer also shows the earlier 0.30 coefficient. For this example the earlier assumption gives
491.2 m of path instead of 157.0 m. The difference measures model sensitivity, with no
statistical confidence level.

#### One fixed nozzle across altitude

The same nozzle and reservoir now use the atmosphere table. Select a path length to inspect that
run. Widths are maximum outer diameters. The 64-ring count is shown only after all seven trials
reach pressure decay. Cold marks a temperature below 100 K. Scale marks dimensions above a tenth
of a local scale height. Either caution can apply to just one member of the pair. Treat the
large lengths as extrapolations.

| km | Pa | K | Cells | Still path | Still width | 50 m/s path | Wind width | Drift | Caution |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 0 | 101325 | 288.1 | Bulk | [157.4 m](coverage/full.html#alt-round-00km-still) | 57.9 m | [73.2 m](coverage/full.html#alt-round-00km-wind) | 11.0 m | 67.2 m | — |
| 5 | 54019.9 | 255.7 | Bulk | [187.0 m](coverage/full.html#alt-round-05km-still) | 68.9 m | [82.2 m](coverage/full.html#alt-round-05km-wind) | 14.2 m | 73.9 m | — |
| 10 | 26436.3 | 223.2 | 17 | [239.4 m](coverage/full.html#alt-round-10km-still) | 88.3 m | [102.2 m](coverage/full.html#alt-round-10km-wind) | 18.9 m | 90.7 m | — |
| 15 | 12044.6 | 216.7 | 16 | [342.1 m](coverage/full.html#alt-round-15km-still) | 126.3 m | [144.2 m](coverage/full.html#alt-round-15km-wind) | 27.6 m | 127.2 m | — |
| 20 | 5474.89 | 216.7 | 19 | [502.6 m](coverage/full.html#alt-round-20km-still) | 185.6 m | [210.8 m](coverage/full.html#alt-round-20km-wind) | 41.0 m | 185.4 m | cold |
| 25 | 2511.02 | 221.7 | 20 | [747.4 m](coverage/full.html#alt-round-25km-still) | 276.1 m | [313.0 m](coverage/full.html#alt-round-25km-wind) | 61.2 m | 274.9 m | cold, scale |
| 30 | 1171.87 | 226.7 | Bulk | [1.10 km](coverage/full.html#alt-round-30km-still) | 407.9 m | [462.2 m](coverage/full.html#alt-round-30km-wind) | 90.5 m | 405.7 m | cold, scale |
| 40 | 277.522 | 251.1 | Bulk | [2.38 km](coverage/full.html#alt-round-40km-still) | 880.8 m | [1.00 km](coverage/full.html#alt-round-40km-wind) | 195.6 m | 877.0 m | cold, scale |
| 50 | 75.9448 | 270.6 | Bulk | [4.73 km](coverage/full.html#alt-round-50km-still) | 1.75 km | [1.99 km](coverage/full.html#alt-round-50km-wind) | 388.1 m | 1.74 km | cold, scale |
| 60 | 20.3143 | 245.4 | Bulk | [8.71 km](coverage/full.html#alt-round-60km-still) | 3.22 km | [3.65 km](coverage/full.html#alt-round-60km-wind) | 715.1 m | 3.20 km | cold, scale |
| 70 | 4.63422 | 217.4 | Bulk | [17.17 km](coverage/full.html#alt-round-70km-still) | 6.34 km | [7.17 km](coverage/full.html#alt-round-70km-wind) | 1.41 km | 6.29 km | cold, scale |
| 80 | 0.886279 | 196.7 | Window | [—](coverage/full.html#alt-round-80km-still) | — | [—](coverage/full.html#alt-round-80km-wind) | — | — | cold |

At every retained section the relative mass, exhaust, net momentum and total enthalpy errors are
bounded by 1e-11 after subtracting ambient imports. This checks the equations and
implementation. The 29 control runs vary wind, entrainment, core erosion, decay and endpoint
thresholds. The [pressure comparison](coverage/pressure.html) finds errors in peak positions and
amplitudes. The [mixing comparison](coverage/mixing.html) shows smaller errors on both still-air
surveys with radial states. The [turning comparison](coverage/crosswind.html#sonic) places 15 of
45 measured sonic-jet locations outside the rim. Plume widths and distant dilution need
independent measurements.

### Straight first-cell regions

**87 straight first-cell maps · 711 regions · 27 matched points without shock zones · 102 blocked points.**

[Sample the maps](coverage/regions.html) · [Clean polygons](coverage/regions_partition_v1.csv) · [Raw polygons](coverage/regions_v1.csv)

The clean maps cover 51 overexpanded and 36 underexpanded cases. All stop at one exploratory cell.

**0 overlapping maps and 0 maps with gaps after reconstruction.** The largest relative area discrepancy is `2.21e-16`.

The raw solver returned 627 polygons. 84 maps have overlapping interiors. 84 have gaps along the final compression.

Those gaps occupy 6.60% to 23.03% of the original axial/radial section inside the intended slipline.

### Pressure-matched straight and washed regions

**58 integral maps · 2,106 bulk regions.** The integral model uses the actual exit state from each matched nozzle. Each pair uses the same gas and entrainment.

[Explore swept regions](coverage/washed.html) · [Station states](coverage/washed_regions_v1.csv) · [Solver inputs](coverage/washed_inputs_v1.json)

| Shape | Matched exits | Wind along y | Regions |
| --- | ---: | ---: | ---: |
| Straight | 27 | 0 m/s | 891 |
| Curved / washed | 27 | 50 m/s | 891 |

Four prescribed-source controls cover still air, mirrored crosswind and an oblique 3D source. They stay outside the nozzle counts. The separate integral runs leave the original shock solver outcomes intact.

### First-cell and conservation checks

**8 of 12 local checks pass.** The [flow checks](coverage/first_cell_v1.csv) use synthetic inputs. They add no operating points or product approvals.

Each row gives the largest normalized cell residual. A pass also requires the applicable geometry, jump and transport checks. The four-triangle entropy wedge has a separate limit.

| Gate | Case | Source samples | Max residual | Limit | Local check |
| --- | --- | ---: | ---: | ---: | --- |
| WP3-A | Uniform axial first cell | 9 | 3.1e-13 | 1e-07 | pass |
| WP3-A | Uniform axial first cell | 17 | 3.1e-13 | 1e-07 | pass |
| WP3-A | Uniform axial first cell | 33 | 3.1e-13 | 1e-07 | pass |
| WP3-A | Weak reflected terminal | 9 | 8.916e-08 | 1e-07 | pass |
| WP3-A | Weak reflected terminal | 17 | 8.516e-08 | 1e-07 | pass |
| WP3-A | Weak reflected terminal | 33 | 7.453e-08 | 1e-07 | pass |
| WP3-B | Variable-entropy first wedge | 9 | 0.009694 | 0.01 | pass |
| WP3-B | Variable-entropy first wedge | 17 | 0.009972 | 0.01 | pass |
| WP3-B | Variable-entropy first wedge | 33 | 0.01011 | 0.01 | open |
| WP3-R | Three-cell reflected chain | 9 | 0.0002976 | 1e-07 | open |
| WP3-R | Three-cell reflected chain | 17 | 0.0003221 | 1e-07 | open |
| WP3-R | Three-cell reflected chain | 33 | 0.0003074 | 1e-07 | open |

The uniform first cell and the weak reflected terminal solve are separate references. At 33
samples the four original triangles miss their limit. Solving the centerline pressure on the
refined wedge brings the local and perimeter errors below 1%. Both handoffs in the reflected
chain carry state, but cells 2 and 3 fail the shock jump and flux audits. The downstream
mixed-regime boundary remains open. The full plume combines a separate annular launch and
entraining flow. Radial grid agreement screens the numerical stop. Pressure amplitudes,
crosswind shape and mixing distance are unqualified.

#### Can the first wedge conserve transverse momentum?

Compare the [same wedge meshes](coverage/wedge_balance_v1.csv) at four
refinements. Each step bisects the characteristic edges and solves
both halves of their compatibility equations. Interpolation alone can
reduce the largest local error while increasing the net transverse
momentum error on the perimeter.

| Samples | Triangles | Pressure treatment | Worst triangle | Net mass | Net axial momentum | Net transverse momentum | Net energy |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 33 | 16 | interpolated | 0.01137 | 0.007058 | 0.006205 | 0.01127 | 0.007058 |
| 33 | 16 | centerline | 0.009824 | 0.007058 | 0.006205 | 1e-11 | 0.007058 |
| 33 | 64 | interpolated | 0.007732 | 0.006708 | 0.005954 | 0.0127 | 0.006708 |
| 33 | 64 | centerline | 0.006267 | 0.006708 | 0.005954 | 1e-11 | 0.006708 |
| 33 | 256 | interpolated | 0.004451 | 0.006696 | 0.005952 | 0.01338 | 0.006696 |
| 33 | 256 | centerline | 0.003753 | 0.006696 | 0.005952 | 1e-11 | 0.006696 |
| 33 | 1,024 | interpolated | 0.002382 | 0.006734 | 0.005983 | 0.0137 | 0.006734 |
| 33 | 1,024 | centerline | 0.002078 | 0.006734 | 0.005983 | 1e-11 | 0.006734 |

The centerline calculation solves for the pressure needed to balance
transverse momentum. The correction varies quadratically across the
two triangles that touch the axis. It vanishes at the original nodes
and along every characteristic. Total pressure and flow direction
are fixed. Recompute the Mach number and independently audit all faces
and the complete perimeter. Values below 1e-11 appear at that floor.

Of 12 corrected cases, 12 meet 1% on both comparisons.
The nominal gate applies to individual triangles. The additional
perimeter test uses the same numerical threshold. Nonzero mass, axial
momentum and energy errors remain. The original four triangles keep
their own result. No refined field can supply a chain handoff here.

#### Which part of the reflected chain fails?

The [per-cell balances](coverage/reflected_balance_v1.csv) follow a separate planar test
through three cells. Each shock cell contains many small control polygons. The table
compares the largest imbalance in any polygon with that of the complete perimeter.
It uses a common total temperature and normalizes each equation by its own flux scale.
Shared faces must have opposite orientations and cancelling fluxes. The five-point
column changes only the reconstruction of the shock direction. It has no role in
the original acceptance check. Reported bounds have a floor of 1e-11.

| Samples | Cell | Jump | Five-point jump | Peak mass | Peak axial momentum | Peak transverse momentum | Peak energy | Worst net |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 9 | 1 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 |
| 9 | 2 | 5.26e-06 | 2.87e-07 | 0.000127 | 9.86e-05 | 0.000298 | 0.000127 | 1.84e-06 |
| 9 | 3 | 5.26e-06 | 2.87e-07 | 0.000127 | 9.86e-05 | 0.000298 | 0.000127 | 2.03e-06 |
| 17 | 1 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 |
| 17 | 2 | 1.32e-06 | 3.85e-08 | 0.000138 | 0.000107 | 0.000322 | 0.000138 | 5.18e-07 |
| 17 | 3 | 1.32e-06 | 3.85e-08 | 0.000138 | 0.000107 | 0.000322 | 0.000138 | 7.09e-07 |
| 33 | 1 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 |
| 33 | 2 | 3.29e-07 | 4.97e-09 | 0.000132 | 0.000103 | 0.000307 | 0.000132 | 1.88e-07 |
| 33 | 3 | 3.29e-07 | 4.97e-09 | 0.000132 | 0.000103 | 0.000307 | 0.000132 | 3.8e-07 |
| 65 | 1 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 | 1e-11 |
| 65 | 2 | 8.22e-08 | 6.32e-10 | 0.000114 | 8.9e-05 | 0.000266 | 0.000114 | 1.06e-07 |
| 65 | 3 | 8.22e-08 | 6.32e-10 | 0.000114 | 8.9e-05 | 0.000266 | 0.000114 | 2.98e-07 |

At 65 samples the five-point direction brings the maximum jump under 1e-8. The
largest local transverse momentum error in the two continued cells still exceeds
the 1e-7 polygon limit. It occurs beside the shock at the centerline. The 65-sample
calculation is an additional diagnostic. It leaves the count of twelve checks above
unchanged. This planar study does not qualify the circular plumes.

For the adjacent strip of 64 polygons, hold the perimeter loads and the original
flux scales fixed. The magnitude of each net load divided by the sum of the 64
local scales is a lower bound on the worst normalized error in that equation.
Shared faces cancel in the sum. In both continued cells the transverse bound
exceeds 4.6e-7. Substituting the upstream load only on the incident shock
raises it above 5.1e-7. The next check must vary the strip perimeter loads.
Both comparisons retain the original conservation gate.

### Shock-train continuation and decay (WP3-T)

At 64 rings, 75 of 87 mapped exits reach the pressure criterion (14–19 cells). 12 encounter the
axial sonic limit. The march carries 1,044 full cell interfaces. Relative mass, thrust and
energy errors stay at or below 1e-12 across all retained sections. At 32 and 64 rings, 42 of 75
completed cases agree on cell count. The stop reason changes for 3 exits.

[View the straight trains](coverage/train.html) · [Section audits by nozzle](coverage/train_march_v1.csv) · [Cell histories](coverage/train_cycles_v1.csv)

The annular march solves from the nozzle. Adjacent cells share one complete radial profile.
For decay, every ring must stay within 1% of ambient pressure for two complete cycles.
The sonic guard leaves the endpoint blank. Neither stop establishes core or thermal plume length.

The [relaxation study](coverage/train_sensitivity_v1.csv) holds T2-A2-G2-under at 64 rings and caps each run at 32 cells.
The coefficient is an uncalibrated assumption. Zero removes the explicit relaxation term.

| Radial relaxation | Completed cells | Decay distance / D | Stop |
| ---: | ---: | ---: | --- |
| 0 | 32 | — | `max-cell-limit` |
| 0.125 | 26 | 137.66134 | `pressure-oscillation-decayed` |
| 0.25 | 14 | 74.116253 | `pressure-oscillation-decayed` |
| 0.5 | 9 | 47.920547 | `pressure-oscillation-decayed` |

The [four-grid check](coverage/train_refinement_v1.csv) repeats three selected cases.
An empty distance means the solver stopped before meeting the pressure criterion.

| Nozzle | Rings | Cells | Last x / D at decay | Stop |
| --- | ---: | ---: | ---: | --- |
| T1-A1-G2-P1 | 32 | 17 | 45.128479 | `pressure-oscillation-decayed` |
| T1-A1-G2-P1 | 64 | 0 | — | `axial-sonic-limit` |
| T1-A1-G2-P1 | 96 | 0 | — | `axial-sonic-limit` |
| T1-A1-G2-P1 | 128 | 0 | — | `axial-sonic-limit` |
| T2-A2-G2-under | 32 | 14 | 74.1252 | `pressure-oscillation-decayed` |
| T2-A2-G2-under | 64 | 14 | 74.116253 | `pressure-oscillation-decayed` |
| T2-A2-G2-under | 96 | 15 | 79.438339 | `pressure-oscillation-decayed` |
| T2-A2-G2-under | 128 | 15 | 79.436659 | `pressure-oscillation-decayed` |
| T1-A2-G3-P2 | 32 | 12 | 69.544026 | `pressure-oscillation-decayed` |
| T1-A2-G3-P2 | 64 | 14 | 81.037655 | `pressure-oscillation-decayed` |
| T1-A2-G3-P2 | 96 | 14 | 81.033508 | `pressure-oscillation-decayed` |
| T1-A2-G3-P2 | 128 | 14 | 81.032501 | `pressure-oscillation-decayed` |

#### Separate first-cell and reduced-model controls

The basic solver returns one cell at caps of 1, 3 and 64 for 87 of 87 mapped exits. Exit Mach
ranges from 2.62 to 7.12. The experimental train seed covers Mach 1.0 to 1.2 and rejects 87 of
these exits. Treating the display outlet as a uniform disk without entrainment gives absolute
mass-flow errors of 1.04% to 85.61% relative to the nozzle.

[Handoff audit by nozzle](coverage/train_handoffs_v1.csv) · [Stopping rules](coverage/train_cutoffs_v1.csv) · [Reference case](validation/shock_train_component_validation_v1.json)

The separate near-sonic CJ-UEJ-001 adapter uses unfitted coefficients.
The pressure test applies the same tolerance to amplitude and absolute mean departure for two consecutive cells.
Distance is measured in exit diameters. A cap truncates the calculation.

| Pressure tolerance | Cell cap | Cells returned | Last end / D | Stop reason |
| ---: | ---: | ---: | ---: | --- |
| 1.0% | 3 | 3 | 2.20445 | `max-cell-limit` |
| 0.5% | 128 | 24 | 9.05025 | `core-became-subsonic` |
| 1.0% | 128 | 24 | 9.05025 | `core-became-subsonic` |
| 2.0% | 128 | 15 | 7.67487 | `pressure-oscillation-decayed` |
| 5.0% | 128 | 8 | 5.06846 | `pressure-oscillation-decayed` |

The table tests sensitivity to the stopping rule. None of these counts is an observed cell count.

### Reproduced operating points

Each point counts once. The 15 original cases are a subset of the fixed-pressure rows.

| Study | Points | Solver failures | Unique maps | Raw gaps | Raw overlaps | Tubes, marginal | Synthetic signatures | FPA frames |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 101,325 Pa | 27 | 15 | 12 | 12 | 12 | 12 | 12 | 0 |
| 10,000 Pa | 27 | 6 | 21 | 18 | 18 | 21 | 21 | 0 |
| 100 Pa | 27 | 27 | 0 | 0 | 0 | 0 | 0 | 0 |
| 1 Pa | 27 | 27 | 0 | 0 | 0 | 0 | 0 | 0 |
| 0.01 Pa | 27 | 27 | 0 | 0 | 0 | 0 | 0 | 0 |
| Pe/Pa = 0.85 | 27 | 0 | 27 | 27 | 27 | 27 | 27 | 0 |
| Pe/Pa = 1 | 27 | 0 | 0 | 0 | 0 | 27 | 0 | 0 |
| Pe/Pa = 1.2 | 27 | 0 | 27 | 27 | 27 | 27 | 27 | 0 |
| **Total** | 216 | 102 | 87 | 84 | 84 | 114 | 87 | 0 |

Solver applicability was inside at 9 points, marginal at 105 and outside at 102. These labels apply to the basic solver only.

### Nozzle results at fixed pressure

Each fraction counts verified single-valued maps over attempted points. Area ratio and throat area give two views of the same cases.

| Nozzle parameter | 101,325 Pa | 10,000 Pa | 100 Pa | 1 Pa | 0.01 Pa |
| --- | ---: | ---: | ---: | ---: | ---: |
| Exit / throat area = 4 | 9/9 | 3/9 | 0/9 | 0/9 | 0/9 |
| Exit / throat area = 9 | 3/9 | 9/9 | 0/9 | 0/9 | 0/9 |
| Exit / throat area = 25 | 0/9 | 9/9 | 0/9 | 0/9 | 0/9 |
| Throat area (m²) = 0.001 | 4/9 | 7/9 | 0/9 | 0/9 | 0/9 |
| Throat area (m²) = 0.01 | 4/9 | 7/9 | 0/9 | 0/9 | 0/9 |
| Throat area (m²) = 0.1 | 4/9 | 7/9 | 0/9 | 0/9 | 0/9 |

### Component evidence outside the sweep

The generator runs `scripts.validate_product_lanes` on local fixtures. These checks do not qualify new pressure or nozzle groups.

| Component | Local status | Evidence and limits |
| --- | --- | --- |
| Visualization | passed | 5 standardized model views including washed integral and planar research results. Each keeps its own claim limits. |
| Signature | passed | Table interpolation with explicit source data. Gas-derived emission remains open. |
| Straight optics | passed | Analytic gray slab and chord checks with prescribed optical coefficients. |
| Curved optics | diagnostic-only | At 65 sections the circular path length error is 3.44e-05 m against a 0.0001 m tolerance. This checks geometry only. |
| Ray to intensity | passed | Synthetic integration over projected area. This conversion is one-way. |
| Detector | boundary-validated-downstream | Camera, pixel, sampled noise and digitization checks with synthetic inputs. No calibrated detector comparison. |
| Mission | passed | Synthetic visual snapshots at 0, 5, 10 s. A selected detector pixel passed the timeline check. Flight validation remains open. |

### Delivery order and exit criteria

Prioritize complete plume dimensions, field quality and the pressure limits of repeated cells. Signature and FPA follow independently.

| Work | Stage | Close when |
| --- | --- | --- |
| **WP2-F** Size the full plume and map each state | Partial | For 21 circular designs over nine exit-area ratios from 1 to 64, inspect straight and washed geometry, core and layer states, pressure cycles and exhaust bands. Of 9,732 distinct settings, 7,826 give mixing endpoints. Keep 1,221 open launch windows and 685 withheld turns separate. Show 420 still and wind pairs and 21 vacuum launches in the quick comparison. Allow all nine gas and temperature settings in its standalone version. Check single ownership, gas conservation and closed 3D meshes. Record occupied spans on three axes separately from centerline length and normal width. Preserve disjoint intervals and hollow shells for gas selected by local temperature, pressure, Mach and composition. Compare five regional inventories, 27 recovery criteria and three shear coefficients. Qualify size, dilution and gas properties against independent cases. Resolve grid and low-density limits or document the exclusions. |
| **WP2-R** Deliver simple spatial regions | Local pass | Verify the first-cell tiling and the separating planes of each swept tube. Check unique ownership at seams, exterior rejection and the zero-wind limit. Keep unsupported cases explicit. |
| **WP3-T** Continue shock cells to decay | Partial | Carry the full profile through every handoff. Require all rings to remain within 1% of ambient pressure for two complete cycles. Of 1,994 seven-trial candidates, 956 reach decay through 384, 512 and 1,024 rings. The finest trial removes 428 more candidate trains. The remaining 471 straight and 485 curved trains contain 15,898 cells and 14,942 internal transfers. Retain 5,954 bulk estimates. All 28 undamped trials extended past 64 cycles meet the pressure criterion. Two trigger warnings. Doubling the radial resolution roughly doubles the decay distance in all ten complete pairs. Exclude these estimates. Audit mass, momentum, species and energy across each cell and at every transfer. Rebuild the entire field with a bulk adjustment when a train loses support. Keep the count and pressure endpoint blank in those cases. Test seven stopping rules on extended 64-ring histories and repeat the complete 9∶1 example on ten pressure trials at each rule. At each of 376 choked openings test three initial expansions on ten trials apiece. All 30 attempts reach decay in 24 settings. Four depend on the start, 24 have grid disagreements at every start and 324 always reach the sonic limit. Audit 1,610 internal transfers across 1,690 conditional cells. Retain the original bulk controls. At each of 500, 800 and 1,500 K analyze 397 supersonic launches with a mixed-flow entrance, ten pressure trials and two wind settings. The 125 at γ = 1.4 and the 136 each at γ = 1.2 and 1.67 give 794 wind cases per temperature. Of the 2,382 cases, the standard guide has only bulk estimates for 1,734 and already has pressure cells for 648. Match all three temperatures by geometry, atmosphere, gas and wind. Compare these alternatives to their corresponding standard fields and preserve the standard totals. Compare a direct Mach 1 inlet on ten cold jets and 92 existing choked settings against the bulk estimate and three starting expansions where available. Keep the 30 straight and 62 washed controls in the original denominator. Seven measured cold jets pass all original direct trials. Early spacing is 5.26% too short with mixing, 2.86% too long before mixing. The two other measured jets pass at twice the iteration budget without moving any physical guard. Compare contraction at fixed air uptake. Check the modeled inlet against twenty NASA pressure traces at design Mach 1, 1.5 and 2. Contrast early spacing with amplitude and peak counts. Check pressure, spacing, width and gas properties against experiments. Calibrate damping and validate the assumptions about mixed and sonic flow before adopting them. |
| **WP0** Review the unified candidate | Parallel | Refresh the upstream delta, record a decision for each included path and verify the committed review against its base. Retire the stale release freeze only after qualification. |
| **WP1** Secure comparable evidence | Parallel | Verify the corpus, alignment archive and provider assets. Record rights, hashes, case conditions, units, uncertainty, operators and disjoint calibration and holdout sets before fitting. |
| **WP3-A** Extend the first cell beyond uniform flow | Partial | The axial reference and weak terminal case pass at 9, 17 and 33 samples. Resolve characteristic intersections for nonuniform postshock flow and verify the complete perimeter, jumps and cell fluxes below 1e-7 on independent cases. |
| **WP3-B** Conserve the variable-entropy wedge | Research | Retain the original four-triangle control and the centerline momentum solution on 16 to 1,024 triangles. Reduce the remaining perimeter flux errors. Verify the first forward pair and downstream boundary before transferring the refined field. |
| **WP3-C** Couple the global field | Next | Find a forward interface update that decreases the signed conservative residual after a fresh field solve. Verify both sides, ambient boundaries and conservative fluxes across distinct cases and meshes. |
| **WP3-R** Conserve the reflected chain | Partial | Sum the net flux on each physical surface and remeasure front motion with the original law. Carry the chosen compression side into fresh boundary solves. Check the shock normal with a five-point derivative and retain the original chord test. Correct the near-axis imbalance in cells 2 and 3. Revisit the incident shock shape and outgoing strip loads together. Keep the original local scales in both lower-bound checks. Close individual polygon and perimeter mass, momentum and energy balances below 1e-7. On the separate transonic source, retain the 32-interval local closure and resolve the higher transverse momentum error at 64 intervals. Require agreement across resolutions before extending either result to a chain. Check overlap and compare held-out cell lengths. |
| **WP3-P** Map pressure transitions | Partial | Sweep ambient pressure, altitude and reservoir-to-ambient ratios from 1.02 to 100. Check unchoked, sonic, internal-shock and supersonic exits. Resolve expansion from a sonic opening. Establish separation and Mach-disk boundaries. Replace bulk estimates with resolved profiles where possible. |
| **WP3-V** Establish low-density limits | Partial | The 648 straight density sweeps reach 3,522 of 3,888 requested levels. Ambient pressure stops 366 requests first. Compare uniform and angular profiles on separate grids and keep the limiting streamline. A partial expansion supplies an initial gas state and size only. Resolve the kinetic transition, atmospheric coupling and downstream dilution before claiming a terminal length. |
| **WP3-N** Qualify nozzle families | Partial | Twenty-one geometry tracks at one throat and reservoir separate cone angle, area ratio and contour. Similarity rescales a design at fixed wall slopes and checks changes in continuum limits. Check whether assuming the full exit area is credible. In 163 still-air settings within the pressure range of NASA TP-1207, 72 show possible separation. A separate fit gives 28 candidate sections inside bell nozzles. Measure exit profiles and losses before using the downstream dimensions of separated jets. |
| **WP3-W** Qualify the curved plume | Partial | Of 5,372 transverse wind inputs, 4,185 give mixing endpoints, 502 are uncoupled expansion windows and 685 fail the unique-section check. Keep the three bend radii separate. Across 3,816 ground wind bearings and vehicle speeds, 3,068 reach the mixing limits, 709 retain a partial path and 39 have no supported field. Of 72 tailwinds, 33 close the 10% region and only 18 reach all mixing limits. At 30 m/s vehicle speed the 441 guide controls give 2,936 mixing endpoints, 369 forward cuts and 16 withheld fields in each pressure treatment. Verify 38,232 cell transfers with the extra trains. Keep the 144 weak jet sensitivity runs separate from the supported fields. Compare all 369 coupled settings at nine signed axial speeds with 0 and 50 m/s across the jet. Retain 2,952 forward portions against the wind. Preserve closed gas regions for all 6,642 coupled wind fields and separate 86 partial core segments from 14,377 complete cycles. Against 100 m/s without crosswind, 13 of 49 pressure trains fit on the primary grid and none on all grids. Stop before sections intersect. Determine stagnation, return flow and upstream pressure feedback separately. Against a water counterflow the four modeled 20% diameters inside the cut average 61% below measurements. A separate two-way water calculation checks 187 tracer fields, 935 regions and 1,870 display solids. At a prescribed penetration the fine calculation misses two of six labelled contours with 42.7% mean absolute relative width error. Keep all water results outside the gas counts. The variable-density gas return study balances 13 subsonic nozzle discharges. Keep its 113 diagnostic fields outside the endpoint totals. Verify temperature, pressure, dilution and return velocity against measurements before assigning full sizes. With the reported Sandia air speed, the 50% crossing lies at 25.94 diameters versus 15.88 observed. The 10% width error changes sign. Check scalar spread independently of speed. Two trajectory surveys show excess penetration. The 10% tracer signal extends 20–26% too far in two low-speed wind tests. Check near-exit dilution, wake asymmetry, wind shear, width and pressure distortion against other velocity ratios before changing the projected width law. |
| **WP3-G** Qualify gas and temperature bounds | Partial | Conserve species mass and enthalpy across rings, pressure cycles and exhaust bands. Compare 500, 800 and 1,500 K at each of γ = 1.2, 1.4 and 1.67. Verify the 927 repeated controls separately from the 6,822 additional settings. Cold round jets show too little modeled air uptake. Increasing it raises speed errors in the high-speed surveys. Check the properties of actual frozen and reacting gases independently before qualifying hot plume predictions. |
| **WP4-M** Traverse regimes in time | Next | Replay and propagate ascent separately. Cross pressure boundaries with throttle, altitude, wind, mass and burnout. Check step refinement, continuity, out-of-domain behavior and exact shared snapshots against telemetry. |
| **WP2** Accept visualization by feature | Evidence | Finish the result and view inventory and compare held-out features for each declared shape and source. Record unsupported combinations explicitly. |
| **WP4** Accept spectral products | Evidence | Qualify flow, chemistry, atmosphere and radiation inputs. Compare spectral and directional intensity separately from spatial ray radiance, including time-dependent observations. |
| **WP5** Accept detector outputs | Evidence | Require resolved radiance, calibrated optics and detector data. Compare expected charge and measured digital counts with masks and saturation on independent cases. |
| **WP6** Reproduce and release | Blocked | Keep the repaired source and figure checks passing. Run full CI and review the supported scope on main. Require independent product decisions, an isolated online build and an exact-commit release audit before tagging. |

<!-- coverage:end -->

## How to read the matrix

Open the HTML locally. Select a product and pressure cell, then select a
shape in the table to inspect the limiting issue and its next work package.
Sampled groups link to individual operating points. The product evidence tab
links to tests and fixtures for both shapes. Export filtered rows as CSV.
Join groups to cases on `matrix.id = probes.group`. Join polygons to cases
on `case_id` and the probe's `region_result_id`. This is `source_result_id`
for a partition and `result_id` for raw polygons. The viewer links use
`regions.html#<case_id>`.

Each row describes one combination of shape, nozzle family, ambient pressure,
expansion, gas model and operating mode. It has separate local results and
external decisions for all three products. Counts describe this screening
study only. A row can contain several different throat areas or exit states.

- **All studies** covers the [consolidated size guide](coverage/sizes.html).
  Join `matrix.id` to `plume_estimates_v1.group`. Count distinct case IDs.
  `size_attempts` sums `size_endpoints`, `size_windows` and
  `size_withheld`. The endpoint count includes `size_bulk`,
  `size_train` and no-wave discharges. For an endpoint each of the
  five rows describes one nested region. Other cases have a single row.
  `input_digest_sha256` identifies the input for the reported size.
  `source_digest_sha256` refers to the original source on its primary grid.
- **Full plume** opens the main sizing study. Join `matrix.id` to
  `full_plumes_v1.group` and load `full.html#<case_id>`. `full_attempts`
  counts all operating points, `full_outputs` counts modeled endpoints
  after grid-checked pressure decay or a no-wave discharge, `full_bulk`
  counts estimates with unresolved waves, `full_windows` counts open
  expansions and `full_rejected` counts turns without a certified sweep.
  The four counts partition the attempts. **Reached** means every sampled
  run contributes to `full_outputs`. **Bulk**, **Window** and **Rejected**
  mark groups containing only that type. **Mixed** combines outcomes.
  `source_id` pairs each positive-pressure source across the wind settings.
- **Unrun** means the indicated study has no case in that group. Some groups
  need a feasibility decision before implementation. **Blocked** means no
  downstream output passed the prerequisites. **Mixed** means some did.
- The **Integral** column records separate `bulk_outputs` and `bulk_zones`
  for the matched exits. Select that metric to see the count for each
  shape. A unique integral map assigns each point in the swept domain
  one bulk state. Join [station rows](coverage/washed_regions_v1.csv)
  to a matrix group on `group`, and to the original straight probe on
  `exit_case_id`. Prescribed controls leave both fields empty. The links
  use `washed.html#<case_id>` with the integral case ID. The original
  `points`, `failures` and `visual_outputs` count shock study outcomes only.
- **Unique** in the first-cell column means the derived regions cover the declared first-cell
  outline exactly once. `partition_outputs` counts cases and
  `partition_zones` counts individual polygons. The two
  `partitions_with_*` counts record geometric defects.
- **Mapped** requires a raw spatial field. **No zones** means the solver
  matched ambient pressure and provided a tube only. `regions_outputs`
  counts raw maps, `maps_with_gaps` and `maps_with_overlap` count raw defects, and `visual_outputs`
  counts tubes. `region_gate` points to the current visualization milestone, WP2-F.
- **Marginal** records a bounded tube result. **Synthetic** records an
  intensity calculation using prescribed optical properties. **No rays**
  means this source cannot supply eligible resolved radiance to FPA.
- **Open** means no independent acceptance for the product and group.
  Software tests, solver applicability and physical acceptance are separate.
  Sampled groups do not establish coverage between points or across a band.
- `next_gate` identifies the first source issue to investigate. Follow the
  relevant product and evidence gates as well. All gates must apply to the
  same provider, inputs and claimed domain.

### Scope and feasibility

| Axis | Scope and decision rule |
| --- | --- |
| Shape | Straight and curved or washed. Record the driver, wind vector, density ratio and entrainment for each curved case. Check the zero-crossflow limit. Curvature at zero ambient pressure needs a separate physical driver. |
| Ambient | Report Pa in bands starting at 100,000, 1,000, 10, 0.1 and strictly positive pressure below 0.1. Keep exactly zero separate. Pressure alone determines neither altitude nor continuum applicability. |
| Expansion | For positive ambient pressure use exit static pressure divided by ambient pressure (Pe/Pa). Matched means absolute relative mismatch at most 0.0001. Split overexpansion below 0.5 and underexpansion at 5 for reporting. These splits do not diagnose separation or Mach disks. |
| Exact vacuum | The full study gives an open expansion window. The shock and integral control studies require positive ambient pressure. Do not substitute a small pressure or compute a ratio at zero. |
| Gas | Constant gamma, frozen mixture and reacting gas. Specify species, temperature, reservoirs and applicable chemistry for each provider. |
| Operation | Steady state, prescribed history and propagated mission. Synthetic trajectory replay and the bounded vertical propagator each need validation against telemetry. |

The pressure bands and nozzle priorities are planning choices. Many combinations
require different stagnation pressures, geometry or boundary conditions.
For each proposed claim, first establish a feasible operating point, the
appropriate flow model and the measurement operator. Record physically
inapplicable combinations with a reason. Leave unsupported ones open.
There is no meaningful percentage complete from counting planning groups.

### Nozzle priorities

| Priority | Families | What the next cases must vary |
| --- | --- | --- |
| Core | Equivalent circular, conical, contoured bell, high-expansion vacuum | Start with independent throat area and area ratio. Add wall angle, length, contour and pressure history, then verified exit profiles, losses and separation. A ratio of 25 alone does not qualify a vacuum nozzle. |
| Extended | Rectangular or other noncircular, interacting nozzles | Vary aspect ratio and corner geometry, then count, spacing, cant, throttling and plume interaction. |
| Specialized | Altitude-compensating or aerospike | Define the plug, truncation, wake and external expansion before assigning a pressure coordinate. |

Treat these as study families. A high-expansion bell needs a declared primary
family and case identifier to avoid counting the same evidence twice. Agree
the release scope explicitly for every family and product before WP6.

### What was actually run

The [full sizing study](../scripts/coverage_full.py) has 855 sources.
It augments the 216 original conditions with 224 geometry variations,
55 vacuum launches, 108 reservoir cases and 252 altitude cases. Each of 21
nozzles has a track through 12 geopotential altitudes from sea level
to 80 km at one throat area, reservoir state and gas composition.
Ambient pressure and temperature vary together on those tracks.
Positive-pressure sources each have still and 50 m/s transverse inputs.
The reservoir sweep adds 1 and 5 m/s crosswind to all nine round nozzles
at 12 reservoir pressure ratios. Each rejected turn remains in the
matrix with its nozzle state and no dimensions. When the ambient
continuum screen fails, the pair retains the same straight, unmixed
source window. The [sensitivity study](coverage/full_sensitivity_v1.csv)
varies one parameter at a time for a reference nozzle. The 885 coupled
wind cases include a second estimate for the earlier crossflow coefficient.
The [pressure screen](coverage/pressure.html) and the
[trajectory screen](coverage/crosswind.html) identify systematic errors.

#### Original component studies

The [original 15 cases](validity_envelope.md) remain identifiable as
`baseline`. Three returned marginal geometry and twelve failed numerically.
Crossing throat areas of 0.001, 0.01 and 0.1 m² with area ratios of 4, 9
and 25 and three paired gamma/temperature profiles gives 27 configurations.
The pairs are 1.2/500 K, 1.4/800 K and 1.67/1,500 K. These runs cannot
separate temperature effects from gamma. Total pressure is 2,026,500 Pa
and ambient temperature is 300 K.

Each configuration has five fixed ambient pressures and three additional
pressures set from its own exit pressure. The latter target Pe/Pa of 0.85,
1 and 1.2. The absolute pressure and ratio are coupled. The study uses
steady, straight, supersonic equivalent-area exits throughout.

For each matched exit the [integral comparison](../scripts/coverage_washed.py)
preserves the exit radius, mass flow, axial velocity, static temperature,
pressure, density and Mach. It uses the same caloric properties in both
streams. The chosen domain is 40 exit radii. Constant entrainment doubles
mass flow over that domain. The two runs differ only in ambient velocity.
These are prescribed visualization inputs. The 33 station values verify
the handoff and exercise the geometry, without validating the mixing
law or predicting plume length. Four controls use 81 stations over 8 m
at 101,325 Pa, including the original oblique demonstration.

The [swept partition](../src/exhaust_plume/products/washed_regions.py)
uses each station state unchanged across a circular disk. Neighboring
stations share a midpoint face. The downstream region owns that face.
Each station plane must separate all preceding disks from all following
disks, including the linearly interpolated sections between stations.
This conservative test can reject tightly curved paths. Inside the
accepted sweep the plane equation has one crossing per point. The
outer radius and flat caps bound the volume. Exterior queries return
no state. The native provider retains its sectioned-tube capability.

The region probe requests the typed axisymmetric field from the same
snapshot as the tube. It checks the zone IDs, vertices, labels, angles,
pressure, temperature, density and Mach against a separate run of the same
solver. The overlap test checks for positive-area intersections between
polygon interiors, excluding shared edges and coordinate roundoff. It
cannot establish completeness or physical accuracy.

The raw gap measurement uses the intended terminal slipline joining the
last reflected fan to the original end. When the two shock edges cross,
the triangle above the crossing is missing and the triangle below is
double-covered. Both areas are measured in m² in the x/r plane. They
reconcile the raw polygon sum to the original outer boundary.

The clean product builds a new terminal boundary from the incident and
reflected wave directions. Each interior edge must occur exactly twice
with opposite directions. The remaining edges must trace the independently
constructed outline, including the axis and the end face. The generator
checks for overlapping interiors and compares the sum of the region areas
with the outline area using exact ratios of the stored coordinates.
It records floating-point roundoff separately. A failed check stops the
refresh. These are geometry and lookup checks. They cannot establish
conservation or measured plume accuracy.

The tube probe checks 16 sections, an 8 m extent limit, frame, channels,
geometry and claim bounds. Matched outputs use the requested display extent
and supply no shock zones. All 87 cases with zones reached the one-cell
construction limit. They cannot establish the downstream plume length.
The separate gray Signature probe checks two
directions and three wavelengths with supplied test coefficients. Neither
output supplies the resolved ray grid required for a detector image.

### What limits the shock train

#### Conservative march for straight nozzles

The [annular solver](../src/exhaust_plume/models/shock_train/annular.py)
uses the circular nozzle state and ambient pressure directly. The
[study](../scripts/coverage_annular.py) selects the same 87 mapped
sources for comparison. The three throat sizes give 29 distinct
dimensionless inputs. Their distances scale with exit diameter.
They cannot serve as independent calibration or validation data.

Each annulus carries a fixed mass fraction. Write `m` for cumulative
mass fraction, `x` and `r` in nozzle radii, velocities `u, v` in exit
speed units and pressure in units of exit density times speed squared.
The steady finite-volume update advances the following section variables.

- Specific area `a = d(r²)/dm = 1/(ρ u)` changes by the difference
  of the face values `2r v/u` divided by the ring mass fraction.
- Specific axial impulse `J = u + (p − pa) a` uses the same face
  values multiplied by `p − pa`. Internal contributions cancel.
  The axis has zero radius and the free surface has pressure `pa`.
- Radial velocity follows the pressure gradient `−2r ∂p/∂m` with an
  explicit relaxation term `−k c v/(u R)`. Here `c` is local sound speed
  and `R` is the current free-surface radius. Total enthalpy per unit
  mass remains fixed as transverse kinetic energy converts to heat.

The solver recovers the axially supersonic state from these variables
and the gas law. It uses limited pressure and slope reconstruction,
an acoustic face approximation and two-stage Runge–Kutta stepping.
There is no entrainment, chemistry or heat exchange. The relaxation
coefficient of 0.25 per radial acoustic transit is a study assumption.
Shock losses and numerical dissipation remain when it is zero.

Every complete cycle ends at the first station where the mass-weighted
moment of `r v` returns to the original sense of motion after reversal.
Thus the spacing and pressure history emerge from the march. The outlet
of one cycle and inlet of the next are the same station, including all
radial velocities and ring radii. Verify the interface before advancing
and reintegrate mass, axial thrust and energy from the dimensional
fields at **every** saved station. The radial kinetic term is included
in energy. A relative discrepancy above `1e-7` rejects the result.
The published CSVs round to eight significant figures and bound errors
below `1e-12` at that value. Use the CLI for unrounded fields and errors.

The reported endpoint is the end of the second consecutive complete
cycle within the pressure band, including its inlet and outlet.
A single excursion above tolerance resets the count. This is an
operational definition of weak waves. The local axial Mach guard
at 1.001, loss of the real supersonic branch, invalid states and
step, distance or cell limits cannot certify decay. Invalid trial
states trigger up to 12 step halvings. Only an accepted update advances
the solution. The march table records the number of retries. The last retained
station may lie inside an unfinished cycle. This straight reference alone
does not determine core termination, thermal extent or a washed plume.
The full study adds a separate model for erosion and entrainment. The [cell table](coverage/train_cycles_v1.csv) reports the
width of the fully supersonic section at each completed outlet.

#### Earlier first-cell and scaled-train controls

The [basic solver](../src/exhaust_plume/models/shock_cells/solve.py)
requests one construction pass whenever a mismatched exit has a positive
cell budget. The [handoff audit](../scripts/coverage_train.py) repeats
that call at three caps. It also tests the raw first cell against the
experimental train's declared range. The seed additionally limits total
pressure ratio and total temperature ratio.

A separate calculation screens the **clean display** for reuse as an
inlet. Assume an axial, uniform outlet over the terminal disk, constant
ambient pressure on the side boundary, no mixing or heat addition. For
each section of area A, compare mass flow `ρ u A`, axial thrust
`ρ u² A + (p − pa) A` and energy flow `ρ u A (cp T + u²/2)` with their
nozzle values. The CSV stores outlet/inlet ratios. Unity would be a
necessary check under these assumptions. Total pressure can decrease
through a shock. Its decrease alone cannot establish that pressure
oscillations have died out. The terminal pressure is one state, not a
measure of the amplitude over a cell.

The [reduced model](../src/exhaust_plume/models/shock_train/train.py)
scales the raw first-cell shapes. Spacing varies with core diameter and
`sqrt(M² − 1)` with corrections for the shear layer. Pressure amplitude
`(p_max − p_min)/(2 pa)` decays by a factor of `exp(−k L / D_mid)` per
downstream cell of length L. Mean pressure offset and total pressure
have separate coefficients. These coefficients and mixing-layer growth
need independent calibration. The first mean is an unweighted average
over the original zones.

Default stopping conditions include core diameter at or below 0.1% of
the reference diameter, estimated core Mach at or below 1.001, or both
normalized pressure measures within 1% for two consecutive cells.
Check the next inlet as well as the last complete cell. The default
64-cell ceiling and optional axial bound are safety limits. The sensitivity
study uses the component example's 128-cell and 10-diameter bounds plus a
deliberately truncated three-cell control. Keep failure, out-of-range,
truncation, loss of coherent shocks and thermal plume extent distinct.

For WP3-T compare pressure extrema, spacing and attenuation against
separate calibration and validation cases. A starting point for slightly
off-design jets is the [multiple-scales model of Tam, Jackson and Seiner](https://ntrs.nasa.gov/citations/19850067203),
which includes the influence of turbulent mixing. Require measurements
of the endpoint and their uncertainty before selecting a production
threshold. Check whether the downstream display still gives unique
point states after the interfaces and wave geometry change.

### Parallel solver investigations

Keep the signed uniform cell and weak terminal case as regression controls
(WP3-A). Carry forward the pressure checks for WP3-B. For WP3-R
start with the final post-shock strip at the centerline. Check its area,
face states and fluxes against the adjacent characteristic cells. The
[per-cell audit](coverage/reflected_balance_v1.csv) shows why improving
the shock direction alone leaves transverse momentum out of balance.
Recheck both the local and perimeter balances at each refinement. Keep
the tolerances fixed.

Fixing the shock jump alone does not close the strip. In each
continued cell, integrate the load over the perimeter of the strip.
Divide its absolute value by the sum of the local flux scales in
the same equation. The triangle inequality bounds the largest
normalized polygon error from below, even after redistributing
internal loads with those scales fixed. In the 65-sample case,
the transverse lower bound exceeds 4.6e-7 using the original faces
and 5.1e-7 using the upstream flux on the same shock segments.
Check the other strip boundaries and the shock shape together.

The [centerline calculation](coverage/wedge_balance_v1.csv) solves
for the pressure load at the symmetry boundary of the first planar wedge.
For the 33-sample source on 64 triangles, the net transverse momentum
error falls from 1.2705% to below 1e-11 in relative units. The largest
local error drops from 0.7732% to 0.6267%. The mass and energy errors
on the perimeter remain 0.6708% and the axial momentum error remains
0.5954%. Bisection to 1,024 triangles brings the local error down to
0.2078% without closing the mass budget. Keep the correction separate
from the original four-triangle test. At 65 source samples the prescribed
shock fails to give a forward ambient crossing at sample 63. There is
no wedge to refine at that source resolution. Check the incoming
total pressures at the first forward crossing before allowing continuation.

The [first forward crossing](coverage/wedge_boundaries_v1.csv)
uses source indices (1, 0) on all three grids. Its two total pressures
differ by 2.081%, 2.517% and 2.940% respectively. The equal-entropy
intersection fails at that pair. Keep the variable-entropy interior
and the two physical boundaries separate. On the original outgoing
boundary, four additional rows give peak conservation errors of 10.06%
at 9 samples and 10.25% at 17 samples. At 33 samples the original
source fails before those rows can be built. The refined solution
does not supply a conforming downstream mesh.

On a separate [transonic reflection test](../tests/src/models/moc/test_reflected_domain.py),
use the inward compression angle. Keep the original boundary vertices
when sampling additional rays. For the 9-sample source, the 32-interval
characteristic remesh has 7,168 triangles. Reconstructing the interior
boundary states from both families of characteristics reduced the
largest normalized transverse momentum residual from 1.7302% to
0.9844%. Solving the outgoing layer on 64 intervals gave a maximum
cell residual of 0.6052% across 127 triangles. The local closure
passes its independent check.

Keep **WP3-R partial**. Rebuilding the upstream mesh itself with
16 and 64 intervals gives peak residuals of 1.2827% and 1.3081%.
Both exceed the 1% local criterion. Resolve the difference between the
two projected states at the ambient boundary and repeat the check.
The three-cell chain retains its own stricter conservation target.
These planar tests do not supply sizes for the circular nozzles.

Hold the second baseline nozzle and gas fixed between
`geometry-2-pressure-2` (10,000 Pa, marginal geometry) and
`geometry-2-pressure-3` (100 Pa, numerical failure). Record termination,
fields and flux residuals across each transition (WP3-P). Check for multiple
failure intervals. The quick-look solver cannot qualify the physical source.

## Maintaining the roadmap

1. Choose a group and product, then record the provider, operating point,
   expected behavior, comparison operator, tolerance, uncertainty and
   independent holdouts before collecting results.
2. Add cases in `scripts/coverage_full.py` or `scripts/coverage_probes.py`. Preserve failures
   and case identifiers. Extend the group mapping when adding a new source.
   Update the baseline commit, date, evidence paths, priorities and exit
   criteria in [the plan](coverage/plan_v1.json).
3. From the repository root with project dependencies installed, regenerate
   and verify the outputs. Review changes to the underlying cases before
   committing the plan, generated files and ledger together. Set
   `MERCIER_PDF` to the local copy of the [registered sonic jet survey](validation/supplements/sonic_face_v1/README.md)
   to regenerate the two early spacing comparisons. The solver checks
   below can run without that file.

```bash
python3 -m scripts.coverage_gas --controls-only
python3 -m scripts.coverage_mixed
python3 -m scripts.coverage_mixed_supplies
python3 -m scripts.coverage_mixed_supplies --temperatures
python3 -m scripts.validate_sonic_face --pdf "$MERCIER_PDF"
python3 -m scripts.validate_sonic_continuation --pdf "$MERCIER_PDF"
python3 -m scripts.validate_mixed_pressure
python3 -m scripts.validate_sonic_entrance
python3 -m scripts.validate_sonic_contact
python3 -m scripts.validate_sonic_transfer
python3 -m scripts.validate_mixed_cones
python3 -m scripts.validate_mixed_extremes
python3 -m scripts.validate_mixed_guard
python3 -m scripts.validate_guard_start
python3 -m scripts.validate_mixed_extremes --sonic
python3 -m scripts.validate_pressure_ramp
python3 -m scripts.validate_relaxation_contact
python3 -m scripts.validate_march_budget
python3 -m scripts.validate_inlet_restart
python3 -m scripts.validate_march_tail
python3 -m scripts.validate_radial_pressure
python3 -m scripts.validate_pressure_relaxation
python3 -m scripts.validate_cell_limit
python3 -m scripts.validate_pressure_tail
python3 -m scripts.validate_undamped_trains
python3 -m scripts.coverage_inlet_winds
python3 -m scripts.coverage_coflow
python3 -m scripts.validate_counterflow
python3 -m scripts.validate_counterflow_width
python3 -m scripts.validate_counterflow_profiles
python3 -m scripts.validate_counterflow_return
node scripts/check_return_meshes.cjs --write
python3 -m scripts.validate_oblique_counterflow
python3 -m scripts.coverage_counterflow
python3 -m scripts.coverage_opposing_limits
python3 -m scripts.coverage_turnback
python3 -m scripts.validate_turnback
python3 -m scripts.coverage_signed_inlets
python3 -m scripts.coverage_wind_angles
python3 -m scripts.coverage_wind_models --output docs/coverage/wind_models.html
python3 -m scripts.coverage_wind_sizes
python3 -m scripts.coverage_vehicle --guide standard
python3 -m scripts.coverage_vehicle --guide combined
python3 -m scripts.coverage_vehicle_limits
python3 -m scripts.coverage_rear_wind
python3 -m scripts.coverage_local
python3 -m scripts.coverage_matrix --refresh-sizes
python3 -m scripts.coverage_pairs
python3 -m scripts.coverage_shapes
python3 -m scripts.coverage_sonic_shapes
python3 -m scripts.coverage_sonic_face
python3 -m scripts.coverage_turn_shapes
python3 -m scripts.validate_plume_handoffs
node scripts/check_plume_meshes.cjs --write
node scripts/check_mixed_meshes.cjs --write
node scripts/check_mixed_meshes.cjs --supplies --write
node scripts/check_mixed_meshes.cjs --temperatures --write
node scripts/check_mixed_meshes.cjs --sonic --write
node scripts/check_mixed_meshes.cjs --continuation --write
node scripts/check_mixed_meshes.cjs --entrance --write
node scripts/check_mixed_meshes.cjs --coflow --write
node scripts/check_counterflow_meshes.cjs --write
node scripts/check_counterflow_meshes.cjs --turn --write
node scripts/check_counterflow_meshes.cjs --inlets --write
node scripts/check_counterflow_meshes.cjs --angles --write
node scripts/check_axial_balance.cjs --write
node scripts/check_axial_balance.cjs --inlets --write
python3 -m scripts.validate_axial_profiles
python3 -m scripts.validate_axial_profiles --inlets
node scripts/check_mixed_meshes.cjs --inlets --write
node scripts/check_mixed_meshes.cjs --wind-inlets --write
python3 -m scripts.pack_plume_guide --output build/plume-guide.html
python3 -m scripts.export_plume_regions --output build/plume-regions.zip
python3 -m scripts.pack_plume_guide --output build/plume-guide.html --check
python3 -m scripts.coverage_gas --check
python3 -m scripts.coverage_pairs --check
python3 -m scripts.coverage_matrix --check
python3 -m scripts.coverage_adjustment --check
python3 -m scripts.coverage_extent --check
python3 -m scripts.coverage_shear --check
python3 -m scripts.coverage_shapes --check
python3 -m scripts.coverage_sonic_shapes --check
python3 -m scripts.coverage_turn_shapes --check
node scripts/check_plume_meshes.cjs --check
node scripts/check_mixed_meshes.cjs --check
node scripts/check_mixed_meshes.cjs --supplies --check
node scripts/check_mixed_meshes.cjs --temperatures --check
node scripts/check_mixed_meshes.cjs --sonic --check
node scripts/check_mixed_meshes.cjs --continuation --check
node scripts/check_mixed_meshes.cjs --entrance --check
node scripts/check_mixed_meshes.cjs --coflow --check
node scripts/check_counterflow_meshes.cjs --check
node scripts/check_counterflow_meshes.cjs --turn --check
node scripts/check_counterflow_meshes.cjs --inlets --check
node scripts/check_counterflow_meshes.cjs --angles --check
node scripts/check_axial_balance.cjs --check
node scripts/check_axial_balance.cjs --inlets --check
node scripts/check_wind_map.cjs --all
python3 -m scripts.validate_axial_profiles --check
python3 -m scripts.validate_axial_profiles --inlets --check
node scripts/check_mixed_meshes.cjs --inlets --check
node scripts/check_mixed_meshes.cjs --wind-inlets --check
python3 -m scripts.coverage_mixed --check
python3 -m scripts.coverage_mixed_supplies --check
python3 -m scripts.coverage_mixed_supplies --temperatures --check
python3 -m scripts.validate_sonic_face --check
python3 -m scripts.validate_sonic_continuation --check
python3 -m scripts.validate_mixed_pressure --check
python3 -m scripts.validate_sonic_entrance --check
python3 -m scripts.validate_sonic_contact --check
python3 -m scripts.validate_sonic_transfer --check
python3 -m scripts.validate_mixed_cones --check
python3 -m scripts.validate_mixed_extremes --check
python3 -m scripts.validate_mixed_guard --check
python3 -m scripts.validate_guard_start --check
python3 -m scripts.validate_mixed_extremes --sonic --check
python3 -m scripts.validate_pressure_ramp --check
python3 -m scripts.validate_relaxation_contact --check
python3 -m scripts.validate_march_budget --check
python3 -m scripts.validate_inlet_restart --check
python3 -m scripts.validate_march_tail --check
python3 -m scripts.validate_radial_pressure --check
python3 -m scripts.validate_pressure_relaxation --check
python3 -m scripts.validate_cell_limit --check
python3 -m scripts.validate_pressure_tail --check
python3 -m scripts.validate_undamped_trains --check
python3 -m scripts.coverage_inlet_winds --check
python3 -m scripts.coverage_coflow --check
python3 -m scripts.validate_counterflow --check
python3 -m scripts.validate_counterflow_width --check
python3 -m scripts.validate_counterflow_profiles --check
python3 -m scripts.validate_counterflow_return --replay
node scripts/check_return_meshes.cjs --check
python3 -m scripts.validate_counterflow_return --check
python3 -m scripts.validate_oblique_counterflow --check
python3 -m scripts.coverage_counterflow --check
python3 -m scripts.coverage_opposing_limits --check
python3 -m scripts.coverage_turnback --check
python3 -m scripts.validate_turnback --check
python3 -m scripts.coverage_signed_inlets --check
python3 -m scripts.coverage_wind_angles --check
python3 -m scripts.coverage_wind_models --output docs/coverage/wind_models.html --check
python3 -m scripts.coverage_wind_sizes --check
python3 -m scripts.coverage_vehicle --guide standard --check
python3 -m scripts.coverage_vehicle --guide combined --check
python3 -m scripts.coverage_vehicle_limits --check
python3 -m scripts.coverage_rear_wind --check
python3 -m scripts.coverage_local --check
python3 -m scripts.validate_helium_jet --check
python3 -m scripts.coverage_sonic_face --check
python3 -m scripts.coverage_resolution --check
python3 -m scripts.coverage_pressure_limits --check
python3 -m scripts.coverage_sonic --check
python3 -m scripts.validate_sonic_spacing --check
python3 -m scripts.coverage_turns --check
python3 -m scripts.coverage_bends --check
python3 -m scripts.coverage_expansion --check
python3 -m scripts.coverage_angular --check
python3 -m scripts.validate_free_expansion --check
python3 -m scripts.digitize_nasa_tm_84521_series --check
python3 -m scripts.digitize_nasa_tm_84521_nozzles --check
python3 -m scripts.validate_core_shrinkage --check
python3 -m scripts.validate_scalar_spreading --check
python3 -m scripts.validate_wind_dilution --check
python3 -m scripts.digitize_zaman_jets --check
python3 -m scripts.validate_annular_modes --check
python3 -m scripts.validate_plume_handoffs --check
python3 -m scripts.coverage_fine_pressure --check
python3 -m scripts.coverage_refined --check
python3 -m scripts.coverage_decay --check
python3 -m scripts.validate_decay_coupling --check
python3 -m scripts.export_plume_regions --output build/plume-regions.zip --check
python3 -m scripts.extract_thx5_survey --check
python3 -m scripts.validate_thx5_survey --check
python3 -m scripts.validate_mixed_start --check
python3 -m scripts.validate_zaman_jets --check
python3 -m scripts.validate_mixing_profiles --check
python3 -m scripts.validate_sonic_crosswind --check
python3 -m scripts.validate_crosswind --check
python3 -m scripts.test_lanes --check
```

The gas comparison builds from the common 0.01 m² inputs. The matrix
generator owns the current coverage section and the main and
supplemental guide tables. It verifies the 927 shared controls.
Start with `--controls-only` to avoid applying old pressure checks
to a new gas study. The matrix command with `--refresh-sizes` solves
the original eight mixing grids, recomputes pressure, recovery and
shear comparisons, runs the three finer pressure grids, rebuilds the
affected bulk fields, reruns both complete plumes at the seven pressure
criteria and updates the gas viewer. A normal rebuild
validates the stored trials and recomputes the original geometry. Rebuild
the additional shape studies against the consolidated guide
before making the portable file. The study commands use
`PLUME_STUDY_WORKERS` to set local parallelism.
Rebuild the pressure map and the conditional
launches with `python3 -m scripts.coverage_pressure_limits` and
`python3 -m scripts.coverage_sonic` after a change to the main study.
Run `python3 -m scripts.coverage_turns` to regenerate the weak-jet sweep,
then `python3 -m scripts.coverage_bends` to recompute conditional shapes.
Run `python3 -m scripts.coverage_expansion` for the uniform density windows,
`python3 -m scripts.coverage_angular` for the alternative radial profiles
and `python3 -m scripts.validate_free_expansion` for the sonic comparison.
The pressure, mixing and wind comparisons have their own generators and protocols.
Generate the sonic transfer before the joint wind viewer.
The drift check reruns the study, the [flow fixtures](../scripts/coverage_first_cell.py),
the [shock-train audit](../scripts/coverage_train.py), the
[annular sweeps](../scripts/coverage_annular.py), full sizing and component checks.
It also verifies the referenced files. External
acceptance requires a recorded, provider-specific comparison and review.
Keep all external fields open until that evidence is bound to the relevant
group and product. Never infer acceptance from counts.

### Integration and release blockers

An earlier Python 3.12 checkpoint passed eleven local lanes together
(1,146 tests). The latest reflected-domain collection has 395 cases.
All 395 passed across the focused runs. The whitepaper now reproduces
a decreasing scaled conservative residual. The [reproduction notes](whitepaper/REPRODUCING.md)
explain which failed remesh remains excluded. The five figure,
sensitivity and source-manifest checks passed. The [subsonic-domain study](design/moc_all_subsonic_global_coupling_adr_v1.md)
still shows sensitivity to the outlet and transverse resolution.
Passing these checks does not establish the global free boundary.

The integrated test manifest assigns 324 modules to thirteen lanes.
Reproduce the [moving wind checks](full_plumes.md#reproduce-the-moving-nozzle-study)
separately from the standard roadmap and the local product checks.
See the [integration record](product_suite_candidate_reconciliation_v1.md#local-integration-checks-on-december-28)
for the test groups and offline package verification. Independent
product comparisons remain pending. The release freeze still refers to `b73cb609`.
Full CI, provider assets, alignment data and an exact-candidate
release audit remain open.

See the [earlier solver investigations](product_suite_checkpoint_history_v1.md)
and the [technical packet archive](product_suite_execution_roadmap_v1.md)
for previous experiments and rejected approaches.

## Objective

Deliver three complete, independently validated products: standardized
Visualization, physically grounded Signature, and downstream Focal-Plane
Array (FPA). Preserve distinct contracts and solver fidelities. Release only
when the reviewed implementation, validation evidence, package, and release
manifest all identify one clean, exact candidate.

## Product boundaries

| Product | Deliverable | Required evidence for acceptance | Current position |
| --- | --- | --- | --- |
| **Visualization** | Renderer-neutral views for supported plume geometry, fields, regions, slices, projections, paths, time series, and diagnostics. Every result carries units, axes, frame, masks, fidelity, and source lineage where applicable. | Matched, rights-cleared geometry or feature observations; predeclared measurement operators, uncertainty, and held-out cases. | The one-cell display returns unique states and retains raw polygons for comparison. Matched straight and washed sweeps carry one bulk state per region. External geometry/feature acceptance remains open. |
| **Signature** | Source-bound spectral outputs queried by wavelength, direction, position, and mission time. Keep spectral radiant intensity, resolved radiance, radial radiance distributions, and band-integrated quantities distinct. | Eligible flow, chemistry, radiation, atmosphere, and ray operators compared with provider-bound spectral/angular/spatial/time observations in the same measurement space. | State replay and a bounded vertical mission propagator pass focused local checks. The propagator has no flight-data validation and is not a qualified vehicle or plume model. No physical Signature comparison is accepted. |
| **FPA** | Compose eligible resolved radiance through camera/optics, exposure, detector, pixels, noise/full-well behavior, and digitization. Preserve separate charge, saturation, and ADC semantics. | Calibrated optics and detector metadata plus held-out measured pixel/count observations; qualify noise, saturation, masks, and digitization. | Synthetic/local operator evidence only. No calibrated FPA provider or measured image/count set is admitted. |

Visualization can display results from multiple fidelity lanes, but a view
does not upgrade the result's physical claim. Signature validation does not
validate FPA, and FPA image formation does not validate its source.

## Fidelity policy

Keep each solver selectable, labeled, and validated on its own evidence. Do
not feed improvements or fitted parameters from a higher-fidelity lane back
into a fast lane unless that change is independently reviewed and validated.

| Lane | Planned role | Promotion ceiling until separately qualified |
| --- | --- | --- |
| Basic shock-cell solver | Fast, optional quick-look/developer visualization utility with simple throat and chemistry controls. Keep it outside the dependable mainline physical-source path. | Engineering geometry and named visual features. No direct ray-transfer or FPA eligibility. |
| Reduced-order shock train and planner | Fast planning, mock, and chain-level exploration. Make reduced status visible. | Reduced-order geometry only; never evidence for a physical shock or production cell chain. |
| Straight or washed integral plume | Separate simple-flow studies with explicit support and assumptions. | Only the products and quantities named by that lane's contract and accepted evidence. |
| Planar/reflected and axisymmetric rotational MOC | Higher-fidelity research lanes with geometry and source limits explicit. | Research until each source, boundary, conservation, entropy, and refinement gate passes. |
| Globally coupled mixed-regime flow | Candidate physical source for production cells and downstream products. | No source admission until the global gates below pass. |

The fast quick-look tool remains useful and easy to run, but it must not
become a hidden dependency for validated Signature or FPA workflows. Public
contracts and result metadata must make lane, assumptions, validity domain,
and claim ceiling discoverable.

## Work packages and exit gates

Work one bounded packet at a time. Record its exact candidate, changed paths,
product/API and fidelity scope, acceptance criteria, commands and outcomes,
claim ceiling, and next dependency in the completion ledger.

| ID | Work package | Main deliverables | Exit gate |
| --- | --- | --- | --- |
| **WP2-F — Full plume size and fields** | Compare nozzles, pressure, altitude and transverse flow. | Dimensions, state queries, mesh export and distances to each decay or dilution threshold. | Reproduce conservative results and unique ownership. Qualify each physical claim against independent measurements and document exclusions by case. |
| **WP2-R — Simple spatial regions** | Inspect straight first cells and pressure-matched swept regions. | Offline viewer, state lookup, partition and raw exports, area, sweep and boundary checks. | Every interior point has one owner, shared edges have a deterministic rule, exterior queries return no state and unsupported cases remain explicit. |
| **WP0 — Candidate control** | Reconcile committed branch changes and dirty worktree separately; map each path to a product, contract, fidelity lane, and evidence record; settle the integration base and conflict plan. | Reviewed, dispositioned candidate inventory and small integration units. | No unexplained paths; no unmerged index; conflicts resolved in reviewed units; exact source and release scope chosen. |
| **WP1 — Evidence and rights** | Restore exact validation archives; verify archive/member hashes, provenance, source/member rights, units, frames, uncertainty, measurement operators, and disjoint development/validation/holdout splits. Find provider-matched data for every external claim, including FPA. | Reproducible evidence manifest and product-specific comparison plan. | Every observation is admissible and comparable to a named provider in the same measurement space, or the associated claim remains explicitly unaccepted. |
| **WP2 — Visualization** | Finish the standard result/view matrix across supported APIs; provide useful sections, slices, projections, field maps, region/feature views, trajectory/time views, and residual/uncertainty displays. Mark unsupported combinations explicitly. | Stable renderer-neutral API, examples, and provider-specific evaluation bundles. | Contract and rendering checks pass; a rights-cleared, matched, held-out geometry/feature comparison passes for every claimed lane. |
| **WP3 — Global physical flow and production shock cells** | Establish connected, source-owned characteristic support across the fold; solve the responsive shock/front together with its upstream and downstream fields and separate ambient boundary; transport entropy/total pressure; close conservation and boundaries; refine across distinct cases. Then fit production shock-cell chains from admitted sources and eligible indexed measurements. | Admitted physical source, followed by a production cell-chain provider with topology, identity, lengths, uncertainty, termination, and lineage. | Independent boundary, mass/momentum/energy, entropy/total-pressure, support/coverage, distinct-case, and refinement audits pass. Cell fits pass held-out measurements. Until then, keep source admission and production promotion false. |
| **WP4 — Mission evolution and Signature** | Define explicit mission-state advancement and replay. Bind time-varying position, altitude, throttle, propellant/burn state, atmosphere, flow, chemistry, populations, emissivity/absorption, and ray-transfer through versioned operators. Implement or bind a qualified propagator where states must be generated rather than supplied. | Time-indexed, source-bound Signature queries with units, domains, uncertainty, and lineage. | Independent spectral, angular, spatial, and temporal comparisons pass for the declared source and operating domain. Never describe scheduled-state replay as physical evolution. |
| **WP5 — Focal-plane array** | Compose eligible resolved radiance with camera/optics, exposure integration, detector response, pixel mapping, noise, full-well/saturation, and ADC. Add calibrated behavior such as nonlinearity or blooming only when supported by data. | Reproducible image/count outputs and measurement-bound evaluation artifacts. | Calibrated, held-out pixel/count comparisons pass, including required detector and digitization behavior. Synthetic galleries remain software evidence only. |
| **WP6 — Product acceptance, integration, and release** | Make separate accept/reject decisions for VIS, SIG, and FPA. Review and integrate only accepted scope; resolve merge conflicts; update API docs, examples, data policy, manifests, and package metadata. | One clean release candidate, built package, and exact-candidate release audit. | All three product gates pass independently; rights/provenance and package checks pass; manifest says `release_ready=true` for the exact clean `HEAD`; tag and push identify that same commit. |

### Dependency order

```mermaid
flowchart TD
    A[WP2-R: simple spatial regions] --> B[WP2-F: full plume sizing]
    T[WP3-T: pressure decay] --> B
    W[WP3-W: mixing and turning] --> B
    B --> V[WP2: Visualization acceptance]
    C[WP0: candidate and contracts] --> R[WP6: integration and release]
    D[WP1: data, rights, operators] --> V
    D --> S[WP4: Signature acceptance]
    D --> F[WP5: FPA acceptance]
    P[WP3: admitted physical flow] --> H[Production shock-cell chains]
    P --> S
    S --> F
    V --> R
    H --> R
    S --> R
    F --> R
```

WP0, evidence acquisition, local contract work, and fidelity/utility
documentation can advance in parallel. WP3 is the physical critical path for production cell
fitting and any downstream claim that depends on its flow source. Signature
acceptance needs its own source/operator evidence. FPA acceptance additionally
waits for eligible resolved radiance and calibrated optics/detector data.

The basic shock-cell quick-look solver and reduced-order planner are
cross-cutting utility lanes governed by the fidelity policy above, not separate
promotion stages. Keep their contracts, diagnostics, and claim ceilings
separate from WP3's physical-flow admission and production-cell fitting.

## Completion criteria

The long-running goal remains active until all of these hold:

1. The current candidate and every path included in the release are reviewed,
   with conflicts resolved against the selected upstream integration base.
2. Product APIs, fidelity metadata, documentation, examples, data rights, and
   package contents agree with their declared support and claim limits.
3. Visualization, Signature, and FPA each pass local contract gates and their
   own held-out external acceptance in the appropriate measurement space.
4. Production flow and shock-cell claims use an admitted physical source;
   approximate, planner, and research lanes retain their separate limits.
5. A clean exact-`HEAD` release audit passes, and the package, manifest, and
   version tag all identify that same commit.

Do not treat a passing local test lane, a candidate dataset, or a successful
package import as product acceptance. Continue the goal in bounded packets,
updating the current status and next dependency after each packet.
