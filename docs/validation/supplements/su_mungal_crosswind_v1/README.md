# Concentration and width in a transverse jet

[Interactive comparison](../../../coverage/wind_dilution.html) ·
[Procedure and inputs](protocol.json) · [Model results](comparison.json) ·
[Plume guide](../../../full_plumes.md)

At the 10% tracer level, the calculation carries the signal **20–26%
too far** in these two low-speed tests. The projecting pipe is the
closer approximation to uniform wind. The measurements show a difference
between the two positions that a single uniform flow cannot capture.

## Experiment and quantities

Su and Mungal report a 4.53 mm inside diameter, a 16.9 m/s jet and
2.95 m/s air passing across it. One pipe ends at the tunnel wall and one
projects 100 mm from it. See [their Stanford CTR report, pp. 21–25](https://web.stanford.edu/group/ctr/ResBriefs99/su.pdf#page=3).
Only the nonreacting jet is used here. The 6.35 mm outside diameter
describes the pipe. All lengths below use the inside diameter D.

The [trajectory readings](trajectory.csv) follow the maximum mean
tracer in the central measurement plane. The
[concentration readings](concentration.csv) use distance along the
fitted centerline. Each [width](width.csv) extends between the two
locations at 20% of that section’s peak signal. A different cutoff
applies at every location. This width can be much smaller than the
diameter of the complete modeled gas envelope.

Use the tick coordinates and vector strokes in figures 4–5 on
[printed page 24](https://web.stanford.edu/group/ctr/ResBriefs99/su.pdf#page=6).
Convert both axes of figure 4 linearly. The two plotted symbols give
100 flush and 97 projecting positions, retaining repeated drifts. Read
figure 5a on its log axes, with 63 and 60 markers. Retain observations
above the nominal initial signal. For figure 5b interpolate the published
lines in log coordinates at 12 common locations per configuration. The two
partial widths sum to within 6.5% of the separately drawn total at those
locations. Use the full curve directly for scoring. Coordinates are given
in multiples of the printed speed ratio 5.7 times D. Extra digits in the
CSVs preserve the extraction and do not measure experimental precision.

The [protocol](protocol.json) and observations were saved in
`f970aa58` before running the comparisons. The plots were visible
when choosing the measures. Each row of the table uses the last
descending pair of points around that signal level. Interpolate on the
printed log scales. For example the two readings around 10% on the
projecting jet are at 19.23 and 19.94 D. This bracket reflects sample
spacing alone.

| Fraction of initial signal | Flush pipe | Projecting pipe | Model | Error for projecting pipe |
| --- | ---: | ---: | ---: | ---: |
| 50% | 5.11 D | 4.43 D | 6.53 D | +47.3% |
| 20% | 12.89 D | 11.22 D | 13.16 D | +17.3% |
| 10% | 20.78 D | 19.87 D | 24.97 D | +25.7% |

## How to read the errors

The calculation assumes dry air at 298.15 K and 101,325 Pa and the
same static temperature and pressure at the outlet. An equivalent
unchoked round opening imposes the measured bulk speed. The nozzle
gas includes the reported approximate 10% acetone by volume. Convert
mole fractions to a molar mass and molar heat capacity using
[the NIST acetone data at 298.15 K](https://webbook.nist.gov/cgi/cbook.cgi?ID=C67641&Mask=1)
and the project air model. Use constant heat capacities. The
air-only check removes the density change from this assumption.

The model signal is the local mass fraction of gas originating at the
nozzle multiplied by local density and divided by exit density. This
counts tracer molecules per volume relative to the initial amount, with
passive transport and a linear optical response. The reported 10% mass
region ends at **27.40 D** in this model. It describes a different
quantity from the observed signal. The calculation also assumes
axisymmetric sections, equal response across the light sheet and no
wall effects. Actual concentrations can peak outside the observation
plane. No comparison here establishes the final 1% length.

For each flow use every occupied native section, checking the peak
against the sampled center. Measure the diameter of the outermost
qualifying ring and interpolate across stations at the measured paths.
Compare penetration along the nozzle axis at each measured distance
downwind. Root mean square errors on the projecting pipe are 1.08 D
in penetration, 0.50 D in width and 12.99 percentage points in tracer
signal. Error in the peak is largest near the pipe, where the model
retains undiluted gas too long.

The 10% signal length stays at 24.97 D to two decimals on the four
mixing grids. The width error ranges from 0.50 to 0.52 D. Increasing
the crossflow coefficient from 1 to 1.5 improves tracer RMS error to
3.60 percentage points while worsening width error to 1.69 D and
penetration error to 1.57 D. The 10% length then falls to 16.76 D.
Keep the original coefficient pending a better description of the
near field, asymmetry and the effect of the wall. The sensitivities
and the two normalizations of the same measurements add no new
operating points to the guide.

## Reproduce

Use the project environment at the repository root. The first command
uses the checked-in numerical readings. The second also requires
`pypdf` and the original report whose digest appears in the protocol.

```bash
python3 -m scripts.validate_wind_dilution --check
python3 -m scripts.validate_wind_dilution --check --pdf /path/to/su.pdf
```

Use `python3 -m scripts.digitize_su_crosswind --check --pdf /path/to/su.pdf`
to check only the measurements. To run an operating point independently,
select the calculation in the interactive comparison and save its input
JSON. The two nozzle positions use the same model input.
