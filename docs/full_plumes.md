# Size and properties of a full plume

[Quick comparison](coverage/pairs.html) · [Size guide](coverage/sizes.html) · [Compare nozzles, air and gas](coverage/gas.html) ·
[Additional sizes and wind speeds](coverage/shapes.html) ·
[Choked starts](coverage/sonic_shapes.html) · [Sharp turns](coverage/turn_shapes.html) ·
[Explore original runs](coverage/full.html) ·
[Pressure treatment](coverage/pressure_adjustment_v1.csv) · [Mixing limits](coverage/mixing_limits_v1.csv) ·
[Measured widths and gas properties](coverage/thx5.html) ·
[Off-design pressure measurements](coverage/mixed.html) ·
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

Start with the [straight and curved comparison](coverage/pairs.html).
Select the nozzle and the surrounding air. Each outline uses the same
scale along and across the nozzle. Choose **Whole** to include the
dilute tail or set a minimum local exhaust fraction. **See pressure
cells** appears for trains that reach decay on nine trials. Use the
slider or select a bar to inspect one cell in both plumes. The chart
tracks the largest pressure departure in any ring during each cycle.
The dashed level is 1% of ambient. The [last reference cycle](coverage/pairs.html#round-9-0/under/0.1/cells/14)
in the example is the second consecutive cycle below that limit.
Enter an [exit diameter in metres](#use-a-different-exit-diameter) to
estimate both plumes at the requested size.

**Treat the distances as model estimates.** In
[two straight low-speed tests](coverage/mixing.html#dilution), the
10% boundary was 79–85% farther downstream than the experimental
fits. The discrepancy depends on how the model takes in surrounding
gas. The [two low-speed wind tests](coverage/wind_dilution.html)
also show excess length, 20–26% for a 10% tracer signal. Neither
comparison gives a general correction for other nozzles or velocities.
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
Its `fine_pressure` column marks **nine-trial-decay** and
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
334 with repeated pressure cells, 628 with no external train and 1,004
with a bulk pressure
adjustment. Another 267 are open launch windows. The 677 unresolved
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
the entire core. Cycle ranges include all nine trials. The color and
the individual value in the CSV come from the displayed 64-ring field.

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
| Pressure cells only | Each complete cycle in the unmixed core. The color initially shows peak pressure departure on a log scale. Available on trains that pass all nine pressure trials. |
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

In thin air and vacuum, `initial_expansion.windows` contains all six
straight expansion requests, each with an exact still-air input,
terminal properties, gas inventory and a list of axial stations and
outer radii. Select just one of these overlapping windows. The
field `distance_to_density_m` is blank for an unreachable target.
`retained_length_m` gives the part supported by the calculation.
There is no mixing endpoint or modeled wind deflection in these files.
The archive README gives the axis conventions and the meaning of stops.

### How closely do the meshes match the modeled regions?

The [mesh ledger](coverage/mesh_checks_v1.json) covers 315,576 closed
surfaces across the original fields, the 610 bulk replacements and
the conditional fields. It includes full and cutaway versions and
all six density requests for each straight launch. The preferred guide
accounts for 217,308 surfaces. The other surfaces include superseded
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
file. Its 420 pairs use the same gas, reservoir pressure and throat area.
The 21 vacuum launches have no wind partner. At very low density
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

Use `--all-gases` for the same comparison with three temperatures
and three ratios of specific heats. The two supply selectors then
switch between 7,749 settings. Changing γ leaves the nozzle, molar
mass and atmosphere fixed, including the three back pressures defined
relative to the γ = 1.4 design. The selected gas and temperature are
part of the saved drawing, CSV and page address. To generate the
default page or choose a different supply, run these commands after
the nine-trial gas view is ready.

```sh
python3 -m scripts.coverage_pairs
python3 -m scripts.coverage_pairs --check
python3 -m scripts.coverage_pairs --gamma 1.2 --temperature 1500 --output build/hot-plumes.html
python3 -m scripts.coverage_pairs --all-gases --output build/all-plumes.html
```

Open `docs/coverage/sizes.html` with the other study files in the same
folder. To carry the guide, four geometry viewers and their downloads
in one file, run these commands from the repository root.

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

There are **1,384 retained trains**, 684 straight and 700 in wind.
Their 64-ring solutions contain 23,704 complete cells with 22,320
internal transfers. All nine pressure trials reach decay. The count
varies across trials for 1,146 of these settings. An individual
sequence in the 3D inspector always comes from one calculation.

The [train audit](coverage/train_balance_v1.csv) joins the pressure
trials and region inventories to the [gas comparison](coverage/gas_cells_v1.csv)
and [other designs](coverage/shapes_cells_v1.csv). Each row identifies
one candidate train from the seven-trial survey. `internal_handoffs`
omits the nozzle and final transfer. The four native error bounds
come from the full ring calculation. Values below 10⁻¹¹ are
recorded as 10⁻¹¹.

Use `guide_result` to select trains that also reach decay on the two
finer grids. `guide_cells`, `guide_internal_handoffs` and the four
`guide_decay_` columns are blank for a bulk replacement. The audit
checks the input digest, both additional stops, the reference count
and the full range against the [preferred sizes](coverage/plume_estimates_v1.csv)
at all five concentrations. `guide_trial_flux_error_bound` includes all
nine reference pressure runs.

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
trains bounds the excess over reservoir pressure at 0.345%. Among the 1,384
retained trains this drops to 0.059%. The 25∶1 parallel nozzle in still
air at 80 km, γ = 1.67 and 500 K has the largest retained value.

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
384 and 512 rings. It keeps 334 trains with 5,332 cells and replaces
the other 102 with bulk estimates.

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

The [aligned choked opening comparison](coverage/sonic_shapes.html)
covers 376 settings. Each uses three possible starting expansions
and nine pressure trials per start. Of 10,152 individual results,
940 reach decay and 9,212 hit the axial sonic limit. Only **28
settings** have a pressure range supported at every start and grid.
The 24 with conflicting grids have no supported range. In another
324 settings every trial reaches the sonic guard.

| Trials per start | All starts agree on decay | Depends on the start | Grids disagree at every start | Always reaches sonic guard |
| --- | ---: | ---: | ---: | ---: |
| Through 256 rings, seven trials | 28 | 4 | 20 | 324 |
| Through 512 rings, nine trials | 28 | 0 | 24 | 324 |

The four changes are the same [3∶1 reservoir pressure case](coverage/sonic_shapes.html#npr-sonic-3-wind)
at four wind speeds. Both finer trials reach the sonic limit even at
the two starts that worked on the original seven trials.

Use the [launch table](coverage/sonic_shapes_cases_v1.csv) to distinguish
individual results from agreement across all 27 combinations. The
[conditional audit](coverage/sonic_balance_v1.csv) checks mass, momentum,
energy, consecutive weak cycles and total core inventory wherever one
start reaches decay on all nine trials. Match the conditional field by
`case_id` and the unmodified input by `guide_case_id`. The size guide
keeps the bulk pressure model in every original choked case.

The 84 conditional trains contain 1,774 cells and 1,690 internal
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

| Option | Meaning |
| --- | --- |
| `--altitude-km 12.5` | Use uniform dry air from the atmosphere table at a geopotential altitude from 0 to 84.852 km. |
| `--ambient-pressure 20000 --ambient-temperature 245` | Set pressure in Pa and temperature in K directly. Either can be changed alone. This preserves the ambient gas in the file. |
| `--crosswind -15 20` | Set signed y and z components in m/s. Use `--crosswind 0 0` for still air. |
| `--total-pressure 1800000 --total-temperature 900` | Set reservoir total pressure in Pa and total temperature in K. Either can be changed alone. |
| `--gamma 1.2` | Set the nozzle gas heat capacity ratio. Keep the molar mass, passive labels and ambient gas. |
| `--pressure-tolerance 0.005 --persistence-cells 3` | Require every ring to stay within 0.5% of ambient pressure for three complete cycles. Each option also works alone. The step and cell budgets stay fixed. |
| `--mixing-limits 0.005 10 20` | Continue until the core is gone and exhaust is at most 0.5% by mass, temperature within 10 K of ambient and speed relative to the air at most 20 m/s. Use only with ambient coupling. |
| `--summary` | Print size and gas properties by region, the recovery distances and the pressure result. A partial run reports only the retained field. |

Choose altitude or explicit ambient conditions. The reservoir pressure
must exceed ambient. For a vacuum use `--ambient-pressure 0 --crosswind 0 0`.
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
of nine pressure trials throughout the guide.

At the [9∶1 nozzle at 15 km](coverage/sizes.html#alt-round-15km-wind?min=10),
requiring two cycles within 5%, 1% or 0.1% gives 11, 16 or 23 cycles
on the reference grid. The still-air path to that point is 8.46, 10.34
or 12.49 m. In a 50 m/s wind the distances are 7.56, 9.04 or 10.65 m.
These limits quantify the effect of the rule. They cannot establish
a physical dissipation distance.

The [fully coupled control](coverage/decay_coupled_v1.csv) re-solves
all nine pressure trials, the transfer of the core and the mixing
field for the standard 9∶1 example in 14.45 kPa air. It compares two
winds at each of the seven pressure settings and five concentration
levels. Select the [still](coverage/sizes.html#T2-A2-G2-under-still?min=50)
or [wind](coverage/sizes.html#T2-A2-G2-under-wind?min=50) example and
open **How far do the pressure cells continue?** Use **Compare this
property** to see the effect on the selected gas region. Save the
CSV to compare all five
concentrations at once. These particular rows require two cycles
below the stated limit. The count and pressure path span nine trials.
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
16 cycles on both fine grids. The [overexpanded 4∶1 exit](coverage/sizes.html#T1-A1-G1-over-wind?min=50)
reaches 16 cycles on 384 rings and stops at the sonic limit before
one complete cycle on 512 rings. In wind, switching to bulk adjustment
shortens the 50% region from 1.10 to 0.84 m. The 10% region ends at
2.42 m in both estimates.

```bash
exhaust-plume-visualize --full --config fixtures/products/visual_full_v1.json \
  --align-exhaust --mixing-resolution 128 1281 --fine-pressure-checks \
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
