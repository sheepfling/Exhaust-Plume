# Radiant Plume coverage matrix and master roadmap

[Size guide](coverage/sizes.html) · [Full plume explorer](coverage/full.html) ·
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
[Turning in wind](coverage/crosswind.html) ·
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

Start with the [size guide](coverage/sizes.html). It brings the main
sweep, extra wind speeds and choked controls into one table of 2,910
distinct settings. Filter by design and ambient pressure, altitude,
gas, nozzle, wind or result. Select local exhaust content, compare
path lengths and maximum widths, and inspect the gas inside each
region. Expand **What changes with wind?** to compare the same sources
in still air and wind. The [comparison table](coverage/plume_sizes_v1.csv)
keeps atmosphere, wind and nozzle inputs beside the dimensions.
Expand the exit Mach and speed line to compare design and modeled
discharge at all 2,910 settings, including rejected turns. Check
static pressure, temperature, density, speed, Mach and mass flow
before comparing plume sizes. Use the optional filter to exclude cold gas and large extrapolations in
uniform air. Save a case to reproduce the finest aligned calculation.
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

**In progress · Separate temperature from the gas model.** The original
three pairs change both at once. At the common 0.01 m² throat, cross
three reservoir temperatures (500, 800 and 1,500 K) with three ratios
of specific heats (1.2, 1.4 and 1.67) at each nozzle and atmosphere.
Hold molar mass, reservoir pressure, air and nozzle dimensions fixed.
Recompute the discharge and pressure trials, then check mixing and
region ownership. This gives 7,749 planned cases, including 927 controls
that repeat existing conditions. Require agreement on the controls before
adding any new settings to the totals.

**Open · The 10% region extends too far in two slow straight jets.**
The [measured fits](validation/supplements/dowling_round_jets_v1/README.md)
give 45.36 and 48.04 exit diameters. The model gives 83.80 and 85.80.
An independent integration of its mixing equation confirms the
calculated lengths. [Increasing shear](coverage/mixing.html#dilution)
improves this comparison and worsens high-speed velocity errors.
Keep these results visible with the sizes. Check transport of jet gas
separately from the spreading of momentum. Test both in new data
before changing defaults. The distant 1% boundary remains unverified.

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
bias, then check concentration and spreading in wind against measured
jets. Keep rarefied sections open until the change of flow model and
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
core into the layer.

**Qualify the stopping distance (WP3-T).** The full plume checks each
supersonic launch at 32, 64, 96, 128, 192 and 256 rings with a second
192-ring march at half the step factor. See [pressure limits](coverage/pressure_limits.html)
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
Each of the 677 withheld settings has three alternative shapes that
limit local air uptake. All pass the geometry and balance checks on
three grids. The two-radius setting keeps the rim downstream of the
exit plane within the bounds tolerance. The other two can extend
upstream. See the [size sensitivity](coverage/bend_limits_v1.csv)
and [assumptions](full_plumes.md#can-i-still-draw-the-weak-jet).
These scenarios add no independent operating points or unrestricted
fields. Measure the near-exit velocity and shape at low momentum ratios
before using the results for prediction.

**Choose a density in [thin air or vacuum](coverage/expansion.html) (WP3-V).**
The 267 launch windows reduce to 161 sources when uncoupled wind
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
with mixing endpoints. The combined **2,910 distinct settings** give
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

Screening baseline `6aef05bc` · 2026-12-26

**3,276 planning groups · 10 original shock groups · 216 original shock points · 0 products externally accepted.**

The original shock study covers steady, straight, equivalent circular nozzles with constant gamma. The integral comparisons below reuse its matched exits.

| Product | Straight | Curved / washed | Product work |
| --- | --- | --- | --- |
| Visualization | Full plume estimates | Washed plume estimates | WP2-F |
| Signature | Synthetic optics | Diagnostic optics | WP4 |
| Focal-plane array | Synthetic detector | Synthetic detector | WP5 |

### First goal · Full plume dimensions and local gas properties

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
| [curved](coverage/full.html#T2-A2-G2-under-wind) | 14 | 8.46 m | 66.12 m | 67.89 m | 156.98 m | 49.16 m | 138.39 m | 24.60 m | 29.60 m |

The example uses a 0.01 m² throat, an area ratio of 9, γ = 1.4 and a 2.0265 MPa, 800 K
reservoir. The ambient is 14.45 kPa at 300 K. Distances to thresholds follow the curved or
straight axis.

#### Size at a specified concentration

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

### How large are the modeled plumes?

[Compare sizes and gas properties](coverage/sizes.html) · [Operating points by region](coverage/plume_sizes_v1.csv)

The table covers 1,966 endpoints, including 902 bulk estimates with unresolved shocks. Each
entry gives the minimum, median and maximum over the sampled conditions, in metres. The still
and wind populations have different operating points. Use paired rows in the size guide to
isolate wind.

| Wind | Region | Runs | Path to last section (m) | Maximum width (m) |
| --- | --- | ---: | ---: | ---: |
| Still | Whole plume | 707 | 19.39 / 451.1 / 166,216 | 7.111 / 165.3 / 61,163 |
| Still | ≥ 50% exhaust | 707 | 0.4585 / 10.54 / 4,210 | 0.0396 / 0.8482 / 254.3 |
| Still | ≥ 10% exhaust | 707 | 2.025 / 45.48 / 16,749 | 0.1562 / 3.611 / 1,288 |
| Still | ≥ 5% exhaust | 707 | 3.955 / 90.61 / 33,357 | 0.2985 / 6.96 / 2,520 |
| Still | ≥ 1% exhaust | 707 | 19.39 / 451.1 / 166,216 | 1.434 / 33.35 / 12,297 |
| Crosswind | Whole plume | 1,259 | 10.93 / 187.1 / 74,782 | 0.9956 / 16.23 / 12,312 |
| Crosswind | ≥ 50% exhaust | 1,259 | 0.1476 / 2.677 / 3,825 | 0.03965 / 0.6083 / 254.6 |
| Crosswind | ≥ 10% exhaust | 1,259 | 0.6054 / 11.33 / 7,757 | 0.1424 / 1.864 / 1,260 |
| Crosswind | ≥ 5% exhaust | 1,259 | 1.259 / 24.71 / 12,577 | 0.2225 / 2.75 / 2,275 |
| Crosswind | ≥ 1% exhaust | 1,259 | 10.93 / 187.1 / 74,782 | 0.5051 / 7.167 / 6,157 |

The guide uses 128 mixed rings with boundaries at all four exhaust fractions and 1,281 requested
tail stations. The detailed viewer uses its original 32-ring mixing profile. The pressure trials
are the same. The guide preserves all open windows and rejected turns outside the size ranges.
These are sample ranges under chosen mixing limits. They carry no probability or qualification
claim.

#### Same nozzle and atmosphere at two wind speeds

Among 1,386 settings without either model caution, 380 pairs have both still air and a 50 m/s
crosswind. In 214 pairs the near field is a bulk estimate. Each percentage compares wind with
still air for the same source, then takes the median over sources. The temperature columns give
medians of volume-weighted means.

| Local exhaust | Path in wind / still | Width in wind / still | Volume in wind / still | Still (K) | Wind (K) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Whole plume | 44.8% | 20.1% | 3.0% | 301.6 | 304.2 |
| ≥ 50% | 73.1% | 100.1% | 73.9% | 417.8 | 417.2 |
| ≥ 10% | 44.1% | 97.8% | 37.1% | 362.1 | 366.4 |
| ≥ 5% | 37.0% | 90.2% | 25.7% | 334.4 | 337.9 |
| ≥ 1% | 44.8% | 50.0% | 11.7% | 307.4 | 308.2 |

The filters exclude runs with gas below 100 K or a length or width greater than 10% of the local
scale height. The pairs use the same entrainment assumptions. Varying the crosswind coefficient
alone can change the size substantially.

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

The uniform first cell and the weak reflected terminal solve are separate references. The
four-triangle wedge misses its limit at 33 samples. Both handoffs in the reflected chain carry
state, but cells 2 and 3 fail the shock jump and flux audits. The downstream mixed-regime
boundary remains open. The full plume combines a separate annular launch and entraining flow.
Radial grid agreement screens the numerical stop. Pressure amplitudes, crosswind shape and
mixing distance are unqualified.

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
| **WP2-F** Size the full plume and map each state | Partial | The explorer covers still air and transverse wind, nine exit-area ratios from 1 to 64 and four circular families. Recompute at custom throat area, exit diameter, area ratio, wall tangent, atmosphere, wind and reservoir conditions. Compare the outer rim, exhaust transport widths and the volumes above 1%, 5%, 10% and 50% local exhaust. Overlay the same nozzle in still air and wind. Inspect dimensions, gas and exhaust masses and property ranges for each core, layer, pressure cycle and concentration band. Check eight mixing grids at each concentration, with separate boundaries at the four thresholds on three grids. Export closed cell and layer meshes. Compare paired states across 2,910 distinct operating settings in the size guide. Of 1,966 modeled endpoints, 902 have unresolved shocks. Separate 267 open launch windows and 677 turns that fail unique ownership. Qualify size, temperature, density, Mach, pressure and dilution against independent cases. Close the grid-sensitive and low-density gaps or document exclusions by case. |
| **WP2-R** Deliver simple spatial regions | Local pass | Verify the first-cell tiling and the separating planes of each swept tube. Check unique ownership at seams, exterior rejection and the zero-wind limit. Keep unsupported cases explicit. |
| **WP3-T** Continue shock cells to decay | Partial | Full plume runs compare 32, 64, 96, 128, 192 and 256 rings plus a second 192-ring march at half the step factor. The pressure limits study compares the final section with a local planar lip calculation. Each successful handoff carries the section fluxes. The primary 64-ring trains contain 7,248 cycles across 436 operating points. The extra step and ring checks withdraw 30 earlier decay estimates. Withhold decay if any grid stops early. A separate Mach 1 entry reaches decay on all three starts and seven pressure trials for 18 of 130 settings. Another four depend on the starting expansion, 20 show grid disagreement at every start and 88 encounter the sonic guard throughout. Four of nine measured settings permit common spacing checks. All four periods are short. Resolve the sonic guard and check core shrinkage, spacing and loss before qualifying decay. |
| **WP0** Review the unified candidate | Parallel | Refresh the upstream delta, record a decision for each included path and verify the committed review against its base. Retire the stale release freeze only after qualification. |
| **WP1** Secure comparable evidence | Parallel | Verify the corpus, alignment archive and provider assets. Record rights, hashes, case conditions, units, uncertainty, operators and disjoint calibration and holdout sets before fitting. |
| **WP3-A** Extend the first cell beyond uniform flow | Partial | The axial reference and weak terminal case pass at 9, 17 and 33 samples. Resolve characteristic intersections for nonuniform postshock flow and verify the complete perimeter, jumps and cell fluxes below 1e-7 on independent cases. |
| **WP3-B** Conserve the variable-entropy wedge | Research | Resolve the 33-sample failure by refining the four-triangle discretization. Retain the six characteristic equations, pressure lineage and 0.01 local limit. Then verify the first forward pair and the downstream boundary. |
| **WP3-C** Couple the global field | Next | Find a forward interface update that decreases the signed conservative residual after a fresh field solve. Verify both sides, ambient boundaries and conservative fluxes across distinct cases and meshes. |
| **WP3-R** Conserve the reflected chain | Partial | Check the shock normal with a five-point derivative and retain the original chord test. Correct transverse momentum at the shock near the centerline in cells 2 and 3. Close individual polygon and perimeter mass, momentum and energy balances below 1e-7. Repeat on distinct meshes and sources, check overlap and compare held-out cell lengths. |
| **WP3-P** Map pressure transitions | Partial | Sweep ambient pressure, altitude and reservoir-to-ambient ratios from 1.02 to 100. Check unchoked, sonic, internal-shock and supersonic exits. Resolve expansion from a sonic opening. Establish separation and Mach-disk boundaries. Replace bulk estimates with resolved profiles where possible. |
| **WP3-V** Establish low-density limits | Partial | Screen the ambient and unmixed core by mean free path. Compare uniform and angular profiles at six density levels on three grids. Preserve the limiting streamline and check the radial model against independent data beyond the sonic example. Resolve a kinetic transition and any remaining dilution before claiming plume length in rarefied gas. |
| **WP3-N** Qualify nozzle families | Partial | Twenty-one geometry tracks at one throat and reservoir separate cone angle, area ratio and contour. Similarity rescales a design at fixed wall slopes and checks changes in continuum limits. Measure size effects, projected discharge, radial profiles, total pressure loss and off-design wall behavior. |
| **WP3-W** Qualify the curved plume | Partial | Two crosswind surveys favor full projected width but show excess penetration. Check the 21 weak discharges at 1 m/s intervals on three grids. Withhold folded and grid-sensitive sweeps. Keep the 677 conditional shapes at each of three assumed bend radii separate. Test air uptake, wall interference, penetration, dilution and shock asymmetry against measurements. Keep the earlier coefficient as a sensitivity control. |
| **WP3-G** Qualify gas and temperature bounds | Partial | Carry passive species mass and total enthalpy from the two streams to each sampled point, concentration region and shock cell. Reintegrate energy independently from the native rings. Isolate the effects of reservoir temperature and heat-capacity ratio at common nozzles, pressures and winds. Validate actual frozen gases separately from reaction rates and radiating populations. |
| **WP4-M** Traverse regimes in time | Next | Replay and propagate ascent separately. Cross pressure boundaries with throttle, altitude, wind, mass and burnout. Check step refinement, continuity, out-of-domain behavior and exact shared snapshots against telemetry. |
| **WP2** Accept visualization by feature | Evidence | Finish the result and view inventory and compare held-out features for each declared shape and source. Record unsupported combinations explicitly. |
| **WP4** Accept spectral products | Evidence | Qualify flow, chemistry, atmosphere and radiation inputs. Compare spectral and directional intensity separately from spatial ray radiance, including time-dependent observations. |
| **WP5** Accept detector outputs | Evidence | Require resolved radiance, calibrated optics and detector data. Compare expected charge and measured digital counts with masks and saturation on independent cases. |
| **WP6** Reproduce and release | Blocked | Resolve both whitepaper checks and run full CI. Review the supported scope on main. Require independent product decisions, an isolated online build and an exact-commit release audit before tagging. |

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
  Join `matrix.id` to `plume_sizes_v1.group`. Count distinct case IDs.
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
(WP3-A). Refine the 33-sample variable-entropy wedge (WP3-B). For WP3-R
start with the final post-shock strip at the centerline. Check its area,
face states and fluxes against the adjacent characteristic cells. The
[per-cell audit](coverage/reflected_balance_v1.csv) shows why improving
the shock direction alone leaves transverse momentum out of balance.
Recheck both the local and perimeter balances at each refinement. Keep
the tolerances fixed.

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
   committing the plan, generated files and ledger together.

```bash
python3 -m scripts.coverage_matrix --refresh-sizes
python3 -m scripts.coverage_matrix --check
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
python3 -m scripts.validate_mixing_profiles --check
python3 -m scripts.validate_sonic_crosswind --check
python3 -m scripts.validate_crosswind --check
python3 -m scripts.test_lanes --check
```

The matrix generator owns the current coverage section and the main
and supplemental guide tables. Use `--refresh-sizes` to solve all
eight grids. A normal rebuild validates the stored trials and recomputes
the original geometry. Rebuild the pressure map and the conditional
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

Eleven local lanes passed together on Python 3.12 (1,146 tests). The planar
method-of-characteristics and governance lanes remain open. The eight targeted
planar modules moved from 90 failures on the earlier checkpoint to 200 tests
passing in focused runs on the signed solver checkpoint. Several tests now
separate valid reference inputs from rejected geometry. A later check
of inward reflection, spacing and boundary sums passed all 252 selected
tests, including 21 that previously failed. The broader reflected-domain
run remains partial. The moving-interface line
search still fails to reduce the signed conservative residual. All five
zone tests passed on rerun. Both whitepaper checks still need a reproducible
source and figure set. The offline package smoke test passed.
Local product checks passed with external comparisons pending. The release
freeze still refers to `b73cb609`. Full CI, provider assets, alignment data
and an exact-candidate release audit are outstanding.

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
