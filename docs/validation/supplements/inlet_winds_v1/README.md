# Experimental pressure trains in following air

The [wind comparison](../../../coverage/coflow.html#round-4-0/pa-101325/2/3?pressure=mixed)
uses a fixed discharge and a single reference pressure solution in each
group. The two reference controls have either still air or 50 m/s across
the nozzle. Add 50 m/s along the nozzle to each control. Only a full
pair of nonoverlapping new gas fields qualifies for comparison.

## What changes

The pressure field is axisymmetric. All four paths traverse the same
sequence of pressure peaks. The gas takes up air with the specified
momentum and temperature. This changes the physical path, dilution
rate, width, turning and gas volume. The unmixed core and surrounding
layer share the same moving sections and the same transfer of gas
across the edges of each pressure interval.

For the round 4∶1 nozzle at 101,325 Pa and 300 K, the 32-ring field
has 16 complete pressure cycles. Values in the final four columns
refer to gas with at least 10% local exhaust by mass. Temperature and
Mach number are averages over that volume.

| Wind along, across (m/s) | Pressure end (m) | Path (m) | Width (m) | K | Mach |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0, 0 | 3.79 | 15.26 | 1.20 | 363 | 0.384 |
| 0, 50 | 3.28 | 6.90 | 1.18 | 368 | 0.437 |
| 50, 0 | 3.90 | 19.30 | 1.03 | 358 | 0.502 |
| 50, 50 | 3.42 | 9.75 | 1.01 | 361 | 0.541 |

## How many settings have pressure cells?

In the 21 by 21 map at 800 K and γ = 1.4, the standard calculation
gives a train in 49 settings. Its 298 bulk adjustments include
183 where an alternative pressure solution passes. The other 49
successful alternatives address settings that already have a
standard train. Count those settings once.

| Pressure model used for four winds | Train | Bulk | Matched | Subsonic | Open expansion |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standard | 49 | 298 | 9 | 13 | 72 |
| Standard with gaps filled from trials | 232 | 115 | 9 | 13 | 72 |

The second row keeps the standard field where it has a pressure
train. It includes 16,992 complete cycles across the four winds.
Of the 53 settings left by the [three caution filters](../../../full_plumes.md#what-does-a-change-of-wind-do-to-the-size),
12 have a standard train and 20 more have a conditional train.
This distinction matters in thin air where formally converged
solutions can give implausible temperatures.

There are 2,330 pressure trials for the 232 alternatives, giving
928 gas fields. The added two winds contribute 8,430 completed
cycles. All adjacent cycles match on station and distance. The
largest recorded relative error bound for mass, exhaust, energy
or momentum is below 10⁻¹⁰.

## How to read the evidence

- [Trials](trials.csv) retains the input digest, pressure result and
  all four distances for each radial grid and perturbation. The two
  extended cone settings have 15 trials each. The other settings have
  ten. Every retained train ends on two complete pressure cycles within
  1% of ambient in every ring.
- [Sizes](sizes.csv) gives five concentration thresholds for each
  wind, including the dilute end at the model's recovery criteria.
  Read the exact solver input and conditional status in
  [comparison.json](comparison.json).
- [Regions](regions.csv) and [handoffs](handoffs.csv) are the detailed
  records for the two added winds. They keep the input digest, the
  cell endpoints and the bounds for mass, exhaust mass, momentum and
  energy. Adjacent cells meet on the same section. Sum only disjoint
  parts within a chosen partition.
- The [mesh check](../../../coverage/inlet_winds_meshes_v1.json) is a
  separate check on the exported GLBs, including cut faces, volumes
  and region inventories. Use the tabulated gas field to measure
  volumes and masses.

The [protocol](protocol.json) binds these results to the parent inlet
studies. A calculation with an unsupported pressure train, overlapping
turn or open expansion cannot supply an experimental four-wind result.
Check the baseline guides for the supported bulk estimate or observation
window. A reduction in numerical error does not establish the physical
accuracy of attenuation, turning, temperature or plume size. The
[following-air comparison](../sandia_coflow_v1/README.md) gives one
independent check on mixing in a different flow regime.

## Reproduce

Generate the parent pressure studies and the standard shapes as in
the [roadmap](../../../product_suite_master_plan_v1.md). The first
command also repeats every registered pressure trial, including the
unchanged wind controls.

```sh
python3 -m scripts.coverage_inlet_winds --check
python3 -m scripts.coverage_coflow --check
node scripts/check_mixed_meshes.cjs --wind-inlets --check
python3 -m pytest tests/src/validation/test_inlet_winds.py
```
