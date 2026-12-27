# A light jet near the 1% mass boundary

How far downstream does the last 1.25% of jet gas remain on the axis?
For a 6.12 mm helium jet at 72.5 m/s, the published concentration fit
gives **0.671 m**. The reference calculation gives **1.525 m** and
a maximum diameter of **0.116 m** at this threshold. The diameter is
a prediction. The measured half-width describes a different boundary.

## Measurement and assumptions

[Panchapakesan and Lumley, JFM 246 (1993), 225–247](https://doi.org/10.1017/S0022112093000102)
report a helium jet in still air. Table 1 and §4.1 describe the source.
Figures 3 and 4 give the inverse axial speed and mass fraction fits used
here. Figures 9 and 10 and the associated discussion give half-widths.
Write `D` for the exit diameter, `x` for downstream distance and `Ue`
for exit speed. Use the physical origin at the outlet.

* At 50 through 120 diameters, compare `Ue/u = 0.414 x/D` and
  `1/Z = 0.73 x/D`, where `Z` is the helium mass fraction. These
  are smooth fits. The eight evaluation points are not eight
  independent measurements.
* At 90 through 120 diameters, the speed half-radius is `0.116 x`.
  The concentration half-radius is `0.138 x`. Each is measured at
  half the local center value.
* Impose the reported air to jet density ratio of 7.24 using ideal
  gases at 300 K and 101,325 Pa. The uniform exit and these room
  conditions are assumptions. This vertical jet is transitioning
  towards buoyant flow. The calculation neglects gravity.

## Where the plume ends

| Mass fraction | Fit in diameters | Model in diameters | Excess distance |
| ---: | ---: | ---: | ---: |
| 2.5% | 54.79 | 126.51 | 131% |
| 2% | 68.49 | 157.17 | 129% |
| 1.5% | 91.32 | 208.28 | 128% |
| 1.25% | 109.59 | 249.16 | 127% |
| 1% | Outside survey | 310.49 | Unknown |

The fit is still at 1.142% at the last station. The model gives
2.640% there and reaches 1% at 1.900 m. Leave the experimental 1%
crossing blank. The 50%, 10% and 5% crossings of the fitted line
would precede the measured interval and are also excluded.

## Why a single mixing adjustment is insufficient

For this pressure-matched, unchoked control the standard solution
assigns the same normalized radial profile to speed and composition.
The centerline ratio `Z/(u/Ue)` is 1 everywhere sampled. The fits
give 0.567. The model assigns both quantities the same half-width,
whereas the measured scalar half-width is 19% larger. The following
biases average the pointwise relative errors at the finest grid.
The radius column averages the last four stations.

| Shear | Mass fraction bias | Speed bias | Common half-radius divided by x |
| ---: | ---: | ---: | ---: |
| 0.060 | +135.5% | +33.5% | 0.0729 |
| 0.070 | +102.4% | +14.8% | 0.0844 |
| 0.075 | +89.1% | +7.3% | 0.0906 |
| 0.105 | +35.8% | −23.0% | 0.1242 |

As an isolated sensitivity check, integrate dilute sections in a mass
coordinate `q` ranging from 0.01 to 1. Keep speed proportional to `q`
and use either `q` or `q^0.7` for concentration, normalizing both
fields to their required mass-flow averages. Recover temperature from
energy, density from the mixture and area from mass flow. Check total
and jet mass flows, impulse and energy independently. At 120 diameters
the second profile gives half-radii of 0.0866 x and 0.0728 x for
concentration and speed. Their ratio approaches the measured one,
but both widths remain too small. Predicted centerline mass fraction
still exceeds 2.24%. These sensitivities leave the atlas unchanged.

The [protocol](protocol.json) fixes the comparison. Inspect
[stations](stations.csv), [thresholds](regions.csv), [alternative
profiles](profiles.csv) and the [summary](comparison.json). The
16 calculations cover four shear settings and four grids each.
Run `python3 -m scripts.validate_helium_jet --check` at the repository
root. This is an experimental discrepancy at one low-speed source.
Do not apply a factor of 2.27 to other nozzle or atmospheric settings.

