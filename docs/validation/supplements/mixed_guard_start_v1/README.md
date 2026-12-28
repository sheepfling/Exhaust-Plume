# Can the longer numerical inlet start from a gradual change of pressure?

[Registered controls](protocol.json) · [Decisions](settings.csv) ·
[Trials](trials.csv) · [Earlier controls](earlier.csv) ·
[Slower starts](repeatability.csv) · [Results](comparison.json)

The [first extension](../mixed_guard_v1/README.md) keeps the original
initial conditions while moving the transfer beyond the last accepted
station. Sometimes the longer inlet calculation stops before it has
a stationary solution. Use the exact transfer distances and repeat
only refusals covered by the [startup study](../mixed_ramp_v1/README.md).
A temperature screen, a local pressure gain or a sonic stop is
insufficient reason for this retry.

During the iteration both directions of contact motion are allowed.
At the requested ambient pressure the inlet must again pass the
forward-flow residual, flux, outlet and local state checks. Iteration,
step and pressure limits stay fixed. Keep the same sequence of 15 trials.
The first two are mandatory. Stop on any later issue.

For every earlier successful trial reached again on its own grid,
compare the complete cell count and the endpoint along each wind path.
After 15 successes, also repeat the 12- and 32-ring primary trials
with 100 startup steps per ring in place of 40. Each comparison must
reproduce the cell count exactly and both distances to within 0.1%. Withhold any failed or
sensitive solution. The
[regions](regions.csv) and [handoffs](handoffs.csv) tables include
accepted results only.

## Results

All five selected catalogue entries remain unresolved. Of 24 attempts,
20 reach pressure decay, including two with a local stagnation pressure
warning. The other four hit the stationary inlet iteration limit.
The fixed and altitude catalogues repeat the same two sea-level
conditions. Each pair gives the same result.

| Mach at exit | Air | Entries | Trials per entry | Reason for withholding |
| ---: | --- | ---: | ---: | --- |
| 1.36 | 101.325 kPa | 2 | 3 | Stationarity residual 0.000103 after 30,000 iterations at 16 rings |
| 1.63 | 101.325 kPa | 2 | 8 | Stationarity residual 0.429 after 30,000 iterations at 24 rings |
| 1.36 | 5 km | 1 | 2 | Local stagnation pressure gain of 1.65% at both positions on 12 rings |

The two trials at 5 km reach 19 cycles. The pressure gain exceeds
the limit, so those cycles cannot supply a supported count or any
gas regions in the size guide. Retain the earlier bulk estimate.
There are no accepted trains in the region or handoff tables.

## Reproduce

Run after the first extension. Omit `--check` to regenerate.

```sh
PYTHONPATH=src python3 -m scripts.validate_guard_start --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_guard_start.py
```
