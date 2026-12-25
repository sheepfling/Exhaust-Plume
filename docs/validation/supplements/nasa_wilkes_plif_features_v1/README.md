# NASA Wilkes PLIF feature digitization candidate v1

This supplement contains plot-digitized candidate marker centers from figures
9–11 of Wilkes et al., AIAA Paper 2006-0910. It is a reproducible source-
screening artifact for plume-geometry visualization. It is not the original
PLIF data, a provider validation result, or accepted product evidence.

## Source and scope

J. A. Wilkes, C. M. Glass, P. M. Danehy, and R. J. Nowak, *Fluorescence
Imaging of Underexpanded Jets and Comparison with CFD*, AIAA Paper 2006-0910
([NASA NTRS record](https://ntrs.nasa.gov/citations/20060004779),
[official paper PDF](https://ntrs.nasa.gov/api/citations/20060004779/downloads/20060004779.pdf)).
The NTRS record reports Public Use Permitted. The supplement stores figure
crops, not the paper PDF. Attribute the source to the authors and NASA.

The paper describes seeded-nitrogen sonic-orifice free jets with 0.5% nitric
oxide seed. The plotted abscissa is jet pressure ratio,
`JPR = p_exit_static / p_ambient`. The digitized ordinates are primary
wavelength divided by exit diameter (`w/D_e`, figure 9), Mach-disk diameter
divided by exit diameter (`D_m/D_e`, figure 10), and Mach-disk location
divided by exit diameter (`x_m/D_e`, figure 11). These are planar PLIF
geometry features.

## Files and reproducibility

- `wilkes_plif_feature_points_candidate.csv` — candidate centers of blue,
  open-circle plotted markers, including pixel coordinates, transformed
  values, the applied digitization envelope, and explicit missing case and
  Reynolds-number identity.
- `digitization_metadata.json` — source/PDF/crop digests, axis calibration,
  OpenCV version and detector settings, per-figure counts, overlay digests,
  limitations, and the digitizer script digest.
- `scripts/digitize_nasa_wilkes_plif_features.py` — deterministic detector
  and coordinate transform for the checked-in crops; requires Python, NumPy,
  and OpenCV.
- `source_excerpts/figure_*.png` — source plot crops used by the script.
- `figure_*_overlay.png` — review images with detected centers marked.
- `checksums.sha256` — SHA-256 digests for the packet files (excluding this
  checksum list and the enclosing ZIP).
- [`nasa_wilkes_plif_candidate_v1.json`](../../nasa_wilkes_plif_candidate_v1.json)
  — external manifest with the reproducible ZIP digest and the explicit
  comparison blockers.

From the repository root, regenerate the CSV, metadata, and overlays with:

```sh
python3 docs/validation/supplements/nasa_wilkes_plif_features_v1/scripts/digitize_nasa_wilkes_plif_features.py
```

The current detector finds 35, 40, and 38 markers in figures 9, 10, and 11,
respectively (113 panel detections). This is not a count of unique or
cross-panel-matched operating points. Closely spaced markers may be merged,
and image processing may omit or misidentify a point; review the overlays
before using individual values. A 2.5-pixel location envelope maps to about
±0.20 JPR and ±0.056 in `w/D_e` or `x_m/D_e`, and ±0.028 in `D_m/D_e`.
This is a plot-digitization envelope, not a statistical confidence interval,
and it excludes experimental uncertainty.

## Evidence limits and next use

The plotted markers are not supplied as indexed source observations. The
paper does not identify each marker by Reynolds number or case, and no
pointwise experimental uncertainties or cross-figure case links are present.
Because several Reynolds numbers were tested, JPR alone does not uniquely
identify an operating condition. Do not infer a case split from marker order
or assume that markers at similar JPR in different figures are the same run.

Use this packet only to prototype a separately contracted, sonic-orifice
Visualization feature operator. Before a provider comparison, resolve the
case mapping or obtain indexed observations, define the measurement operator
and operating-point split, and establish a matching provider input/output
contract. Even then, this source supports planar plume geometry only. PLIF
brightness is not spectral radiance and does not validate Signature, ray
transfer, or FPA products.
