# How far should the mixed inlet extend?

[Pressure settings](settings.csv) · [Inlet positions](placements.csv) ·
[Pressure trials](trials.csv) · [Gas regions](regions.csv) ·
[Cell transfers](handoffs.csv) · [Results](comparison.json)

A supersonic march assumes that the flow carries information
downstream. The [parent trials](../mixed_extremes_v1/README.md)
sometimes approach an axial sonic state before completing even one
oscillation. Each [last accepted station](../mixed_extremes_v1/guard_stations.csv)
is a position in the undiluted reference calculation. It gives
neither the end of the shock train nor its location along a bent
plume. No endpoint is assigned to a stopped calculation.

## Which jets were tried?

The [protocol](protocol.json) records the earlier results available at
selection. Include launches whose only failure to reach decay is a
first-cycle axial sonic stop. Omit jets that already pass below
100 K in any such trial. At these temperatures the constant-property
gas assumption warrants separate review. The temperature screen
cannot establish the validity of a warmer result.

Write the nominal inlet length as L in exit diameters. Round the
farthest accepted station of the stopped trials up to a multiple
of L/2. Try transfers another L/2 and L downstream of that multiple.
For example, the Mach 2 nozzle at 5 km has L = 2. The last accepted
disk on 32 rings is at 4.64 diameters. The new transfers are at
6 and 7 diameters.

The same stationary two-dimensional calculation can accommodate a
local subsonic pocket. It must regain forward supersonic flow through
the transfer and outlet buffer before starting the downstream march.
The longer calculation retains the original mesh spacing, exit and
ambient conditions, pressure damping, flux checks, stationarity
tolerance and limit on iterations.

## Counting and rejection

Run both 12-ring calculations. Continue only after success at both
positions. Each later failure stops the trial sequence. Compare
six radial resolutions at each position, plus a wider outlet buffer,
finer axial resolution and half the marching step at the first
position. All 15 trials must retain the pressure and conservation
checks and complete two successive cycles with every ring within 1%
of ambient. Only then reconstruct fields from the 32-ring calculation
at the first position. Verify the geometry and gas in both winds.
The original screen stays unchanged. Use this as sensitivity evidence
only. The position rule was designed after inspecting the failed runs.

## What happened?

Seven settings entered the longer inlet check. Of 42 trials, 35
reached the pressure threshold. Two of those exceeded the total
pressure allowance. Four trials stopped at a reversing contact,
two lost a valid volume and one reached the axial sonic limit.
No setting passed the full set of checks. The two ranges include
some equivalent nozzle conditions. The count refers to catalogue
entries, without assuming they are independent measurements.

The Mach 2 jet at 5 km passed eleven checks, including both 32-ring
positions. With a 6 D transfer and 48 rings the reference flow
completed one cycle and reached the sonic limit at 10.06 D.
The 7 D case at 48 rings was never tested. This example shows why
a coarse pass cannot supply the final cycle count. Neither the
earlier first-cycle stop at 4.64 D nor the later 10.06 D stop is
a plume dimension.

## Reproduce

Run these commands after the parent pressure study. Omit `--check`
to regenerate the tables.

```sh
PYTHONPATH=src python3 -m scripts.validate_mixed_guard --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_mixed_guard.py
```
