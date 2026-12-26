# How core contraction changes pressure-cell spacing

[Explore the pressure traces](../../../coverage/shrinkage.html) ·
[Fixed comparison](protocol.json) · [Computed results](comparison.json)

**Keep the original exponent of 1.** In this model, pressure loss and
transfer of gas out of the core are separate mechanisms. Reducing the
exponent to 0.5 moves the last pressure cell farther downstream. This
helps some spacing measurements. It also increases pressure error on
the added surveys. Neither value qualifies the decay distance.

## Effect on full plume size

Before taper let *f* be the fraction of total mass flow supplied by the
nozzle. The reference core radius is multiplied by *f* raised to *k*.
The fraction of nozzle flow still in the pure core is consequently
*f* raised to *2k*. The calculation changes that exponent and retains
the same pressure solution, entrainment law and conservation equations.

For the 0.339 m exit at 14.45 kPa, the primary grid has 14 cycles at
both exponents. Core size changes appreciably while mixing distances stay
the same in this example. Whole-plume and 10% paths have different
definitions. The 10% region includes gas with at least that much
exhaust by local mass.

| Wind | k | End of waves | Core volume | 10% path | 10% volume | Whole path |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Still | 1 | 9.31 m | 0.264 m³ | 36.92 m | 153.8 m³ | 368.45 m |
| Still | 0.5 | 13.46 m | 0.505 m³ | 36.92 m | 153.7 m³ | 368.45 m |
| 50 m/s | 1 | 8.46 m | 0.226 m³ | 18.09 m | 63.7 m³ | 156.98 m |
| 50 m/s | 0.5 | 12.33 m | 0.431 m³ | 18.09 m | 63.1 m³ | 156.98 m |

[All eight fields](geometry.csv) also include *k* = 0.25 and 1.5.
They report inventories for each core, layer, 10% region and complete
plume. The checks cover every cell handoff and the sums of the volumes
and masses. Errors below 10⁻¹¹ are recorded at that reporting floor.

## What the measurements support

[NASA TM-84521](https://ntrs.nasa.gov/citations/19820025274) provides
twenty centerline pressure surveys for the unmodified nozzles. Treat
the seven Mach 2 surveys as prior information. The
[thirteen added traces](observations.json) use design Mach 1 and 1.5.
The published axis labels, digitized tick positions, trace spans and
extrema are retained. All twenty surveys are from one facility.
A conditional launch models the sonic exit. The other designs have an
idealized parallel exit. The reservoir ratio follows the fully expanded
Mach number through β² = M² − 1.

Of [224 pressure trials](pressure_trials.csv), 128 meet the decay
criterion and 96 encounter the axial sonic limit. Only eight surveys
reach decay across all specified grids and starts. Each of the eight
contributes 7 trials, or 21 for the sonic nozzle. This gives 98 admitted
pressure trials and [392 scores](pressure_scores.csv) across the four
exponents. Multiple trials at one setting probe sensitivity to numerical
choices. They do not increase the number of independent observations.

The primary score uses pressure divided by ambient pressure. Compare
the curves on the same abscissas with no phase shift or rescaling.
Use the 64-ring calculation and the middle sonic start. The primary
filter excludes measured columns more than eight pixels high. The
eight admitted surveys have 735 columns in total. Of these, 239
survive across seven surveys. The added Mach 1.5 survey at β = 1.50
has no qualifying columns. Its all-column score is still available.
Only two samples pass at β = 1.34 for this design. The small sample
sizes and dependence on the column filter limit interpretation.

| Comparison | k = 1 | k = 0.5 | Sample |
| --- | ---: | ---: | --- |
| Filtered pressure RMS | 0.2041 | 0.1837 | 7 surveys |
| All-column pressure RMS | 0.2434 | 0.2567 | 8 surveys |
| Added, filtered pressure RMS | 0.0944 | 0.1049 | 4 surveys |
| Added, all-column pressure RMS | 0.2413 | 0.2692 | 5 surveys |
| First peak RMS | 0.385 D | 0.400 D | 7 first peaks |
| Spacing RMS | 0.432 D | 0.280 D | 21 common intervals |
| Added, spacing RMS | 0.249 D | 0.232 D | 14 common intervals |

D is the exit diameter. Pressure scores above weight each survey
equally. The candidate reduces filtered error in just two of seven
primary comparisons. The largest reduction occurs in the previously
examined Mach 2 case at β = 2.00. The mean can therefore improve
while five individual traces deteriorate. In the spacing comparison,
17 of 21 intervals are too short with the control and 13 are too long
with the candidate. Peak counts and ordering matter.

For the separate [early-period comparison](../mercier_sonic_spacing_v1/README.md)
against [Mercier, Castelain and Bailly](https://doi.org/10.1017/jfm.2017.336),
four of nine matched conditions supply every required interval.
Extending the test from 15 to 21 starts and grids preserves that set.
The mean absolute relative error falls from 5.43% to 2.42% and
RMS error falls from 0.0736 D to 0.0331 D. None of the four measured
means is inside the numerical range at either exponent. Only the
[model predictions](spacing_predictions.csv) and aggregate scores are
included. This four-cycle test concerns early spacing. It cannot
establish the final pressure-cell location.

## Reproduce

Run from the repository root with the package on the Python path.
The first command repeats all model calculations and pressure scores
using the stored observations. It checks the binding of the early
spacing predictions. To repeat the external scoring, supply the
specified paper. To repeat the scan, supply NASA TM-84521. Source
digests are checked before extraction. Poppler supplies the PDF tools.

```sh
python3 -m scripts.validate_core_shrinkage --check
python3 -m scripts.validate_core_shrinkage --check --pdf /path/to/spacing-paper.pdf
python3 -m scripts.digitize_nasa_tm_84521_nozzles --check --pdf /path/to/tm-84521.pdf
python3 -m scripts.digitize_nasa_tm_84521_series --check --pdf /path/to/tm-84521.pdf
```
