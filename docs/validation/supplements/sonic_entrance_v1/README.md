# How far should the Mach 1 entrance extend?

[See the four winds](../../../coverage/sonic_face.html#npr-sonic-4/50/0.1/pressure-cells/peak_departure/long) ·
[Compare gas and size](../../../coverage/sonic_entrance_v1.csv) ·
[All trials](trials.csv) · [Regions](regions.csv) · [Cell transfers](handoffs.csv)

The [original calculation](../sonic_face_v1/README.md) and its
60,000-iteration follow-up left seven of the 30 choked guide sources
without a pressure endpoint. These have reservoir pressures from
3.8 to 5 times ambient. Each has four reference flows in still air
and crosswinds of 1, 5 and 50 m/s.

An axial sonic pocket prevents a purely downstream calculation from
starting there. Extend the entrance where waves may propagate in both
directions from one to three exit diameters. Move the later control
from 1.5 to 4.5 diameters. Keep the same inlet state, buffer length,
axial cell size and 60,000-iteration budget. The [protocol](protocol.json)
requires the full set of ten pressure trials at each setting. Each
must demonstrate two complete cycles in succession with the largest
pressure departure in any ring at most 1% of ambient.

## Reading the comparison

[Each pressure trial](trials.csv) carries the original input hash,
earlier stop and earlier transfer location. [comparison.json](comparison.json)
contains the original long-entrance results, including refusals.
The [separate startup test](../sonic_contact_v1/README.md) keeps
these trials and compares them with two gradual starts on a refused
inlet. The guide uses at most one long-entrance result per wind.
The original sizes and previous tests remain available.

A retained 32-ring calculation must conserve mass, exhaust,
momentum and energy. The last disk of one cell is the first disk
of its successor. In the transfer ledger the first row describes
the first cell, so there is one fewer internal handoff than rows.
The gas regions include the tail after pressure decay. The modeled
extent depends on air intake and on the chosen local exhaust cutoff.
These trials provide estimates under the stated numerical assumptions.
The experiments on early shock spacing do not measure these endpoints.

## Longer entrance results

The 32-ring trials at the four settings below all give 20 cycles.
The other grids and controls show how sensitive the count is. Read
each pair of distances in metres for still air and 50 m/s crosswind.
The 10% path extends to the last section where the local exhaust
mass fraction reaches 10%. Width is the largest diameter at that
cutoff anywhere along the path.

| Reservoir / ambient | Cycles across trials | Pressure end | 10% path | 10% width |
| ---: | ---: | ---: | ---: | ---: |
| 3.8 | 16–20 | 1.69 / 1.30 | 7.88 / 2.97 | 0.612 / 0.588 |
| 4.0 | 16–20 | 1.75 / 1.35 | 8.03 / 3.05 | 0.624 / 0.600 |
| 4.2 | 17–20 | 1.81 / 1.40 | 8.18 / 3.12 | 0.636 / 0.612 |
| 4.4 | 17–20 | 1.86 / 1.45 | 8.32 / 3.20 | 0.647 / 0.624 |

At 4.6, 4.8 and 5 only nine of ten trials reach decay. The 64-ring
trial reaches a sonic limit at 4.6 and stops during iteration at
4.8 and 5. Keep all three out of this table.

## Reproduce

```sh
PYTHONPATH=src python3 -m scripts.validate_sonic_entrance --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_sonic_entrance.py
```
