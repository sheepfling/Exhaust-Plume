# Measured widths and gas properties in thirteen supersonic jets

[Interactive profiles](../../../coverage/thx5.html) · [Protocol](protocol.json) ·
[Source inventory](observations.json) · [Raman](raman.csv) · [PIV](velocity.csv) ·
[Computed results](comparison.json)

**Use these comparisons for the near field.** They test the shape of
the high-speed and heated parts of a straight jet. The concentration
thresholds in the [size guide](../../../full_plumes.md) describe a
different quantity. No survey here measures the 10% exhaust boundary or
the end of a complete plume.

## Source and selection

Mark P. Wernet, Nicholas J. Georgiadis and Randy J. Locke report
velocity, temperature and density for three 50.8 mm nozzles.
See [NASA/TM-20205007269 and its data](https://ntrs.nasa.gov/citations/20205007269)
and the [later Raman analysis](https://ntrs.nasa.gov/citations/20210010691).
The papers describe the same facility. The NASA catalog states Public
Use Permitted. This supplement contains a numerical subset of the
[THX5 archive](https://ntrs.nasa.gov/api/citations/20205007269/downloads/THX5_Public_Data_metric_DVDv2.zip).
The extraction inventory gives the names, sizes and SHA-256 digests of
the members used. Their directory spelling is preserved.

Use all 13 nominal settings in [Table 2, printed page 23](https://ntrs.nasa.gov/api/citations/20205007269/downloads/TM-20205007269.pdf#page=27).
The [protocol](protocol.json) and readings were recorded in
`0f633a63` before computing these scores. The paper, input tables,
some readings and [prior 2001 profile comparison](../full_plume_mixing_v1/README.md)
were visible. The data include a repeat of the earlier nozzle and
setting. Treat the other cases as additional comparisons in the same
rig. No model parameter is fitted here.

- The SMC015, SMC017 and SMC020 designs have Mach numbers 1.36,
  1.63 and 2.00, respectively. Use the design value to calculate
  the exit to throat area ratio for a parallel jet. The Mach number
  for ideal expansion to ambient sets the reservoir pressure ratio.
  At 1404 these numbers are 1.36 and 1.63. At 1664 they are 1.63
  and 1.36. The other eleven settings are nominally matched.
- Use the planned plenum temperature and pressure. Assume dry air
  with constant γ = 1.4. For each setting take the median ambient
  temperature of its radial Raman rows. This avoids depending on a
  single probe position or an ambiguous centerline reference.
  For example, the 1661 centerline temperature file lists 318.6 K
  in the ambient column while the radial references span 279–283 K.
  The 2004 case has no Raman file. Use 293 K from the planned static
  temperature minus the temperature difference. Actual gas composition,
  specific heats, moisture and ambient conditions varied between runs.
- The 1,364 paired observations contain 1,000 points on radial
  traverses, 280 along the axis and 84 at a radius of 0.5 D.
  Use all mean temperatures and densities. The 1405 source note
  indicates a traverse on the axis when the positioning stage failed.
  Keep the two 4 November centerline records and the separate
  5 November lip line at their reported coordinates. The two dates
  for the 1664 axial traverses remain distinct. The 1405 directory
  labeled `Temeprature` contains the corresponding temperature files.
- Use the streamwise particle image velocimetry (PIV) mean axial
  speeds. There is no streamwise survey for 1404. The source note
  identifies poor core seeding. The archive instead has a cross-stream
  file, which is outside this comparison. Retain the nearest measured
  plane to 1, 2, 4, 6, 8, 10, 12, 16 and 20 D within the recorded
  domain. For 2004 the field ends at 15.74 D. Preserve the two rows
  straddling the axis at every axial position, including the positions
  on these planes. This selection has 48,134 unique grid locations.
  The extra axis rows do not extend the radial surveys. Ignore rows with
  zero reported samples and limit the axis comparison to 24 D.
- Divide physical distances by the nozzle diameter D. For example,
  the high-resolution traverse step is 6.35 mm, or 0.125 D.
  [Figure 32 in the report](https://ntrs.nasa.gov/api/citations/20205007269/downloads/TM-20205007269.pdf#page=45)
  uses an effective diameter of about 47 mm for 1664. This comparison
  uses the physical diameter in the data file throughout.

## What the measured width means

Evaluate the plume at each actual measurement position, with ambient
air outside its edge. Interpolate the two velocities straddling the axis
to get the centerline value for each trace. Take half this speed and
find the last outward crossing on each side by linear interpolation.
Their separation gives the **full velocity width**. Use each field’s
own centerline value, so a velocity scale error and a width error can
be distinguished.

For positive planned heating take the temperature rise on the axis
above ambient and find the radius at half that rise. Use the ambient
reference for the measured traverse and the modeled ambient for the
computed samples. Only the positive radius is surveyed. The **hot
half-radius** is one-sided. Both width calculations require a bracket
at the actual sample spacing. An absent outer crossing or missing
reading leaves a blank. Neither measure tracks the edge of all gas.

## Results

The table gives root mean square errors. Compute the mean squared error
within each setting, take the mean over available settings, then take the
square root. This weights settings equally even with different sample
counts. The matched column covers the ten other matched settings,
including the velocity-only cold run. The off-design velocity column
uses only 1664. The pressure comparison is also specific to 1664.

| Quantity | Matched | Earlier 2001 | Off design |
| --- | ---: | ---: | ---: |
| Full velocity width, D | 0.348 | 0.438 | 0.240 |
| Hot half-radius, D | 0.082 | — | 0.297 |
| Centerline speed, m/s | 86.80 | 91.70 | 56.96 |
| Centerline temperature, K | 15.48 | 10.66 | 45.01 |
| Centerline density, kg/m³ | 0.0304 | 0.0527 | 0.1332 |
| Speed across the jet, m/s | 29.30 | 30.38 | 27.64 |
| Radial temperature, K | 19.99 | 11.83 | 38.66 |
| Radial density, kg/m³ | 0.0763 | 0.0477 | 0.1290 |

The ten additional matched settings have 87 of 88 usable velocity
widths and 63 of 63 heated radii. The model gives a velocity width
0.219 D too large on average and a hot radius 0.030 D too small.
The average speed error on the axis is −48.07 m/s. Across the sampled
radii it is −0.99 m/s. A single radial mean can conceal a large error
in the central high-speed gas.

For example, at [Mach 2 and 940 K supply](../../../coverage/thx5.html#2003/velocity_width_D)
the velocity width near 20 D is 3.12 D in the model and 2.11 D
from PIV. The hot radius there is 1.71 D in the model and 1.60 D
from Raman. On [the overexpanded nozzle](../../../coverage/thx5.html#1664/hot_radius_D)
the 20 D hot radius is 1.57 D in the model and 2.43 D in the survey.
An error of 1 D in either width or radius corresponds to 50.8 mm.

Repeat the calculation with 32, 64 and 128 aligned mixing rings
and 161, 641 and 1,281 tail stations. The largest change in an individual
setting’s RMS width error from the last two grids is 0.025 D.
For hot radius it is 0.010 D. Centerline speed RMS changes by less than
0.05 m/s. These numerical changes are smaller than the measurement
discrepancies. The section and pressure flux errors were below the
10⁻¹¹ reporting floor on these runs.

## Pressure waves

[For 1664](../../../coverage/thx5.html#1664/pressure_ratio) the
20 November centerline survey has 65 sample pairs. Estimate pressure
relative to ambient from the ratio of mean density times mean
temperature to the product of their reported ambient values.
This assumes a common gas constant. The unknown covariance contribution
to the numerator is bounded in magnitude by the product of the reported
standard deviations for paired samples. That term divided by the same
denominator reaches 0.0085 at most. The bound excludes systematic errors,
the gas constant approximation and uncertainty in the ambient references.

At 0.25 and 0.375 D this pressure estimate rises from 0.661 to 1.667
times ambient. The bulk calculation gives 0.789 and 0.879. Its RMS
error over the 65 readings is 0.205 times ambient. All nine unmixed
marches reach the axial sonic guard between 0.351 and 0.357 D.
The guard cannot locate the normal shock. The measured compression
and later oscillations show why a smooth bulk estimate cannot supply
a cell count. The instantaneous structures in Figures 33–35 of the
NASA report are identified by a velocity threshold and an area filter.
Their count can vary between snapshots. The modeled stopping criterion
tests pressure in every ring over two complete cycles.

[For 1404](../../../coverage/thx5.html#1404/axis_K) the first eight
pressure trials give 18–19 complete cycles. The 512-ring trial reaches
the axial sonic guard at 1.076 D in the unmixed reference, before
the first cycle completes. Keep the separate bulk estimate and omit
pressure decay. The sparse temperature and density traverse cannot
select a grid or verify a steady count.

### Where does the supersonic calculation break down?

After scoring, rerun only the first compression at 384, 448, 512, 640,
768 and 1,024 rings. Repeat up to 768 rings with half the step factor.
Use a spatial cap of 1.2 D at 1404 and 0.45 D at 1664. The 22 checks
are diagnostic extensions. They do not enter the scores. The last
retained section is still axially supersonic. An inadmissible attempted
update can stop the march.

At 1404, both 384- and 448-ring runs reach the distance cap at each
step size. All seven finer runs stop between 1.0756 and 1.0764 D.
The lowest axial Mach number is in the ring on the axis. Halving the
step does not restore the first cycle. At 1664 all eleven runs stop
between 0.351 and 0.352 D, with the lowest axial Mach number in a
ring about 19% of the way from the axis to the rim. There the total
Mach number is about 1.033. A test of total speed alone would miss
the limit on the axial equations.

Open **What stopped the first cell?** in either off-design setting
for the last stations and the locations of those rings. The largest
local total pressure gain in the initial intervals is about 0.011%
of the inlet total pressure, despite closure of the fluxes.

## Can a two-dimensional start cross the first compression?

A [separate comparison](../mixed_start_v1/README.md) repeats the two
off-design settings. It uses these same bulk fields and readings.
The [experimental calculation](../../../coverage/mixed.html) reduces
pressure error on 1664 and increases speed error. The original
13-point results here stay fixed.

## Reproduce

```bash
python3 -m scripts.extract_thx5_survey --check
python3 -m scripts.validate_thx5_survey --check
python3 -m pytest -q tests/src/validation/test_thx5_survey.py
```

The first command verifies the local CSV digests. Add
`--archive /path/to/THX5_Public_Data_metric_DVDv2.zip` to repeat
the source reduction and compare the files byte for byte.
The second command reruns all 39 fields and checks the JSON and
[offline viewer](../../../coverage/thx5.html). Omit `--check`
to regenerate the corresponding files. The input download in the
viewer preserves the full precision of the nominal source. The [model
comparison](../../../../scripts/validate_thx5_survey.py) and
[extraction](../../../../scripts/extract_thx5_survey.py) use only
local data.
