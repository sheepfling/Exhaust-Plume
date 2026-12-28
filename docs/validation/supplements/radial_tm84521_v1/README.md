# Does the pressure history hold away from the axis?

[Open the probe comparison](../../../coverage/radial.html) · [Method](protocol.json) ·
[Scanned pressures](observations.json) · [Every trial](trials.csv) ·
[Scores](scores.csv) · [Local gas and measurements](profiles.csv) ·
[Pressure by region](pressure_by_region.csv) ·
[Full comparison](comparison.json) · [Roadmap](../../../product_suite_master_plan_v1.md)

Use this study to check **where a pressure oscillation is visible**
and how its amplitude changes across a real jet. In the interactive
view the dashed horizontal line on the lower plot is the probe radius.
Select a point in either plot to read the modeled pressure, temperature,
Mach number, velocity and gas fraction in its region. **Offset minus axis**
compares pressure changes between two radii at the same axial location.
Only static pressure was measured here.

## What the survey can establish

The source is [Norum and Seiner, NASA TM-84521](https://ntrs.nasa.gov/citations/19820025274),
Appendix A. The [centerline study](../mixed_tm84521_v1/README.md) and the
figures in this report were already available when the procedure was
selected. These are comparisons to known data. They are restricted to
unheated jets in still air, with contoured nozzles at three design
Mach numbers. They cannot qualify the turned geometry, hot gas, far
dilution or an endpoint at 1% of ambient.

Take all 29 nonzero offsets at 25 combinations of design Mach and β.
Here β = √(Mⱼ² − 1), with Mⱼ the isentropic fully expanded Mach number.
The computational diameter of 1 m sets the unit of length only. All
radii and distances in the comparison use the nozzle exit diameter D.

The abscissa in the report refers to the tip. Its pressure ports are
within about 0.1 D of that tip. The authors describe an estimated
recovery error below 1% at zero incidence for free stream Mach numbers
of about 1.45 to 2.5. This estimate does not cover every sample through
a shock. Retain the published coordinates without shifting either
trace. The other source of uncertainty is reading finite-width ink.
The 180 dpi scan gives 3,592 columns on a 0.1 D grid beginning at 0.5 D.
The separate thin-line comparison excludes columns where the ink spans
more than eight vertical pixels. A point can be sensitive to the choice
of column or to the closest plotted edge of a shock.

## Compare the same pressure at the same point

Use all ten pressure trials of the [parent study](../mixed_tm84521_v1/protocol.json).
Retain a prediction only if **all ten** pass the original balance,
stationarity, outlet, stagnation pressure and decay checks. Include each
refusal in the trial table. Compare overlapping controls with their
original pressure records. Fix the annular solution for each trial and
couple the four pre-existing core contraction choices. The headline
profile uses 32 rings and exponent 1. Changing the exponent changes
the distance and local core radius at a given stage of the same train.

At each x/D and y/D, read the state that owns that point in the core
or the mixing layer. Assign ambient pressure outside the plume. Count
such assignments and reject gaps in the interior. Use the actual
centerline state for the second pressure in each radial difference.
Only use overlapping columns for the measured contrast. There are
centerline data for 15 of the 25 launch conditions. Give each survey
the same weight in the mean square, irrespective of its length.
The two half-interval spreads are population standard deviations
relative to each half's own mean. They include changes in mean pressure
within a half as well as pressure oscillations.

Report the last **sample** strictly outside the 5% or 10% pressure
band. If this is the final sample, the survey ends while a departure
is still observable. A missing value means no departure in the measured
interval. A later departure can occur beyond any survey. The separate
modeled end requires two complete cycles within 1% at **every ring**.
It cannot be inferred from a single axial survey.

### Where does the measured signal persist?

The [regional breakdown](pressure_by_region.csv) is an additional
diagnostic motivated by the Mach 2, β = 1.34 survey. The scoring rules
and the predictions are unchanged. Count columns in each modeled
region at each limit, using the published profile precision.
An observed departure missing in the model counts as a miss. The
reverse counts as an extra. If both depart, count opposite signs
separately. The mixed gas is at ambient pressure by construction.
A miss outside the modeled core can reflect a misplaced boundary or
a limitation of that pressure assumption. It does not distinguish
the two. Within each region this diagnostic weights each column
equally. A long traverse contributes more columns.

## Reproduce

Use the linked NASA PDF and the project environment with the same
PDF rasterizer as the centerline comparison. From the repository root
run the following checks. Omit `--check` to recreate the files.

```sh
python3 -m scripts.digitize_nasa_tm_84521_offsets --pdf /path/to/19820025274.pdf --check
python3 -m scripts.validate_radial_pressure --check
python3 -m pytest -q tests/src/validation/test_radial_pressure.py
```
