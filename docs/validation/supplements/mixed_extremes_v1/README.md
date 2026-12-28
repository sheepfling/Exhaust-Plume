# Large pressure mismatch at a supersonic exit

The [moderate study](../mixed_start_v1/README.md) covers 125 of 332
supersonic reference discharges needing a pressure or direction
adjustment. These 207 cover the rest. Actual exit pressure is below ¼
of ambient at 40 sources and above 4 times ambient at the other 167.
All use γ = 1.4, 800 K and the guide's original 0.01 m² throat.

## What the result means

In [settings.csv](settings.csv) each row represents one nozzle and
atmosphere. The wind options share a pressure calculation. A blank
endpoint means that the calculation cannot supply a train for that
wind. The [trial ledger](trials.csv) records every attempted grid
and distinguishes an incomplete pressure history from a converged
calculation with a local total pressure gain. A cycle count on a
stopped trial gives only the cycles completed before the stop.
Unattempted trials have no physical interpretation.

For an axial sonic limit in the first cycle, the
[station table](guard_stations.csv) retains the last accepted reference
position, grid, temperature minimum and rejected steps. See the
[transfer study](../mixed_guard_v1/README.md) for the results of
solving a longer two-dimensional inlet through that position.

The [protocol](protocol.json) fixes the two first checks at 12 rings
with the nominal handoff and 16 rings with a later handoff. Attempt
each subsequent trial only if every earlier check succeeds. End the
train after two full cycles with every ring within 1% of ambient.
Each retained reference uses 32 rings and three mixing resolutions.
For [cell boundaries and balances](handoffs.csv) count one fewer transfer
than cells in each train. Adjacent cells must share the entire section.
The four flux errors are for mass, exhaust mass, momentum and energy.

The [regional table](regions.csv) contains two disjoint partitions
and cumulative concentration cuts. Sum one partition at a time.
[comparison.json](comparison.json) carries both the numerical evidence
and the input, profile and pressure data for retained gas fields.
A field can close the flux balances while predicting a physically
implausible temperature or a long path through a changing atmosphere.
The results are conditional on an ideal nozzle and gas, the pressure
model and the assumed mixing law. A missing train does not imply an
absence of physical shocks.

## Reproduce

```sh
PYTHONPATH=src python3 -m scripts.validate_mixed_extremes --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_mixed_extremes.py
```

Use the [matrix](../../../coverage/index.html#outer) for the applicable
wind controls and the [gas guide](../../../coverage/local.html) for
regions within each retained plume.
