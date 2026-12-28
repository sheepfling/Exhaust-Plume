# Starting the inlet with a gradual pressure change

A large pressure difference can stop the iteration before the
entrance flow settles. Repeat the [supersonic](../mixed_extremes_v1/README.md)
and [Mach 1](../sonic_extremes_v1/README.md) attempts that failed
during inlet relaxation. The [protocol](protocol.json) lists the
eligible stops and the pilots that motivated this test.

The artificial starting pressure moves from exit pressure to ambient
over 40 pseudo time steps per ring, with a half cosine in log pressure.
The time steps count against the iteration limit. Discard the starting
history and measure stationarity, gas properties and balances at the
requested ambient pressure. These steps have no length in the plume.

If a contact still prevents a forward solution during iteration,
see the [two-sided calculation](../mixed_contact_v1/README.md).
For a step limit after a successful entrance, see the
[longer march](../mixed_march_v1/README.md).

## Reading the evidence

Start with [settings.csv](settings.csv). Each row is one nozzle
and atmosphere at 800 K and γ = 1.4. The two winds share an inlet.
The [trial ledger](trials.csv) separates attempted and skipped
calculations. Run both mandatory trials first. Stop at the first
subsequent failure. Only use a train if all ten trials reach two
successive complete cycles with every ring within 1% of ambient
and pass the other pressure and balance checks.

For a gradual start, repeat the 12- and 32-ring trials with 100
steps per ring if all ten trials qualify. Check [repeatability](repeatability.csv)
at each resolution separately. Require the same cycle count and
a change of at most 0.1% in both still-air and crosswind pressure
distances. Counts on different grids may differ.

The 32-ring [gas regions](regions.csv) include the dilute tail.
Select one partition when adding volumes. Concentration cutoffs
are cumulative. The [cell transfers](handoffs.csv) test full
section identity and fluxes of mass, exhaust mass, momentum and
energy. [comparison.json](comparison.json) retains the inputs,
profiles and original reasons for repeating a calculation.

Use the [matrix](../../../coverage/index.html#outer) to compare
these conditional estimates with the standard guide. The repeated
calculations add no new operating conditions. A blank endpoint
means there is no usable train for that wind. A successful numerical
calculation still depends on the ideal gas, discharge, pressure
damping and mixing assumptions.

## Reproduce

```sh
PYTHONPATH=src python3 -m scripts.validate_pressure_ramp --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_pressure_ramp.py
```
