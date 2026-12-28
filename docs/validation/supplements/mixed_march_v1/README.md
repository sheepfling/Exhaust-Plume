# A longer calculation for unfinished shock trains

The standard pressure march has a guard at 75,000 accepted steps.
It can interrupt a train before the pressure fluctuations have died
away. The [protocol](protocol.json) selects each unresolved setting
with this stop in its latest applicable calculation. This includes
the [direct](../mixed_extremes_v1/README.md),
[gradual](../mixed_ramp_v1/README.md) and
[two-sided](../mixed_contact_v1/README.md) starts.

Raise the guard to 300,000 accepted steps. Keep the 64-cycle guard,
the inlet and all physical and numerical settings. At step 75,000,
each interrupted trial must reproduce its earlier cycle count.
Inlet diagnostics must still match. Trials that stopped before
the original limit must reproduce all reported physical outputs.
An unfinished train can establish a lower bound on the number of
completed cycles. It cannot establish the pressure endpoint.

The guards limit computational work. The actual length of each
cycle comes from the pressure evolution along the plume. The
assumed damping and the threshold below are model choices.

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
PYTHONPATH=src python3 -m scripts.validate_march_budget --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_march_budget.py
```
