# Can the stationary solution extend through a second slow region?

[Pressure trials](trials.csv) · [Startup checks](repeatability.csv) ·
[Effect of transfer position](sensitivity.csv) · [Regions](regions.csv) ·
[Cell balances](handoffs.csv) · [All attempts](comparison.json)

At a reservoir pressure 4.6 times ambient, the 64-ring calculation
has a supersonic outlet through the buffer at 3.5 exit diameters.
Downstream it reaches the sonic limit around 3.73 diameters.
Continuing an axially supersonic calculation through that point
would violate its assumptions. Move the end of the stationary
solution to 4.5 diameters, keeping the same outlet tests. Repeat
the full procedure with a later control at six diameters.

The [protocol](protocol.json) includes all three unresolved
[long entrance cases](../sonic_entrance_v1/README.md) before the
[contact checks](../sonic_contact_v1/README.md). Use the same Mach
1 boundary, grid sizes, two-sided startup and stopping criteria.
The stationary domain can contain subsonic flow. It must settle
under the forward operator and must pass the existing balance,
loss and supersonic outlet tests.

Each of ten trials must reach two successive full pressure cycles
within 1% of ambient in every core ring. Repeat 12, 32 and 64 rings
with 100 steps per ring instead of 40 during startup. Also compare
the new 16-ring trial against the earlier late trial. They use the
same 4.5 diameter handoff. In all four comparisons require identical
counts and at most 0.1% difference in distance for every wind.

The sensitivity table compares each grid at the two **different**
transfer positions. It reports the later distance divided by the
earlier one, minus one, and the change in cycle count. Leave both
blank if either trial lacks a usable pressure endpoint.

The [guide](../../../coverage/sonic_face.html#npr-sonic-4.6/50/0.1/pressure-cells/peak_departure/long)
keeps an earlier qualifying pressure solution when one exists.
It gives at most one extended field per wind. All qualifying 32-ring
fields for the present comparison remain in this folder. A successful
calculation is conditional on the numerical choices, gas and mixing
model. The end of the pressure train and the last appreciable exhaust
depend on different thresholds.

## Results

| Reservoir to ambient pressure | Decays out of 13 | Remaining stops |
| ---: | ---: | --- |
| 4.6 | 11 | Iteration limit on both 64-ring runs |
| 4.8 | 10 | Contact at 48 rings and iteration limit on both 64-ring runs |
| 5 | 10 | Iteration limit at 48 rings and on both 64-ring runs |

None qualifies for a new geometry. The region and transfer files
therefore have headings only. Of the 30 grid comparisons across
transfer positions, 25 have two endpoints. The later position
removes at most one cycle. In still air the distance changes by
−3.3724% to +0.0108%. The largest difference is at a ratio of 4.6
on 12 rings. Missing pairs provide no estimate of the sensitivity.

## Reproduce

```sh
PYTHONPATH=src python3 -m scripts.validate_sonic_transfer --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_sonic_transfer.py
```
