# Upstream travel of a photographed round jet

NASA reported visible penetration in opposing air. The earlier
[laser Doppler comparison](../bernero_counterflow_v1/README.md)
locates mean axial stagnation. The two observations have different
endpoints and are never pooled.

## What was observed

R. J. Margason, [NASA TN D-4919, November 1968](https://ntrs.nasa.gov/citations/19690002303),
figure 17 on printed page 33, reports the maximum upstream extent
of a water-seeded air jet directed into the oncoming flow. The nozzle
was circular, convergent, 25.4 mm in diameter. Temperatures were
near ambient and were not measured. The exit profile was nonuniform.
The difference between maximum and minimum total pressure was about
6% of the nominal value.

Only the seven measured circles enter [wake.csv](wake.csv). The
smooth line is excluded. The curves drawn over the photographs
at 120° and 150° in figures 14 and 15 come from the report's
empirical equation. Counting them as separate measurements would
give a false independent check on curved flow.

## What was compared

The horizontal coordinate is the square root of the free-stream
dynamic pressure divided by the exit dynamic pressure. For a
uniform, equal-density comparison the reciprocal is the ratio of
jet speed to air speed. Use that ratio in the same pressure-matched
cold model as the laser Doppler check, without fitting a coefficient.
Lengths are in nozzle diameters. The forward cut occurs when the
section mean speed equals the opposing speed. The momentum scale
extrapolates to zero net forward impulse.

| Jet / air speed | Visible extent | Forward cut | Momentum scale |
|---:|---:|---:|---:|
| 11.96 | 32.63 | 23.73 | 36.05 |
| 6.41 | 23.59 | 13.47 | 20.64 |
| 5.07 | 16.27 | 10.83 | 16.85 |
| 2.82 | 12.07 | 5.97 | 10.21 |
| 2.09 | 9.06 | 4.12 | 7.89 |
| 1.65 | 4.81 | 2.82 | 6.38 |
| 1.24 | 1.04 | 1.37 | 4.93 |

The [comparison](comparison.csv) gives four longer and three shorter
momentum estimates, with a median absolute difference of 13.0%.
At a speed ratio of 1.24 the momentum estimate is nearly 4.74
times the visible extent. Even the earlier cut goes beyond this
measurement. Neither estimate bounds the real plume. These cold
observations do not establish the extent of a hot tracer, pressure
decay, recirculation or a separation distance.

## Reading sensitivity

The [digitizer](../../../../scripts/digitize_margason_counterflow.py)
takes the native one-bit image from page 38 of the PDF. It fits
each frame edge away from the corners to follow the small tilt in
the scan. It refines a seed at each ring using radial residuals
within progressively narrower annuli. Every one of 48 angular bins
must contain ink near the ring. The horizontal axis runs from 0 to
1. The vertical axis runs from 0 to 35 diameters. Extra digits
in the data files allow replay of the measurement.

The report estimates errors in effective ratio of about 1% near
0.1 and 3% near 0.8. In a sensitivity test, vary all ratios by
3% plus six native pixels across the plot. Vary the observed extent
by six pixels vertically. Six pixels allows three pixels per edge
or symbol center. These choices bound the reading exercise alone. They carry no
experimental confidence level. Three extrapolations stay long,
three stay short and one overlaps the measured interval. The shortest
wake remains shorter than even the lower estimate of the forward
cut. Effects of tracer visibility and a nonuniform exit are unquantified.

## Oblique jets

The [eight photographs](oblique_spray.csv) provide an independent
check on travel into simultaneous opposing and transverse air.
They show the bright water spray as a two-dimensional projection.
The bright boundary has no measured correspondence to a temperature,
velocity or exhaust mass fraction. It also depends on the camera and
the loading of droplets. Use it to identify discrepancies and avoid
using it to calibrate a concentration threshold.

Read the [report](https://ntrs.nasa.gov/citations/19690002303) on PDF
pages 35 and 36. The axis labeled x/D is positive into the wind.
The angle is between the exhaust and the relative air velocity.
For example, 150° means the wind has an opposing component of
0.866 times its speed and a transverse component of half its speed.

| Panel | Angle | Jet / air speed | Bright edge range | Furthest center | 10% edge | Whole edge | Forward limit |
|---|---:|---:|---:|---:|---:|---:|---|
| 14a | 120° | 4.63 | 2.35–2.55 | 1.41 | 3.27 | 4.17 | Speed |
| 14b | 120° | 3.24 | 1.80–1.90 | 0.78 | 2.30 | 2.95 | Speed |
| 14c | 120° | 2.67 | 1.45–1.75 | 0.56 | 1.87 | 2.48 | Bend |
| 14d | 120° | 1.96 | 1.10–1.25 | 0.31 | 1.34 | 1.73 | Bend |
| 15a | 150° | 5.38 | 7.05–7.20 | 5.93 | 7.65 | 8.73 | Speed |
| 15b | 150° | 3.66 | 4.90–5.20 | 3.31 | 4.57 | 5.21 | Speed |
| 15c | 150° | 2.69 | 5.80–6.05 | 1.91 | 2.88 | 3.29 | Speed |
| 15d | 150° | 2.00 | 1.90–2.05 | 1.05 | 1.79 | 2.07 | Speed |

All four distance columns are in exit diameters, from the nozzle
center against the air. The nominal calculation uses 128 mixing rings
and 1,281 tail stations. The complete [numerical table](oblique_comparison.csv)
also includes 64 rings with 641 stations and 256 rings with 2,561
stations. The greatest change in the projected whole edge is 0.0018 D
or less. Section mass, species-independent exhaust tracer, energy and
vector momentum residuals stay below 1e-7. None of the unchoked jets
has a modeled external pressure train.

The center of the jet turns downwind before the cut only in 14a and
14b. Use the entire forward sweep for the greatest upstream extent.
In the two sharper bends the calculation stops before assigning
overlapping disks. In 15c even the outermost modeled gas falls short
of the bright spray by over 2.5 D. Grid resolution alone cannot
explain this difference. All four 150° cases still point partly
upstream at the last section. The forward cut omits the rest of
the turning flow.

### Reading the photographs

Use the original background grid, with fine spacing of one exit
diameter near the nozzle and coarse spacing of two diameters farther
away. The [panel coordinates](../../../../scripts/digitize_margason_counterflow.py)
record a manually read nozzle center and scale for each frame.
Sample mean RGB intensity on a 0.05 D grid between 0.6 and 10.5 D
below the exit. Use a median window of 0.45, 0.55 or 0.65 D to
suppress narrow lines. Take the largest connected bright area at
40%, 50% and 60% of the interval between the eighth and ninety-ninth
intensity percentiles. This uses the photographed signal. It does
not trace the dark empirical line.

Retain all 72 attempts in the table. A region reaching the upstream
crop is censored. A component smaller than one square diameter or
failing to cross the zero line is marked as a fragment. One reading
in 14d fragmented and one in 15b reached the crop. The remaining
70 include the central setting in every frame. The ranges reflect
only these image processing choices. Image alignment, parallax,
exposure and tracer physics remain additional sources of uncertainty.

### Gas model

For the [calculation](../../../../scripts/validate_oblique_counterflow.py),
use the dynamic pressure divided by atmospheric pressure printed
below each image. Assume uniform, pressure-matched air at the same
temperature as ambient. Choose 101,325 Pa and 300 K as reference
conditions. These are normalization choices. The report does not
give measured jet temperatures. Choose stagnation conditions for a
25.4 mm convergent nozzle so that the ideal exit reproduces the
given dynamic pressure ratio. Verify the ratio and inlet momentum
on every run.

At each retained disk, project the center and add the support of
the disk in the upstream direction. Interpolate the disk normals
inside each half chord. A normal crossing perpendicular to the
wind can put the largest support between stations. Include each
side of discontinuous concentration radii and discard empty
intervals. The measured spray does not affect this computation.

## Through the turn

Apply the same source conditions and image readings to the
[free-plume calculation](../../../../scripts/validate_turnback.py).
Keep only sweeps with separate disks and positive local downstream
velocity in every occupied ring through the final mixing criterion.
The [results](turnback_comparison.csv) give the following comparisons
on the middle grid. Distances are in exit diameters. The first two distances
are upstream projections from the nozzle center.

| Panel | Spray range | Outer gas through the turn | Greatest center coordinate along the nozzle axis |
| --- | ---: | ---: | ---: |
| 14a | 2.35–2.55 | 4.17 | 6.27 |
| 14b | 1.80–1.90 | 2.95 | 3.73 |

The outer gas reaches beyond the spray in both cases. Use a
different column for the axial extent because the air arrives at
120° to the jet. For 14c, 14d and 15a–d the section test rejects
the complete turn. All three mixing grids make the same decisions.
The eight forward solutions above remain available on their own
domains. These comparisons cannot identify a concentration threshold
for visible spray or establish where the gas finishes mixing.

## Reproduce

Download the [original report](https://ntrs.nasa.gov/api/citations/19690002303/downloads/19690002303.pdf).
Its SHA-256 is `b09a90b0fd6a679fe7cc3320ec792e0a35029b60c718cbccd55dd3d430b80343`.
The image check requires Poppler's `pdfimages`. The numerical checks
use the archived data and run offline. Omit `--check` to regenerate.

```sh
PYTHONPATH=src python3 -m scripts.digitize_margason_counterflow nasa-4919.pdf --check
PYTHONPATH=src python3 -m scripts.validate_counterflow --check
PYTHONPATH=src python3 -m scripts.validate_oblique_counterflow --check
PYTHONPATH=src python3 -m scripts.validate_turnback --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_counterflow_study.py tests/src/validation/test_oblique_turn_study.py
```
