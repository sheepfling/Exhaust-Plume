# Pressure histories at three nozzle Mach numbers

[Study design](protocol.json) · [Pressure profiles](comparison.json) ·
[Every attempt](trials.csv) · [Pressure and spacing errors](scores.csv) ·
[Sizes](sizes.csv) · [Master roadmap](../../../product_suite_master_plan_v1.md)

This comparison uses the unmodified, contoured nozzles in
[Norum and Seiner, NASA TM-84521](https://ntrs.nasa.gov/citations/19820025274).
The [earlier comparison](../core_shrinkage_v1/README.md) provides
the digitized axis pressures and the scoring rules. Those observations
and the first seven cold-jet spacing comparisons were available
before this study. The scores measure how well these models describe
known data. They cannot establish a production error bound.

Use the design Mach number and β to identify a survey. The six
Mach 1 conditions begin on the physical sonic face. The seven Mach
1.5 and seven Mach 2 conditions use the same pressure solver with a
supersonic inlet. Each of the 20 rows of observations is compared
against ten trial launches, with up to 60,000 inlet iterations each.
The exit diameter is the length unit. A 1 m reference sets the
computational scale. These runs apply to still air.

A pressure profile is available only after all ten trials reach the
same decay criterion and pass the flux checks. Compare the 32-ring
profile against the data at their original positions. The four
contraction exponents change the mapping to physical distance,
keeping the upstream calculation fixed. The scores report pressure
divided by ambient pressure on the selected columns and on all
columns. Peak spacings use the shared leading sequence in order.
A missing spacing has no score. Extra and missed peaks remain in
the record. The ranges give the spread over the ten trials.

For comparisons with the earlier march, use the two common subsets
in `comparison.json`. Pooling all available profiles would compare
different operating points. The separate size estimates use three
mixing resolutions at each of the four contractions. The surveyed pressure
data supply no observation of the remote end of mixing or curved
trajectory. The 1% amplitude rule is a model choice.

## What the comparison shows

The solver reaches the specified decay in **197 of the 200 trials**.
The largest reported flux error is below 9.74 × 10⁻¹⁰. All ten trials
pass at 18 of the 20 operating points, including all six Mach 1 starts.
The earlier calculation retained eight of those 18. At design Mach 1.5
and β = 0.4 the 64-ring calculation reaches its iteration limit. At
Mach 2 and β = 1.1 the 48-ring calculation reaches its iteration limit
and the 64-ring one loses the contact. Both points keep all trials
and have no accepted dimensions.

The pressure errors below are RMS values in units of ambient pressure.
Each survey has equal weight. Sixteen surveys have at least one
eligible column under the [original rules](../core_shrinkage_v1/protocol.json).
All 18 contribute to the next column. Spacing error uses 42 paired
peak intervals in units of the exit diameter D.

| Radius exponent | Selected pressure | All pressure | Spacing RMS / D | Shorter / longer intervals | Missing / extra peaks |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.171 | 0.236 | 0.330 | 30 / 12 | 3 / 21 |
| 0.5 | 0.160 | 0.250 | 0.213 | 16 / 26 | 3 / 18 |
| 0.25 | 0.156 | 0.265 | 0.204 | 9 / 33 | 4 / 11 |
| 1.5 | 0.204 | 0.242 | 0.435 | 38 / 4 | 3 / 27 |

At exponent 1 on the **same eight** points, the all-column pressure
error changes from 0.243 to 0.235 and the spacing error from 0.432 D
to 0.425 D. The selected-column error changes from 0.204 to 0.207.
The wider coverage helps inspect many more geometries. Pressure
accuracy on the common cases changes little. A smaller exponent
improves the spacing average while tending to stretch the intervals
and increasing the error over the complete traces. Keep the
exponent at 1 and retain the other three for sensitivity checks.

Recreate the files with `python3 -m scripts.validate_mixed_pressure`.
Add `--check` to repeat the calculations and compare every file.
