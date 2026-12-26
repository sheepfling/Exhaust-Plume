# Penetration of an underexpanded jet in crossflow

[Inspect the six settings](../../../coverage/crosswind.html#sonic) ·
[Observations](observations.csv) · [Protocol](protocol.json) ·
[Predictions](comparison.json) · [Plume model](../../../full_plumes.md)

The projected-width assumption reduced trajectory error at every
pressure setting and resolution. **The remaining error is large.** The
predicted axis overshoots by 9.51 orifice diameters on average. Of 45
measured peak locations, 15 lie outside even the updated outer rim.

## What was measured

Schindler, Castner and Zaman describe an unheated jet issuing from a
0.02 inch circular opening in a plate across a Mach 0.275 stream in
[NASA/TM-20210024918](https://ntrs.nasa.gov/citations/20210024918).
Use D = 0.508 mm. X points downwind, Z follows the injection axis and
both start at the orifice center. We used every experimental point in
[Figure 6, PDF page 11](https://ntrs.nasa.gov/api/citations/20210024918/downloads/TM-20210024918.pdf#page=11).
The path of peak Pitot readings serves as an observed trajectory.

The extraction uses PDF axes and color-coded marker centers. Deduplicate
the fill and stroke of each symbol. Check all 45 coordinates against the
second presentation in Figure 7, with differences bounded by 0.01 D in
X and 0.0011 D in Z. Each observation counts once. Rounding to 0.001 D
describes digitization precision only. The repository contains derived
coordinates, source attribution and a document digest. Refer to the
original for plots, apparatus and experimental limitations.

## Transfer rule and inputs

The earlier coefficient 0.30 and the projected-width hypothesis 1.00
had both been evaluated on the [subsonic jets](../nasa_tp_1506_crosswind_v1/README.md).
We recorded this second data set, the comparison and the decision rule
in `c1940826` before evaluating the solver on this apparatus. The
observations were visible when specifying the test. No trajectory offset,
change to the upstream pressure, or fitted coefficient was used.

Both streams use ideal dry air at an assumed total temperature of 300 K.
Use 101325 Pa as the reference static pressure. Set wind static
temperature and velocity from Mach 0.275. The tabulated Mach is a
**fully expanded equivalent**. For γ = 1.4 the reservoir pressure divided
by ambient pressure is `(1 + 0.2 M²)^3.5`. The actual modeled exit is sonic
for all six conditions. Use the pressure thrust of a choked circular
opening. A separate integral expansion represents the near field without
an external cell count or decay location.

Interpolate the axis at each measured X/D. A second comparison searches
the native disks at that X/D in the plane of symmetry. Use the height
of the maximum speed, with the midpoint of exact ties. This is a proxy
for the location of a Pitot peak. We have no observed peak speeds from
these symbols.

## Results

| Fully expanded Mach | Locations | Axis RMS, earlier (D) | Axis RMS, projected (D) | Inside projected rim |
| ---: | ---: | ---: | ---: | ---: |
| 1.38 | 6 | 13.19 | 2.69 | 6 |
| 1.80 | 8 | 16.55 | 4.21 | 8 |
| 2.25 | 7 | 21.10 | 7.38 | 5 |
| 2.88 | 8 | 30.98 | 12.79 | 3 |
| 3.12 | 9 | 31.93 | 13.85 | 4 |
| 3.29 | 7 | 32.49 | 14.72 | 4 |
| **All** | **45** | **26.07** | **10.66** | **30** |

At 1601 tail stations, the earlier rim contained 2 of 45 observations.
The speed-peak proxy reduced RMS error from 23.85 to 8.23 D. Both
overall trajectory errors decreased across the two experiments. The
improvement persisted at 161, 1601 and 3201 stations for each of the
six transfer settings. This passes the relative selection rule. The
atlas now uses 1.00 and carries the older value as a sensitivity run.

The plate, finite wind stream, wall boundary layer, discharge losses,
vortex pair, asymmetric shocks and probe response are unresolved.
The mismatch grows with pressure ratio. Neither the width, temperature,
exhaust fraction nor the distant plume endpoint is established by this
measurement.

## Reproduction

With the project installed, verify the committed observations and both
offline reports with these commands.

```sh
python3 -m scripts.validate_sonic_crosswind --check
python3 -m scripts.validate_crosswind --check
```

The first command optionally accepts `--pdf path/to/TM-20210024918.pdf`
with `pypdf` installed. This checks the document digest and extracts both
plots again. Omit `--check` on both commands to regenerate the reports
and the joint viewer, in the order shown.
