# Temporary flow reversal during inlet relaxation

The [gradual pressure study](../mixed_ramp_v1/README.md) can stop
when an axial contact moves upstream during iteration. Repeat every
setting where this happens on a main trial or on a slower startup.
Keep the pressure ramp, grids and physical inputs. The
[protocol](protocol.json) records which pilots were seen in advance.

During relaxation only, a negative contact selects the reflected
solution from the right side of the axial Riemann problem. This
keeps the transverse velocity from the correct side. Require the
settled solution to pass the original forward operator, the outlet
test and the balance checks. An attached forward jet remains a
condition of this model. It cannot describe a recirculating core.

See the [longer march](../mixed_march_v1/README.md) for downstream
trials where the step limit prevented a decay decision.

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
PYTHONPATH=src python3 -m scripts.validate_relaxation_contact --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_relaxation_contact.py
```
