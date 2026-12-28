# What pressure belongs to the gas leaving the core?

[Offline comparison](../../../coverage/pressure_transfer.html) ·
[Study rules](protocol.json) · [Inlet and disk checks](balances.csv) ·
[Probe errors](scores.csv) · [Gas at each point](profiles.csv) ·
[Missed excursions](pressure_by_region.csv) · [Full results](comparison.json)

Use the [NASA TM-84521 traverses](../radial_tm84521_v1/README.md)
to ask two different questions. Does it help to transfer the outer
gas first? Does it help to retain its pressure force in the mixed
layer? These questions arose from looking at the measured errors.
This is an exploratory comparison on known data. A preferred treatment
would need an independent check. The released sizing model is unchanged.

## What stays fixed

Of 29 measured traverses at 25 inlets, 20 at 16 inlets have an accepted
pressure train in the original comparison. Keep every one of their
2,396 stations. Leave the other nine traverses unresolved. Recompute
each accepted source with 32, 16 and 64 core rings. The 32-ring
reference must reproduce the earlier point states, geometry, region
assignments and input identity. Each pair of alternatives uses the
very same reference core, path, mass of entrained air, concentration
quadrature and terminal cycles. There is no shift of the measured
coordinates and no fit of a pressure factor.

## What changes

1. **Reference** contracts all annuli with the same radius factor.
   Its mixed gas has ambient pressure.
2. **Outer gas first** retains the innermost exhaust up to the same
   remaining mass flux. Split the annulus cut by this boundary in
   proportion to its area. Match the discarded portions in order,
   by cumulative exhaust flux, to the exhaust in the layer. Thermalize
   transverse motion. Retain axial thrust and total enthalpy. Convert
   the transferred pressure force to axial momentum at ambient pressure.
3. **With pressure** uses the same mass partition. Carry the specific
   pressure force separately. For a contributing streamtube with axial
   velocity `u`, density `ρ` and pressure `p`, this term is
   `g = (p − pₐ)/(ρ u)`. Combine by exhaust mass flux and dilute by the
   local exhaust mass fraction. Recover the axial speed from specific
   thrust less this pressure term, then temperature from total enthalpy.
   With the mixture gas constant `R`, the ideal gas equation gives
   `p = pₐ/(1 − g u/(R T))` using the resulting local quantities.
   Rebuild density and area. Nonpositive states disqualify the field.

In both alternatives a cubic weight with zero endpoint slopes joins
the redistributed impulse to the original mixed profile over the last
weak interval. The pressure term vanishes with this weight. The remap
is a calculation on each cross section. It does not solve the
transverse momentum equation or propagate waves back into the core.
A zero-width annulus has no gas and owns no points.

## What earns a preference

Reintegrate mass, exhaust mass, net vector impulse including pressure,
and total enthalpy over every disk in SI units. Subtract the incoming
air fluxes and compare to the nozzle discharge. All four maximum
relative imbalances must be at most 10⁻⁷. Check local stagnation pressure
against the supply with a 1% allowance. The two terminal cycles must
remain within 1% of ambient in both occupied regions. A failed pressure
check withholds an endpoint. The reported parent length is an input
to these tests.

Calculate root mean square errors in local static pressure divided by
ambient and in the difference between probe and axis ratios. Give each
traverse equal weight. The difference uses the 1,310 shared positions
on 18 traverses. Report both halves separately. For threshold counts,
first hold each station in its original region. Then group points by
the new region. A movement of the boundary should never make a point
disappear. Each station has one vote in those counts.

A preference requires smaller errors on both measures than both other
treatments on all three grids, no increase in local pressure error for
any nozzle family relative to the reference, and all numerical checks.

## Result

All 144 combinations of source, grid and treatment passed the numerical
checks. The largest relative balance error was 2.21 × 10⁻¹⁰ or less.
Neither variant met the rule for replacing the reference treatment.

| Rings | Reference RMS | Outside first RMS | With pressure transfer RMS | Misses, reference | Misses, outside first | Misses, with transfer |
|---:|---:|---:|---:|---:|---:|---:|
| 16 | 0.10348 | 0.10264 | 0.10249 | 1,474 | 1,345 | 1,310 |
| 32 | 0.10215 | 0.10229 | 0.10237 | 1,451 | 1,309 | 1,255 |
| 64 | 0.10165 | 0.10226 | 0.10260 | 1,438 | 1,292 | 1,229 |

The first three values on each row are errors in local pressure divided
by ambient. A miss is a position where the measured ratio departs from
one by more than 5% and the prediction stays inside that band. All three
methods use the same 2,396 positions.

With 64 rings the transfer variant catches 209 more departures on
balance. Its local pressure error rises. Its error in probe-to-axis
contrast falls from 0.25012 to 0.24917. In the downstream half, the
modeled standard deviation increases from 0.00910 to 0.02075 against
0.05444 observed. The alternative restores some variation. Increasing
the resolved variation does not establish where the peaks belong.

## Reproduce

Run after generating the original radial comparison. Set
`PLUME_STUDY_WORKERS` to choose the number of worker processes.
Omit `--check` to rewrite the comparison.

```sh
PYTHONPATH=src python3 -m scripts.validate_pressure_transfer --check
PYTHONPATH=src python3 -m pytest -q tests/src/models/plume/test_pressure_transfer.py tests/src/validation/test_pressure_transfer_study.py
```
