# Inlet checks after a stopped pressure calculation

[Review each setting](settings.csv) · [Pressure trials](trials.csv) ·
[Slow startup](repeatability.csv) · [Earlier grids](earlier.csv) ·
[Gas regions](regions.csv) · [Cell balances](handoffs.csv)

An earlier calculation can reach its step limit on a coarse grid
and then fail during startup on a finer one. Another possibility
is a [two-sided start](../mixed_contact_v1/README.md) that runs
out of iterations. The [protocol](protocol.json) selects the last
eligible numerical stop for each of the 221 original settings. A
sonic transition or a failed outlet check remains unresolved.

Use the [longer march](../mixed_march_v1/README.md) and allow
60,000 inlet iterations. Only the iteration method and numerical
limits may change. Retain the original grid, gas, geometry,
handoff, buffer and final forward-flow checks. A threshold or
iteration count in the inlet does not define a shock cell.

Start with the same two mandatory pressure trials. If both pass,
continue in the same order until a failure or until all ten reach
two successive complete cycles with every ring within 1% of ambient.
Repeat the 12- and 32-ring trials and each failed inlet grid of
the preceding attempt with 100 steps per ring in place of 40.

Require the same count on each repeated grid and at most 0.1%
change in each wind's pressure distance. Make this comparison
with every successful earlier trial on the same grid, including
earlier slow starts. A disagreement withholds the entire estimate.
[All attempts](comparison.json) retain their source hashes. The
[matrix](../../../coverage/index.html#outer) counts the setting
only once. A conditional estimate depends on the discharge, ideal
gas, damping and mixing assumptions.

## Reproduce

```sh
PYTHONPATH=src python3 -m scripts.validate_inlet_restart --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_inlet_restart.py
```
