# Size and properties of a full plume

[Quick comparison](coverage/pairs.html) · [Local gas regions](coverage/local.html) · [Size guide](coverage/sizes.html) · [Compare nozzles, air and gas](coverage/gas.html) ·
[Additional sizes and wind speeds](coverage/shapes.html) ·
[Wind from ahead or behind](coverage/wind_angles.html) · [Alternative inlets in wind](coverage/signed_inlets.html) ·
[Four wind vectors](coverage/coflow.html) · [Direct Mach 1 inlet](coverage/sonic_face.html) · [Choked starts](coverage/sonic_shapes.html) · [Sharp turns](coverage/turn_shapes.html) ·
[Explore original runs](coverage/full.html) ·
[Pressure treatment](coverage/pressure_adjustment_v1.csv) · [Mixing limits](coverage/mixing_limits_v1.csv) ·
[Measured widths and gas properties](coverage/thx5.html) ·
[Off-design pressure measurements](coverage/mixed.html) ·
[Nozzle attachment](coverage/attachment.html) ·
[Separate profiles](coverage/scalar_profiles.html) ·
[Air intake sensitivity](coverage/shear_sensitivity_v1.csv) · [Cold jets](coverage/round_jets.html) ·
[Pressure limits](coverage/pressure_limits.html) · [Subsonic pockets](mixed_pressure.md) ·
[Overlay still air and wind](coverage/full.html#T2-A2-G2-under-wind?pair=10) ·
[Gas by region](coverage/full_regions_v1.csv) · [Dimensions and gas ranges](coverage/full_plumes_v1.csv) ·
[Sonic exits](coverage/sonic.html) · [Conditional trains](coverage/sonic_v1.csv) ·
[Change one input](coverage/full_sensitivity_v1.csv) · [Pressure comparison](coverage/pressure.html) ·
[Mixing comparison](coverage/mixing.html) · [Wind paths](coverage/crosswind.html) ·
[Wind dilution and width](coverage/wind_dilution.html) ·
[Weak jets in wind](coverage/wind_limits.html) · [Conditional bends](coverage/bend_limits.html) ·
[Thin air and vacuum](coverage/expansion.html) ·
[Density windows](coverage/expansion_v1.csv) ·
[Radial expansion](coverage/angular.html) ·
[Sonic free-jet comparison](coverage/expansion_reference.html) ·
[Coverage matrix](coverage/index.html)

## What is the size?

Open the [sizing overview](coverage/overview.html) in a browser.
The first screen separates the pressure train, the selected exhaust
region and the whole mixing envelope. Choose **Minimum** or **Maximum**
for local extremes in the selected gas. The default values are volume
means. **Sizes CSV** saves all five cutoffs in all four winds, or six
density windows in an open expansion. **Four winds SVG** saves a
dimensioned drawing on one common scale.

Below the comparison, the **Operating map** crosses 21 circular
nozzles with 21 atmospheric settings. Choose a square to see both
plumes. A question mark keeps the cell count unresolved. A zero means
the model has no external train. An arrow opens the early expansion
without a final length. Numeric colors group available values by rank.
**Map CSV** preserves all 441 decisions, including exclusions and the
units behind each number.

Use **Add missing trains** to supplement the standard calculation
only where it has no supported count for the pressure waves. **Prefer
experimental** selects every available alternate pressure field.
An asterisk marks each alternate on the map. Both comparisons retain
the original discharge and atmosphere. **Exclude flagged settings**
omits a setting if any wind raises a caution. A flagged square still
opens the calculation so you can see the cause.

The overview is a single offline file. To regenerate it from the
four-wind study in a checkout, run

```bash
python3 -m scripts.pack_plume_overview --output plume-sizing.html
```

Start with the [straight and curved comparison](coverage/pairs.html).
Select the nozzle and the surrounding air. Each outline uses the same
scale along and across the nozzle. Choose **Whole** to include the
dilute tail or set a minimum local exhaust fraction. **See pressure
cells** appears for trains that reach decay on ten trials. Use the
slider or select a bar to inspect one cell in both plumes. The chart
tracks the largest pressure departure in any ring during each cycle.
The dashed level is 1% of ambient. The [last reference cycle](coverage/pairs.html#round-9-0/under/0.1/cells/14)
in the example is the second consecutive cycle below that limit.
Enter an [exit diameter in metres](#use-a-different-exit-diameter) to
estimate both plumes at the requested size.

For sample dimensions and gas properties, see [how wind changes
the size](#what-does-a-change-of-wind-do-to-the-size).
To see what wind along the axis does, open the [four-wind comparison](coverage/coflow.html#round-9-0/under/2/3).
Select **10%** to follow the less dilute gas. At the reference supply
there are 369 coupled launches with the four wind vectors. Adding
50 m/s along the axis increases the median 10% path by 23.7% in
otherwise still air and 38.0% with 50 m/s across. Maximum diameter
at that cutoff falls by 13.4% and 13.0% respectively. These are
medians of changes computed separately for each nozzle and atmosphere.
Each group contains 49 standard trains, 298 bulk estimates, nine
matched exits and 13 subsonic exits. The 72 other launches give
expansion windows only. Wind is unspecified in vacuum.

To see a nozzle where the standard grids disagree, open the
[4∶1 comparison](coverage/pairs.html#round-4-0/pa-101325/0.1?pressure=mixed).
Toggle **Standard** and **Experimental pressure**. The former gives
the bulk gas envelope. The latter resolves the entrance separately,
then follows the pressure cycles until they decay. The [trial results](mixed_pressure.md#compare-the-same-nozzle-with-and-without-this-calculation)
show how the pressure endpoint varies. Experimental results cover
397 launches at each of 500, 800 and 1,500 K. At each temperature,
125 use γ = 1.4, 136 use γ = 1.2 and 136 use γ = 1.67. The
[temperature comparison](coverage/mixed_temperatures_v1.csv) keeps
the same geometry, atmosphere and wind in each group of three.
For the [4∶1 example](mixed_pressure.md#how-much-does-changing-the-reservoir-temperature-matter),
raising the reservoir from 500 to 1,500 K reduces the path to 10%
from 19.03 to 11.43 m in still air and 8.05 to 5.62 m in wind.
This calculation holds reservoir pressure fixed. Mass flow changes.
It assumes an attached flow at the overexpanded exit.

[Compare the three supply temperatures](coverage/supply.html) for the
same nozzle, gas and atmosphere in still air and a 50 m/s crosswind.
The default selection has 79 settings with all six fields and no
low temperature, long path or overexpansion warning. From 500 to
1,500 K, all 79 have a shorter and narrower 10% region in each wind.
The full mixing path lengthens in 55. Choose **Full path** to see which
condition sets the endpoint, then select the distances to 1% exhaust,
10 K or 20 m/s to check each crossing separately.

**Treat the distances as model estimates.** In the [20 measured pressure surveys](validation/supplements/mixed_tm84521_v1/README.md),
the experimental calculation passes all the numerical checks on 18.
Its spacing error is 0.33 exit diameters RMS and it produces 21
extra peaks in the measured range. The measurements do not extend
to the modeled end of the plume.

For the [Mach 2 survey at β = 1.34](coverage/radial.html#M2-1.34-0.25/1/local/35),
the probe passes a quarter of a diameter from the axis. The last
prediction more than 5% from ambient occurs at five exit diameters.
The measured pressure still exceeds this departure at ten diameters,
the last available sample. Keep this discrepancy visible when sizing
the repeated cells. All ten pressure trials can pass while the local
pressure amplitude decays too fast.

In [two straight low-speed tests](coverage/mixing.html#dilution), the
10% boundary was 79–85% farther downstream than the experimental
fits. The discrepancy depends on how the model takes in surrounding
gas. The [two low-speed wind tests](coverage/wind_dilution.html)
also show excess length, 20–26% for a 10% tracer signal. For a
[helium jet](validation/supplements/helium_jet_v1/README.md), the
1.25% mass boundary extends to 1.525 m in the calculation versus
0.671 m from the fit. None of these ratios is a general correction.
The [cold jet comparison](coverage/round_jets.html) shows how changes
that improve air uptake can degrade the speed prediction.

Open the [size guide](coverage/sizes.html) and choose **Try an example**.
Switch between still air and wind at the same nozzle. The whole plume
includes very dilute gas. Select **≥ 10%** for a more concentrated
region or **Show the shape here** to see the boundaries. Where the
pressure trials support a train, switch the view to **Shock cells** to
see where the cycles end. The endpoints in the table follow the gas path.
Axial reach is distance along the nozzle axis. Drift is measured across
that axis. Maximum width is perpendicular to the local path.

To see what a change in air density does to one nozzle, compare the
[9∶1 round nozzle at twelve altitudes](coverage/gas.html#alt-round-15km-wind?min=10&view=profiles&series=altitude&scale=individual).
The **12 altitudes** and **5 ambient pressures** links below a
selected nozzle open the corresponding outlines for its gas and
reservoir settings. For a reservoir sweep, use **12 supply pressures**.
The drawings fit each pair to its own scale. Choose **Same for all
shapes** for a common scale.

To compare any two complete estimates, open **Show the shape here**.
Choose **Draw box** for the axial and downwind limits of the selected
gas. **Save dimensions CSV** includes the limits and spans in all three
directions. The display rounds distances below one millionth of an exit
diameter to approximately zero. The CSV retains the reported values.
Choose **Compare with still air** or **Compare with 50 m/s** when
both shapes are available. For different sources, choose **Keep as
reference** and select a second case in the map, examples, plot or
table. The dashed outline stays fixed to the reference. The two
nozzles share the same exit center and a scale in metres. The fraction
selector updates both outlines and the comparison table. **Swap plumes**
changes which case supplies the denominator for percentage changes.
**Save pair CSV** keeps the reference first, then the selected run.
A window or withheld turn suspends the overlay until a full estimate
is selected again.

The [nozzle and gas comparison](coverage/gas.html) uses a common
0.01 m² throat and a 2.0265 MPa reservoir. Each nozzle and surrounding
atmosphere has nine combinations of heat capacity ratio and reservoir
temperature. The [other settings](coverage/shapes.html) cover different
sizes, reservoir pressures and wind speeds. These two viewers use the
same boundaries and gas values as the size guide. Choose
**Filter by operating conditions** to limit the range plot and table.
Choose a nozzle, ambient pressure band,
altitude, gas, wind and pressure result. The design pressure filter
uses the ideal exit pressure before any internal shock. Pick a point
or search by case ID. Change the local exhaust fraction to see
which part of the gas occupies the reported volume. The table compares
different winds at the **same nozzle, atmosphere and reservoir**. Means
are weighted by volume. The [regional size table](coverage/plume_estimates_v1.csv)
keeps these values beside the operating conditions and inputs.
Its `fine_pressure` column marks **ten-trial-decay** and
**lost-on-refinement**. Blank means no train qualified for this
additional test. In the [seven-trial controls](coverage/plume_sizes_v1.csv)
you can check the earlier calculation with the same `case_id`.
The [additional pressure trials](coverage/fine_pressure_v1.csv)
identify the resolution and the reason each march stopped. For
settings that lose a train, use the [new bulk regions](coverage/refined_regions_v1.csv),
[recovery limits](coverage/refined_mixing_v1.csv) and
[air intake estimates](coverage/refined_shear_v1.csv).
The guide and both region inspectors select these fields automatically.
The original controls remain available in the study tables.

To check a particular nozzle, expand [How far do the pressure cycles
continue?](coverage/pairs.html#round-9-0/under/0.1/trials) in the quick
comparison. **Save standard trials CSV** gives the step and grid,
stop, completed cycles, minimum axial Mach and two candidate path
lengths at the original diameter. A trial stopped before its first
cycle shows zero completed cycles with both distances blank. This
leaves the plume's count unresolved. A pressure-matched parallel
exit needs no adjustment and has zero external cycles.

For one set of air conditions, open **Compare nozzle designs in
still air and wind**. Read the exit diameter and the two lengths
in metres or change the measurement to width, volume, gas mass,
temperature, pressure, Mach, speed or pressure decay. The two bars
use one scale. The percentage change divides the difference by the
still-air value. Select either number to inspect a shape. **Save both
winds CSV** includes every nozzle in the comparison and all the
measurements at the selected concentration.

Choose **See all shapes together** for longitudinal sections drawn
from the same disks as the 3D view. The nozzle points right and the
wind points up. Green shows still air and orange shows a 50 m/s
crosswind. The default scale and origin are common to the whole
sheet. Switch to **Fit each pair** if a single large plume makes the
other sections hard to see. Use the scale bar on each drawing after
that change. The dimensions come from the original gas calculation.

Select **Vary** to compare nozzles in one atmosphere or a single
nozzle across altitudes or fixed ambient pressures. For the supply
study, vary reservoir pressure at a fixed nozzle. Choose a gas region
or the entire envelope. Mean temperature, peak pressure and peak Mach
refer to that selection. Cell counts and the plotted pressure decay
marker refer to the core. A missing outline can mean an open launch,
a withheld turn or the absence of an unmixed core. **Save drawings
SVG** saves a vector sheet with dimensions and gas properties.

If every selection is an open launch, the sheet switches to
**Initial expansion only**. For a mixture of open and closed
settings you can choose this option to isolate the launches.
Select a fraction of the exit density from 90% down to 0.01%.
Orange values mean the calculation reached ambient pressure or
the continuum limit before the requested density. The gas properties on
these sheets describe the last retained section. Each
drawing shows one straight expansion shared by both wind inputs.

The comparison covers all 21 nozzles at 12 altitudes and five fixed
ambient pressures for each of the nine gas settings. An additional 12
reservoir pressures cover nine parallel or converging exits. The 3,321
pairs retain windows and withheld turns. Vacuum has no wind partner.
At nozzle-relative pressure settings each nozzle has its own ambient
pressure, so those columns appear only in the wider map.

Choose **Compare nozzles across atmospheres** to read one row per
nozzle across twelve altitudes, five fixed pressures, vacuum in
still air and three design-relative pressures. The last three
columns keep the γ = 1.4 reference back pressures while γ varies.
A separate reservoir comparison covers nine round nozzles at twelve
supply pressures. Select path, width, volume, mass, temperature,
density, pressure, Mach, speed, cell count or pressure decay.
Changing wind keeps a common color scale. Select a value to inspect
the calculation. Italic values with an asterisk use bulk pressure
adjustment. **Save table CSV** includes the numerical values,
model cautions, inputs and transition pressures for the map.

Expand the line showing exit Mach and speed to compare the ideal
choked design with the discharge at the selected back pressure.
Both columns show Mach, static pressure, static temperature, speed,
density and mass flow. Net thrust includes the pressure force.
[At 1.25 times sea-level pressure](coverage/sizes.html#npr-round-1.25-wind)
the 9∶1 nozzle has a design speed of 1,093 m/s. The internal-shock
model gives 45.52 m/s and an exit temperature of 799 K. The
modeled exit state remains available when a strong wind prevents
a unique plume geometry. In the CSV, use `exit_speed_mps` for the
actual discharge and `design_speed_mps` for the choked reference.

The exit panel gives the modeled transition pressures. For example,
at the 9∶1 parallel exit and 2.0265 MPa reservoir, γ = 1.4, the
throat chokes as back pressure falls past 2.0206 MPa. The ideal
normal shock reaches the exit at 290.2 kPa. The design pressure is
17.34 kPa, the table pressure at about 12.69 km. The ambient Knudsen
limit at 300 K is 2.012 Pa. Using both pressure and temperature from
the atmosphere table, the same limit occurs near 77.54 km.
A missing height means the crossing falls outside the 0–80 km study
or the atmosphere table does not resolve it. A tilted exit can
produce a wave even at a pressure match. These limits do not locate
separation or a Mach disk.

Choose **Prior studies** to reproduce the 2,910 original settings.
After refinement their 1,966 estimates with a mixing endpoint include
262 with repeated pressure cells, 628 with no external train and 1,076
with a bulk pressure adjustment. Another 267 are open launch windows. The 677 unresolved
turns supply no size. **Main sweep** in the Study filter isolates
the original 1,871 cases. The [extra wind speeds](coverage/wind_limits.html)
and [unmodified sonic controls](coverage/sonic_bulk.html) add 1,039
settings. Their [operating inputs](coverage/additional_plumes_v1.csv)
and [gas by region](coverage/additional_regions_v1.csv) use the same units.
The conditional sonic starts and prescribed bend radii remain separate.

With all studies included, **What changes with wind?** compares 3,612
sources with both a wind and a still-air endpoint at the 50 m/s
setting. Omitting pairs with very cold gas or a large atmospheric
extent leaves 1,556. In that subset the median 10% path in wind
is 44.6% of its still-air value. The median relative width is 98.0%.
For the full envelope those figures are 45.5% and 19.6%. They
describe the selected inputs and the assumed entrainment law.

With **Prior studies** selected, **What changes with wind?** at 50 m/s has
385 matched pairs after the two model cautions are applied. For the
10% region the median wind-to-still path ratio is 44.1% and the
median width ratio is 97.8%. The entire dilute envelope gives
44.8% and 20.1%, respectively. The guide forms these ratios for
each source first. Dividing the two column medians generally gives
a different value. Removing both filters admits 686 pairs.

The guide uses 128 mixed rings with boundaries at the four concentration
levels and 1,281 requested tail stations. The original
[explorer](coverage/full.html) keeps the 32-ring, 161-station mixing
calculation and includes all eight mixing grids for comparison. The newer
gas study uses the original fixed grid and three aligned grids. The
pressure trials are the same. For an exit of 0.3385 m at an ambient
pressure of 14.45 kPa, the guide gives these values.

| Wind | Gas included | Path | Max width | Volume | Mean temperature | Exhaust mass |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [Still](coverage/sizes.html#T2-A2-G2-under-still) | All | 368.45 m | 135.74 m | 1,780,050 m³ | 301.6 K | 958.3 kg |
| [50 m/s](coverage/sizes.html#T2-A2-G2-under-wind) | All | 156.98 m | 29.60 m | 57,789 m³ | 304.2 K | 79.98 kg |
| [Still](coverage/sizes.html#T2-A2-G2-under-still?min=10) | ≥ 10% | 36.92 m | 2.944 m | 153.84 m³ | 358.4 K | 3.276 kg |
| [50 m/s](coverage/sizes.html#T2-A2-G2-under-wind?min=10) | ≥ 10% | 18.09 m | 2.899 m | 63.69 m³ | 361.4 K | 1.496 kg |

The most dilute gas can occupy most of the volume. The mass here is
gas present in the region at one instant. The supply rate is in kg/s.
Filter **Model cautions** to omit runs with a length or diameter above
one tenth of the local atmospheric scale height or with any gas below
100 K. These checks flag extrapolations. All endpoints still depend on
the closure and threshold choices. Ranges weight each sampled case
equally and do not represent flight probabilities.

### When does the full exit area become questionable?

[Check the nozzle](coverage/attachment.html) before using the
dimensions of an overexpanded plume. The exit pressure test compares
the actual supply-to-air ratio to an empirical limit for a turbulent
jet in still air. The wall calculation asks where the flow might
leave a contoured bell. The two checks use different data and ranges.
A possible separation point is inside the nozzle. It gives neither
a new plume origin nor the end of the exhaust.

For example, hold the throat area at 0.01 m², the supply at 2.0265 MPa
and 800 K and γ at 1.4. These are the original 10% exhaust regions
of the short bells, assuming full discharge over the exit. The
wind is 50 m/s across the axis. Each temperature is a volume mean.

| Bell | Altitude | Still path × width, m | Wind path × width, m | Still / wind, K | Still-air check |
| --- | ---: | ---: | ---: | ---: | --- |
| 9∶1 | 0 km | 16.21 × 1.27 | 6.71 × 1.24 | 357 / 363 | Possible separation at 59% of wall length along the axis |
| 9∶1 | 5 km | 19.12 × 1.53 | 8.60 × 1.50 | 325 / 331 | Below exit limit, no interior wall location |
| 9∶1 | 10 km | 24.33 × 2.00 | 11.32 × 1.97 | 295 / 300 | Above exit limit |
| 25∶1 | 0 km | 26.98 × 2.08 | 7.17 × 1.76 | 369 / 373 | Exit test outside range, possible separation at 27% |
| 25∶1 | 5 km | 22.71 × 1.79 | 8.43 × 1.73 | 333 / 340 | Exit test outside range, possible separation at 42% |
| 25∶1 | 10 km | 25.94 × 2.11 | 11.31 × 2.07 | 299 / 305 | Both tests outside range |

The [25∶1 bell at 5 km](coverage/attachment.html#alt-bell25-05km-still?min=10)
has a 0.564 m exit. Its candidate section just 0.284 m past the
throat is 0.369 m in diameter. The ideal gas immediately upstream
is at Mach 4.00, 191 K and 13.38 kPa. Keep the 22.71 m and 8.43 m
lengths conditional. A separated flow calculation could change both
the geometry and the gas state.

The [study](validation/supplements/nozzle_attachment_v1/README.md)
uses [NASA TP-1207](https://ntrs.nasa.gov/citations/19780022611).
Neither check applies to the wind cases. A favorable exit check in
still air does not establish attachment or pressure decay.

### What does a change of wind do to the size?

Open [the same 53 settings in four winds](coverage/coflow.html#round-9-0/under/2/3?model=standard&range=end_m&air=all&cut=2&change=absolute&omit=1).
These are the standard estimates after excluding any setting with
an overexpanded supersonic exit, gas below 100 K or a warning about
the extent of the plume in a uniform atmosphere in any of the winds.
This leaves 13 of the 21 nozzle designs. The sample includes fixed
pressures, ratios tied to the nozzle and altitudes of 0, 5 and 10 km.
The controls at sea level and 101,325 Pa appear separately. These
are sample medians, with no weighting by expected flight conditions.

| Air motion in m/s | 10% path range | Median 10% path | 10% width | Whole path | Whole width |
| --- | ---: | ---: | ---: | ---: | ---: |
| Still | 6.40–36.92 m | 19.07 m | 1.51 m | 187.92 m | 69.13 m |
| 50 across | 1.91–18.09 m | 8.60 m | 1.48 m | 82.50 m | 14.16 m |
| 50 along | 9.58–45.62 m | 23.90 m | 1.30 m | 463.16 m | 13.55 m |
| 50 along and 50 across | 3.26–24.80 m | 12.14 m | 1.28 m | 148.74 m | 11.65 m |

Path follows the centerline. Each width is the median of the
largest local diameters perpendicular to that path. The **10%**
selection keeps gas with at least 10% exhaust by mass at each
point. **Whole** extends to the modeled mixing limit, where every
ring has at most 1% exhaust, is within 10 K of the ambient temperature
and moves within 20 m/s of the air. A dilute plume can occupy most
of the volume. The assumed rate of air intake strongly affects these
distances.

| Air motion in m/s | 10% forward reach | Sideways drift | Gas volume | Temperature | Pressure | Mach |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Still | 19.07 m | 0 m | 20.76 m³ | 359 K | 54.03 kPa | 0.404 |
| 50 across | 7.97 m | 2.60 m | 8.08 m³ | 362 K | 54.06 kPa | 0.459 |
| 50 along | 23.90 m | 0 m | 19.89 m³ | 352 K | 54.03 kPa | 0.523 |
| 50 along and 50 across | 11.64 m | 2.98 m | 9.38 m³ | 355 K | 54.05 kPa | 0.564 |

These are medians for the 10% regions. Each temperature, static
pressure and Mach value is first averaged by volume within its own
plume. Different columns can have their median in different cases.
To see the variation within one plume, open its sections or choose a
maximum instead of a volume mean. Twelve of these 53 settings have
a standard train, 33 a bulk adjustment, seven a matched exit and
one a subsonic exit. A bulk calculation supplies sizes without a
resolved sequence of pressure cells.

Choose **Compare operating ranges** to change the nozzle, gas
cutoff, atmosphere, pressure method or quantity. Pick an extreme to
see its original plume. Changes in wind are computed within each
setting before ranking. The CSV includes skipped settings and
their reasons. The [pressure range](coverage/coflow.html#round-9-0/under/2/3?model=combined&range=shock_end_m&air=altitudes&cut=2&change=absolute&omit=1)
uses experimental trains only where the standard calculation gives a
bulk adjustment. Each comparison holds the nozzle and atmosphere
fixed across all four winds. With the three caution filters applied,
the [combined pressure calculation](validation/supplements/inlet_winds_v1/README.md#how-many-settings-have-pressure-cells)
adds 20 trains to the 12 standard trains. Across all 441 settings it
adds 183 to the original 49. That leaves 115 bulk estimates without
a cell count. The 72 open expansions still have no mixing endpoint.

### Save one size drawing for all four winds

In the [four-wind view](coverage/coflow.html#round-9-0/under/2/3)
choose a nozzle, an atmosphere and **Exhaust by mass**. Open
**Dimensioned drawing** and choose **Save drawing**. The SVG opens
in a browser or vector editor. It embeds every outline and label.

All four panels use the same scale. The outer contour follows the
chosen threshold. The darker contours show gas with more exhaust.
The shaded table row gives the measured size and volume means for
the selected region. The other rows let you compare up to five
nested regions. Adding their volumes would count gas more than once.

Each orange mark gives the end of one pressure cycle. The last
mark is larger. It locates the final confirming cycle, which can
end far upstream of the mixing limit. Unresolved pressure fields
have no marks. The span labels include the rims of tilted sections
on the full numerical grid. The outlines use fewer points to keep
the drawing small. Use the displayed dimensions or **Sizes and gas
CSV** for calculations.

In vacuum or thin air the drawing changes to a single retained
expansion at the selected density drop or earlier model stop.
The final size stays unknown.

### How much space does a curved plume occupy?

Open **Space occupied** in the [straight and curved comparison](coverage/pairs.html#round-9-0/under/0)
or the [four winds](coverage/coflow.html#round-9-0/under/0/1). Each
axis has its own scale shared by all winds. The origin is the center
of the exit. X follows the nozzle, Y follows the crosswind, and Z is
perpendicular to both. For example, take the parallel 9∶1 nozzle in
14.452 kPa air at 300 K with the reference supply.

| Gas selected | Wind (m/s) | Path (m) | Centerline end X (m) | Forward edge X (m) | Y interval (m) | Z span (m) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Whole | Still | 368.45 | 368.45 | 368.45 | −67.87 to 67.87 | 135.74 |
| Whole | 50 across | 156.98 | 49.16 | 63.86 | −1.08 to 140.03 | 29.60 |
| Whole | 50 along | 870.45 | 870.45 | 870.45 | −14.09 to 14.09 | 28.19 |
| Whole | Both | 283.51 | 225.07 | 233.19 | −0.73 to 176.52 | 24.28 |
| At least 10% | Still | 36.92 | 36.92 | 36.92 | −1.47 to 1.47 | 2.94 |
| At least 10% | 50 across | 18.09 | 16.94 | 17.08 | −0.58 to 5.20 | 2.90 |
| At least 10% | 50 along | 45.54 | 45.54 | 45.54 | −1.28 to 1.28 | 2.56 |
| At least 10% | Both | 24.80 | 23.92 | 23.93 | −0.51 to 5.81 | 2.53 |

In the dilute crosswind case the gas extends 14.71 m farther
forward than the end of the centerline. The tilted sections of the
jet account for the difference. The bars enclose the disks along
each chord of the numerical field. Coordinates within the geometric
tolerance of zero appear as ≈0. The CSV retains the signed values.
Use **Volume** for the gas itself. Multiplying the three spans
includes empty parts of the box.

Select **Axial span**, **Downwind span** or **Out-of-plane span**
in the [nozzle grid](coverage/pairs.html#round-9-0/under/0?grid=span_y_m&flow=50)
or the [operating ranges](coverage/coflow.html#round-9-0/under/0/1?model=standard&range=span_x_m&air=all&cut=0&change=absolute&omit=1).
A selected pressure cell encloses its core gas. In rarefied air or
vacuum the box covers the selected expansion window only.

### How much does resolving the cells matter?

In the [wind example](coverage/sizes.html#T2-A2-G2-under-wind?min=50)
expand **What changes without the cells?** Both fields have the same
reservoir, nozzle, ambient gas, wind and mixing grid. One follows the
cycles to pressure decay. The other uses the smooth bulk pressure
adjustment normally reserved for unresolved shocks.

| Quantity in gas with ≥ 50% exhaust | Repeated cells | Bulk adjustment |
| --- | ---: | ---: |
| Path | 8.46 m | 6.06 m |
| Axial reach | 8.41 m | 6.04 m |
| Drift | 0.746 m | 0.320 m |
| Maximum width | 0.565 m | 0.601 m |
| Volume | 1.026 m³ | 1.151 m³ |
| Mean temperature | 330.1 K | 340.6 K |
| Peak static pressure | 20.83 kPa | 17.34 kPa |
| Peak Mach | 4.54 | 3.94 |

Both estimates end at 156.98 m for the full envelope. The calculation
sets the rate of air intake from net discharge, wind and dilution.
After the pure core is gone, both solutions follow the same evolution
in dilution and meet the same terminal criteria. Similar whole lengths
can therefore coexist with different internal states and geometry.

The [radial damping comparison](coverage/relaxation.html#M2-1.85)
shows how the pressure waves can change within the same envelope.
For the Mach 2 nozzle at β = 1.85 in NASA TM-84521, these are individual
32-ring calculations. β refers to the fully expanded Mach number
through $M_j = \sqrt{1+\beta^2}$. D is the nozzle exit diameter.

| Radial relaxation | Completed cells | Pressure end | Path to 10% exhaust | Maximum width at 10% |
| ---: | ---: | ---: | ---: | ---: |
| 0.125 | 25 | 25.84 D | 118.06 D | 8.67 D |
| 0.25 | 14 | 18.53 D | 118.06 D | 8.67 D |
| 0.5 | 8 | 13.10 D | 118.06 D | 8.67 D |

The 10% boundary in each run is far past the last pressure cell.
The common downstream mixing law explains the agreement in those
columns. Pressure data over a short interval cannot verify the
extent of that tail. See the [paired checks](validation/supplements/relaxation_tm84521_v1/README.md)
for the zero damping control, the finer grid, the measured pressure
variation and which launches pass all the checks. The
[longer zero-damping run](coverage/pressure_tail.html) is a separate
test of the stopping limits. Its first 64 cycles last 42.83 D on
32 rings. It still has pressure variations larger than 1% at 87.17 D.
On 32 rings it takes 565 cycles to meet the pressure criterion at
129.97 D. On 64 rings it takes 2,261 cycles at 260.75 D. Both runs
conserve mass, thrust and energy through every cycle. The difference
in distance is too large to treat either as a physical prediction.
Use the separate checks on measured pressure and grid sensitivity.

The same [extended test at all 28 earlier cell limits](coverage/undamped.html)
reaches the 1% criterion in every run. Two endpoints have pressure
warnings. All ten complete pairs show a large dependence on radial
resolution. Doubling the number of rings increases the count by
a factor of 3.83 to 4.23 and the distance by 1.96 to 2.06. These
undamped counts stay out of the sizing table.

The [paired results](coverage/pressure_adjustment_v1.csv) keep the
original decision, primary pressure stop, input digest and numerical
checks. When pressure grids disagree, a 64-ring trial that reaches
decay can show sensitivity to the pressure model. The guide keeps the
bulk estimate and withholds a cell count. A failed primary trial or
a turn without unique sections leaves the comparison empty.

### Compare a range of nozzles and atmospheres

Choose **Compare all 21 nozzles** in the [quick comparison](coverage/pairs.html#round-9-0/alt-15/0.1).
The rows identify the nozzle family, exit to throat area ratio and
cone angle where applicable. Each column is one operating condition.
Choose an altitude, an absolute back pressure at 300 K or a pressure
relative to the γ = 1.4 design. In vacuum the columns give six
density ratios relative to the exit. There is no wind partner there.

Select **Still air**, **50 m/s wind** or **Wind − still**. The last
choice subtracts measurements in the displayed units for the same
nozzle and atmosphere. For example, the 9∶1 reference example loses
18.84 m of path to 10% exhaust in the wind. Values cover only the
region you choose. Pressure cycles and decay distance always refer to
the entire core. Cycle ranges include all ten trials or 15 for the
delayed cone cases. Color and CSV values refer to the selected field.

To see where pressure cells have been resolved, open the
[combined grid](coverage/pairs.html#round-9-0/alt-20/0.1?grid=complete_cells&method=combined&flow=50).
Choose **Combine available cells** under **Pressure**. The grid keeps
the standard 64-ring pressure solution where available. A triangle in
the lower left marks a 32-ring experimental solution filling a gap.
A difference uses the same model for both winds. The CSV records the
model and pressure grid for each case. Selecting a value opens that
model. Switch to **Standard** or **Experimental** for separate
comparisons. The page address preserves the current grid choices.

For a quick size range choose **By condition** to see the
[variation across nozzles at each altitude](coverage/pairs.html#round-9-0/alt-20/0.1?grid=end_m&method=combined&flow=50&group=air)
or **By nozzle** to see the
[variation across altitudes for each nozzle](coverage/pairs.html#round-9-0/alt-20/0.1?grid=end_m&method=combined&flow=50&group=nozzle).
Click a low or high value to open that field. The middle marker is the
median of the available values, averaging the central two in the
displayed units when the count is even. Each case has equal weight.
Missing fields have no rank. **Exclude flagged** omits estimates
carrying a caution and updates the number used. **Save ranges CSV**
records coverage, flags, methods and the two extremes. These are
ranges of modeled conditions. They give no uncertainty bound for
an individual plume.

A dot marks a bulk estimate. A gold corner indicates a modeling caution.
Focus or hover for its meaning. Select a value to open its two outlines.
**Open** means the model provides an initial expansion. **Fold** means a
turn could give two owners to one point. **Rerun** indicates a size
change that needs a new solve. A bulk pressure estimate has no decay
path. An unneeded train has zero cycles.

**Save grid CSV** includes both measurements, support flags, original
IDs and input hashes. The sampled nozzles share a 0.01 m² throat.
[Enter a diameter](#use-a-different-exit-diameter) before opening the
grid to compare them at the same exit size instead. Those estimates
assume geometric similarity and keep the original input hashes.

### Compare the gas in straight and curved sections

Open [the 9∶1 sections](coverage/pairs.html#round-9-0/under/0.1?sections=exhaust-bands&property=volume_mean_temperature_K)
or expand **Compare gas by region**. The two sections share an exit
position along the horizontal axis, a length scale and a color scale.
The nozzle points right. Wind points up. The white circle marks the
last pressure cycle of the displayed grid when it lies inside the
selected region. Use the trial table for the spread across grids.

- **Exhaust bands** separates the gas by local exhaust mass fraction.
  For the 10% outline, the outer band contains 10% to below 50%
  exhaust. The inner band contains at least 50%. **Whole** shows all
  five disjoint bands including the dilute rim.
- **Core and mixing layer** shows the entire modeled plume. Where a
  repeated train is supported, the pressure cells divide the core.
- [Pressure cells only](coverage/pairs.html#round-9-0/under/0.1?sections=pressure-cells&property=peak_departure)
  numbers the cycles. Peak pressure departure is the largest absolute
  difference from ambient in the reference cycle, divided by ambient
  pressure. The colors use a logarithmic scale for this quantity.
- For an [open expansion](coverage/pairs.html#round-9-0/vacuum/0.1/density/0.1?sections=retained&property=volume_mean_density_kgpm3)
  only one section is drawn. The heading gives the fraction of exit
  density actually reached. The case has no mixing endpoint.

Hover over a section or focus its row. The table lists start and
end along the path, greatest diameter, occupied volume and the selected
property. A color applies to a whole region. A volume mean may differ
substantially from the temperature, pressure or Mach number on the axis.
For the spatial variation use [the native gas field](#get-colored-geometry-and-native-gas-states).

**Save sections SVG** keeps the two drawings to scale. **Save regions
CSV** includes SI values, extrema and volume means, inventories, pressure
endpoints, source identifiers and the RGB color of every part. In this
file fractions and relative pressure departures are ratios. The drawing
shows them as percentages. Add volumes or masses within one
partition and one wind setting. The core view and the exhaust bands
partition the same gas when **Whole** is selected.

### Inspect and save the current comparison in 3D

Choose **Inspect in 3D** from the [paired example](coverage/pairs.html#round-9-0/under/0.1).
Choose **Flow** to switch between still air and wind. The two plumes
use the same color range for the selected regions. Drag to orbit,
scroll to zoom, and choose a region to isolate it. Its panel gives
path limits, three-dimensional bounds, width, volume, gas and exhaust
mass, temperature, pressure, density, speed, Mach and exhaust fraction.

| Regions | What the colored solids contain |
| --- | --- |
| Selected exhaust level | The adjacent concentration bands above the cutoff. For example, ≥ 10% includes the 10–50% and ≥ 50% bands. **Whole** includes all five bands. |
| Core and layer | The full modeled plume with a hollow layer around the core or its pressure cells. Where the core is absent the layer fills the plume. |
| Pressure cells only | Each complete cycle in the unmixed core. The color initially shows peak pressure departure on a log scale. Available on trains that pass all ten pressure trials. |
| Exit density | The selected unmixed, straight expansion in very thin air or vacuum. Only the supported portion is exported. It has no mixing endpoint. |

Open the [last cell](coverage/pairs.html#round-9-0/under/0.1/cells/14?diameter=0.25)
then select **Inspect in 3D** to highlight cycle 14. Choose **All cells**
to restore the whole train. **Save full GLB** saves the entire selected
partition, including the side hidden for the cutaway. Use **Save cutaway
GLB** inside the inspector for a half model or **Save 3D page** for
the interactive view with both meshes. The files work offline. Choosing
a particular region in the inspector only changes the view.

One material represents each region. The mesh `extras` retain the
region’s bounds, inventories and local extrema. The scene `extras`
identify the underlying input, pressure treatment, color range and
selected partition. A [custom diameter](#use-a-different-exit-diameter)
uses uniform glTF node scales on the verified vertices. Apply each
node’s transform once when reading positions. Volumes, measurements and
section centers in `extras` already refer to the selected size. The
input hash remains attached to the reference run. These exports use
the simplified surfaces. For point values or per-vertex colors, see
[the native solver output](#get-colored-geometry-and-native-gas-states).

### Use the geometry in another viewer

Choose **Save regions JSON** in either region viewer. For a batch
export, run the command below from the repository root. It uses the
same sampled sections as the two GLB viewers. There is no new solve.

```bash
python3 -m scripts.export_plume_regions --output build/plume-regions.zip
python3 -m scripts.export_plume_regions --output build/plume-regions.zip --check
```

Open `index.csv` for the whole plume values and the corresponding
`cases/*.json` paths. Every setting has a record. An open window
keeps just the initial expansion. A rejected turn has no primary
geometry. The CSV and JSON both include the design and actual
discharge, with Mach number, velocity, pressure, temperature,
density, mass flow, net thrust and exit energy flow. This also
keeps the outlet conditions available for withheld geometries.

For dimensions and gas without a JSON reader, open `regions.csv`.
Choose one `guide_case_id`. Filter `partition` to `bands` for five
disjoint exhaust bands, or to `core_and_layer` for the cells or core
and the mixing layer. Each partition adds up to the whole plume.
`summary` rows overlap. Sort `cell` numerically to follow the pressure
cycles. `region_key` names the matching volume in the JSON.

The complete archive holds 9,732 primary records and 3,183 conditional
alternatives. It has 117,921 primary table rows and 37,915 conditional
rows, including summaries. Across 23,239 partitions the sums of volume,
exhaust mass, gas mass, total enthalpy and internal plus kinetic energy
agree with the retained inventories to within 9.08 × 10⁻⁸ relative.
This checks the sampled archive against its source inventories.

Use `span_x_m`, `span_y_m` and `span_z_m` for the dimensions of the
box containing the region. The exit is at the origin, x follows the
nozzle axis and y points downwind. The spans include the tilted rims.
A curved plume can extend farther across the wind direction than the
diameter of its widest normal disk. `window` rows describe only the
initial expansion. `conditional_regions.csv` uses the same columns.
Choose one alternative `case_id` within a `guide_case_id` before
combining any volumes.

To inspect one result without making the ZIP, use its guide ID.

```bash
python3 -m scripts.export_plume_regions --case-id T2-A2-G2-under-wind \
  --output build/under-wind.json
```

The batch format is `exhaust-plume.regions@1`. Each section contains a
center, a tangent angle and six radii in metres. For a disk at `(x, y, 0)`,
tangent angle `a`, radius `r` and azimuth `b`, the point on the rim is

```text
(x - r sin(a) cos(b), y + r cos(a) cos(b), r sin(b)).
```

Use `partitions.core_and_layer` to draw individual cells and the
surrounding layer, or `partitions.bands` for adjacent gas bands.
Each key selects an entry under `regions`. The `inner` and `outer`
fields name columns in `geometry.rows`. Null inner means the axis.
Indices `first` and `last` include both endpoints. Neighboring cells
share a disk. A band with equal radii has no thickness. Close any
exposed ends and collapse zero radii to tips.

The regions include gas mass, exhaust mass, energy, bounds and the
minimum, maximum and volume mean of each gas property. The sampled
geometry is for drawing. For a point query or native computation,
save the embedded `input` as its own file and use `--full --config`.
For the 685 withheld turns and 376 unresolved sonic openings,
`conditional_models` gives three separate calculations per input.
Each records the assumptions, exact input, geometry, gas regions and
any pressure history from its particular start. The main turn remains
withheld and the main sonic estimate still uses bulk adjustment.
Use one model at a time. The archive index counts the alternatives
separately from the operating points.

For the 2,382 supersonic settings with an [experimental pressure comparison](mixed_pressure.md#compare-the-same-nozzle-with-and-without-this-calculation),
`mixed_start` records the decision and ten pressure trials, including any
unsuccessful attempts. An admitted field appears in `conditional_models`.
Use `mixed_handoff_diameters` in `conditional_regions.csv` to select
these fields. The 32 pressure rings describe the core. The 128 aligned
mixing rings resolve the concentration bands. No standard record gains
a pressure cell from this choice.

In thin air and vacuum, `initial_expansion.windows` contains all six
straight expansion requests, each with an exact still-air input,
terminal properties, gas inventory and a list of axial stations and
outer radii. Select just one of these overlapping windows. The
field `distance_to_density_m` is blank for an unreachable target.
`retained_length_m` gives the part supported by the calculation.
There is no mixing endpoint or modeled wind deflection in these files.
The archive README gives the axis conventions and the meaning of stops.

### How closely do the meshes match the modeled regions?

The [mesh ledger](coverage/mesh_checks_v1.json) covers 324,404 closed
surfaces. The four main views supply 302,606 meshes. The 1,038
bulk replacements add another 21,798. It includes full and cutaway versions and
all six density requests for each straight launch. The preferred guide
accounts for 202,552 surfaces. The other surfaces include superseded
pressure trains, which are excluded from the preferred results.

The [mesh check](../scripts/check_plume_meshes.cjs) runs the viewer’s
geometry code. It checks paired edges, the connected ring of triangles
at every vertex, shared disks between consecutive cells, the sum of
each partition and the volume after mirroring a cutaway. Within each
drawing the volumes agree to 10⁻¹¹ relative. Across the tested shapes
the largest relative volume discrepancy from the model is 0.477%
for a launch window, 0.455% for a concentration band and 0.418% for
a pressure cell, rounded up. Use the inventories for quantitative work.
The triangles approximate circular sections and curved paths.

```sh
node scripts/check_plume_meshes.cjs --check
```

### Use the guide without a connection

The [quick comparison](coverage/pairs.html) works as a single local
file. Each combination of gas and supply temperature has 420 wind
pairs and 21 vacuum launches with no wind partner. At very low density
the model treats the launch as a straight expansion even in wind.
Choose **Target density relative to the exit** to see how large it
is at 90%, 50%, 10%, 1%, 0.1% or 0.01% of exit density. The table
gives both the mean and the tip conditions. If a model limit comes
first, the page shows the actual density at that limit. The mass
fraction of exhaust stays at 100% in these open windows.

Choose **Save drawing** to keep the outlines, scale and measurements
in a vector file. In the region view **Save values CSV** keeps all
five gas thresholds. In the cell view **Save all cells CSV** keeps
each core inventory and pressure peak. **Save six windows CSV** gives
the requested and attained densities in a free expansion. Zooming the
drawing preserves the measurements. Entering a new exit diameter
applies the [similarity estimate](#use-a-different-exit-diameter).

The two supply selectors switch between 7,749 settings with three
temperatures and three ratios of specific heats. The page loads
each setting locally when selected. For a browser without local
decompression, request a single supply with `--output`. Changing γ leaves the nozzle, molar
mass and atmosphere fixed, including the three back pressures defined
relative to the γ = 1.4 design. The selected gas and temperature are
part of the saved drawing, CSV and page address. To generate the
default page or choose a different supply, run these commands after
the ten-trial gas view is ready.

```sh
python3 -m scripts.coverage_pairs
python3 -m scripts.coverage_pairs --check
python3 -m scripts.coverage_pairs --gamma 1.2 --temperature 1500 --output build/hot-plumes.html
python3 -m scripts.coverage_pairs --all-gases --output build/all-plumes.html
```

Open `docs/coverage/sizes.html` with the other study files in the same
folder. To open the paired plumes, local gas, air motion and Mach 1 inlet in
a single offline file, build the compact comparison below. It opens
on the paired plumes. **Compare four winds** carries the current
nozzle, atmosphere and concentration to the air motion page at
the original diameter and γ = 1.4 supply. **Choose a gas condition**
opens the local sections at those settings. Use the other tabs
to resume the last view on each page. The address includes the
full path to the chosen pressure cell.

```bash
python3 -m scripts.pack_plume_guide --comparisons-only --output build/plume-comparisons.html
```

Add `--all-gases` for all nine supplies in the comparison. The
compact pack otherwise includes all three gases at 800 K. The
four-way wind comparison keeps the 800 K, γ = 1.4 supply, and the
Mach 1 study keeps its measured and guide conditions. To include
the full size guide, its four geometry viewers and their downloads
in the file, use the following commands.

```bash
python3 -m scripts.pack_plume_guide --output build/plume-guide.html
python3 -m scripts.pack_plume_guide --output build/plume-guide.html --check
```

Open `build/plume-guide.html` in a browser with gzip decompression
support. Use the 3D controls to inspect a cutaway and export the
selected solids. The one-file guide decompresses each study locally.
It includes the numerical pressure trials and regional properties.
The measurement reports, original grids and full CSV archives remain
in the project folder.

### Inspect a shape on the original grid

Pick a nozzle and an atmosphere in the [full explorer](coverage/full.html). Choose **Compare still air and wind**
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
| Every ring within 10 K of ambient | 179.7 m | 65.9 m |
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
Both primary runs count 14 cycles. For 32, 64, 96, 128, 192, 192 with
half the step factor, and 256 rings, the counts are 14, 14, 15, 15, 16,
16 and 16. Decay occurs at 9.31–10.01 m
in still air and 8.46–9.04 m in wind. The
crosswind case extends to x = 63.9 m and y = 140.0 m when the rim is
included. Its regions span 156.2–404.8 K and 6.66–20.83 kPa. Peak Mach
is 4.54. The last section is 0.505% exhaust by mass on average when the
most concentrated ring reaches 1%. Requiring 0.5% in every ring extends
the path to 409.8 m.

### How far is the plume if I change the cutoff?

Open **Where should the whole plume end?** in the
[size guide](coverage/sizes.html#T2-A2-G2-under-wind). Set the allowed
exhaust mass fraction, temperature difference and velocity difference
independently. The highlighted row is the last condition to be met.
For instance, at 50 m/s wind, keeping 10 K and 20 m/s as the temperature
and velocity limits gives these estimates on the aligned grid.

| Exhaust limit | Path | Axial reach | Drift | Max width | Volume | Mean temperature |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2% | 67.1 m | 35.6 m | 49.6 m | 20.9 m | 10,610 m³ | 308.1 K |
| 1% | 157.0 m | 49.2 m | 138.4 m | 29.6 m | 57,790 m³ | 304.2 K |
| 0.5% | 409.8 m | 68.3 m | 390.4 m | 41.8 m | 323,300 m³ | 302.1 K |

The pressure cells fade at the same distance for all three. At 2%
exhaust, changing only the temperature tolerance to 5 K moves the
end to 155.6 m. That temperature limit now determines the size.
The last section can be narrower than the widest one along the path.

**Save all 27 choices CSV** includes each recovery distance and the
peak remaining differences at the end. **Save input JSON** in that panel
saves the original nozzle with the selected limits. Use that file to
[generate the geometry](#get-colored-geometry-and-native-gas-states).
The map and the precomputed 3D surfaces keep their original limits.

The [recovery table](coverage/mixing_limits_v1.csv) records nine events
per successful extension. Each row describes the volume from the exit
to that event. Use the longest of the three paths for a given choice.
Never add the three volumes. The events share one trajectory to the
tightest limits. A weak jet may already satisfy the velocity limit at
the exit. Its initial disk has zero volume and no volume average.
A failed extended sweep supplies no alternate size. An open expansion
requires a density criterion instead of a mixing limit.

### How much does air intake change the plume?

Select this comparison in the size guide at any modeled endpoint.
It reruns the mixing calculation with shear coefficients 0.070 and
0.075 alongside the 0.060 reference. All three runs retain the same
source, ambient gas, wind, pressure march, resolution, profile and
recovery limits. Only the rate of shear-driven air uptake changes.
The selected exhaust fraction controls the reported volume, size,
gas and exhaust masses and properties. Mean values are weighted by
volume. The table also gives the full path and, for a resolved train,
the last cell position. Use the input buttons to generate either
alternative with the same pressure checks as the guide. If a modified
sweep would give two owners at a point, its dimensions stay blank.

For the 9∶1 nozzle in the opening example, raising the coefficient to
0.075 shortens the full path from 368 to 295 m in still air and from
157 to 156 m in the 50 m/s crosswind. The 10% region in wind shortens
from 18.09 to 16.96 m and its volume falls from 63.69 to 60.89 m³.
The 14 primary pressure cycles occupy 8.46 m and 8.00 m, respectively.
Changing the rate at which the core shrinks can move the cells even
when the pressure march is unchanged. See the
[paired calculation records](coverage/shear_sensitivity_v1.csv)
and [measurement comparisons](coverage/round_jets.html).
These sensitivity runs do not supply confidence intervals.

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

### Which gas meets a local condition?

Open the [local sections](coverage/local.html). Choose a nozzle,
atmosphere and pressure model, then pick a condition. Compare the
wind rows or select another nozzle from the table. **Save section**
exports a vector drawing. **Save selection** gives the measured spans,
field ranges, quantities and projected outlines. **Save input** and
the command below it reproduce the full annular geometry. The
[measurements](coverage/local_v1.csv) keep one row per condition and
field, including valid empty selections. The [pocket table](coverage/pockets_v1.csv)
gives a second view with one row per connected volume. Choose a pocket
in **Connected gas** to see its position, mass, pressure, Mach and
temperature. The wind rows still compare the entire selection.

The guide has 1,548 standard fields and 928 alternate fields
across 441 settings. Its 22,179 selections include 3,591 empty
results. The other 18,588 selections have 60,274 connected
volumes. These include 382 volumes from the two extra cone
studies reported separately in the coverage matrix. For a moving
vehicle, [compare gas pockets in different winds](#locate-gas-pockets-in-headwinds-and-tailwinds).

Two bands connect when they share a surface of positive area. A
point or ring of contact alone leaves two separate pockets. The
two sides of a hollow shell are one pocket in three dimensions.
The [1% pressure example](coverage/local.html#round-9-0/under/pressure/still/standard)
has 14 pressure cells and 13 occupied path intervals. Those intervals
contain **23 gas pockets**. Each has a unique component number within
this selection. Pocket numbers start at the nozzle and proceed toward
the tail. A different wind or threshold can split or merge pockets.

For a 9∶1 round nozzle underexpanded into 14,452 Pa air at 300 K,
the 339 mm exit supplies gas with total temperature 800 K. Distances
below follow the centerline and include any preceding gaps.

| Wind in m/s | Last cell (m) | Last Mach > 1 (m) | Last T ≥ 400 K (m) | Last p > 1.08 ambient (m) |
| --- | ---: | ---: | ---: | ---: |
| Still | 9.31 | 10.17 | 10.96 | 5.20 |
| 50 across | 8.46 | 8.46 | 8.52 | 4.91 |
| 50 along | 9.54 | 12.32 | Empty | 5.28 |
| 50 along and 50 across | 8.78 | 9.44 | Empty | 5.00 |

The [still gas above 400 K](coverage/local.html#round-9-0/under/warm/still/standard)
first occupies a shell around a cold, rapidly expanding center.
The model puts its peak at 403.4 K. The cutoff is close enough to
that peak that a change in mixing can remove the entire volume.
Static temperature can fall well below the reservoir temperature.
For [pressures over 108% of ambient](coverage/local.html#round-9-0/under/compression/still/standard)
the six occupied path intervals together measure 1.88 m. Their
volume is 0.0353 m³. Their last position is 5.20 m. Neither the
number of intervals nor the last position determines the number of
pressure cycles. The two quiet cycles in the decay rule can extend
past all the pressure intervals.

The four-wind calculation has 369 nozzle and atmosphere combinations.
The other 72 use the last retained density window in thin air or vacuum,
with the earliest of the density, pressure and continuum limits.
A selection that reaches that edge can extend farther. In vacuum use
absolute temperature or Mach. No ambient gas is available for relative
limits. In a bulk calculation the approximate adjustment can miss
pressure peaks. The mixed and Mach 1 inlet choices have separate
pressure trials in still air and crosswind.

To build a single interactive 3D comparison from the repository, run

```bash
python3 -m scripts.coverage_pockets --setting round-9-0/under \
  --output plume-gas-3d.html
```

The file includes all applicable conditions and available wind vectors
for that setting. Switch winds or conditions, isolate a pocket,
then save the GLB or a self-contained copy of the view. Open **Get the
input and original annuli** in the local guide to copy the command for
another nozzle and pressure model.

### Rotate and save local gas volumes

To carry the section measurements and 3D geometry together, build a
standalone page for a setting. Repeat `--setting` to add other nozzles
and atmospheres. Each setting includes its available winds and pressure
models. The following commands assume the current [local guide](coverage/local.html).

```bash
python3 -m scripts.coverage_surfaces --setting round-9-0/under --output selected.html
node scripts/check_gas_surfaces.cjs selected.html --colors --individual
```

Open the page and choose a condition. Select **Inspect in 3D** for
the whole selection or choose a connected pocket first. Switch color
between temperature, static pressure, density, Mach, speed and exhaust
mass fraction. **Save GLB** exports the selected solids in metres.
**Save 3D page** embeds the current view. An empty selection has
no geometry. A boundary reaching the last retained station may continue
downstream. Its closing cap shows the limit of the data.

For the entire guide, keep the page and its adjoining `surfaces`
folder together. The page loads the selected field from disk on demand.
Use a new output name or add `--check` to compare an existing file
with a fresh run. Building the complete archive repeats the flow solves.

```bash
python3 -m scripts.coverage_surfaces --workers 4 --output gas-volumes.zip
python3 -m zipfile -e gas-volumes.zip gas-volumes
node scripts/check_gas_surfaces.cjs gas-volumes/index.html
```

Open `gas-volumes/index.html` after extracting the archive. The Node
check rebuilds the same GLBs as the page. It pairs every directed
triangle edge with one opposite edge and compares each solid with
its annular volume. The allowed difference is 0.5% per pocket. Each
cross section uses 48 segments around its local axis. Gas values come
from the occupied side of the boundary. Use the original annuli to
sample the interior.

### Select other gas conditions

For a custom threshold, choose a field, comparison and SI value.
Repeat `--where` to require all conditions at once. For example,
select supersonic gas where pressure exceeds 108% of ambient.

```bash
exhaust-plume-visualize --full \
  --config fixtures/products/visual_full_v1.json --align-exhaust \
  --where mach gt 1 --where pressure_ratio gt 1.08 --selection-glb \
  --summary --output-dir supersonic-compression
```

| Field | Local measurement |
| --- | --- |
| `temperature_K`, `pressure_Pa` | Static temperature or pressure |
| `density_kgpm3`, `speed_mps`, `mach` | Density, speed or Mach number |
| `exhaust_fraction` | Mass fraction from the nozzle, from zero to one |
| `temperature_excess_K` | Signed temperature difference from ambient |
| `pressure_ratio` | Local pressure divided by ambient |
| `pressure_departure` | Absolute difference of the ratio from one |

Use `gt`, `ge`, `lt` or `le` for >, ≥, < or ≤. A selection
is evaluated on the complete retained field. The concentration mesh
option `--minimum-exhaust` separately controls the surface export.
Add `--where exhaust_fraction ge 0.1` to include that limit in the
selection. The cuts overlap and should be compared individually.

`visual_full_selection.json` gives the intervals, outer dimensions,
volume, gas mass, exhaust mass and field ranges. An empty selection
has zero volume and no start, end or gas properties. In each occupied
half of a station interval, the geometry lists disjoint radial runs
within the core or mixing layer. For half index *h*, interpolate
between fractional station indices *h*/2 and (*h* + 1)/2. Interpolate
center, radii and normal linearly and normalize the resulting normal.
Use the stored ring indices from `first_ring` through the ring before
`past_last_ring` to locate the original states in `visual_full.npz`.
Always use the nearest occupied endpoint for a ring that opens or
closes. Rotate each annulus about the local normal. The integrated
volume excludes holes and gaps. The widest diameter and Cartesian
bounds enclose them. The SVG section simplifies the visible edges.
Small steps arise when a local state crosses the threshold.

The geometry array `component_by_annulus` maps each radial run to its
entry in `components` by the one-based component number. Include
`--selection-glb` for a 3D model of the nonempty selection. The file
`visual_full_selection.glb` stores a selectable, closed mesh per
component. Open `visual_full_selection.html` to turn the model,
isolate one pocket, inspect its state and download the original GLB.
Neighboring bands share the open area of their common
face. Only the exposed remainder appears as a cap. Surface colors
use one scale for all components and interpolate between occupied
boundary samples. Choose the color quantity with `--channel`.
Measurements in the mesh metadata use the original circular sections.
At 40 segments, inscribed polygons reduce the displayed volume of
the pressure example by about 0.41%. The surface can omit planes on
smooth stretches. Every cap and change of connectivity stays in place.
A further volume difference above 0.1% relative to the expected
polygon volume triggers a retry using every native plane. Use
`selection_glb(flow, report, compact=False)` for all original planes.
An empty selection still gives
a report and a preview, with no selection mesh.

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
for the full shape. If a ring has zero area at one end, the occupied
end supplies its gas state. Adjacent cells split a shared station at
the interface. `core_volume_m3` and `layer_volume_m3` in the NPZ retain
those contributions by native station and ring, summed over adjacent
segments. The core array is absent if the model has no core. A single section has no volume or inventory table. Resizing
all lengths by the same factor scales the masses and volumes by its cube.

### What gas does a point or a region contain?

In the [plume explorer](coverage/full.html), move the distance and radius
sliders in **Local gas properties**. Expand **Composition and total
temperature** for the mass fractions, local heat capacity, speed of sound
and total temperature in the nozzle frame. For an integrated result,
choose a cell, layer or concentration in **Gas by region** and expand
**Gas components and energy in this region**. The point is sampled. The
integrals use the full native rings and the same boundaries as the gas
mass calculation. Browser sizing at a different diameter applies the
same similarity assumptions as the geometry.

The two streams are the nozzle gas and its surroundings. The source
file can specify `species_mass_fractions` separately under `gas` and
`ambient_gas`. For example, this list would label two constituents
in one stream.

```json
[
  {"species": "A", "mass_fraction": 0.4},
  {"species": "B", "mass_fraction": 0.6}
]
```

Names are case sensitive and passive. The list for each stream must sum
to one or be empty. An empty list leaves that stream unnamed. If both
streams contain B, the model combines their contributions. Both gases
in the example atlas carry the label `dry-air` with separate gas settings.
Use the **exhaust fraction** to distinguish material from the nozzle.
The labels provide no chemical or optical prediction. Each input stream
uses its specified molar mass and constant ratio of specific heats.

For a local exhaust mass fraction *f*, mass average the two specific
gas constants and the two specific heats at constant pressure. Compute
the local ratio of specific heats from these mixed values. The total
enthalpy per kilogram is the static enthalpy plus half the squared
speed, including radial motion. The reference for sensible enthalpy is
zero at 0 K. In the surrounding gas include the wind kinetic energy.
The local check recomputes pressure, Mach and total enthalpy from each
occupied state. The section flux audit remains separate.

The integral of total enthalpy is the sum of the two stream masses
multiplied by their respective total enthalpies per kilogram. Subtract
volume times the volume mean static pressure for internal plus kinetic
energy. For example, the 10% region on the original grid contains
**8.25 MJ** of total enthalpy in still air and **3.45 MJ** in wind.
The corresponding internal plus kinetic energies are 6.01 and 2.53 MJ.
These numbers include entrained air and exclude chemical energy.

The [gas routines](../src/exhaust_plume/products/plume_gas.py) expose
`point_gas(case, state)` and `audit_gas(flow)` in Python. Use
`spatial_inventory(flow, include_gas=True)` to attach the mass and
energy totals to every region. The command-line exporter includes
these by default. Look for `gas_basis`, `gas_audit`, `sample.gas` and
the `gas` object on each inventory row. The per-case CSV stores
`species_mass_kg` as a JSON object, and the split GLBs carry the same
fields in their metadata. In the NPZ, combine the two rows of
`gas_species_mass_fractions` in `gas_streams` order using the local
exhaust fraction. Columns correspond to `gas_species`. A pure core has
a fraction of one. An empty volume contributes zero mass.

### Does each cell conserve mass, momentum and energy?

A pressure cell in the inventory covers its **unmixed core**. Gas passes
from that core into the surrounding layer. To check conservation across
a cell, include **both** regions and the air that enters between the
two faces. Use the [cell balance calculation](../src/exhaust_plume/products/plume_cells.py)
as `cell_balances(flow)` or read `cell_balances` in `visual_full.json`.
The list contains one record per complete retained cycle. A truncated
solution can have balances without having reached pressure decay.

The outlet of one cell is the inlet of the next, at the same native
station, center, tangent and diameters. The check integrates each ring
from its density, velocity, pressure, temperature, composition and area.
It uses the pressure force relative to ambient, radial kinetic energy
in the core, and the momentum vector in nozzle coordinates. The mass
of air added per second is the change in entrained flow across the cell.
Subtract its momentum and total enthalpy flux when comparing the faces.
The remaining changes in mass, exhaust, momentum and energy should be
zero. The errors use the nozzle mass flow, thrust or energy flow to set
the scale. The export rejects relative errors above 1e−7.

At the final transfer the pure core can carry zero mass while the
layer still carries the entire nozzle exhaust. The two total-pressure
values in each balance describe the unmixed **reference** calculation
before its core is eroded. A small balance error does not validate
the model's pressure losses or mixing length.

There are **956 retained trains**, 471 straight and 485 in wind.
Their 64-ring solutions contain 15,898 complete cells with 14,942
internal transfers. All ten pressure trials reach decay. The count
varies across trials for 804 of these settings. An individual
sequence in the 3D inspector always comes from one calculation.

The [train audit](coverage/train_balance_v1.csv) joins the pressure
trials and region inventories to the [gas comparison](coverage/gas_cells_v1.csv)
and [other designs](coverage/shapes_cells_v1.csv). Each row identifies
one candidate train from the seven-trial survey. `internal_handoffs`
omits the nozzle and final transfer. The four native error bounds
come from the full ring calculation. Values below 10⁻¹¹ are
recorded as 10⁻¹¹.

Use `guide_result` to select trains that also reach decay on the three
finer grids. `guide_cells`, `guide_internal_handoffs` and the four
`guide_decay_` columns are blank for a bulk replacement. The audit
checks the input digest, all three additional stops, the reference count
and the full range against the [preferred sizes](coverage/plume_estimates_v1.csv)
at all five concentrations. `guide_trial_flux_error_bound` includes all
ten reference pressure runs.

A second check uses only exported section values and inlet conditions.
Accumulate all air from the nozzle to each cell outlet. The expected
outflow includes this mass, its transverse momentum and its sensible
and kinetic energy. The axial momentum flux must equal nozzle thrust.
The exhaust mass flow must still equal the original discharge.
The maximum relative difference is `csv_flux_error`.
Add the separate core cells and compare volume, gas mass,
exhaust mass, total enthalpy and energy with the core inventory.
The largest relative difference is `csv_inventory_error`.
Both checks allow 2 × 10⁻⁷ for tables rounded to eight significant
digits. The largest relative differences across the 1,994 candidate
trains are 9.31 × 10⁻⁸ for the fluxes and 5.58 × 10⁻⁸ for inventories.
For retained trains the native flux errors are bounded by 10⁻¹¹.

The audit also verifies a continuous chain of station numbers, positions,
core diameters and reference total pressures. Each cell must end on the
same section as its exported region. A loss of mass-weighted reference
total pressure across the train and a local gain in one ring can coexist.
The audit reports both. Check `local_total_pressure_excess_bound` when
assessing local gas quality. Its largest value across the candidate
trains bounds the excess over reservoir pressure at 0.345%. Among the 956
retained trains the largest bound is 0.033%. It occurs for the 64∶1
slender nozzle in still air at 80 km, γ = 1.67 and 500 K.

### How much does the radial profile matter?

The [separate profiles](validation/supplements/scalar_profile_v1/README.md)
comparison asks how much a chosen mass fraction can change the
measured size, even at the same rate of air entrainment. Give
concentration a broader radial distribution than velocity. Keep the
same pressure core and total fluxes. Rebuild temperature, density
and annulus area.

At 128 mixing rings these are the last crossings in exit diameters.
The measured column is a fitted value or a crossing between published
points. Each row names its observable.

| Jet and threshold | Measured | Reference | Linear intervals | Broader concentration |
| --- | ---: | ---: | ---: | ---: |
| Dowling, Re 5,000, 10% mass | 45.36 | 83.80 | 83.80 | 71.43 |
| Dowling, Re 16,000, 10% mass | 48.04 | 85.80 | 85.80 | 73.12 |
| Helium, 1.25% mass | 109.59 | 249.16 | 249.16 | 212.43 |
| Sandia, 50% mass | 15.88 | 25.94 | 25.94 | 21.40 |
| Stanford flush, 10% tracer | 20.78 | 24.97 | 24.92 | 21.09 |
| Stanford projecting, 10% tracer | 19.87 | 24.97 | 24.92 | 21.09 |

Linear intervals isolate the change in radial discretization.
Compare the last two columns to see the change in distribution.
A better crossing can come with a worse width. For instance, the
Stanford flush width error rises from 0.50 to 0.79 diameters.
The study keeps the current sizing model. Use the gas region
appropriate to the question and avoid treating a tracer signal
as a mass fraction.

#### Size and gas quality at the same air intake

At 14.45 kPa ambient pressure with an 800 K supply and a 9∶1
round nozzle, the model gives 14 cycles on the reference grid.
The table uses the same threshold of 10% local exhaust mass throughout.
Each pair gives the current profile first and the broader concentration
profile second. Length follows the plume. Width is the largest section
diameter of that gas. The temperature and Mach number are volume means.

| Wind along and across, m/s | Cell train, m | Length, m | Width, m | Volume, m³ | Temperature, K | Mach |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0, 0 | 9.31 | 36.92 → 31.41 | 2.94 → 2.99 | 153.84 → 134.74 | 358 → 357 | 0.440 → 0.453 |
| 0, 50 | 8.46 | 18.09 → 16.40 | 2.90 → 2.93 | 63.69 → 60.48 | 361 → 360 | 0.495 → 0.497 |
| 50, 0 | 9.54 | 45.54 → 37.82 | 2.56 → 2.60 | 147.49 → 126.38 | 352 → 350 | 0.561 → 0.579 |
| 40, 30 | 9.19 | 30.10 → 26.24 | 2.61 → 2.66 | 96.70 → 87.37 | 355 → 353 | 0.563 → 0.574 |

The pressure solution, path and rate of dilution are held fixed.
Only the distribution across each disk changes. The 10% region can
get shorter and wider at the same time. Open the [profile comparison](coverage/scalar_profiles.html)
to check other thresholds, resolutions, extrema and volumes. A region
still present at the last disk has a lower bound on its length.

### How sensitive is the size to resolution?

Select a concentration and gas property under **How much does the grid
change the size?** in the [main atlas](coverage/full.html). Compare
32, 64 and 128 mixed rings with 161, 641 and 1,281 requested downstream
stations. The first five combinations hold each ring at a fixed fraction
of the local peak. The last three keep boundaries at the four requested
concentrations. None of these choices changes the underlying pressure
trials. Guarded bends have blank sizes. Free expansions have
[a separate check](coverage/angular.html).

In the example with 50 m/s wind, gas with at least 10% exhaust reaches a
maximum width of 3.119 m on the original grid and 2.948 m on the finest
fixed grid. A single annulus crossing the threshold moves the boundary
even when the integrated volume changes very little. On the three
aligned grids the widths are 2.8991, 2.8993 and 2.8993 m. The last two
volumes round to 63.69 m³. The comparison measures numerical sensitivity.
Physical uncertainty also depends on the entrainment and pressure models.

**Save eight grids CSV** exports sizes, masses and property ranges.
**Save fine aligned grid JSON** supplies the size guide input. The other
JSON button gives the fine fixed grid. Use `--mixing-resolution 128 1281`
to refine a radial profile. Add `--align-exhaust` to place boundaries at
50%, 10%, 5% and 1% local exhaust plus any custom `--minimum-exhaust`.
A custom concentration adds a boundary and can slightly change numerical
integration at other levels. Use the saved input unchanged to reproduce
a specific run. The [main](coverage/size_checks_v1.csv) and
[supplemental](coverage/additional_size_checks_v1.csv) tables keep
all eight trials for every continuum case. The
[sensitivity table](coverage/full_sensitivity_v1.csv) changes individual
controls.

For the 1,579 main mixing endpoints, the maximum 10% width changes by
a median 4.60% between the first and finest fixed grids. The median
difference falls to 0.0067% between the first and finest aligned grids.
At all five region selections, the two finest aligned grids differ by
less than 0.004% in width and 0.020% in volume. These percentages use
the finer result as denominator. They measure discretization within
the chosen profile. Entrainment, pressure attenuation and the choice of
a boundary require separate physical checks.

```sh
exhaust-plume-visualize --full \
  --config fixtures/products/visual_full_v1.json \
  --align-exhaust --mixing-resolution 128 1281 --split-regions \
  --channel exhaust --minimum-exhaust 0.10 --output-dir ten-percent
```

The regular GLBs enclose the 10% region. The split GLBs include every
retained cell and the surrounding layer. The station and state files
always preserve the full gas field.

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

The [original study](coverage/full.html) retains its seven trials.
Of 1,871 main attempts, 436 reach pressure decay on all seven trials.
Another 293 start with a matched or subsonic discharge, and 850 supply a bulk
estimate with unresolved shocks. Together these give 1,579 modeled
endpoints. There are 267 launch windows and 25 rejected sweeps.
The [size guide](coverage/sizes.html) retests these 436 trains on
384, 512 and 1,024 rings. It keeps 262 trains with 4,062 cells and
replaces the other 174 with bulk estimates.

Of the 436 repeated trains, 209 are straight and 227 are curved.
The 64-ring solutions contain 7,248 complete cycles, with 4 to 20
per run. In 364 runs the number varies across the seven trials.
The 192 and 256 ring grids agree on the count at the original step
factor in 396 runs. The median range in decay distance is 3.2% of
the primary length. The [largest range](coverage/full.html#npr-roundM136-3-still)
is 58.2%. This spread measures numerical sensitivity only.

Adding the 128 and 192 ring checks withdrew 100 pressure endpoints.
For example, [the 30 km setting](coverage/full.html#alt-round-30km-wind)
gave 19, 20 and 20 cycles at 32, 64 and 96 rings. All four remaining
trials reach the axial sonic guard during the first cell. The new
half-step and 256-ring checks withdrew 30 further endpoints.
[One case](coverage/full.html#T2-A2-G3-P3-still) completes 20 cycles
on the first six trials and none at 256 rings. The revised field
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

Try a [direct Mach 1 inlet](coverage/sonic_face.html). The solver
places the prescribed gas directly on the exit and checks that
the flow has become supersonic through a downstream buffer before
continuing the pressure cycles. Compare the same nozzle in still
air and wind, then switch between the cells and the exhaust bands.
For the 92 existing guide cases, the table also shows the bulk
estimate and each of three initial expansions. The [comparison CSV](coverage/sonic_face_v1.csv)
keeps all five choices separate, including failed pressure trials.
At the original budget, 15 of 30 nozzle settings reach decay on
all ten grids. That supports 15 straight and 29 curved estimates
of pressure decay. Each includes 19 or 20 complete cycles on the
retained grid. The same calculation with [more iterations](coverage/sonic_continuation_v1.csv)
recovers eight more sources and 20 more wind and nozzle combinations.
The original 48 unresolved cases fall to 28. Keep the bulk estimate
where pressure remains unresolved.

For example, in the [2∶1 reservoir pressure comparison](coverage/sonic_face.html#npr-sonic-2/50/0.1/pressure-cells/peak_departure/60000)
choose the 60,000 iteration budget. All ten trials reach decay.
The selected grid gives 14 complete cells to 0.514 m in still air
and 0.395 m in a 50 m/s crosswind. The gas with at least 10% exhaust
extends to 6.59 m and 2.14 m respectively. The pressure count depends
on the tolerances and model. The longer flow path depends on how fast
the jet entrains air.

The [38 mm cold jet at pressure ratio 3.67](validation/supplements/sonic_face_v1/README.md#reading-a-38-mm-example)
illustrates why the end of the cells and the end of the gas differ.
In still air the pressure cycles end at 0.638 m. The portion with at
least 10% exhaust extends 4.07 m. The dilute envelope reaches 40.56 m.
Use the [replay input](mixed_pressure.md#apply-the-nozzle-state-at-mach-1)
for the native field. The length of this plume has no matching measurement.

### Assume a short expansion at the exit

There are two experimental ways to resolve this case. The
[direct sonic inlet](mixed_pressure.md#apply-the-nozzle-state-at-mach-1)
allows the pressure field to settle just downstream of the exact
nozzle face. The expansion study below assumes a small initial density
drop. The main estimate keeps its bulk pressure adjustment throughout.

The [aligned choked opening comparison](coverage/sonic_shapes.html)
covers 376 settings. Each uses three possible starting expansions
and ten pressure trials per start. Of 11,280 individual results,
1,020 reach decay and 10,260 hit the axial sonic limit. Only **24
settings** have a pressure range supported at every start and grid.
Four depend on the start. At 24 the grids disagree at every start.
In the other 324 settings every trial reaches the sonic guard.

| Trials per start | All starts agree on decay | Depends on the start | Grids disagree at every start | Always reaches sonic guard |
| --- | ---: | ---: | ---: | ---: |
| Through 256 rings, seven trials | 28 | 4 | 20 | 324 |
| Through 512 rings, nine trials | 28 | 0 | 24 | 324 |
| Through 1,024 rings, ten trials | 24 | 4 | 24 | 324 |

For the [3∶1 reservoir pressure case](coverage/sonic_shapes.html#npr-sonic-3-wind),
all three finer trials reach the sonic limit at both starts that
worked on the original seven trials. For [2.8∶1](coverage/sonic_shapes.html#npr-sonic-2.8-wind),
29 trials reach decay. At the largest assumed density drop the
1,024-ring trial reaches the sonic limit before a full cycle. Each
case affects all four wind speeds.

Use the [launch table](coverage/sonic_shapes_cases_v1.csv) to distinguish
individual results from agreement across all 30 combinations. The
[conditional audit](coverage/sonic_balance_v1.csv) checks mass, momentum,
energy, consecutive weak cycles and total core inventory wherever one
start reaches decay on all ten trials. Match the conditional field by
`case_id` and the unmodified input by `guide_case_id`. The size guide
keeps the bulk pressure model in every original choked case.

The 80 conditional trains contain 1,690 cells and 1,610 internal
handoffs. The recorded upper bound on each native flux imbalance is
10⁻¹¹. Recomputing from the rounded tables gives at most 8.71 × 10⁻⁸
relative imbalance and 5.43 × 10⁻⁸ relative error in the inventory.
The reference total pressure falls by 0.112–0.995% along the core.
Individual samples still have local increases up to 6.57 × 10⁻⁶
relative to reservoir total pressure. Flux closure alone cannot establish
correct local losses or validate the assumed start.

### Original seven-trial choked study

The model of a converging nozzle has a uniform sonic exit when choked.
At Mach 1 the axial pressure equations cannot be marched directly. The
main atlas uses a separate bulk adjustment for 78 of these cases. The
[sonic study](coverage/sonic.html) compares the original estimate with
a small initial expansion and a conditional pressure calculation.

| Distinct operating points | All grids reach decay | Grids disagree | Sonic stop on every grid |
| --- | ---: | ---: | ---: |
| 78 from the original atlas | 6 | 4 | 68 |
| 52 additional pressure and wind combinations | 12 | 20 | 20 |
| **130 total** | **18** | **24** | **88** |

The new points add 13 reservoir ratios from 2.2 to 4.8 in steps of 0.2,
skipping the existing 3.0. Each has still air and winds of 1, 5 and 50 m/s.
Three expansion settings give [390 fields](coverage/sonic_v1.csv) and
[5,988 region records](coverage/sonic_regions_v1.csv), including
1,308 cycles. Six straight and 12 wind cases reach decay on all three
starts and seven pressure trials. The middle log density drop of 0.002
alone gives 22. Of the 24 disagreements in the table, 20 occur at
every start. Four depend on the initial expansion. A sonic stop does
not establish the absence of shocks.

[At 2.8:1](coverage/sonic.html#npr-sonic-2.8-wind-sonic0.002?pair=all)
all 21 calculations give 20–21 cycles. Decay occurs at 1.330–1.368 m
in still air or 0.993–1.018 m with a 50 m/s crosswind. The respective
paths to mixing are 68.74 m and 35.22 m.

[Compare the 3:1 pressure case](coverage/sonic.html#npr-sonic-3-wind-sonic0.002?pair=all)
with an exit diameter of 0.1128 m, reservoir temperature of 800 K and
ambient air at 101,325 Pa and 300 K. For log density drops of 0.001
and 0.002 the original seven trials gave 20–21 cycles. In still air the pressure end
spans 1.416–1.456 m. With a 50 m/s wind it spans 1.065–1.091 m.
At 0.004 the 256-ring trial reaches its sonic guard for all four winds.
The 384- and 512-ring trials rule out quoting those earlier distances
as current pressure predictions.
Use the [bulk adjustment](coverage/full.html#npr-sonic-3-wind)
when an estimate independent of the launch choice is required.
The two full paths are 70.23 m and 35.63 m
and their maximum widths are 25.82 m and 4.339 m. In wind the tip center
is 6.86 m downstream and 33.61 m downwind. The wave model changes the
core. Final dilution follows the same entrainment relation in the bulk
control, so matching endpoint dimensions do not validate the cells.

**How to reproduce it.** Select a bulk case marked as a choked opening
in the [main atlas](coverage/full.html#npr-sonic-3-wind) and save its
input JSON. In the CLI add `--sonic-start 0.002 --pressure-checks`.
In Python use `case.with_sonic_start(.002).with_pressure_checks()`.
This adds missing pressure trials while keeping any custom grids,
step limits and primary settings. Inputs saved directly from the
sonic study already specify the launch and verification grids.

```sh
exhaust-plume-visualize --full --config npr-sonic-3-wind.json \
  --sonic-start 0.002 --pressure-checks --channel pressure --output-dir sonic-example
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
was 0.0017% among trains reaching decay and 0.0363% across all attempts.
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
For the original 677 settings this happens for 677 at 1.05 radii,
80 at 1.25 and none at 2, with identical counts at each grid.
The [extended set](coverage/turn_shapes.html) includes eight more
settings at the common throat. Each new case projects behind the exit
only for the tightest bend. The median change in axial reach of the 10%
region from the tightest bend to two radii is +20.11% across all 685.
For the same pairs, median path length changes by +2.22%. We therefore open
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

## Air blowing back toward the nozzle

The wind vector is air velocity **relative to the nozzle**. The
nozzle discharges along +x. For an aft-facing nozzle, a headwind on
the vehicle follows the exhaust. A tailwind opposes the exhaust only
when it overtakes the vehicle. At matching speeds there is no axial
flow past the nozzle. For any mounting, project the relative air
velocity onto the exhaust axis.

| Air velocity in m/s | 10% path | Greatest local diameter | Mean temperature | Mean Mach | Pressure endpoint |
| --- | ---: | ---: | ---: | ---: | ---: |
| (0, 0, 0) | 36.92 m | 2.94 m | 358 K | 0.440 | 9.31 m |
| (+50, 0, 0) | 45.54 m | 2.56 m | 352 K | 0.561 | 9.54 m |
| (0, 50, 0) | 18.09 m | 2.90 m | 361 K | 0.495 | 8.46 m |
| (+50, 50, 0) | 24.80 m | 2.53 m | 354 K | 0.602 | 8.78 m |
| (−50, 0, 0) | 18.21 m, open | 4.12 m | 376 K | 0.364 | 9.07 m |
| (−50, 50, 0) | 9.98 m, open | 3.50 m | 379 K | 0.487 | 8.09 m |

Here the 10% region contains at least 10% exhaust by mass. Its
diameter is measured in a plane normal to the local flow. Means
are volume weighted over just this region. **Open** means the gas
still intersects the last computed section. Each width and average
in an open row describes only the retained portion.

Use the [axial comparison](coverage/counterflow.html#round-9-0/under/50/2)
to switch between opposing air, zero axial wind and a following stream
[with crosswind](coverage/counterflow.html#round-9-0/under/50/2/50) or without it.
All share the same discharge and the original pressure decision. The
underexpanded round nozzle here has a 0.01 m² throat, a 0.09 m² exit
and a 2.0265 MPa, 800 K supply. The local atmosphere is at 14.452 kPa
and 300 K. The table gives arc lengths for a 64-ring pressure
solution with 128 mixing rings. For a curved plume, the axial
projection and drift are separate quantities.

In opposing air the forward jet loses axial momentum as it takes
in air. A zero-speed disk carrying the full positive mass flux
would require infinite area. The one-way model cannot represent
a finite turnaround or the returning stream. It instead stops the
field while the section mean speed is at least the opposing speed.
That choice is a reporting limit. It neither locates a streamline
nor establishes a lower bound on the real jet length. The separate
zero-impulse scale of 28.10 m extrapolates the mass and momentum
law. At 50 m/s the earlier cut leaves 17.2% exhaust on the axis.
The 10% region reaches 4.12 m in diameter on the retained portion.
Asking instead for twice the opposing speed shortens the available
forward path to 12.88 m. The 14 pressure cycles in the primary
calculation end before either cut.

```bash
exhaust-plume-visualize --full --config fixtures/products/visual_full_v1.json \
  --crosswind 0 0 --counterflow 50 --compare-still --align-exhaust \
  --mixing-resolution 128 1281 --extended-pressure-checks \
  --split-regions --channel temperature --summary --output-dir opposing-air
```

Give `--counterflow` a positive speed in m/s. Start with a still-air
input or remove the existing wind as above. The example sets the same 128
mixing rings, 1,281 tail stations and ten pressure trials as the
reference comparison. `--coflow` selects a following stream.
To add 50 m/s across the jet, use `--counterflow 50 --crosswind 30 40`.
The resulting air vector is (−50, 30, 40) m/s. A pure rotation of the
transverse components rotates the nozzle-frame geometry and leaves
the radii and gas states unchanged. The solver preserves transverse
air from the input unless it is overridden. To request pure opposing
air, set `--crosswind 0 0`. Recirculation, buoyancy and interaction
with a vehicle remain outside the forward model.
Vacuum supplies no wind. The initial expansion calculations do not
attempt wind entrainment.

### Read the wind comparison table

The [wind table](coverage/wind_sizes_v1.csv) puts the concentrated
gas and the whole retained plume in the same row. It covers 441
standard settings and 232 experimental alternatives at 800 K and
γ = 1.4. Each has 18 forward calculations and four turn attempts.
There are 14,806 rows, including the open windows and refusals.

1. Choose a `setting` and `inlet`. Start with `standard`. Keep a
   second pressure solution for the same jet as a separate estimate.
2. Filter `axial_mps` and `crosswind_mps` in the nozzle frame. To
   compare the two axial directions at a stationary nozzle, choose
   +50 and −50 with no transverse wind. For an aft-facing nozzle on
   a vehicle moving at 30 m/s, an 80 m/s tailwind gives −50.
3. Choose `path`. A `forward` row follows the advancing gas.
   A `turn` row tries to follow the same jet back in a transverse
   wind. Never add the two lengths. Check `status` for the reason
   a field stops or has no size.
4. Use `ten_length_m` for the length of a closed 10% region.
   When `ten_open` is true, `ten_measured_m` gives only the
   distance to the last calculated section. Similarly,
   `retained_m` is the calculated length and `final_length_m`
   requires all mixing limits. Missing lengths remain blank.
5. Read gas properties under `ten_` and `retained_`. Each includes
   the maximum local diameter, center endpoint, volume, masses,
   bounds including the section rims and volume means of temperature,
   static pressure, density, speed, Mach and exhaust fraction.

The pressure columns count complete cells before the cut.
`source_cells` is the original count and `retained_cells` is
the number that fit in the available gas. Check `pressure_status`
before using either count. `last_cell_end_m` is the last completed
cell face, which can coincide with the retained limit even when
pressure decay remains unresolved. A true `partial_cell` identifies
actual gas in a further cell. An empty flag means there is no
resolved train to inspect.

| Value | Interpretation |
| --- | --- |
| `all-checks` | Every pressure trial reached decay. The range is in `decay_earliest_m` to `decay_latest_m`. |
| `partial-checks` | The primary grid reached decay at `shock_end_m`. One or more other grids stopped early. |
| `cut` | The available path ends before the primary train decays. Even a count of zero can mean part of a cell remains. |
| `no-external-cells` | A matched or subsonic discharge has zero modeled external cells. |
| `unresolved` | The bulk gas field has no resolved count. |
| `no-field` | There is no coupled gas field for this wind or turn. |

To inspect every region, match `input_sha256` with the
[forward](coverage/counterflow_regions_v1.csv),
[turn](coverage/turnback_regions_v1.csv) or
[experimental](validation/supplements/signed_inlets_v1/regions.csv)
inventory. Each keeps incomplete core gas separate from complete
cells. The comparison is regenerated by the coverage matrix.
Run `python3 -m scripts.coverage_wind_sizes --check` to compare just
this table against those inventories.

Here is the simplest check of the difference between wind directions.
Hold crosswind at zero. Take the 369 standard settings with coupled
air and exclude the 72 open expansions. The speeds below are relative
to the nozzle.

| Air speed (m/s) | 10% closes with flow | 10% closes against flow | Pressure decay against flow, primary | Pressure decay against flow, all ten |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 369 | 349 | 49 | 49 |
| 25 | 369 | 254 | 49 | 49 |
| 50 | 369 | 0 | 49 | 49 |
| 100 | 369 | 0 | 13 | 0 |

Only 49 standard settings have a pressure train to test. At 50 m/s
all of them reach pressure decay before the cut, even though the 10%
region remains open in all 369 settings. The [calculated speeds](coverage/opposing_limits_v1.csv)
where the cut meets that contour range from 2.64 to 31.49 m/s.
All 369 reach the full mixing limit with following air. The model
leaves the final mixing length unknown for direct opposition at
every speed.

### Compare the same nozzles in three winds

Open the [three-wind map](coverage/overview.html#mapwind/-25/0/2/end_m/cut/compare/filtered).
Each square uses the original inlet decision for one nozzle and
atmosphere. Choose air moving **against** the exhaust, **with** it,
or with **no axial motion**. The two **Change** options subtract
the no-axial case at the same crosswind. In the two columns with
axial wind the speed has the same magnitude and opposite signs.
Selecting a square shows all three fields at the chosen concentration.

For example, with ±25 m/s along the jet and no crosswind, the 10%
region closes in all three calculations for 254 of the 369 finite
settings. The 115 other opposing flows still contain at least 10%
exhaust at the forward cut. The 72 open expansions have no such
wind comparison. Excluding settings flagged for overexpansion,
low temperature or an extended path through uniform air leaves
43 comparable settings.

| Median for those 43 settings | Against, −25 m/s | No axial wind | With, +25 m/s |
| --- | ---: | ---: | ---: |
| 10% path, m | 29.50 | 33.88 | 37.95 |
| Maximum diameter, m | 3.16 | 2.70 | 2.50 |
| Volume, m³ | 134.65 | 118.50 | 116.04 |
| Mean temperature, K | 363.0 | 358.4 | 355.2 |
| Mean Mach | 0.336 | 0.435 | 0.496 |
| Change in path for each setting, m | −4.38 | 0 | +4.06 |
| Relative change in path, % | −13.21 | 0 | +12.21 |

Each nozzle and atmosphere gets one vote. Gas property means are
volume weighted within the chosen region of a single plume.
For the last two rows, take a difference or a percentage change
for **each setting** before finding the median. A flagged setting
in any of the three winds removes the entire group when the filter
is active. These comparisons describe a model sample. The modeled
edge and centerline still disagree with measurements in opposing air.

**Keep the same nozzles when adding a crosswind.** Filter the
[wind table](coverage/wind_sizes_v1.csv) to `compare_at_25_mps`
equal to `True`. Each of the 43 settings above has a closed 10%
region with and without 50 m/s transverse air, at all three axial
speeds. The filter keeps only these six rows per setting. In air
moving against and across the jet, it uses the successful turn
instead of the forward cut. No flagged or alternative case enters
the comparison. The 43 settings cover ten nozzle designs and six
ambient conditions. Nine use a pressure train, two have matched
pressure and 32 use a bulk adjustment with no count.

| Median for those same 43 settings with 50 m/s across | Against, −25 m/s | No axial wind | With, +25 m/s |
| --- | ---: | ---: | ---: |
| 10% path, m | 13.82 | 16.43 | 19.38 |
| Maximum diameter, m | 2.90 | 2.66 | 2.47 |
| Volume, m³ | 45.06 | 48.76 | 52.53 |
| Mean temperature, K | 365.9 | 361.4 | 357.6 |
| Mean Mach | 0.438 | 0.491 | 0.546 |
| Furthest gas along the nozzle axis, m | 13.00 | 15.54 | 18.53 |
| Furthest gas toward the crosswind, m | 4.33 | 4.72 | 5.03 |

In each of these settings the 10% region grows longer and narrower
as the axial air changes from opposing to following. Adding the
crosswind shortens the path at each axial speed. It also carries gas
further sideways even as the maximum local diameter decreases.
To repeat this comparison at ±10 m/s, select `compare_at_10_mps`.
That selection has 80 settings. Use just one filter at a time.
The 50 and 100 m/s comparisons have no closed 10% region in direct
opposition, so no complete group of six exists for those speeds.

The [whole plume in a 50 m/s crosswind](coverage/overview.html#mapwind/-25/50/0/end_m/turn/compare/filtered)
can continue through a turn in 357 settings at −25 m/s. With the same
warning filter, 110 have complete paths in all three winds. Their
median paths are 145.97 m, 147.04 m and 190.26 m. The median change
on adding opposing air is **+0.22 m**. A shorter forward reach can
coexist with a longer path along the bent centerline. Select
**Furthest gas along axis** to measure forward clearance.

**Map CSV** keeps incomplete sizes in `retained_value` and leaves
the comparison empty. **Three winds CSV** includes all settings,
marks the common subset and supplies all three input hashes where
available. The map marks retained gas with ◇, an interrupted
cell count with + and a complete primary train lacking a full trial
range with †. Pressure cycles use the primary solve and have a
separate inclusion rule. An unresolved count remains blank.
Counts and endpoints are independent of the chosen gas concentration.

### Air speed when the nozzle is moving

Use [Air and vehicle speeds](coverage/overview.html#velocity) to
enter both velocities in a common frame, with the coordinate axes
aligned with the nozzle. The calculation subtracts nozzle velocity
from air velocity. These are vectors pointing in the direction of
motion. A forecast usually names the direction the wind comes from.

| Air X | Nozzle X | Relative X | Effect for an aft-facing nozzle |
| ---: | ---: | ---: | --- |
| +20 | −30 | +50 | Headwind follows the exhaust |
| −20 | −30 | +10 | Vehicle outruns the tailwind |
| −30 | −30 | 0 | No axial air motion relative to the nozzle |
| −80 | −30 | −50 | Tailwind opposes the exhaust |

All velocities are in m/s. The same subtraction applies along Y
and Z. The circular jet uses the magnitude of the transverse
component to compute the bend, then returns the geometry in the
specified direction. At a speed in the guide, the panel displays
the chosen gas region and its volume means. For any straight wind
within the model limits, choose **Inspect this speed** to read
the local gas properties downstream of the core. For a new
crosswind or a complete geometry, download the still-air input
and run the displayed command.

```sh
exhaust-plume-visualize --full --config fixtures/products/visual_full_v1.json \
  --air-velocity -55 30 40 --nozzle-velocity -30 0 0 --allow-turn \
  --align-exhaust --mixing-resolution 128 1281 --extended-pressure-checks \
  --compare-still --summary --split-regions --output-dir moving-nozzle
```

The nozzle sees (−25, 30, 40) m/s, with 25 m/s against the
exhaust and 50 m/s across. For an aft-facing nozzle, negative X
indicates forward motion of the vehicle. The calculation assumes
a straight translation at the stated speed. It excludes rotation,
acceleration and any flow disturbance due to a vehicle.

Either velocity option replaces the entire stored wind. An omitted
velocity is zero. Give `--allow-turn` explicitly for a free return
with these options, even if the input previously followed a turn.
Otherwise opposition selects the forward calculation. Use the two
velocity options separately from `--coflow`, `--counterflow` and
`--crosswind`. The output JSON keeps both velocities under
`wind_frame` and the signed difference under `config.wind_mps`.
The still-air comparison uses zero relative wind.

In Python, `WindFrame` in [full_source.py](../src/exhaust_plume/models/plume/full_source.py)
provides the same subtraction through `relative_mps`.

### Change the wind direction at a fixed ground speed

Open the [direction sweep](coverage/wind_angles.html#round-9-0/under/30/100/120/2/turn/end_m/gas).
Use **Ahead**, **Across** or **Behind**, or move the bearing
slider. Select a point on the graph to inspect that direction.
**Flip** reverses the along-vehicle component of the ground wind
while holding the crosswind and vehicle motion fixed. The arrows
show where the wind comes from and the direction in which air
moves relative to the nozzle.

For an aft-facing nozzle, take the vehicle speed $V$ as positive
forward, with the nozzle pointing along $+X$. For wind of speed
$W$ from $\theta$ degrees away from the nose, the air relative to
the nozzle moves at $(V+W\cos\theta, W\sin\theta, 0)$. The wind
opposes the exhaust when the first component is negative. If $W$
is below $V$, **no bearing gives axial opposition**. At equal
speeds the tailwind at 180° cancels vehicle motion. Only a faster
wind can oppose the jet. For 100 m/s wind and 30 m/s vehicle
speed the change of sign is at about 107.46°.

The [moving example](coverage/overview.html#from/round-9-0/under/30/100/120/2)
uses the round 9∶1 nozzle with a 0.3385 m diameter exit in 14.452 kPa
air at 300 K. The supply is at 2.0265 MPa and 800 K. In each row the
ground wind is 100 m/s and the vehicle speed is 30 m/s. Path length
follows the plume center. The columns for width, temperature and
Mach cover the gas with at least 10% exhaust by mass. Values at an
open end describe the portion retained.

| From | Along jet (m/s) | Across (m/s) | 10% path (m) | Width (m) | Mean K | Mean Mach | Pressure decay (m) | Mixing end (m) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0° | +130 | 0 | 58.83 | 2.16 | 342 | 0.757 | 9.92 | 1,412.51 |
| 90° | +30 | 100 | 15.13 | 2.57 | 358 | 0.594 | 7.25 | 224.91 |
| 120° | −20 | 86.60 | 12.50 | 2.98 | 365 | 0.475 | 7.22 | 187.18 |
| 135° | −40.71 | 70.71 | 12.08 | 3.29 | 368 | 0.418 | 7.51 | 187.71 |
| 150° | −56.60 | 50 | 9.30+ | 3.51 | 382 | 0.498 | 8.04 | Unknown |
| 180° | −70 | 0 | 13.18+ | 3.81 | 387 | 0.425 | 8.97 | Unknown |

At 120° the 10% region ends at a center position of (10.23, 5.48) m,
before the plume turns at 33.34 m along its path. Its volume-mean
pressure is 14.452 kPa. At 150° a full turn would lead to overlapping
sections. At 180° there is no crosswind to carry the returning gas
clear of the jet. In both cases **+** indicates that gas still reaches
the cut. Extrapolating the two distances into a trend would confuse
different stopping rules. Long travel in uniform air, especially the
0° mixing distance, is sensitive to the assumed environment.

For this same nozzle at 30 m/s vehicle speed, a wind from behind
can give three different outcomes. The
[table for all nine settings](validation/supplements/wind_angles_v1/cardinal_winds.csv)
keeps the length of a closed 10% region separate from the distance
reached when the calculation stops.

| Tailwind (m/s) | Air along exhaust (m/s) | 10% path (m) | Width (m) | Mean K | Mean Mach | Mixing end (m) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 25 | +5 | 37.82 | 2.90 | 358 | 0.452 | 443.02 |
| 30 | 0 | 36.92 | 2.94 | 358 | 0.440 | 368.45 |
| 50 | −20 | 33.18 | 3.32 | 362 | 0.362 | Unknown |
| 100 | −70 | 13.18+ | 3.81 | 387 | 0.425 | Unknown |

All four have 14 complete pressure cycles. At 50 m/s the 10%
region closes before the forward cut at 44.69 m. At 100 m/s the
10% region is still present at the cut. Its stated width and gas
properties cover the computed portion only.

In the [overlaid directions](coverage/wind_angles.html#round-9-0/under/30/100/55/2/turn/end_m/gas/space)
the 10% surface reaches farthest to the side at 55° among the
fully computed one-degree samples. Its outer edge reaches 6.92 m
off axis, compared with 6.45 m in the direct crosswind. At 55°
the positive axial air component also lengthens the 10% path to
22.61 m. The full mixing calculation reaches its endpoint through
142° and retains only a forward section at 143° through 180°.
These angles describe this setting and grid. The cut does not
locate the real limit of the plume.

Select **Angles CSV** for the chosen vehicle and wind speed at every
sampled bearing. **Sections JSON** includes center coordinates, tangent
angles, gas radii and pressure-cell faces. **Regions CSV** includes
thermodynamic ranges and volume means. **Inspect in 3D** opens the
colored regions and exports the GLB. The primary calculation tests
each angle separately. The graph leaves unavailable values unconnected.

To repeat the 120° example, save **Still-air input JSON** from
**Run this wind and inspect local states** in the direction sweep.
In the directory containing the saved file run

```sh
exhaust-plume-visualize --full --config round-9-0-under-standard-still.json \
  --pressure-grids 64 --wind-from 100 120 --vehicle-speed 30 \
  --allow-turn --compare-still \
  --minimum-exhaust 0.1 --summary --split-regions --output-dir plume-120
```

Here `--pressure-grids 64` uses the primary grid alone for quick
geometry. Remove that option to run all stored verification grids
up to 1,024 rings. The input file retains them. Only use this
shortcut for an unchanged inlet with a supported train. A different
pressure or nozzle can change the outcome of the grid checks. The
guide keeps those checks when the standard pressure result is a
bulk estimate. Experimental inlets store the primary grid and
report the additional trials separately.

The same controls in Python are `WindFrame.from_heading(100., 120., 30.)`.
The CLI accepts 0° through 360°. At 90° the air goes toward +Y,
at 270° toward −Y. These bearings are relative to the nose. A
geographic bearing needs the vehicle heading first. Use
`--wind-from` in place of `--air-velocity` and `--vehicle-speed` in
place of `--nozzle-velocity`. Either pair can also mix a speed
option with the other object's vector. Omitted speeds are zero.
Use `--allow-turn` only for net opposition with a crosswind.
The [sizing guide](coverage/overview.html#velocity) accepts both
input styles. Other directions can be run from its command box.

The [protocol and comparison](validation/supplements/wind_angles_v1/README.md)
identify the sampled cases and checks. The results use a stationary
wind field in the nozzle frame. The vehicle supplies only a velocity.
The calculation cannot establish where a wake or returning exhaust
would strike a vehicle or a nearby surface.

### Rotate the same plume in three wind directions

Open the [linked 3D comparison](coverage/wind_models.html) to compare
wind from ahead, across and behind at the same ground speed.
Choose a nozzle, atmosphere and speed pair. The first speed is
the vehicle speed. Positive axial airspeed follows the exhaust.
The cameras share their orientation, distance scale and color range.
Choose **Pressure cells only** to inspect the pressure calculation
at its own scale. Switch back to **≥10% exhaust** to see how much
farther the gas travels. **Inspect regions** lists dimensions, volume,
temperature, pressure, Mach, speed, density and exhaust fraction.

**Save GLB** exports the visible gas partition for that bearing.
Select **Solid** for complete volumes or **Cutaway** for the positive
half in z. A browser without WebGL shows the middle section and
retains both export choices. The GLB carries the full gas inventories,
stop reason and input digest. A cap at the forward limit closes
the surface for display. The downstream length remains unknown.

Create the same comparison for a [custom sweep](#sweep-your-own-nozzle-and-wind-speeds)
after generating its files.

```sh
python3 -m scripts.coverage_wind_models \
  --sweep build/my-winds --include-study --output build/three-winds.html
```

Repeat `--sweep` to include more directories. Each study keeps its own
controls. The optional `--include-study` adds the published nine settings.
With no sweep directory the command packs those settings alone.
It reads the computed fields and checks the source table digests.
It does not rerun the solver. Use `--check` to verify an existing page.

### Locate gas pockets in headwinds and tailwinds

Compare the same moving vehicle in calm ground air and in winds
from ahead, across and behind. From a checkout, run

```sh
python3 -m scripts.coverage_pockets --setting round-9-0/under \
  --vehicle-speed 30 --wind-speed 80 --ring-segments 48 \
  --output build/local-winds.html
```

Open the HTML file. Pick **At least 10% exhaust by mass** to see
the retained gas. Select **Mach greater than 1** to locate the
supersonic gas or **At least 100 K above ambient** to isolate hot
pockets. Each button shows the air speed relative to the nozzle.
The second speed on the side-wind button is the transverse component.
The comparison shows maximum diameter, last position along the path
and volume means. Use **Save measurements** for the four winds and
all nine conditions. Choose **Save pockets** for the connected volumes, with pressure,
temperature, Mach, speed, density and exhaust fraction. Select a
pocket to inspect the detailed state and save the GLB for that
condition.

For all the 3D solids and tables in one operation, change the output
extension to `.zip`. The same option works for a custom `--config`.

```sh
python3 -m scripts.coverage_pockets --setting round-9-0/under \
  --vehicle-speed 30 --wind-speed 80 --ring-segments 48 \
  --output build/local-winds.zip
```

Extract the ZIP and open `index.html` or use the numbers directly.
`conditions.csv` gives all 36 wind and condition combinations in
this example. Seven are empty. `pockets.csv` gives each of the 137
connected volumes, with bounds in nozzle coordinates. Match `wind`
and `condition` to `wind` and `selection`. The `solid` column locates
one of 29 GLBs and `component` identifies the mesh within that file.
The flag `reaches_retained_edge` applies to the specific row. When a
pressure cell is cut, earlier disconnected pockets can be complete.
Only add gas masses within a single wind and selection.

`controls.json` records the thresholds and comparison. The effective
nozzle inputs are in `inputs/`. For a custom nozzle the archive also
retains the original `input.json`. Use `SHA256SUMS` to check the files
without rerunning the model or repeat the command with `--check`
to compare every file against a fresh solution.

The vehicle travels at 30 m/s. Its aft-facing nozzle has an exit
diameter of 0.3385 m. The supply is at 800 K and 2.0265 MPa. The
ambient gas is at 300 K and 14,452 Pa. The first row has no ground
wind. Each other row has the same 80 m/s ground wind.

| Wind from | Along jet (m/s) | Across (m/s) | 10% path (m) | 10% max width (m) | Last Mach > 1 (m) | Last T ≥ 400 K (m) | End of pressure cycles (m) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Calm | +30 | 0 | 42.17 | 2.69 | 11.37 | Empty | 9.45 |
| Ahead | +110 | 0 | 55.49 | 2.24 | 16.42 | Empty | 9.82 |
| Side | +30 | 80 | 17.03 | 2.61 | 7.80 | Empty | 7.80 |
| Behind | −50 | 0 | Open at 18.21 | 4.12 before cut | 9.07 | 14.64 | 9.07 |

The rear wind overtakes the vehicle. The calculation stops while
10% exhaust is still present. The one pocket at or above 400 K
occupies 13.69 m³ of the forward field. Its volume means are
414.2 K, 14,452 Pa and Mach 0.711. The hottest gas in the side
wind reaches 398.6 K, close to the threshold. These comparisons
depend on the mixing and pressure assumptions.

**A pressure pocket and a pressure cycle count different things.**
The primary solution has 14 cycles in each wind. The ten pressure
checks give 14–16 cycles. Gas differing from ambient by more than
1% in either direction occupies 23 connected volumes in each
solution. A cycle can contain more than one disconnected volume.

To compare the standard and conditional pressure solutions, use
`--setting round-4-0/pa-101325` with `--wind-speed 100` and zero
vehicle speed. Save another page with `--model mixed`. The standard
calculation leaves the count unresolved. The alternate model has 16
cycles in calm air. For air from behind it keeps 15 complete cycles
before the cut and gives no pressure endpoint. A direction that fails
the range or overlap checks has a reason and no solid. Thin air and
vacuum retain their separate [expansion windows](coverage/expansion.html).

For a different nozzle, replace `--setting` and `--model` with
`--config path/to/input.json`. This applies the same input and radial
sampling rules as the [bearing sweep](#sweep-your-own-nozzle-and-wind-speeds).
The saved input supplies the pressure checks. The guide settings use
the original controls, including the decision to keep only a bulk
estimate. Repeating the command with `--check` compares the entire
offline page with a fresh calculation.

### Sweep your own nozzle and wind speeds

From the source tree with the package installed, run

```sh
python3 -m scripts.sweep_plume_wind \
  --config fixtures/products/visual_full_v1.json \
  --vehicle-speed 30 --wind-speed 20 30 80 --step-deg 15 \
  --pressure-grids 64 --output-dir build/my-winds
```

Open `build/my-winds/wind_angles.html` locally. Press **Behind** and
change the wind speed. The three relative velocities along the exhaust
are +10, 0 and −50 m/s. Select **Across** to retain the 30 m/s following
component from vehicle motion. **Follow if possible** attempts a turn
when a transverse component accompanies opposition. **Forward only**
stops at a cut where the rest of the plume is unknown.

Open **Ahead, across, behind** for an equal-scale drawing at the
current exhaust threshold. In this example at 80 m/s ground wind
and 30 m/s vehicle speed, the three 10% regions have the following
properties. The gas means use occupied volume as the weight.

| Wind from | Air along exhaust | 10% path | Width | Mean temperature | Mean Mach | 14th cell ends |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ahead | +110 m/s | 55.49 m | 2.24 m | 345 K | 0.708 | 9.82 m |
| Across | +30 m/s | 17.03 m | 2.61 m | 357 K | 0.580 | 7.80 m |
| Behind | −50 m/s | 18.21 m+ | 4.12 m | 376 K | 0.364 | 9.07 m |

All three have a volume-mean pressure of about 14.45 kPa. The
opposing jet still contains gas above the threshold at the cut.
Its measured width, temperature and Mach number cover only that
retained part. To see the size difference between the shock
train, a concentration contour and the dilute plume, choose
**Whole modeled region** and save **Three directions SVG** again.
In these examples the local mixing criteria give 1,284.71 m
from ahead and 216.30 m from the side. Such long extensions rely
on the uniform atmosphere assumption. Direct opposition leaves
the end unknown.

Repeat `--config` to add nozzle or atmosphere inputs. Both speed options
accept lists of nonnegative values in m/s. The angular step must divide
90° so the sweep includes the nose, side and tail. The study uses one
side of a circular nozzle. The other side is its mirror image. Each
bearing is computed independently from the same still-air pressure
solution for that input. A different pressure, geometry or supply gets
its own discharge and pressure calculation.

The example uses **one pressure grid** for a quick view. Remove
`--pressure-grids 64` to keep the input's checks or supply more grid
sizes after the primary one. A train reports the calculated cycles
and the configured pressure tolerance and persistence. A bulk
adjustment gives no count. If a pressure check stops at the wind cut
it has no decay distance. A single grid cannot measure sensitivity
to resolution.

For the **ten pressure checks**, choose the round 9∶1 underexpanded
case in the [bearing study](coverage/wind_angles.html#round-9-0/under/30/100/120/2/turn/end_m/gas).
Save **Still-air input JSON**. Keep its primary grid and verification
schedule by running the following command from the project root.

```sh
python3 -m scripts.sweep_plume_wind \
  --config round-9-0-under-standard-still.json \
  --vehicle-speed 30 --wind-speed 20 30 80 --step-deg 15 \
  --output-dir build/checked-winds
```

The primary grid gives 14 cells. The ten tests through 1,024 rings
give 14 to 16. With an 80 m/s wind, the distance to the pressure
cutoff ranges from 9.82 to 10.60 m from ahead, 7.80 to 8.32 m
across and 9.07 to 9.74 m from behind. These ranges measure the
spread of numerical results. The one-grid and ten-grid runs
agree on every primary region and completed cell. The latter
records 410 pressure endpoints across 39 forward paths and two
successful turns. Attempts to turn at 150° and 165° with this wind
fail the section overlap check. The 180° calculation has no
transverse motion and retains only the advancing part.

Use full-plume JSON with local radial mixing limits, positive
transverse entrainment, an exhaust endpoint of 1% or
less and no fixed arc cut. The sweep replaces previous wind and bend
settings. It uses a forward speed ratio of one, 128 mixing rings,
1,281 tail stations and radial edges at 50%, 10%, 5% and 1% exhaust.
Unless overridden it retains the nozzle, supply, gas models,
ambient state, mixing coefficients and local stopping criteria. The original file stays
unchanged. Repeat the command with `--check` to verify the export.

| File | What it contains |
| --- | --- |
| `wind_angles.html` | Standalone viewer with cross sections, downloads and 3D tools |
| `sweep.json` | Input digests, exact still-air controls, speeds and bearings |
| `settings.csv` | One row per nozzle and atmosphere with exit conditions, pressure route and wind coverage |
| `cases.csv` | One row per bearing and path, including rejected paths and open cuts |
| `handoffs.csv` | Complete pressure cells with section coordinates, fluxes and balance errors |
| `pressure.csv` | Reference and coupled distances for the retained train and each verification grid |
| `regions.csv` | Dimensions, gas properties and inventories for each occupied region |

Match rows on setting, vehicle speed, wind speed, bearing and path.
A forward field and its optional turn describe alternatives for one
bearing. A minimum concentration includes all richer gas. Sum only
disjoint bands when computing inventories.


### Compare the same wind across nozzles and atmospheres

The next example holds the throat area, gas and reservoir fixed.
Each of six nozzles runs at four altitudes and two additional
pressures. These 36 settings include the 9∶1 nozzle from the
example above. To reproduce the study from the project root, run

```sh
python3 -m scripts.sweep_plume_wind \
  --config fixtures/products/visual_full_v1.json \
  --nozzle round 1 0 --nozzle round 4 0 --nozzle round 9 0 \
  --nozzle cone 9 7.5 --nozzle bell 9 5 --nozzle wide 64 4 \
  --altitude-km 0 20 40 80 --ambient-pressure 14451.978762861243 0 \
  --wind-speed 20 30 80 --vehicle-speed 30 --step-deg 30 \
  --pressure-grids 64 --output-dir build/wind-grid
```

Open `build/wind-grid/wind_angles.html`. Choose **Behind**,
then **Compare settings**. At 20 m/s the air follows the exhaust
at 10 m/s. At 30 m/s the wind cancels the vehicle motion. At
80 m/s the air opposes the exhaust at 50 m/s. **Across** adds
the ground wind to the transverse component and retains 30 m/s
of following air. **Comparison CSV** keeps the selected wind,
concentration, pressure status, dimensions and gas properties for
each setting. The + on a path means the contour is open at the
last retained section. Its width and volume apply to the portion
shown. A dash means the quantity is unavailable.

The 64-ring example gives 12 trains, 12 bulk estimates and one
subsonic launch. Six vacuum settings and five rarefied settings
give only early expansion windows. The 25 coupled settings have
525 sampled wind directions. Of these, 472 reach the full mixing
limits, 51 retain an open portion and two cannot provide a field.
All 25 slower and all 25 matching tailwinds give complete paths.
At 80 m/s from behind, all 25 cuts occur with the 10% region
still present. This example uses a single pressure grid.

- Supply the family, exit-to-throat area ratio and lip angle in
  degrees after each `--nozzle`. An area ratio of one with zero lip
  angle gives a converging opening. Omitting the nozzle options
  preserves each original geometry.
- Add `--exit-diameter 0.1 0.25` to rerun every design at 10 cm
  and 25 cm exit diameters. This rescales each throat to preserve
  the area ratio. It changes the mass flow as well as the length scale.
- `--altitude-km` uses the project's uniform dry-air atmosphere at
  each geopotential height. `--ambient-pressure` adds cases at the
  original ambient temperature and gas composition. Supply pressure
  in pascals. Zero selects vacuum. With neither option, each input
  keeps its atmosphere.
- A vacuum or rarefied expansion has a **window**. Read its stopping
  condition and final axis density before using the dimensions.
  The model does not calculate a wind response there. An interrupted
  pressure calculation likewise keeps a single still-air result with
  the available cells and their handoffs. Wind speeds, shock decay
  and full lengths remain blank. Rows with `path=reference` use
  only the setting and input digest for matching. Each window can
  be inspected in 3D if it spans a nonzero volume.

To audit the geometry with Node installed, run

```sh
node scripts/check_counterflow_meshes.cjs --sweep build/wind-grid/wind_angles.html
```

This checks the full and cutaway meshes, including watertight
components, shared pressure-cell faces and volume agreement with
the native regions. Geometry checks do not establish physical accuracy.

### Moving vehicle across the sizing guide

Start with the [wind speed map](coverage/rear_wind.html). Choose
**Behind**, set the vehicle speed to 30 m/s and change the ground
wind from 20 to 30 to 80 m/s. The air first follows the exhaust
at 10 m/s, then exactly matches the moving nozzle, then opposes
the jet at 50 m/s. With **Ahead**, add both speeds. For a nozzle
pointing in any other direction, use the air and vehicle velocities
in the nozzle frame.

Choose an exhaust mass fraction in the map. Its colors show where
the advancing gas should fall below that fraction before the cut.
At a boundary, use a direct calculation to check the final disk.
The table of solved sizes below the map always uses **10%**.
It holds the nozzle and atmosphere fixed at eleven relative
velocities between −100 and +110 m/s. Click a velocity to set the
ground wind that gives it. Unlisted speeds give limits only.
**Download map CSV** saves the decision for each setting. The
**sizes CSV** contains dimensions, properties, pressure checks
and input digests for the selected nozzle and atmosphere.

For geometry in three directions open the [standard study](coverage/vehicle_standard.html)
or the [study with extra pressure trains](coverage/vehicle_combined.html).
Select **Ahead**, **Across** or **Behind** and **Compare settings**.
The horizontal flow seen by an aft-facing nozzle on a vehicle moving
at speed $V$ is $(V+W,0)$, $(V,W)$ or $(V-W,0)$ respectively. The
ground wind speed is $W$. +X points downstream. A side wind retains
the vehicle's axial component. All speeds are in m/s. The vehicle
sets the reference velocity. It has no modeled surface or wake.

For the underexpanded 9∶1 round nozzle the exit is 0.3385 m across.
The reservoir is at 2,026,500 Pa and 800 K, with γ = 1.4. The air
is at 14,452 Pa and 300 K. Hold the vehicle speed at 30 m/s.

| Wind and speed | Axial air | Pressure end | 10% path | Width | Mean K | Mean Mach | Mixing end |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Behind 20 | +10 | 9.36 | 38.71 | 2.85 | 357 | 0.464 | 505.99 |
| Behind 30 | 0 | 9.31 | 36.92 | 2.94 | 358 | 0.440 | 368.45 |
| Behind 80 | −50 | 9.07 | 18.21+ | 4.12 | 376 | 0.364 | Unknown |
| Across 80 | +30 | 7.80 | 17.03 | 2.61 | 357 | 0.580 | 216.30 |
| Ahead 80 | +110 | 9.82 | 55.49 | 2.24 | 345 | 0.708 | 1,284.71 |

Lengths are in metres along the centerline. Width is the largest
diameter normal to it. Width and volume means cover the retained gas
with at least 10% exhaust by mass. A + means this gas intersects the
last disk. No return flow is inferred. Pressure end is the primary
grid's last cycle. All five rows have 14 complete primary cells and
all ten pressure trials reach decay. The dilute mixing end requires
1% exhaust or less, temperature within 10 K of ambient and speed
relative to the air within 20 m/s in every ring. Very long paths in
uniform air require particular caution.

#### When does a rear wind hide the end?

Add the vehicle speed to a [direct opposing speed](#will-the-forward-calculation-include-a-whole-region)
to get the ground wind at the same cut. The [speed table](coverage/rear_wind_v1.csv)
gives relative limits and the corresponding rear wind at 30 m/s
vehicle speed. Each limit comes from the nozzle discharge and the
forward momentum balance. For the 9∶1 example the 10% boundary
meets the cut at a ground wind of 58.55 m/s. The first pressure
trial loses its endpoint at 129.56 m/s. The primary grid loses its
endpoint at 137.66 m/s. At 130 m/s the primary grid still shows
14 cells but only four of ten trials reach decay.

| Rear wind at 30 m/s vehicle speed | Opposing air | 10% edge before cut | All pressure trials before cut, standard | With extra trains |
| ---: | ---: | ---: | ---: | ---: |
| 40 | 10 | 349 / 369 | 49 / 49 | 232 / 232 |
| 50 | 20 | 333 / 369 | 49 / 49 | 232 / 232 |
| 55 | 25 | 254 / 369 | 49 / 49 | 232 / 232 |
| 80 | 50 | 0 / 369 | 49 / 49 | 232 / 232 |
| 130 | 100 | 0 / 369 | 0 / 49 | 7 / 232 |

These counts use the limits. The 20 m/s opposing case lies between
the comparison speeds. At 10, 25, 50 and 100 m/s against the jet,
the limit decisions agree with the signed gas and pressure tables.
In addition to the [490 standard trials](coverage/opposing_pressure_limits_v1.csv),
the [1,840 conditional trials](coverage/rear_wind_trials_v1.csv)
check the pressure endpoint just below and above the predicted
limit on each grid. The checks use direct transport at 0.99999 and
1.00001 times the limit. A cut follows the loss of forward speed.
These calculations cannot establish where a real flow stagnates
or how it travels back around the jet.

#### Reproduce the moving nozzle study

The [standard sizes](coverage/vehicle_standard_v1.csv) and
[combined sizes](coverage/vehicle_combined_v1.csv) give two views
of the same 441 controls. Each uses 21 circular designs and 21 air
settings. At each of the 369 coupled settings, run three wind speeds
and three bearings. Keep each of the 72 thin-air and vacuum cases
as one stationary expansion window, outside the wind counts.

| Treatment | Trains | Bulk | No external train | Reference windows | Complete cell transfers |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standard | 49 | 298 | 22 | 72 | 7,434 |
| With extra pressure trains | 232 | 115 | 22 | 72 | 38,232 |

The second treatment preserves every standard train. It adds
78 mixed, 102 outer, two extended and one sonic inlet results.
They are experimental. Each guide has 2,936 mixing endpoints, 369
forward cuts and 16 requests without a field. Do not add the guides
together. Compare the same setting and inlet. In each guide 1,476
cases overlap the original signed study, with all 71 common columns
agreeing. The [standard](coverage/vehicle_standard_meshes_v1.json)
and [combined](coverage/vehicle_combined_meshes_v1.json) mesh checks
cover 13,364 GLB exports per guide, including the expansion windows.
Each mesh volume differs by less than 0.45% from its reference
inventory.

For a short run use one setting. Remove the `--setting` line for
the complete guide. The pressure trials can be expensive. Set
`PLUME_STUDY_WORKERS` to the number of independent solves to run
at once. Its default is one. Add `--check` to the sweep to recompute
each output and verify it without replacing files.

```sh
python3 -m scripts.sweep_plume_wind --guide standard \
  --setting round-4-0/pa-101325 \
  --vehicle-speed 30 --wind-speed 20 30 80 --output-dir build/moving
python3 -m scripts.coverage_wind_models --sweep build/moving \
  --output build/moving/three-winds.html
```

Open `wind_angles.html` for the sections or `three-winds.html`
for the linked 3D views. The latter requires the three cardinal
bearings. These guide sweeps default to 90° steps. A smaller step
dividing 90 adds intermediate winds. Use `--config` instead of
`--guide` to change the pressure grids, geometry or atmosphere.

`cardinal_winds.csv` holds the three main directions. Compare
`ten_measured_m` with `ten_length_m`, and `retained_m` with
`final_length_m`. Only the latter column of each pair requires
closure. `settings.csv` includes the windows. `regions.csv` keeps
the individual cell and concentration inventories. `handoffs.csv`
and `pressure.csv` record the balances and pressure trials. Check
`cold`, `overexpanded` and `scale_caution` before interpreting a
size. A missing length or count means unresolved. Zero cells means
no external train.

To rebuild both comparisons and verify the saved pages, run

```sh
for guide in standard combined
do
  python3 -m scripts.sweep_plume_wind --guide "$guide" \
    --vehicle-speed 30 --wind-speed 20 30 80 --output-dir "build/$guide"
  python3 -m scripts.coverage_vehicle --guide "$guide" \
    --sweep "build/$guide" --check
done
python3 -m scripts.coverage_rear_wind --check
```

#### What happens if the air overtakes the exhaust?

The standard calculation withholds 16 fields. All use a 64∶1
outlet, 80 m/s wind and a vehicle at 30 m/s. The four designs
share a pressure-matched subsonic discharge at 101.88 m/s. The
two atmospheres are the 0 km reference at 288.15 K and a separate
101,325 Pa case at 300 K. The [sensitivity table](coverage/vehicle_limits_v1.csv)
keeps all assumptions and parent digests separate. Each refusal
persists on three resolutions. Three changes per resolution and
direction give 144 conditional results.

- **Ahead.** The air moves downstream at 110 m/s. With the optional
  `--velocity-deficit` assumption, the mixed exhaust accelerates
  toward the air speed. The signed momentum excess
  $\dot m (u-U)$ remains negative and constant. The mixing rate
  uses the magnitude of the velocity difference. The option requires
  purely axial flow, a continuum atmosphere and a pressure-matched
  subsonic discharge slower than the air. At 0 km, winds of 79, 80 and
  81 m/s from ahead give 10% paths of 1,944, 1,712 and 1,531 m.
  The 80 m/s case gives a dilute tail of almost 55 km. As the speeds
  approach equality, this shear-only model can give arbitrarily long
  paths. Background turbulence, atmospheric variation and the vehicle
  wake are absent. Treat the values as sensitivity results.
- **Across.** The original sections intersect. Applying a minimum
  bend radius of 1.05, 1.25 or 2 times the largest radius reached so
  far slows air uptake. The same 0 km case gives 10% paths of
  20.58, 20.61 and 20.81 m. These results depend on the assumed bend.

Generate all 16 nominal examples together. Open `index.html` in the
output directory. The 3D view of a very slender velocity deficit
offers a **Widen view** toggle. This changes only the display.
Downloads, dimensions and gas measurements stay at true scale.

```sh
python3 -m scripts.coverage_vehicle_limits --check \
  --export-dir build/weak-wind
```

### Straight wind between the listed speeds

Open a [headwind](coverage/overview.html#velocity/ahead), a
[slower tailwind](coverage/overview.html#velocity/slower), air at
[matching speed](coverage/overview.html#velocity/matched-speed)
or a [tailwind that catches the vehicle](coverage/overview.html#velocity/behind).
Choose **Inspect this speed** and drag **Relative air**. Or enter
air and nozzle velocities directly. A straight calculation requires
equal transverse components. The magnitude of the axial difference
must be less than the net thrust divided by exhaust mass flow.
The velocity presets assume an aft-facing nozzle.

The blue bars locate each complete pressure cycle on the primary
grid. Open the list to read positions and peak pressure departures
relative to ambient. A bulk calculation gives an approximate recovery
length. It has no cell count. When the cut interrupts the core, the
guide reports the continuous cut position. The mesh ends at the
last solver station before it. In that case the guide offers no
downstream profile.

The green shape starts where the pure core ends. It shows the
selected concentration, with independent length and width scales.
Choose a distance from the exit and a radius from the axis, or click
within the gas. The readout gives temperature, pressure, density,
velocity, Mach number and exhaust mass fraction at that point.
The width at that section can differ from the widest section of
the plume. For thin slices the displayed diameter can approach zero.

**Sections CSV** gives 161 evenly spaced stations from the end of
the core through the selected region. Each row uses the same radial
fraction of the selected width. **Pressure cells CSV** gives the
cell boundaries in both the reference pressure calculation and
the wind, plus the peak departure and consecutive weak cycles.
The moving nozzle frame stays fixed. For a full set of 3D regions,
including the pressure core, use the generated command.

For the underexpanded 9∶1 round example the primary grid gives
14 cycles at all three of these relative speeds.

| Relative axial air | Pressure ends | At least 10% exhaust | Comparison stops |
| ---: | ---: | ---: | ---: |
| [+37.5 m/s](coverage/overview.html#wind/round-9-0/under/37.5/2) | 9.48 m | 43.44 m | 770.99 m, mixed |
| [−0.75 m/s](coverage/overview.html#wind/round-9-0/under/-0.75/2) | 9.30 m | 36.79 m | 355.64 m, still-air dilution |
| [−37.5 m/s](coverage/overview.html#wind/round-9-0/under/-37.5/2) | 9.13 m | 24.09 m, open | 24.09 m, forward speed cut |

At −37.5 m/s the last modeled section still has about 13.03%
exhaust on axis. Its center is at 363.0 K, 14.45 kPa, Mach 0.194
and 74.26 m/s. The cross-section mean axial speed is 37.5 m/s.
Even in weak opposition the end of the returning gas is unknown.

#### How the straight calculation works

The [straight wind calculation](../scripts/coverage_axial_balance.js)
integrates the same entrainment rule as the flow solver. It uses
the standard 369 coupled settings. Let $j$ be net thrust per unit
exhaust mass flow, $v$ the signed axial air speed, $u=v/j$, $b$ the
ratio of entrained air to exhaust mass flow and $s$ the distance
from the exit. For ambient density $\rho_a$, shear coefficient
$\alpha$, development length $L$ and initial development $g_0$,

$$
A=\frac{1}{2\alpha}\sqrt{\frac{\dot m}{\pi \rho_a j}},
\qquad G(s)=s+(1-g_0)L[\exp(-s/L)-1].
$$

The pressure-matched area used for entrainment cancels the local
density in the shear term. For the forward branch,

$$
G(s)=\frac{A}{1-u}\int_0^b\sqrt{1+u z}\,dz
=\frac{2 A b}{3(1-u)}\frac{1+y+y^2}{1+y},
\qquad y=\sqrt{1+ub}.
$$

This form also works in still air. The core contraction exponent
is one in this survey. The reference pressure coordinate is
$X(s)=\int_0^s (1+b(t))\,dt$. At zero wind $b=G/A$ and the
integral is explicit. Recover each reference boundary from its
still-air position, integrate at the requested velocity, and invert
the monotone map for each boundary that fits. The assumed
pressure solution stays fixed throughout.

The mixed layer after transfer has a pure plateau, if present,
and a linear ramp in mass coordinates. For concentration $f$ the
local velocity is $V=v+(j-v)f$ in following or still air and
$V=(j+vb)f$ on the retained opposing branch. With the same gas
and constant heat capacity in both streams,

$$
T=fT_0+(1-f)\left(T_a+\frac{v^2}{2c_p}\right)
-\frac{V^2}{2c_p},
\qquad dS=\frac{RT}{p_a V}\,d\dot m_{\rm local}.
$$

Integrate the area $S$ outward from the axis to the chosen level
and recover the diameter $2\sqrt{S/\pi}$. The radius probe inverts
the same integral. Pressure equals ambient in this layer. The probe
does not assign a uniform pressure to the earlier shock cells.

For $0\le v<j$, the local speed excess is at most $fj$ and
$T-T_a$ lies between $f(T_0-j^2/(2c_p)-T_a)$ and $f(T_0-T_a)$.
The [packer](../scripts/pack_axial_sizes.py) checks these bounds
for every setting before it can use 1% dilution as the whole-plume
endpoint. In opposition, the forward speed cut or the earlier
still-air dilution limits the comparison. The latter avoids a
divergent reporting distance as the opposing air speed tends to zero.

The [numerical check](coverage/axial_balance_v1.json) compares
16,605 region lengths and 7,334 pressure-cell ends with the signed
survey. All counts agree. The 36 cuts through an active core lie
within 0.0057% of the last retained station. Elsewhere the largest
relative length discrepancy is below 0.00001%. At 241,787 downstream
sections the greatest difference in a radial boundary is under
0.001% of the local outer radius. These comparisons check
implementation consistency. They supply no new measurements.

To check speeds between the presets, the [profile test](coverage/axial_profiles_v1.json)
runs the Python solver at +37.5, −37.5 and −0.75 m/s. For each of
369 settings and three winds, it samples seven disks after core
transfer, including the last disk. The five radii on each disk
mark the rim and four concentration levels. The maximum difference
is 0.00029% of the outer radius. A separate set of 38,745 local
comparisons uses five nonempty rings per disk. The continuous
profile is evaluated at the exhaust fraction in each ring because
the native state represents the ring average. Temperature, density,
speed and Mach agree to within one part in a billion at equal
fraction. A gas property at the outer face of a thick ring can
differ from its average.

After building the coverage pages, use Node.js and Python to
repeat both comparisons. The second command recomputes the
pressure solutions once for each inlet with a standard train.

```sh
node scripts/check_axial_balance.cjs --check
python3 -m scripts.validate_axial_profiles --check
```

### Will the forward calculation include a whole region?

For purely opposing air, read the [limits for each setting](coverage/opposing_limits_v1.csv).
Relative to the nozzle the air velocity is $-U$ along
the nozzle axis. The reporting rule stops while the mass-weighted
mean forward speed is $cU$. The guide chooses $c=1$. A larger
value stops the calculation earlier. The speeds below indicate
when this moving cut reaches each endpoint.

| 9∶1 round nozzle, underexpanded | Opposing speed |
| --- | ---: |
| Cut meets the 1% exhaust limit | 2.79 m/s |
| Cut meets the 5% limit | 14.09 m/s |
| Cut meets the 10% limit | 28.55 m/s |
| First pressure grid loses its endpoint | 99.56 m/s |
| Primary pressure grid loses its endpoint | 107.66 m/s |

At 50 m/s the calculation captures every pressure cycle on all
ten grids and only a portion of the 10% region. At 100 m/s it
captures the complete pressure history on four grids. A cut
that meets a threshold exactly can fall between the stored
sections. Use the retained field for the final decision.

The [speed calculation](../src/exhaust_plume/models/plume/forward_limits.py)
uses the mass of added air $b$ per unit exhaust mass. With nozzle
thrust per unit discharge $j$, the axial mean speed and the air
ratio at the cut satisfy

$$
v = \frac{j-Ub}{1+b}, \qquad b_* = \frac{j-cU}{(1+c)U}.
$$

With the core entirely transferred, the linear profile in mass
coordinates has peak exhaust fraction $\min(1,2/[(1+r)(1+b)])$.
Here $r$ is the ratio of rim to peak concentration in the dilute
layer. For a peak fraction $f$ the dilution condition becomes

$$
b_f = \frac{2}{(1+r)f}-1, \qquad U_f = \frac{j}{c+(1+c)b_f}.
$$

The pure core also has to disappear. For a core with uncontracted
length $X$ and contraction exponent $a$, solve for $U$ where

$$
X = \int_0^{s_*(U)} [1+b(s,U)]^a\,ds.
$$

Here $s_*$ is the straight path to the speed cut. This integral
inverts the map from reference pressure stations to contracted
stations. For a resolved train, repeat it on each grid with that
grid's discharge and decay coordinate. In a bulk case it tracks
the end of the assumed pressure relaxation only. Use the lower
of the transfer and dilution speeds for a concentration level.
A matched or unchoked outlet in this model starts with no
separate pure core interval.

For a fixed amount of imported air, increasing $U$ decreases
the length required to entrain it. To see why the inverse integral
also decreases, write $G(s)=\int_0^s g(t)\,dt$ for the development
integral above. The ratio of $dG/db$ at two opposing speeds, faster
over slower, is below one and decreases with $b$. Its value at $b$
cannot exceed the ratio of the two accumulated integrals. For
this positive increasing concave $g$, $Gg'/g^2 \le sg'/g < 1$.
Thus $g$ changes less in relative terms than $G$, so $ds/db$
decreases at fixed $b$. The upper limit $b_*$ also decreases.
This permits a bracketed search in speed.

The [independent transport checks](coverage/opposing_pressure_limits_v1.csv)
evaluate the original forward equation at 0.99999 and 1.00001
times each calculated pressure boundary. The two probes retain
and lose the pressure endpoint respectively on all 490 trials.
The 369 settings also reproduce the 5,904 stored open or closed
decisions from four wind speeds and four gas levels. This verifies
the reporting rule inside the model. The speeds do not predict
physical stagnation, pressure feedback or the extent of a wake.
Crosswind changes the momentum direction, so these equations only
apply to direct opposition.

### When the plume turns back in crosswind

When air moves both against and across a jet, the jet can lose
all its axial momentum and still travel sideways. The [turn
viewer](coverage/turnback.html#round-9-0/under/25/0/1) follows that
path for an unobstructed plume. It shows the same 441 settings as
the forward comparison. Select the concentration, position the
section cursor and inspect the gas. Save a section drawing, the
gas by region, the run input or colored solids. Empty results retain
the reason that the calculation stopped.

For the 9∶1 nozzle, hold the transverse speed at 50 m/s and turn the
axial wind to −25 m/s. The pressure train transfers to the mixing
layer before the centerline doubles back. These distances answer
different questions.

| Quantity | Reference calculation |
| --- | ---: |
| Pressure oscillations end | 14 cycles at 8.29 m along the path |
| End across all ten pressure trials | 14–16 cycles at 8.29–8.83 m |
| Path and maximum width of gas with at least 10% exhaust | 15.23 m and 3.16 m |
| Furthest center along the nozzle axis | 16.10 m at 25.71 m along the path |
| Furthest outer edge along the nozzle axis | 23.79 m |
| Maximum diameter of the whole plume | 28.69 m |
| Path to the final mixing limit | 155.39 m |
| Final center coordinates along and across the axis | −21.45 m and 138.38 m |

At the last section the peak exhaust mass fraction is 1%.
The largest temperature difference on the occupied rings is
5.09 K and the largest speed relative to air is 6.83 m/s. The
calculation uses a uniform atmosphere. It excludes the vehicle,
upstream pressure feedback, a separated return wake and buoyancy.

```bash
exhaust-plume-visualize --full --config fixtures/products/visual_full_v1.json \
  --counterflow 25 --crosswind 50 0 --allow-turn --compare-still \
  --align-exhaust --mixing-resolution 128 1281 --extended-pressure-checks \
  --where exhaust_fraction ge 0.1 --selection-glb --sample-sr 35 0 \
  --summary --split-regions --channel temperature --output-dir turned-air
```

The switch `--allow-turn` requires transverse air. For a JSON input
downloaded from the turn viewer the switch is already encoded by
`"oblique_turn": "after-transfer"`. In Python, start with
`ObliqueTurnCase.from_still(case, 25., crosswind_mps=(50., 0.))`.
Remove the switch for the [forward calculation](#air-blowing-back-toward-the-nozzle)
when supplying wind to a still-air case.

Write $j$ for nozzle thrust per unit exhaust mass flow, $U$ for
the positive opposing speed, $W$ for transverse speed and $b$ for
entrained air mass flow divided by exhaust mass flow. Momentum per
unit original exhaust flow in the wind plane is $(j-Ub,Wb)$.
The axial component changes sign at $b=j/U$. The projection of
momentum on the incoming wind direction changes sign earlier,
at $b=jU/(U^2+W^2)$. Sample both events explicitly. Find the
greatest reach of a disk along the nozzle axis using its axial
center, radius and inclination. See the [region inventory](../src/exhaust_plume/products/plume_inventory.py)
for the definitions. These are geometric extrema of a swept
section model. A particular observed constituent may follow a
different path.

The pressure core must finish transferring before the turn.
Require forward velocity along the local tangent in every occupied
ring and check that section disks remain separate, including
distant pairs on a bend. Keep the full flux audit through the turn.
An invalid sweep supplies no completed geometry. Where the check
fails, the [earlier field](coverage/counterflow.html#round-9-0/under/50/2/50)
can still give a partial answer. At strictly zero transverse wind
the flow would stagnate. This model has no finite area section
carrying positive mass through that state.

A [resolution check](coverage/turnback_resolution_v1.csv) repeats all
1,476 coupled attempts with 64, 128 and 256 mixing rings and 641,
1,281 and 2,561 tail stations respectively. Every decision agrees
across the three grids. For the 718 complete fields, the turn, 10%
endpoint and whole length agree at the displayed precision. Relative
to the finest grid, maximum changes from the coarsest are 0.00171%
in 10% width and 0.00060% in furthest axial edge. The pressure core
is held fixed for this check. The separate [ten pressure trials](coverage/turnback_pressure_v1.csv)
test pressure resolution where a train is supported.

Use the [photo comparison](validation/supplements/margason_counterflow_v1/README.md#through-the-turn)
to judge what remains untested. Only two of the eight photographed
oblique jets admit a complete turn in this model. In both, the outer
gas extends farther upwind than the observed water spray. A gas
concentration and velocity survey is needed to identify the same
boundary in the experiment.

### Inspect the gas in three dimensions

Select **Inspect in 3D** in the [wind comparison](coverage/counterflow.html#round-9-0/under/100/0/50).
Choose the air direction, gas regions and color quantity. The three
directions use one color scale. **Save full GLB** exports the selected
partition around the full circumference. **Save 3D page** keeps the
cutaway, gas table and region selector available offline. **Sections
JSON** includes the section index of each completed shock face.

Concentration bands partition the chosen gas by exhaust mass fraction.
**Core and layer** partitions the entire computed flow instead.
**Pressure cells only** isolates the unmixed core where a train is
resolved. For the 9∶1 example against 100 m/s with 50 m/s across,
nine complete cells fit. Choose **Partial** to see the gas between
6.33 and 6.57 m along the path. This core segment averages 195.4 K,
14.44 kPa and Mach 3.93. Including its gas in the inventory leaves
the completed count at nine.

The last retained disk can cut a ring of gas with a nonzero inner
radius. The mesh joins the outer and inner rims on that disk.
Neighboring bands use identical rings. The closing face marks
the end of the available data. It does not represent a physical
wall. The sampler checks the volume of each band, layer, cell
and partial cell as well as the positions of their rims. It adds
sections where necessary, keeping the original gas inventories.
The [mesh check](../scripts/check_counterflow_meshes.cjs) reads the
actual binary positions and indices for the whole and cutaway files.

### How does wind change the pressure evidence?

The [pressure checks](coverage/counterflow_pressure_v1.csv) transport
the same ten numerical trials at each of the nine axial velocities
with and without transverse wind for each of 49 supported trains. Each trial uses its own nozzle
discharge and forward limit. A range of pressure endpoints is available
only when every trial finishes before its cut. The retained geometry
and gas measurements come from the primary calculation.

Without crosswind, the round 9∶1 example at −50 m/s has pressure endpoints
ranging from 9.07 m to 9.74 m. At −100 m/s the primary calculation
still reaches decay, but only four of ten trials do so. The range
is withheld. Across all 49 trains at −100 m/s, 29 reach the cut
before decay on every grid and 20 reach decay on some grids.
Of 490 trials, 70 retain an endpoint.

At −50 m/s with 50 m/s across the jet the pressure range in the
same example is 8.09 to 8.59 m. The forward sections stop at 9.98 m,
when the 10% diameter reaches 3.50 m. The center is then 9.67 m
along the axis and 1.78 m to the side. The mean axial speed is still
58.33 m/s. A longer model that ignores section overlap would place
the speed cut at 10.32 m. Never count cycles completed beyond the
retained forward geometry.

The upstream direction is opposite the complete relative wind
vector. Projecting the centers gives 5.58 m into the air. The
10% edge reaches 7.31 m. The entire retained layer reaches 10.00 m.
For a disk with center $c$, unit normal $n$ and radius $r$, the
furthest point along a unit vector $e$ projects to
$e\cdot c+r\sqrt{1-(n\cdot e)^2}$. The
[directional bounds](../src/exhaust_plume/products/plume_inventory.py)
include extrema inside chords and both sides of every concentration
jump. A path that bends downwind can reach its greatest upstream
distance before the end of the calculated gas.

### What sets the forward cut?

Let $m$ be nozzle mass flow, $j$ the net thrust per unit mass flow,
$U$ the positive speed of the opposing air, and $b$ the imported
air mass flow divided by $m$. The mean axial velocity is
$(j-Ub)/(1+b)$. The section retains net forward impulse up to
$b=j/U$. Stop the drawing earlier at $b=(j-U)/(2U)$.
With an explicit spatial limit, or for a weak wind where the
reference dilution comes first after core transfer, retain only
the shorter comparison. These stops leave the final length unknown.

For a transverse velocity $\mathbf{W}$ the mean lateral velocity is
$b\mathbf{W}/(1+b)$. Even when the axial component vanishes, the
total impulse is nonzero. Integrate the changing direction, shear
and entrainment together. Check the sweep of the complete disks
before exporting geometry. At a tight bend shorten the retained
path to a prefix with unique sections and repeat the balance audit.
The overlap test covers the whole layer, even if a smaller selected
contour could extend farther. The limit is a modeling choice.

For a purely axial stream, with ambient density $\rho_a$, shear coefficient $\alpha$ and
development factor $g(x)$, the pressure-matched equivalent section
in the shear law gives

$$
\int_0^x g(s)\,ds =
\frac{\sqrt{m j/(\pi\rho_a)}}{3\alpha U(1+U/j)}
\left[1-(1-Ub/j)^{3/2}\right].
$$

The [implementation](../src/exhaust_plume/models/plume/counterflow.py)
inverts this monotone integral. It contracts the reference pressure
field with the same core law as in still air and retains complete
native sections. A cell that straddles the cut contributes gas to
the geometry but cannot confirm pressure decay. In the mixed annulus
the remaining positive impulse is distributed in proportion to local
exhaust fraction. At each ring, recover temperature from imported
enthalpy and local kinetic energy. The pressure is ambient. Reintegrate
mass, tracer, energy and axial momentum over the core and the layer.
The calculation omits upstream feedback on nozzle discharge, shock
position and atmospheric pressure. Large widths at the slow outer
rim are particularly dependent on this velocity profile.

Compare [velocity and dye in four water jets](coverage/counter_profiles.html)
before relying on a forward gas contour. The default model keeps
too much dye on the axis. Across the four speed ratios, mean
absolute differences range from 31.1% to 35.5% of the initial dye
concentration and from 21.6% to 29.8% of the initial speed. Each
profile is compared through the earlier of mean stagnation in the
experiment and the speed cut in the model. The error table also
offers an equal-distance comparison with full uptake at the exit.
In that comparison, changing the uptake helps the speed prediction
at three ratios and worsens it at the lowest one.

Even with the entire plotted symbol and stagnation rounding inside
the calculation, [88 of 138 dye measurements](validation/supplements/tsunoda_counterflow_v1/README.md)
lie below the minimum concentration the model can give at its
speed cut. This result concerns centerline dilution. A change in
entrainment rate can move that cut but cannot lower the minimum.
Keep the opposing-flow dimensions exploratory. The comparison
provides no correction factor for hot exhaust.

The same profile can also give **too little width**. In the
[20% cross sections](coverage/counter_profiles.html#opposedWidths)
from a separate water experiment, the diameter averages 61% low
at the four labelled stations inside the forward calculation.
At a speed ratio of 2.9, the measured region at six diameters
from the exit has an area equivalent to a disk 5.25 diameters
across. The model gives 2.11. Keeping the present relation between
concentration and velocity while allowing any radial distribution
gives [at most 3.16](validation/supplements/takei_width_v1/README.md).
The speed cut, the lack of returning fluid and differences between
a fixed model axis and a wandering jet matter. These discrepancies
in water cannot be used to rescale a hot plume.

[Measured counterflow penetration](validation/supplements/bernero_counterflow_v1/README.md)
provides a separate cold-flow check. The formal zero-impulse distance
exceeds all 21 comparable centerline stagnation measurements. The
median absolute relative error is 22.1%. Even the earlier plotting
limit goes beyond two measured points. Do not use either distance
as a clearance or impingement boundary.

A separate [visible wake comparison](validation/supplements/margason_counterflow_v1/README.md)
uses seven upstream extents photographed in a cold 25.4 mm jet.
The formal momentum distance exceeds four of those seven. At the
lowest jet-to-air speed ratio of 1.24, even the speed cut (1.37 D)
lies past the photographed wake (1.04 D). No adjustment to hot
jets follows from this difference.

### Can we follow a directly opposed jet around the nozzle?

The [two-way comparison](coverage/return_flow.html) follows a dyed
water jet into an opposing stream. Choose the ratio of jet speed to
opposing speed. Teal fluid advances and orange fluid returns toward
the nozzle. Pick a dye threshold, inspect any annulus or switch to
pressure and signed velocity. Open the [3D cutaway](coverage/return_flow.html#cutaway)
and drag it to see inside. Each face reads the value of the ring
that contributed it. The **Grid CSV** and **Field JSON**
preserve the water on both sides of the opening. Download the selected
region as a full or half GLB. Scaling the diameter changes the
display dimensions only.

At speed ratio 2.9 the initial view uses a measured penetration
interpolated from a separate laser experiment. On the fine grid
the axis changes direction at 7.01 nozzle diameters. The 10% dye
region reaches 7.16 diameters forward and 2.21 diameters back
past the lip. Of its 156.50 cubic diameters, 105.59 are moving
back. Select 1% to see the dye continue through the edge of the
calculation. The plane that closes the GLB is a display boundary.

This study uses one pressure and tracer value per annulus. It
balances volume, axial momentum, dye and mechanical power across
both flow directions. The 187 water fields have no temperature,
Mach number or shock solution. The fixed effective Reynolds number
of 64 overshoots 21 of the 22 laser stopping points. Even with a
measured penetration as input, the fine grid misses two of six
labelled 20% contours. The [water comparison](validation/supplements/opposed_return_v1/README.md)
explains the resolution, numerical loss and experimental errors.
Do not attach these water shapes to the last hot-gas section.

## Returning gas under direct opposition

[Rotate the flow](coverage/gas_return.html#cutaway) or [compare the sizes](validation/supplements/opposed_gas_v1/vehicle.csv).
For an aft-facing nozzle at 30 m/s and air from behind at 80 m/s,
the nozzle sees air moving at −50 m/s along the exhaust axis. For the
13 pressure-matched subsonic discharges, a separate calculation starts
at the exit and resolves the return around an idealized tube.
Choose a minimum exhaust fraction or a rise above ambient temperature.
The section and both GLBs use the same ring states. Pressure, temperature,
Mach number, velocity, density and exhaust content are available at each
fluid point. A plus sign means the region still intersects a boundary.
The [study notes](validation/supplements/opposed_gas_v1/README.md) explain
the discharge checks, duct comparisons and remaining uncertainty.

## Air moving along the nozzle axis

Use `--coflow` for a uniform air stream moving downstream along +x.
Use `--crosswind` for the two transverse components. Either option
leaves the other components in the file unchanged. A positive coflow
by itself gives a straight centerline. With both components the jet
turns toward the stream direction. For a purely opposing stream
use the [forward calculation](#air-blowing-back-toward-the-nozzle). The axial air speed must stay below the nozzle's
net thrust divided by the exhaust mass flow. In a rarefied expansion
window the solver leaves ambient flow uncoupled.

For the 9∶1 round opening at the underexpanded setting, all four
calculations use the same pressure solution. Fourteen pressure
cycles reach the decay limit at the reference resolution. The ten
pressure trials give 14–16. Air uptake changes how far those cycles
extend. It changes the dilute region much more.

| Wind (x, y, z), m/s | Pressure end, m | 10% path, m | 10% maximum diameter, m | 1% path, m | Whole maximum diameter, m |
| --- | ---: | ---: | ---: | ---: | ---: |
| (0, 0, 0) | 9.31 | 36.92 | 2.94 | 368.45 | 135.74 |
| (0, 50, 0) | 8.46 | 18.09 | 2.90 | 156.98 | 29.60 |
| (50, 0, 0) | 9.54 | 45.54 | 2.56 | 870.45 | 28.19 |
| (50, 50, 0) | 8.78 | 24.80 | 2.53 | 283.51 | 24.28 |

The last row has a resultant air speed of 70.71 m/s. Its 10%
region occupies 73.08 m³. Across the entire section, speed relative
to ambient falls within 20 m/s at 101.96 m and temperature within
10 K at 102.74 m. Dilution sets the final stop at 283.51 m.
The last center is 225.07 m forward and 167.50 m sideways. The
reported path follows the curved axis. Maximum diameter is measured
perpendicular to it. The whole swept rim includes air with less than
1% exhaust. Use the 10% region for a more concentrated subset.

```bash
exhaust-plume-visualize --full \
  --config fixtures/products/visual_full_v1.json \
  --coflow 50 --crosswind 50 0 --extended-pressure-checks \
  --mixing-resolution 128 1281 --align-exhaust \
  --split-regions --channel mach --summary --output-dir oblique-output
```

The [Sandia experiment](validation/supplements/sandia_coflow_v1/README.md)
checks a much slower unheated jet. The model carries concentrated
gas too far and the width error changes sign along the jet. No
measurement there reaches the 10% centerline crossing. Treat the
distant lengths here as estimates in a uniform atmosphere. A change
in ambient conditions along the path can invalidate that assumption.

## Change the nozzle design

Use the reference JSON as a starting point. For example, this command
sets a 0.002 m² throat, a 6.5 exit-to-throat area ratio and a bell with
a 6.5° tangent at the lip. It uses the project atmosphere at 10 km and
a 5 m/s transverse wind in the negative y and positive z directions.

```sh
exhaust-plume-visualize --full \
  --config fixtures/products/visual_full_v1.json \
  --throat-area 0.002 --area-ratio 6.5 --nozzle-family bell --lip-angle 6.5 \
  --altitude-km 10 --crosswind -3 4 --channel mach --align-exhaust \
  --mixing-resolution 64 641 --split-regions --output-dir bell-output
```

| Control | Geometry used in the solve |
| --- | --- |
| `--throat-area` | Effective circular area in m². Changing it alone preserves area ratio. |
| `--area-ratio` | Exit area divided by throat area. Changing it alone preserves throat area. A ratio of one gives a converging opening. |
| `--exit-diameter` | Exit diameter in metres. Along with throat area it determines the ratio. If supplied with a ratio alone it determines throat area. All three dimensions must agree if given together. |
| `--nozzle-family` | `round` for parallel or converging flow, `cone` for a constant slope, `bell` or `wide` for the two study contours. A new cone defaults to 15°. New bell and wide contours use the study's normalized wall points. |
| `--lip-angle` | Exit tangent in degrees measured outward from the axis. A positive angle on a parallel design selects a cone unless a different wall family is specified. A cone needs a positive angle. A bell can end in a flat section. |

In Python call `case.with_nozzle(family='bell', throat_area_m2=.002, area_ratio=6.5, lip_angle_deg=6.5)`.
A change in area ratio preserves the existing wall's normalized rise
and slope when the family stays fixed. A specified nonzero angle rescales
the axial coordinates to match the interpolated exit tangent. Geometry
and angles are validated again before the march. This approximation
still sees a circular throat, exit and tangent. Upstream wall shape
alone cannot distinguish two exits with the same projected discharge.
For an arbitrary monotone contour supply wall radii and axial stations
in the case file. Recompute the field after changing geometry.

## Use a different exit diameter

In the [quick comparison](coverage/pairs.html#round-9-0/under/0.1?diameter=0.25),
enter **Exit diameter (m)** to resize both outlines, the inventory and
each pressure cell at the same time. The diameter stays fixed when you
change designs. **Original size** restores the 0.01 m² throat. The SVG
and CSV identify a similarity estimate. The reference IDs and input
hashes in the CSV identify the original runs. No new solver run takes
place in the browser. If the geometry cannot be transferred, the
comparison hides the results and explains why.

Open **Run this setting and save the full gas field** for the input
and command for each supported wind. Choose **Save still input** or
**Save wind input**. The file includes the selected nozzle dimensions,
gas, atmosphere and stored pressure grids. The experimental entrance
saves the selected 32-ring solution separately from its sensitivity
trials. For an open launch, **Save expansion input** uses the selected
density limit. A concentration button changes which gas you see.
The saved input retains the four concentration levels so you can
inspect the whole gas field from a single calculation.

In the [size guide](coverage/sizes.html), choose **Try another exit
diameter**. Enter metres. This comparison holds the requested exit
diameter fixed as you change selections. It reports dimensions for the
five exhaust levels. A free expansion shows only the retained window.
Other tables, plots and exports keep the sampled dimensions. Use
**Save resized input JSON** to run the solver and produce new meshes at
the requested size.

In the [original explorer](coverage/full.html), select a nozzle and
choose **Set your own exit diameter**. Enter the new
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

At that diameter, compare nine settings in the quick comparison with
fresh runs. The test includes four straight and wind pairs and six
vacuum windows for a bell nozzle. The pairs include a bulk adjustment,
a train withheld after refinement and two retained trains in each
wind condition. The comparison covers 60 individual cells, eight
whole plumes, 32 minimum-concentration regions and six windows. For
33 values per region, the largest relative discrepancy in the exported
figures is below 5 × 10⁻⁸. This checks similarity within the model.
The [measured discrepancies](#what-is-the-size) remain much larger.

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
  --minimum-exhaust 0.10 --summary --channel mach --output-dir altitude-output
```

This example uses 25 m/s of wind directed toward negative y and
positive z. With the reference reservoir and area ratio, the computed
tip is (40.89, −34.64, 46.19) m. The centerline is 77.68 m long.
The pressure train ends between 4.48 and 4.98 m across seven trials
after 9–11 cycles. The GLB contains the 10% region, 13.95 m long and
at most 1.86 m wide. The station table and arrays still cover 77.68 m.

### Compare your nozzle in still air and wind

Add `--compare-still` to any `--full` run with nonzero wind. For
example, to compare both paths above and inspect their cells, run

```bash
exhaust-plume-visualize --full \
  --config fixtures/products/visual_full_v1.json \
  --exit-diameter 0.25 --altitude-km 12.5 --crosswind -15 20 \
  --minimum-exhaust 0.10 --summary --channel mach --compare-still \
  --split-regions --where mach gt 1 --where pressure_ratio gt 1.08 \
  --selection-glb --output-dir pair-output
```

Open `pair-output/visual_pair.html` offline. Use **Gas region** to
choose the whole plume, a local concentration, a band, the core, the
mixing layer or one pressure cell. The drawing uses equal distances
along both axes. It shows a section through the plane of bending.
Use the x, y and z spans to allow space for all the tilted circular
sections. The last center gives the position of the centerline at the
end of the selected gas. Every gas range and volume average comes
from the original annular states.

| Gas | Path from exit (m) | Peak diameter (m) | x × y × z spans (m) | Gas volume (m³) | Mean temperature (K) |
| --- | ---: | ---: | --- | ---: | ---: |
| Still air, whole | 209.22 | 77.22 | 209.22 × 77.22 × 77.22 | 327,093 | 218.5 |
| Wind, whole | 77.68 | 23.49 | 52.36 × 45.71 × 54.75 | 15,414 | 221.5 |
| Still air, ≥10% exhaust | 21.12 | 1.88 | 21.12 × 1.88 × 1.88 | 31.62 | 288.6 |
| Wind, ≥10% exhaust | 13.95 | 1.86 | 13.87 × 2.42 × 2.81 | 18.91 | 292.0 |

These are exploratory model results. For this example the seven
pressure grids give 9–11 cycles to 4.61–5.14 m in still air and
4.48–4.98 m in wind. The plume continues to mix long after the
oscillations have decayed. The terminal condition requires the core
to finish and every ring to be at most 1% exhaust by mass, within 10 K
and 20 m/s of ambient.

The comparison keeps the discharge, pressure solution and mixing
parameters fixed. It sets all three wind components to zero for the
control and drops any wind-only bend constraint. It recomputes
entrainment, the trajectory, the erosion of the core and the mixed
states, then repeats the geometry and flux checks. If the solution
stops at a length limit, the view shows retained gas. A rarefied
expansion has no modeled wind response or mixing endpoint. For a
vacuum use the single-run command with zero wind.

* `visual_pair.csv` contains both regional inventories, their signed
  bounds and spans. Filter on `member` and `part`. The thresholds
  are nested. Add disjoint bands only.
* `visual_pair.json` records both inputs, stop reasons, pressure
  ranges, region measurements and flux checks. Keep the directory
  together for links from the comparison to individual runs.
* `visual_full.*` contains the requested wind run and `visual_still.*`
  its control. Each includes native sections, arrays and colored
  geometry. With the extra flags above, each also has closed solids by
  region and a separate selection of gas above Mach 1 and above 1.08
  times ambient pressure. A selection with no volume has no mesh.
* `--no-preview` omits the pages and drawings. All numeric outputs
  remain available.

For the selected gas, **Show on diagram** overlays the occupied
annuli, including the hollow portions and any gaps. **Path occupied**
excludes intervals without matching gas. Add `--sample-xyz 18 0 0`
to compare one physical location. In this example that point belongs
to gas at 276.9 K in still air and lies outside the bent plume.
Use `--sample-sr` to compare the same distance along each centerline
and the same radius from it instead.

### Adjust the operating point

Use `--pressure-budget CELLS STEPS` to check a run that reached a
numerical limit. For example, switching from `--pressure-budget 2 75000`
to `--pressure-budget 128 150000` repeats the same nozzle calculation
from the exit. The original pressure tolerance, persistence requirement,
spatial limits and verification step multipliers still apply. A regression
checks that every pressure, temperature, density, velocity, Mach number
and ring location in the short run is reproduced exactly before the
march continues. A separate test starts with a 20-step limit. The
summary names each grid that ran out of work. A sonic or outlet
failure needs a different treatment.

| Option | Meaning |
| --- | --- |
| `--altitude-km 12.5` | Use uniform dry air from the atmosphere table at a geopotential altitude from 0 to 84.852 km. |
| `--ambient-pressure 20000 --ambient-temperature 245` | Set pressure in Pa and temperature in K directly. Either can be changed alone. This preserves the ambient gas in the file. |
| `--pressure-budget 128 150000` | Allow up to 128 complete pressure cycles and 150,000 accepted steps on the primary grid. |
| `--crosswind -15 20` | Set signed y and z components in m/s. Use `--coflow 0 --crosswind 0 0` for still air. |
| `--coflow 50` | Set the downstream x component in m/s. A transverse component in the input still applies. |
| `--total-pressure 1800000 --total-temperature 900` | Set reservoir total pressure in Pa and total temperature in K. Either can be changed alone. |
| `--gamma 1.2` | Set the nozzle gas heat capacity ratio. Keep the molar mass, passive labels and ambient gas. |
| `--pressure-tolerance 0.005 --persistence-cells 3` | Require every ring to stay within 0.5% of ambient pressure for three complete cycles. Each option also works alone. The step and cell budgets stay fixed. |
| `--mixing-limits 0.005 10 20` | Continue until the core is gone and exhaust is at most 0.5% by mass, temperature within 10 K of ambient and speed relative to the air at most 20 m/s. Use only with ambient coupling. |
| `--summary` | Print size and gas properties by region, the recovery distances and the pressure result. A partial run reports only the retained field. |

Choose altitude or explicit ambient conditions. The reservoir pressure
must exceed ambient. For a vacuum use `--ambient-pressure 0 --coflow 0 --crosswind 0 0`.
Unchanged inputs retain their values in the file. The result records the
effective configuration and its digest. In Python use
`case.with_conditions(altitude_km=12.5, crosswind_mps=(-15., 20.))`
before calling `solve_full_plume`. The two wind components are transverse
to the nozzle axis. Each calculation assumes one uniform atmosphere
throughout the plume.

The end criteria and the concentration for the exported mesh are
independent. Use `--mixing-limits` for the first and `--minimum-exhaust`
for the second. A requested concentration can still be present at the
terminal section. The reported dimensions then stop there. In Python,
use `case.with_conditions(gamma=1.2).with_mixing_limits(.005, 10., 20.)`.
The default guide checks every ring. The summary identifies a
section-average criterion when the input selects it. Check the reported
temperature and speed distances separately before choosing a boundary.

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
  --sample-sr 2 0.02 --channel temperature --split-regions --output-dir full-output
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
| `visual_full.json` | Inputs and digest, discharge, limits, cycle balances and grid evidence, native extrema, flux checks, requested point and dimensions |
| `visual_full.csv` | Native stations with center, tangent, radii, 90% and 99% exhaust radii and axis and rim states |
| `visual_full_regions.csv` | Dimensions, x/y/z bounds, mass and gas properties by region and cell for positive volumes |
| `visual_full.npz` | Native sections, rings, volumes and stream coefficients in SI units, readable with NumPy and `allow_pickle=False` |
| `visual_full.glb` | Closed outer surface with vertex colors |
| `visual_full_cutaway.glb` | Closed half plume exposing the center and rings |
| `visual_full.html` | Standalone interactive preview, omitted with `--no-preview` |
| `visual_full_parts.glb` | Independently closed solids with shared interfaces, requested by `--split-regions` |
| `visual_full_parts_cutaway.glb` | The same named regions with the center plane exposed |
| `visual_full_parts.html` | Offline 3D inspector for both split meshes, omitted with `--no-preview` |

Use `temperature`, `pressure`, `density`, `mach`, `speed` or `exhaust`
for `--channel`. The standalone preview opens on the same quantity as the
meshes. Vary `--ring-segments` between 8 and 512. The meshes use
metres and the nozzle frame, with +x along the initial jet and the origin
at the exit center. The browser projects the path into the plane of the
nozzle axis and the wind. Its color scale is local to the selected case.
Meshes and the browser sample the native solution. Interpolated colors
can blur a discontinuity. Use native data for quantitative work.

### Inspect individual cells in 3D

Open `visual_full_parts.html` or choose **Inspect in 3D** from the
section viewer. **Full plume** fits the complete retained length.
**Shock train** fits all completed cells. Choose a numbered region
to isolate it or switch the color menu to **Region**. Drag to orbit,
shift-drag to pan and scroll to zoom. Arrow keys rotate, + and − zoom,
and 0 resets the view. The inspector embeds both GLBs, runs offline
and supports software rendering when WebGL is unavailable.

The split export covers the retained field even if `--minimum-exhaust`
limits the two ordinary GLBs. It partitions the unmixed core into
completed cells and any unfinished interval, and adds a hollow mixing
layer wherever present. A pressure-matched jet may have only a mixing
layer. A window with no mixing may consist solely of a core. A shared
interface has identical triangles on the two solids, with opposite
winding. Contact faces may carry different one-sided colors. Use the
point query to resolve ownership at an interface.

In glTF, each mesh's `extras` give path limits, maximum diameter,
bounds in the exit frame, mass, volume and gas fields. Each field lists
minimum, volume mean and maximum. These values always refer to the native
full circumference. `mesh_volume_m3` measures the displayed triangles,
including the halving for a cutaway. The curved disk is approximated by
chords. In the example, 40 circumferential segments give about 0.41% less
volume than the native sweep. Increase `--ring-segments` for smoother
rims. If very thin rings coincide at GLB precision the split export
declines to write a degenerate solid.

The x, y and z bounds enclose the occupied portions of the swept disks.
They account for extrema between stations, changes in tangent and both
sides of concentration jumps. A hollow band or curved plume generally
occupies only part of that box. Midline reach and path length refer to
the section center.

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
64 rings and checks 32, 96, 128, 192 and 256 independently, with a
second 192-ring trial at half the step factor. Radial relaxation of
0.25 per acoustic transit is prescribed. The cycle count emerges from
the march and depends on this parameter, numerical diffusion and grid
resolution. The example's 64-cell cap, 75,000-step cap, axial sonic guard and
loss of a physical state never certify dissipation. Invalid trial updates
are retried with a shorter step up to 12 times. The retained mass,
impulse, energy and cell history change only on acceptance.

In the [weak-wave test](validation/supplements/annular_modes_v1/README.md)
a single pressure wave with a known attenuation reaches its analytic
stopping cycle at four Mach numbers for both signs of mismatch. At
Mach 2 the same test with a uniform exit takes 14 cycles on the finer
grids, compared with eight for that one wave. Other radial modes can
keep individual rings above the limit. With relaxation switched off,
all 12 controls reach the cap with decay unconfirmed. The
[cycle histories](coverage/annular_modes_v1.csv) use a much smaller
pressure tolerance to test the linear limit. Actual decay distances
still need calibration.

The explorer explicitly enables `unresolved_envelope`. When a grid
hits a sonic or nonphysical state this permits a separate bulk estimate.
An expanding bulk source uses an isentropic family constrained by mass,
energy and net thrust. Overexpanded flow uses a smooth pressure adjustment
over an estimated first compression distance. Neither construction locates
a Mach disk or supplies a resolved wave count. Set this option to
`false` for strict runs, and specify `verification_rings` for an independent
grid check. A directly constructed case defaults to just the primary grid.

### What sets the last pressure cell?

In the [size guide](coverage/sizes.html#T2-A2-G2-under-wind?min=10)
open **How far do the pressure cells continue?** on a resolved train.
Every ring must meet the pressure limit at every station for the
required number of consecutive complete cycles. A larger departure
restarts the count. Each row can save a new input for a full run.
The guide keeps its original pressure field and mixing geometry.

The [cutoff comparison](coverage/decay_limits_v1.csv) extends each
distinct 64-ring reference until three complete cycles stay within
0.1% of ambient or a solver guard intervenes. The
[extended histories](coverage/decay_cycles_v1.csv) include the peak
absolute relative departure in each cycle. The chosen limit affects
only when the march stops. Evaluate seven rules on this common history,
using the first qualifying end in each case. A guard cannot confirm
a missing endpoint. The comparison maps the reference distances to the
individual plume paths. Only the 1% two-cycle rule has the full set
of ten pressure trials throughout the standard guide.

At the [9∶1 nozzle at 15 km](coverage/sizes.html#alt-round-15km-wind?min=10),
requiring two cycles within 5%, 1% or 0.1% gives 11, 16 or 23 cycles
on the reference grid. The still-air path to that point is 8.46, 10.34
or 12.49 m. In a 50 m/s wind the distances are 7.56, 9.04 or 10.65 m.
These limits quantify the effect of the rule. They cannot establish
a physical dissipation distance.

The [fully coupled control](coverage/decay_coupled_v1.csv) re-solves
all ten pressure trials, the transfer of the core and the mixing
field for the standard 9∶1 example in 14.45 kPa air. It compares two
winds at each of the seven pressure settings and five concentration
levels. Select the [still](coverage/sizes.html#T2-A2-G2-under-still?min=50)
or [wind](coverage/sizes.html#T2-A2-G2-under-wind?min=50) example and
open **How far do the pressure cells continue?** Use **Compare this
property** to see the effect on the selected gas region. Save the
CSV to compare all five
concentrations at once. These particular rows require two cycles
below the stated limit. The count and pressure path span ten trials.
The other columns follow the 64-ring solution.

| Wind | Limit | Cells | Pressure path (m) | ≥ 50% path (m) | ≥ 50% mean T (K) | ≥ 10% path (m) | Whole path (m) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Still | 5% | 9–11 | 7.30–8.15 | 7.39 | 335.2 | 36.92 | 368.45 |
| Still | 1% | 14–16 | 9.31–10.01 | 9.31 | 331.7 | 36.92 | 368.45 |
| Still | 0.1% | 21–24 | 11.56–12.40 | 11.85 | 330.7 | 36.92 | 368.45 |
| 50 m/s | 5% | 9–11 | 6.77–7.50 | 6.77 | 331.2 | 18.09 | 156.98 |
| 50 m/s | 1% | 14–16 | 8.46–9.04 | 8.46 | 330.1 | 18.09 | 156.98 |
| 50 m/s | 0.1% | 21–24 | 10.27–10.91 | 10.49 | 329.5 | 18.09 | 156.98 |

The concentrated core changes substantially. The two distant limits
barely change here because they depend on the same downstream
dilution model. This agreement does not quantify errors in air
uptake. For another rule in Python, use
`case.with_pressure_decay(pressure_tolerance=.005, persistence_cells=2)`.

### Can the pressure cells survive further grid refinement?

`--fine-pressure-checks` includes the standard trials and adds 384
and 512 rings at the same step factor. On the guide input each fine
run allows 300,000 steps. The solver still requires all rings to remain
within 1% of ambient for two complete consecutive cycles. If one fine
grid hits the axial sonic limit, a case with `unresolved_envelope`
uses a bulk estimate with no decay count. A step or domain limit
instead leaves that calculation incomplete. The 9∶1 example reaches
16 cycles on all three additional grids, including 1,024 rings. The [overexpanded 4∶1 exit](coverage/sizes.html#T1-A1-G1-over-wind?min=50)
reaches 16 cycles on 384 rings and stops at the sonic limit before
one complete cycle on both finer grids. In wind, switching to bulk adjustment
shortens the 50% region from 1.10 to 0.84 m. The 10% region ends at
2.42 m in both estimates.

```bash
exhaust-plume-visualize --full --config fixtures/products/visual_full_v1.json \
  --align-exhaust --mixing-resolution 128 1281 --extended-pressure-checks \
  --summary --split-regions --output-dir fine-output
```

Use `--extended-pressure-checks` or `case.with_pressure_checks(extended=True)`
for the additional 1,024-ring trial with eight times the base step budget.
`case.with_pressure_checks(fine=True)` retains the previous checks through
512 rings. Either choice preserves custom steps and budgets on the
existing grids. The solver reconstructs the high-resolution verification
fields in blocks of at most 128 march stations. It audits mass, net axial
momentum and energy at every disk, including any short launch from a
choked opening. It carries the shared boundary pressure and mass-weighted
total pressure across each handoff. The primary field still retains the
full history for sampling and geometry.

The number of resolved cells
and the range of distances describe this numerical model. Agreement
across grids does not calibrate the amount of damping.

### Where can the pressure calculation stop?

Open [pressure limits](coverage/pressure_limits.html) for the 556
supersonic launches in the main study. The wind cases use each launch
before turning the trajectory. The [independent checks](coverage/pressure_limits_v1.csv)
repeat the 192-ring run, halve its step factor from 0.55 to 0.275 and
increase the resolution to 256 rings at 0.55. Both additional runs
allow 150,000 steps. Decay requires all seven trials. Their individual
stops and candidate distances remain visible even when the plume falls
back to a bulk size estimate.

The march recovers the branch with axial Mach greater than 1.001 in
every annulus. A ring can lose that branch while the magnitude of its
velocity remains supersonic. An unsuccessful trial step can also cross
the limit before the last retained profile reaches it. For
[an underexpanded case](coverage/pressure_limits.html#geometry-1-pressure-2)
the last supported positions are about 8.28197, 8.28161 and 8.28036
exit diameters along the unmixed reference. These distances locate a
numerical limit. They give no physical position for a Mach disk or the
end of the pressure waves.

A separate check turns the lip flow to ambient pressure in a plane.
Expansion uses the [isentropic pressure relation](https://www.grc.nasa.gov/www/k-12/airplane/isentrop.html)
and the [Prandtl–Meyer angle](https://www.grc.nasa.gov/www/k-12/airplane/pranmyer.html).
Compression uses an [oblique shock](https://www.grc.nasa.gov/www/k-12/airplane/oblique.html).
The axial projection already fails the Mach screen at 28 of the 556
launches. Passing this local check leaves axisymmetric focusing, later
reflections and mixing untested. The pressure map also reports any
local stagnation-pressure gain separately from the flux balances.
All 1,668 independent replay runs closed the tracked fluxes within
1e-11 relative error. Even when the mean total pressure decreased
across every complete cycle, a local increase of up to 0.0507% above
the inlet occurred in [one nozzle](coverage/pressure_limits.html#T1-A2-G1-P2).
A small balance error alone cannot establish physically correct losses.

Of the 556 sources, 209 reach decay across all trials. The axial
sonic guard stops all seven trials at 197 sources. The first five
grids disagree at 134. Another 15 lose decay under the new trials.
For [one remaining setting](coverage/pressure_limits.html#T3-A1-G3-P4)
the coarsest trial loses the physical state and all other trials
reach the sonic guard. The last section at 256 rings is limited
by the innermost ring in 73 runs, the second ring in 78, a
different interior ring in 141 and the outermost ring in 55.

### Mixing and turning

The [trajectory model](../src/exhaust_plume/models/plume/full_plume.py)
carries mass, exhaust mass, net momentum and total enthalpy. For nozzle
mass flow m, net axial thrust F, source specific enthalpy h₀, entrained
mass flow bm and ambient velocity W, the section totals are

- mass flow m(1 + b) and exhaust mass flow m,
- net momentum flow F along the nozzle plus bm W,
- energy flow m h₀ + bm (cpₐ Tₐ + |W|²/2).

The section normal follows net momentum. For mean exhaust mass
fraction q = 1/(1 + b) and axial impulse vector J = (F/m, 0, 0),
the equivalent stream velocity is V = q J + (1 − q) W. Shear depends
on the magnitude of (V − W) projected on the section normal. The
crossflow term depends on the magnitude of W perpendicular to that
normal. A following stream changes both the shear and the speed
used to convert transported mass to area. In the fully mixed tail,
relative speed includes the transverse motion of the air past the
section as well as the slip parallel to V.

The pure core radius is scaled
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
32 concentration levels. The original grid uses trapezoidal mass
weights including the plateau.
At each level the projection of incoming momentum on the tangent sets
the speed, with a common multiplier enforcing the layer momentum while
the pure core turns. Local enthalpy gives the temperature after kinetic
energy is subtracted. Pressure and composition give density. Mass flow
divided by density and normal speed determines ring area.

Only entrained gas brings in wind kinetic energy. For local exhaust
mass fraction *f*, mixture speed *u*, and heat capacities at constant
pressure *cp* and *cpₐ*, the static temperature is

```text
T = [f h₀ + (1 − f)(cpₐ Tₐ + |W|²/2) − u²/2] / [f cp + (1 − f) cpₐ]
```

The calculation of the last crossing uses this same balance. A previous
crossing calculation included wind energy on the nozzle fraction as
well. The corrected example reaches the 10 K band at 65.93 m. The
thermal criterion can set the final length at higher reservoir temperatures.

With `--align-exhaust`, each requested threshold stays at the same
panel boundary along the plume. The panels are divided on a logarithmic
scale. A two-point rule integrates the mass and tracer of the linear
ramp within each panel. The occupied end panels can use one-sided
quadrature to include the rim and peak. A plateau at unity contributes
its own mass. At a threshold touching the peak, the ramp has no area
above it. Rings with no width carry no mass and own no volume. An
adjoining station with positive width supplies their state up to the
point of disappearance.

In the mixed tail, additional stations mark the ends of the plateau and
the crossings of the concentration limits by the peak or rim. The
thermal limit also checks the interior maximum of the continuous
profile, since a mixture can be warmer than both radial endpoints.
The solver still audits local states and integrated mass, exhaust mass,
momentum and energy. Use an even number of rings with at least two
more pairs than the number of requested thresholds.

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

For some nearly transverse limiting directions, the first edge limit
falls too close to the lip for the angular impulse solve to recover a
positive window. A single exit disk supplies no resolved downstream
volume. In this case the angular calculation stops with an explicit
error. A uniform-section window uses a different assumption.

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

### How much of the pressure field is measured?

The [off-axis comparison](coverage/radial.html) uses plotted static
pressure from [NASA TM-84521](https://ntrs.nasa.gov/citations/19820025274).
At each downstream distance, the measurement is compared with the
annulus at the probe radius. The 29 traverses cover 25 nozzle
conditions and begin half a diameter downstream. Of 250 pressure
calculations, 206 reach the numerical decay criterion. The rest
stop at an axial sonic limit (25), a reversed contact (9), the
outlet check (8) or the iteration limit (2). Only 20 traverses
have a usable field on all ten trials.

Across those traverses, the root mean square pressure error divided
by ambient pressure is 0.102, giving each traverse equal weight.
Replacing the local pressure with the centerline pressure raises
this to 0.164. The mean square comparison still shows too little
variation. Over the latter half of each traverse the pooled
standard deviation of pressure relative to ambient is 0.0544
in the measurements and 0.00839 in the model.

**Read mixing-layer pressure with care.** The current model sets
it to ambient. Of the 2,396 sampled positions, 1,513 fall in gas
the model treats as mixed. At 1,029 of those positions measured
pressure differs from ambient by more than 5%. An error in the
predicted core radius can also put the probe in the wrong region.
The [measurement procedure](validation/supplements/radial_tm84521_v1/README.md)
describes the scan resolution and the available range. These data
cannot establish a physical 1% decay distance or the far end of
a washed plume.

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

The [wider THX5 comparison](coverage/thx5.html#2003/velocity_width_D)
checks three 50.8 mm nozzles at thirteen operating points. Near 20 exit
diameters from the Mach 2 nozzle at 940 K supply, the gas is 2.11
diameters wide at half centerline speed. The model gives 3.12.
The [radius at half the temperature rise](coverage/thx5.html#2003/hot_radius_D)
is 1.60 diameters in the survey and 1.71 in the calculation. Speed,
heat and local exhaust fraction therefore need separate checks.
Switch the units to millimetres to read the physical dimensions.

On [the overexpanded jet](coverage/thx5.html#1664/pressure_ratio),
the centerline pressure estimate from Raman density and temperature
reaches 1.67 times ambient at 0.375 exit diameters. The bulk calculation
gives 0.88. It misses later oscillations. On [the underexpanded jet](coverage/thx5.html#1404/axis_K),
the pressure trials disagree on whether a train reaches decay.
Both results keep the count blank. The [measurement record](validation/supplements/nasa_thx5_survey_v1/README.md)
describes the model inputs, surveyed quantities and available distances.

The [experimental pressure calculation](coverage/mixed.html#1664/pressure_ratio/radial-64//1/near)
carries the gas across an internal subsonic region at 1664. Its
finest survey grid predicts 1.81 times ambient at the first pressure
peak. Over 65 locations the RMS pressure error falls from 0.205 to
0.097 times ambient. The error in the width at half speed grows from
0.240 to 0.328 diameters. On [the other nozzle](coverage/mixed.html#1404/pressure_ratio)
the pressure error rises slightly and the later peaks are out of phase.
The [trial record](validation/supplements/mixed_start_v1/README.md)
compares both pressure histories, the gas and the reach in each wind.
The 10% distances agree because both use the same downstream mixing
model. Keep the experimental cell count separate.

The [10% concentration comparison](coverage/mixing.html#dilution)
uses two jets with exit speeds of 4.04 and 28.6 m/s. The estimated
lengths were 83.80 and 85.80 outlet diameters. The
[experimental fits](validation/supplements/dowling_round_jets_v1/README.md)
give 45.36 and 48.04. Only the first experiment provided a separate
radial fit. The model's mean half-radius error there is −2.52 diameters.
Raising the shear coefficient from 0.060 to 0.105 reduces both length
errors to 7–11%. At Mach 2 that same change raises the aligned velocity
error from 30.48 to 74.93 m/s. We keep the original atlas setting.
There is no direct check of the 1% stopping distance in these surveys.

The [helium comparison](validation/supplements/helium_jet_v1/README.md)
checks the dilute end of a 6.12 mm jet. Four thresholds between
2.5% and 1.25% extend 127–131% too far downstream. The last station
still has 1.14% helium according to the fit. The calculation gives
2.64% there and continues to 1.900 m for 1%. The concentration
half-width in the measurements is about 19% larger than the speed
half-width. This calculation gives both fields the same half-width.

The [cold round-jet comparison](coverage/round_jets.html) checks
20 mass flows, 15 rates of air uptake and 16 rates of centerline speed
decay. At 0.060 every measured rate exceeds the prediction. Of four
coefficients, 0.070 gives the smallest mass slope error and 0.075
the smallest speed decay error. On the Mach 2 THX5 data, those changes
increase the speed error from 30.48 m/s to 42.16 and 47.60 m/s.
The [measurement record](validation/supplements/zaman_round_jets_v1/README.md)
keeps the finite readings, limiting slopes and high-speed checks separate.

The [crosswind dilution comparison](coverage/wind_dilution.html)
uses a tracer carried by a 16.9 m/s air jet in a 2.95 m/s wind.
The 10% signal reaches 19.87 diameters on the projecting pipe and
20.78 on the flush pipe. The model gives 24.97 in both cases. The
modeled 10% exhaust **mass** region extends to 27.40 diameters.
Concentration of tracer per volume also depends on the gas density.
The [measurement record](validation/supplements/su_mungal_crosswind_v1/README.md)
compares the peak, path and width at the original measurement stations.
Changing the assumed air uptake improves one error while worsening others.

The [two wind trajectory comparisons](coverage/crosswind.html) cover 61 readings.
With the projected width the position error in the measurement plane
fell from 7.73 to 2.16 diameters RMS on [16 subsonic cases](validation/supplements/nasa_tp_1506_crosswind_v1/README.md).
On the [separate sonic experiment](validation/supplements/nasa_tm_20210024918_trajectory_v1/README.md)
penetration error fell from 26.07 to 10.66 diameters RMS. The axis still
penetrates too far on average. Fifteen measured locations lie outside
the estimated rim. The comparisons favor one entrainment assumption
over another. They do not establish absolute accuracy or verify the
distant mixing thresholds. The [roadmap](product_suite_master_plan_v1.md)
tracks the outstanding numerical, experimental and operating-range work.
