# NASA-TM-84521 Mach-2 centerline pressure plot digitization candidate v1

This supplement contains a pixel-traced derivative of one plotted mean
static-pressure survey. It is a diagnostic validation candidate; it is not an
archive of the original probe readings and it has not been admitted as a
held-out provider comparison.

## Source and scope

Thomas D. Norum and John M. Seiner, *Measurements of Mean Static Pressure and
Far-Field Acoustics of Shock-Containing Supersonic Jets*, NASA-TM-84521
([NASA NTRS record](https://ntrs.nasa.gov/citations/19820025274),
[official report PDF](https://ntrs.nasa.gov/api/citations/19820025274/downloads/19820025274.pdf)).
The NTRS record identifies the report as U.S. Government work and states
“Public Use Permitted.” Attribute the source to Norum and Seiner and NASA.

The selected curve is Appendix A, printed page 28 (PDF page 32): Mach-2.0
contoured nozzle without tab, `beta=2.00`, `y/d=0.00`. The report defines
`beta=sqrt(M_j^2-1)`, so this condition corresponds to fully expanded
`M_j=sqrt(5)` before any model-input mapping. Axes are `x/d` and mean
`p/p_a`.

The report describes 1–2 mm traverse increments, 0.03 mm probe positioning
accuracy, 0.2% transducer accuracy and data scatter, and a calculated probe
recovery error below 1% for local Mach 1.45–2.5. The digitization uncertainty
is additional and does not replace those instrument limits.

## Files

- `plot_crop_printed_page_28.png` — the source plot crop; SHA-256 is recorded
  in `digitization_metadata.json` and `checksums.sha256`.
- `centerline_pressure_profile.csv` — 320 plot-traced samples at 0.1 `x/d`
  spacing. `near_vertical_trace=true` flags columns with an ambiguous
  multi-pixel vertical trace; do not treat those interpolated values as
  independent measurements.
- `pressure_extrema.csv` — extrema from the traced curve using the recorded
  smoothing and prominence settings.
- `digitization_metadata.json` — source PDF and crop digests, page and crop
  coordinates, tick calibration, uncertainty, instrument limits, and scope.
- `basic_shock_cell_comparison_candidate.json` — exploratory comparison with
  the bounded `shock-cell-basic-v1` construction solver.
- `checksums.sha256` — hashes for the supplement files.

## Correction to the downstream coordinate · 2026-12-26

The original digitizer put the zero of x/d at the first visible tick.
The plot labels 0, 5, 10, 15, 20, 25 and 30 align with ticks 3 through
33 in steps of five, counting from one. The 36 ticks cover −2 through 33.
The corrected origin is 161.41 pixels from the left of the crop.
This subtracts two diameters from every previously published x/d and
leaves the relative spacing and pressure calibration intact. The digitizer
checks the independent label centers to catch future origin errors.
The source file and rendered page match the stored digests.

The extrema selection and smoothing checks use the same physical pixels as
before. The peak screen starts at x/d = 1. The pressure at the following
minimum was recomputed from the basic model at its corrected coordinate.
Earlier feature residuals and same-location pressures are superseded.

## Diagnostic comparison

The first prominent plotted pressure maximum is at `x/d=2.8827`,
`p/p_a=1.9782`; the first prominent minimum after it is at `x/d=4.1191`,
`p/p_a=0.3269`. The basic solver's first centerline oblique-shock intercept
moves from `x/d=3.7331` at 2 expansion characteristics to `4.9854` at 64;
the final refinement step is `0.0371 d`. At that finest setting, the shock
intercept is `2.1028 d` downstream of the plotted peak proxy. At the measured
first post-peak minimum, the solver's piecewise centerline pressure is
`p/p_a=0.6700`, compared with the digitized `0.3269`.

The pressure maximum is only a proxy for shock position. The model uses a
uniform parallel Mach-2 exit state inferred from the plotted beta with
calorically perfect air; the report does not provide this complete exit
profile. The feature and pressure results are therefore a source-screening
diagnostic, not an accepted validation result or a production claim. This
single curve is not held out. The data do not provide a shock-boundary map,
full two-dimensional flow field, rocket chemistry, Signature, ray-transfer,
or FPA evidence.

## Reproduction

Requires Python 3, NumPy, Pillow, SciPy, and Poppler's `pdftoppm`.
The checked-in crop makes digitization repeatable without another PDF download.
To regenerate the crop from the exact source PDF, render PDF page 32 at 180 dpi
and crop pixel bounds `(170, 620, 1380, 1410)`:

```sh
pdftoppm -f 32 -l 32 -png -r 180 -singlefile /path/to/19820025274.pdf /tmp/nasa_tm_84521_p32
python3 - <<'PY'
from PIL import Image
Image.open('/tmp/nasa_tm_84521_p32.png').crop((170, 620, 1380, 1410)).save(
    'docs/validation/supplements/nasa_tm_84521_mach2_beta2_centerline_v1/plot_crop_printed_page_28.png'
)
PY
python3 scripts/digitize_nasa_tm_84521_centerline.py --source-pdf /path/to/19820025274.pdf
PYTHONPATH=.:src python3 scripts/validate_nasa_tm_84521_basic_shock_cell.py
```

The scripts verify the source PDF digest when `--source-pdf` is supplied and
record plot/crop digests in their outputs.
