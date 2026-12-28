# Large pressure mismatch at a sonic exit

These 14 inputs have a Mach 1 exit with pressure above four times
ambient. Each belongs to the same 441-setting study at γ = 1.4 and
800 K. The [original study](../sonic_face_v1/README.md) also includes
the single moderately underexpanded choked exit at this supply.
Apply the direct Mach 1 boundary and unit handoff scale used there.

## What the result means

**None of the 14 launches qualified.** The 28 trials ended at the
axial sonic limit (13), a nonphysical volume (10), an outlet check
(3) or an iteration limit (2). The remaining 112 trials were skipped
under the stated rule. Both regional and transfer tables have headers
only. The atmospheric estimate in the main guide remains separate.
A blank count means unresolved pressure cells.

In [settings.csv](settings.csv) each row represents one nozzle and
atmosphere. The wind options share a pressure calculation. A blank
endpoint means that the calculation cannot supply a train for that
wind. The [trial ledger](trials.csv) records every attempted grid
and distinguishes an incomplete pressure history from a converged
calculation with a local total pressure gain. A cycle count on a
stopped trial gives only the cycles completed before the stop.
Unattempted trials have no physical interpretation.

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
PYTHONPATH=src python3 -m scripts.validate_mixed_extremes --sonic --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_mixed_extremes.py
```

Use the [matrix](../../../coverage/index.html#outer) for the applicable
wind controls and the [gas guide](../../../coverage/local.html) for
regions within each retained plume.
