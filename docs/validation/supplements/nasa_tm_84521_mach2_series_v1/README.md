# Mach 2 pressure comparison for the full plume

[Explore pressure profiles](../../../coverage/pressure.html) ·
[Protocol](protocol.json) · [Plot readings](observations.json) ·
[Results](comparison.json)

## What the comparison shows

The [NASA TM-84521 report by Norum and Seiner](https://ntrs.nasa.gov/citations/19820025274)
describes measurements of static pressure in air jets. These seven traces
are from the Mach 2 contoured nozzle without a tab, on the centerline
(y/D = 0). Only three modeled jets reach pressure decay on all three
grids. The numerical failures remain visible. Bulk pressure adjustments
cannot supply the missing measurements or a model score.

| β | Role | PDF page | Measured interval used, x/D | Status | Scored / available | RMS of p/pₐ error |
| ---: | --- | ---: | --- | --- | ---: | ---: |
| 1.10 | Transfer | 27 | 0.5–20 | Axial sonic limit | 0 / 196 | — |
| 1.34 | Challenge | 28 | 0.5–5 | Axial sonic limit | 0 / 46 | — |
| 1.50 | Transfer | 29 | 0.5–5 | Axial sonic limit | 0 / 46 | — |
| 1.60 | Transfer | 30 | 0.5–5 | Only 32 rings finish | 0 / 46 | — |
| 1.72 | Transfer | 30 | 0.5–20 | Three grids finish | 164 / 196 | 0.0589 |
| 1.85 | Challenge | 31 | 0.5–5 | Three grids finish | 10 / 46 | 0.0956 |
| 2.00 | Development | 32 | 0.5–20 | Three grids finish | 23 / 196 | 0.4934 |

At β = 1.72 the calculation misses all three measured prominent
peaks. At 1.85 the first peak is 0.253 D late and 0.108 low in p/pₐ.
At 2.00 the first prominent peak is at 2.914 D versus 2.883 D measured.
Its p/pₐ is 1.634 versus 1.978. All seven comparable spacings are too
short, by 0.27 to 1.01 D. One additional model peak appears in the
common interval. The primary RMS can omit much of a steep trace.
It is inappropriate to rank overall predictive quality by these three
numbers alone. No acceptance tolerance, fitted attenuation coefficient or
production claim follows from this screen.

## Source and operator

The source PDF has SHA-256
`f326d127617fada7f86680c0b58e4a1adc921b3135e8ccf6784413b8adf7f5c4`.
The [source audit](../../source_rights_audit_v1.md) records provenance.
The [acquisition matrix](../../provider_validation_acquisition_matrix_v1.md)
records report-level probe, positioning and setpoint limits. These
plot-digitized traces lack the original probe indices and pointwise
uncertainty. Pixel reading allowances exclude measurement uncertainty,
line thickness, probe averaging and any bias from digitizing an abrupt
jump. A plotted peak is a pressure feature, not a shock-front location.

The [corrected development curve](../nasa_tm_84521_mach2_beta2_centerline_v1/README.md)
was inspected first. Commit `1bb8d056` records the protocol before the
other cases were scored. β is the square root of the fully expanded
Mach number squared minus one. For γ = 1.4 the stagnation pressure ratio
is [1 + 0.2 (1 + β²)] raised to 3.5. Use a dry, unheated parallel exit of
area ratio 1.6875 at Mach 2. The 1 m diameter and 101,325 Pa ambient are
reference scales for a dimensionless comparison. The same 289.85 K total
and ambient temperature, coefficients, 32/64/96 grids and 64-ring reporting
grid apply to all seven settings. A uniform launch omits the actual
boundary layer and wall contour. No axial registration or amplitude fit
is applied.

For each new scan, render at 180 dpi and fit the 36 x ticks from −2 to
33, checking the labeled 0 and 30 independently. Pressure ticks are
spaced by 0.2. The retained observations include scan digests, calibration
residuals, source column range and 1.5-pixel reading allowances. The
digitizer takes the continuous trace's median row at each column, then
interpolates pressures and column spans at 0.1 D. The primary score
uses the unshifted nearest native state at those positions from 0.5 D
to the earlier of 20 D and the end of the trace. A span over eight
pixels excludes that sample from RMS and bias.

Secondary features use a seven-column moving average for peak detection
with a 20-column minimum spacing on scans. The original pressure value
at each detected column is reported. New traces omit incomplete averaging
windows at the ends. The development curve retains its existing extraction.
Model features use native stations. Both use a prominence of 0.08, start
peak matching at 1 D and compare peak spacings in order. Missing and
extra peaks remain explicit. The plotted comparison samples are coarser
than the native extrema.

## Extension to five radial grids

The original table and its three-grid protocol remain fixed. The
extension uses the same seven traces after seeing the original scores
and finding new axial sonic stops on other nozzles. This is a sensitivity
check on known data. There are no new holdouts.

For every pressure setting, retain 32, 64 and 96 rings and add 128 and
192. Allow 75,000 steps at each resolution to accommodate the smaller
steps on the fine grids. Keep the 64-cell limit, radial relaxation 0.25,
the same nozzle and ambient gas, shear, core erosion and both pressure
decay tests. Never replace a stopped march by a pressure trace from the
bulk approximation. Keep all stop reasons and counts. Only if all five
reach decay, compare their separate lengths along the mixing plume,
pressure errors, counts of missed or extra peaks and spacing errors.
Use the original sampling and masks for every mesh. Report the direction
of change at fixed β from 64 to 192 rings. Do not pool samples across
β or choose a grid by its experimental error.

### Results of the extension

The [pressure viewer](../../../coverage/pressure.html) lets you change
the grid used for the profile, cursor and peak table. The original check
is also selectable. The new calculations use the procedure recorded in
`328d95ed`. D denotes exit diameter.

| β | Cycles, 64 → 192 rings | Pressure end / D, 64 → 192 | RMS, 64 → 192 | Change in detected peaks |
| ---: | ---: | ---: | ---: | --- |
| 1.72 | 9 → 11 | 12.77 → 14.48 | 0.0589 → 0.0591 | Three missed → one missed |
| 1.85 | 15 → 16 | 19.30 → 20.06 | 0.0956 → 0.0884 | Both peaks retained |
| 2.00 | 18 → 17 | 24.01 → 23.24 | 0.4934 → 0.4900 | One extra → three extra |

The other four settings still fail the all-grid criterion. At β = 2.00
all seven pairings on the finest mesh have short spacing, by 0.19 to
1.26 D. At 192 rings a weak peak appears at 1.57 D, before the larger
one near 2.9 D. The ordering rule counts it. Even the identity of the
first prominent peak can depend on resolution. The small change in RMS
does not resolve the spacing error, especially with just 23 included
positions out of 196.

## Reproduce

```bash
python3 -m scripts.digitize_nasa_tm_84521_series --check
python3 -m pytest -q tests/src/validation/test_nasa_tm_pressure.py
```

The offline check verifies the results and chart from the saved surveys.
To repeat the image measurements, use the
[official report](https://ntrs.nasa.gov/api/citations/19820025274/downloads/19820025274.pdf),
Pillow and Poppler's `pdftoppm`. A different renderer can change the PNG
digest or tick positions and requires review.

```bash
python3 -m scripts.digitize_nasa_tm_84521_series --pdf /path/to/19820025274.pdf --check
```
