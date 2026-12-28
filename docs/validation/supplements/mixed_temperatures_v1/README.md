# Pressure cells across reservoir temperature

[Matched temperature table](../../../coverage/mixed_temperatures_v1.csv) ·
[Compare a 500 K jet](../../../coverage/pairs.html#round-4-0/pa-101325/0.1?pressure=mixed&gas=1.2-500) ·
[Compare a 1,500 K jet](../../../coverage/pairs.html#round-4-0/pa-101325/0.1?pressure=mixed&gas=1.2-1500) ·
[Coverage matrix](../../../product_suite_master_plan_v1.md)

Hold the nozzle, gas, reservoir pressure, surrounding air and wind
fixed. At each supply temperature, 397 of the supersonic launches
meet the [selection](protocol.json). They give 794 straight and
curved cases. There are 2,382 settings in all, including the
[800 K comparisons](../mixed_supplies_v1/README.md). The standard
guide assigns 1,734 bulk sizes and 648 repeated trains to them.

The [individual comparisons](../../../coverage/mixed_comparison_v1.csv)
give ranges from ten pressure calculations in each model where
available. For a stopped calculation the rejected pressure length and
count stay blank. The matched temperature table includes every
attempt. It gives the 1,500 K to 500 K ratios only for cases with
experimental fields at all three temperatures.

## What stays fixed

In the constant-γ calculation the finite volume entrance uses exit
radius, exit density and exit sound speed as units. Only an exact
match of Mach number, γ, pressure ratio, exit slope and all numerical
settings can reuse a stationary solution. The dimensions and gas
properties are reconstructed at the actual exit. Each reconstruction
must pass checks on stagnation enthalpy, mass, momentum and energy
before the march continues. No distance, concentration boundary or
velocity profile is copied from a different temperature.

The calculation uses six radial grids and four sensitivity trials.
It follows pressure through two complete cycles within 1% of ambient
in every ring, including any cycle open at the transition to the
supersonic march. A shared pressure calculation feeds the two winds.
The turning, air intake, core contraction, gas, mixing distance and
surface checks use the actual wind and supply conditions.

## Records

The two added temperatures contribute [7,940 trials](trials.csv).
The [regional ledger](regions.csv) and [cell balances](handoffs.csv)
cover accepted fields. The [geometry check](../../../coverage/mixed_temperatures_meshes_v1.json)
uses the actual full and cutaway GLBs. For each case the input
fingerprint includes the nozzle contour, supply gas, total conditions,
ambient gas, atmosphere and wind. This connects 14 earlier case names
to the same physical inputs without merging distinct conditions.

| γ | Launches per temperature | 500 K fields | 1,500 K fields |
| ---: | ---: | --- | --- |
| 1.2 | 136 | [Records](fields_g1.2_t500.json) | [Records](fields_g1.2_t1500.json) |
| 1.4 | 125 | [Records](fields_g1.4_t500.json) | [Records](fields_g1.4_t1500.json) |
| 1.67 | 136 | [Records](fields_g1.67_t500.json) | [Records](fields_g1.67_t1500.json) |

Use these records to compare the effect of the inlet assumptions.
Only the [measurement studies](../../../mixed_pressure.md) compare
with observed jets. None establishes the last physical shock, the
full extent of the diluted gas or a visibility threshold.

## Reproduce

```sh
python3 -m scripts.coverage_mixed_supplies --temperatures --check
python3 -m scripts.coverage_pairs --check
node scripts/check_mixed_meshes.cjs --temperatures --check
python3 -m scripts.coverage_matrix --check
```
