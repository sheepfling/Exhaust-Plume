# Wind from ahead, across and behind

[Interactive sweep](../../../coverage/wind_angles.html) ·
[Set wind and vehicle motion](../../../coverage/overview.html#velocity) ·
[Full-plume guide](../../../full_plumes.md#change-the-wind-direction-at-a-fixed-ground-speed) ·
[Coverage matrix](../../../coverage/index.html#opposed)

The jet points aft along +X. The vehicle moves forward along −X at
speed V. Ground wind at speed W from a bearing θ relative to the
nose gives the nozzle-frame air velocity

$$
(u,v,w) = (V+W\cos\theta, W\sin\theta, 0).
$$

At the nose (0°) the wind follows the exhaust. At the tail (180°)
the sign depends on V − W. The wind can oppose the jet only for
W > V and angles beyond arccos(−V/W). With V = 30 m/s and
W = 100 m/s this change occurs at 107.46°. An axial sign change
alone cannot establish where the gas will turn. The other half
of the circle is a reflection in this model. The velocity components
are evaluated with exact zeros on the axes.

## Ahead, across and behind

The [three linked 3D views](../../../coverage/wind_models.html)
share a camera and color range. The [export guide](../../../full_plumes.md#rotate-the-same-plume-in-three-wind-directions)
explains how to include custom inputs and save GLBs.

Use [the three principal directions](cardinal_winds.csv) for a
216-row comparison across all nine sources and eight speed pairs.
Each row includes the maximum section diameter, end coordinates,
volume and volume means of temperature, pressure, density, speed,
Mach number and exhaust mass fraction. The `ten_` values describe
the gas containing at least 10% exhaust by mass. The `retained_`
values describe all computed gas, including the dilute tail.

| Wind from | Full mixing endpoint | Only the 10% region closes | Open at 10% | No field |
| --- | ---: | ---: | ---: | ---: |
| Ahead | 71 | 0 | 0 | 1 |
| Across | 70 | 0 | 0 | 2 |
| Behind | 18 | 15 | 39 | 0 |

`ten_measured_m` is distance along the modeled centerline. It
remains available at a forward cut. Use `ten_length_m` to exclude
such cuts when the contour is still open. Use `final_length_m`
for the final mixing endpoint. An empty value is unknown. A closed
10% region can occur before the end of the forward calculation.

The three refusals all involve the subsonic 64∶1 exit in 101,325 Pa
air and 100 m/s ground wind. The 130 m/s following stream exceeds
the supported range. Both crosswinds fail disk separation. Among
the 48 pressure trains for each direction, the only three cuts before
decay occur at −100 m/s axial air with a stationary nozzle. The
9∶1 cone, the wide 64∶1 nozzle at 40 km and the 4∶1 mixed inlet
retain respectively 16, 14 and 15 whole pressure cycles.

At the wide 40 km exit with 30 m/s vehicle speed, 100 m/s ground
wind and a [130° bearing](../../../coverage/wind_angles.html#wide-64-3.85147/alt-40/30/100/130/2/turn/end_m/gas),
the two radii at the first distinct rim of the outermost band
differ by only 78 nm. Storing both as 32-bit values shifts the
contact downstream by one station. The preview retries at 64 bits
when a band changes support, then rechecks its contact disks, rim
errors and separation. The small difference concerns numerical
representation. It has no experimental significance.

## What is counted

The [protocol](protocol.json) fixes nine sources, two vehicle
speeds and four ground wind speeds. For each speed pair the
underexpanded 9∶1 round nozzle contributes 181 angles and the
eight other settings contribute 37 each. That gives 3,816 bearings.
The 4∶1 sea-level case uses the conditional mixed pressure inlet.
At a given source every calculation uses the same pressure history.
A wind changes the mapping of that history onto distance and the
entrainment of surrounding gas. Pressure feedback is omitted.

The sweep finds 3,068 full mixing endpoints and 709 partial
plumes. In 39 directions no one-way geometry is supported. The
10% region closes in 3,300 directions. Of the 1,217 attempted
turns, 551 reach the final mixing conditions. In 458 of these the
centerline actually turns back. In the other 93 mixing finishes
first. The remaining attempts stop at a section overlap (424) or
a risk of reverse flow in a ring (242).

There are 2,928 directions with a pressure train. The primary
grid reaches decay before the wind cut in 2,836. All ten pressure
trials do so in 2,818. The [handoff table](handoffs.csv) counts
51,332 complete cycles across the forward and turning calculations
together. A cycle can appear once on each path. These totals give
each sampled angle equal weight. They are not probabilities for
a real distribution of winds.

The [case table](cases.csv) contains one forward calculation at
each bearing and an additional attempt where the axial component
opposes the jet and a transverse component is present. Match on
`setting`, `vehicle_mps`, `wind_mps`, `from_deg` and `path`.
Use the accepted turn when available to count each bearing once.
The table preserves the forward result either way.

- `retained_m` is the distance along the center of the calculated
  field. `final_length_m` requires local exhaust fraction at most
  1%, temperature within 10 K of ambient and velocity within
  20 m/s of ambient on every occupied ring.
- `ten_open` indicates gas containing at least 10% exhaust at
  the last disk. A forward cut can leave this contour open while
  all pressure cells are complete. A refused field carries no length.
- `retained_cells` counts complete pressure cycles. Zero means a
  matched or subsonic control. A blank means no resolved count.
  The primary pressure endpoint is distinct from the range across
  all checks. The latter is available only if every trial reaches
  decay inside its own retained domain.
- The [handoffs](handoffs.csv) give the mass, exhaust flow,
  momentum, energy, pressure departures and section indices for
  complete cycles. Any unfinished pressure interval is recorded
  separately in the viewer. The region inventory and geometry
  downloads use the same selected wind.

## Checks and use

Every exact overlap with an existing signed wind is compared with
the [standard](../../../coverage/counterflow_cases_v1.csv) or
[conditional](../signed_inlets_v1/cases.csv) calculation, including
the original grid labels, counts and pressure distances. There are
eight repeated controls per source. Check the full inventory and
the transfers between cycles to 10⁻⁷ relative. Check the geometry,
closed faces and the volumes of the colored solids in the
[mesh report](../../../coverage/wind_angle_meshes_v1.json).

There are 3,777 forward fields and 551 admitted turns. The mesh
check opens all 17,312 GLBs for the two partitions and two cuts of
these 4,328 fields. It compares 96,104 shared cell faces, including
the boundary with a partial cell when present. The largest relative
volume difference from a gas region is 0.434% or less. The two
partitions agree on full geometry volume to within 7 × 10⁻¹⁴
relative. Refused solutions have no mesh.

From the project root with the package and test dependencies installed,
run

```sh
python3 -m scripts.coverage_wind_angles --check
python3 -m scripts.coverage_wind_models --output docs/coverage/wind_models.html --check
node scripts/check_counterflow_meshes.cjs --angles --check
python3 -m pytest tests/src/validation/test_wind_angles.py tests/src/validation/test_sweep_wind.py
```

Use the [custom sweep](../../../full_plumes.md#sweep-your-own-nozzle-and-wind-speeds)
for other continuum inputs and speeds. Its results are
separate from this reference set.

These are steady illustrative fields. The model excludes body contact,
the vehicle wake and returning flow in direct opposition. The
[water-jet measurements](../../../coverage/counter_profiles.html)
show limitations even before the forward cut. A successful balance
or mesh check cannot establish the physical reach of the plume.
