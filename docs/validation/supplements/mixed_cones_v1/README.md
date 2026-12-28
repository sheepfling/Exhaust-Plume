# Two conical nozzles with a longer initial calculation

The original [125-launch comparison](../../../mixed_pressure.md#how-far-does-the-reference-sweep-extend)
identified two cones where the supersonic march encountered a sonic
point before one complete pressure cycle. A later transfer on the
16-ring grid succeeded. The [follow-up plan](protocol.json) asks whether
that improvement survives refinement. These settings were chosen after
the failures were known. They add no coverage credit. The original
diagnoses and the default bulk solutions remain available.

## How far does each region extend?

These examples use 15° cones, γ = 1.4 and an 800 K supply. A pressure
cycle counts as weak when the peak relative pressure departure is at
most 1%. Two consecutive weak cycles end the train. Each 32-ring field
below contains 19 cycles. Distances follow the centerline from the
exit. The other columns describe only gas with at least 10% exhaust
by mass. Temperature and pressure are volume means. Width is the
largest local outer diameter of that gas along the path.

| Cone | Crosswind | Pressure decay | 10% path | Width | Volume | Temperature | Pressure | Max Mach |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [9∶1 at 10 kPa](../../../coverage/local.html#cone-9-15/pa-10000/exhaust/still/extended) | 0 | 13.18 m | 44.52 m | 3.55 m | 269.30 m³ | 358.4 K | 10.00 kPa | 6.48 |
| [9∶1 at 10 kPa](../../../coverage/local.html#cone-9-15/pa-10000/exhaust/cross/extended) | 50 m/s | 11.77 m | 21.76 m | 3.49 m | 111.20 m³ | 361.4 K | 9.99 kPa | 6.48 |
| [4∶1 at 10 km](../../../coverage/local.html#cone-4-15/alt-10/exhaust/still/extended) | 0 | 7.75 m | 24.69 m | 2.02 m | 48.55 m³ | 295.8 K | 26.43 kPa | 5.64 |
| [4∶1 at 10 km](../../../coverage/local.html#cone-4-15/alt-10/exhaust/cross/extended) | 50 m/s | 6.56 m | 11.33 m | 1.99 m | 18.91 m³ | 300.6 K | 26.41 kPa | 5.64 |

The curved 9∶1 field reaches the 10% limit at 20.37 m downstream
and 6.01 m to the side. The 4∶1 field reaches it at 10.55 m and
3.24 m. Dilution continues beyond this level. The outer recovery
paths for still and moving air are 443.97 m and 189.40 m for the
larger cone and 242.46 m and 104.28 m for the smaller cone. The
larger cone reaches 85 K locally. A fixed heat capacity and single
gas phase may be poor approximations there. None of the lengths
is a measured visibility, safety or detection limit.

## Does changing the inlet move the last shock?

The original transfer was at four exit diameters for 9∶1 and three
diameters for 4∶1. The two-dimensional calculation now advances to
1.5 or 2 times those distances. It keeps axial spacing and the
physical downstream buffer fixed at each radial resolution. The
15 trials for each cone include six radial grids at both positions
and independent buffer, axial and downstream step changes. The first
16-ring run reproduces the earlier delayed control exactly.

All [30 pressure trials](trials.csv) reach decay. The 9∶1 count
spans 16–19 cycles, the 4∶1 count 17–19. Both transfers give 19
at 48 and 64 rings. At 32 rings the 9∶1 count drops by one for the
later transfer. Keep the ranges even when reporting the nominal
first transfer. These comparisons isolate a numerical sensitivity.
They do not establish which choice best matches a physical jet.

The [region table](regions.csv) has 124 records. Use a single partition
at a time. The whole plume, core and layer, concentration bands,
cumulative cuts and individual cells have different uses and overlap
with one another. The [cell balances](handoffs.csv) cover 76 pressure
cells and 72 interfaces. The four mass, exhaust, momentum and energy
bounds stay below 1.24 × 10⁻¹¹. The maximum flow balance error across
all pressure grids is below 6.76 × 10⁻¹⁰. These are internal numerical
checks. The [retained inputs and sections](comparison.json) keep the
full trial identities and the digests of the three tables.

Run `python3 -m scripts.validate_mixed_cones --check` to reproduce the
study. Generate a two-wind 3D file with the following command.

```sh
python3 -m scripts.coverage_pockets --setting cone-9-15/pa-10000 \
  --model extended --output build/cone-9.html
```
