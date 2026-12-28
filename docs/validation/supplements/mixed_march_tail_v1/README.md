# Extending the last pressure grid

[Initial extension](../mixed_march_v1/README.md) ·
[Protocol](protocol.json) ·
[Pressure coverage](../../../coverage/index.html#outer) ·
[Full-plume guide](../../../full_plumes.md)

Nine cases reached the previous 300,000-step limit on their
64-ring trial alone. The other required checks finished without
a total-pressure warning. The protocol allows up to 900,000 accepted
steps while retaining the same 64-cycle limit, damping, nozzle,
pressure grids and inlet startup. It excludes alternative restarts.

Recompute all ten pressure trials. Check the cycle count at both
75,000 and 300,000 steps on an interrupted trial and preserve the
results of every earlier completed trial. Keep both ends of every
pressure cell. Check mass, exhaust, energy and momentum through the
handoffs. The pressure criterion is two consecutive cycles with
peak departure from ambient at most 1%. A limit on steps or cycles
does not establish pressure decay.

For any complete set requiring a gradual startup, repeat the 12-
and 32-ring checks with the slower inlet. Only a supported result
can supply a conditional plume. Check each resulting field on three
mixing resolutions and carry forward the low temperature, exit,
rarefaction and uniform atmosphere warnings.

All nine 64-ring trials pass both historical checkpoints. They
reach the pressure criterion after 365,911 to 429,149 steps.
Seven end at 20 cycles and two at 21. In total 90 pressure trials
and 18 slower starts reach decay. Across the primary and alternative
grids the count ranges from 16 to 21.

The selected 32-ring calculation gives 20 cycles for each of
18 fields in still air and 50 m/s crosswind. The 360 cell balances
bound relative errors in mass, exhaust, momentum and energy by
1 × 10⁻¹¹. All 18 reach the model's mixing limits. Every field
also contains gas below 6 K. The ideal gas and uniform atmosphere
assumptions make these high-altitude dimensions conditional.

[Settings](settings.csv) · [Pressure trials](trials.csv) ·
[Slower starts](repeatability.csv) · [Cell handoffs](handoffs.csv) ·
[Gas regions](regions.csv) · [Comparison](comparison.json)

From the project root with the package installed, run

```sh
python3 -m scripts.validate_march_tail --check
python3 -m pytest tests/src/validation/test_march_tail.py
```

This checks numerical continuation under unchanged model assumptions.
It cannot establish physical plume lengths at very low gas temperatures.
