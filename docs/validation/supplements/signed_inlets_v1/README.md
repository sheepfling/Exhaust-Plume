# Opposing and following wind with conditional pressure inlets

[Compare wind directions](../../../coverage/signed_inlets.html) ·
[Standard pressure calculation](../../../coverage/counterflow.html) ·
[Wind from a moving vehicle](../wind_angles_v1/README.md) ·
[Master matrix](../../../coverage/index.html#opposed)

The [protocol](protocol.json) fixes the velocity components and
accounting rules before running the comparison. Each input has a
separate pressure history from the standard calculation. An alternative
inlet may support a repeated pressure train where the standard
calculation gives only a bulk estimate. Both remain visible.

## Wind and length

The positive axial direction points out of the nozzle. Positive air
velocity follows the exhaust. Negative air velocity opposes it. For
each eligible source use 0, ±10, ±25, ±50 and ±100 m/s along this axis,
with 0 and 50 m/s across it. Keep the still, crosswind, following and
diagonal 50 m/s controls from the [four winds](../inlet_winds_v1/README.md).

Each of the four negative speeds with a crosswind also has a second
calculation that attempts to follow the turn. Require completion of
pressure transfer before turning, forward motion on each occupied
ring and sections without overlap. When any of these tests fails,
the attempted turn has no geometry or terminal length. The forward
alternative stays available. The model never assigns a returning
branch to a directly opposed flow.

For the round 4∶1 nozzle at 101,325 Pa and 300 K, the alternative
32-ring field has 16 cells in still air. They end at 3.79 m. With
50 m/s following, they end at 3.90 m. With 50 m/s opposing, they
end at 3.69 m. At 100 m/s opposing there is a forward cut during
cell 16. Report 15 complete cycles, one partial region and no
decay distance. This example assumes attached discharge from an
overexpanded nozzle.

## What the 232 alternatives cover

All 232 settings support all 18 forward calculations. Of the 928
additional turn attempts, 464 reach the mixing limits. The remaining
464 fail on overlap (280) or a turn before pressure transfer (184).
Together the 4,640 retained fields have 81,093 complete cells.
The largest relative error at a completed handoff is below 10⁻¹⁰
for mass, exhaust, momentum and energy.

| Air against the jet (m/s) | Direct 10% contours closed | Direct decay on primary grid | Direct decay on all grids | Decay on all grids with 50 m/s across, forward only | Turns completed |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 232 | 232 | 232 | 232 | 232 |
| 25 | 207 | 232 | 232 | 232 | 232 |
| 50 | 0 | 232 | 232 | 175 | 0 |
| 100 | 0 | 28 | 21 | 0 | 0 |

Every column uses the same 232 settings. Only the final column
tries to continue a turn. At 50 m/s against and across, the primary
pressure grid fits in 190 forward fields. The remaining 42 stop
during the train. With no transverse wind the primary grid fits in
all 232. A complete pressure calculation often leaves the size of
the concentrated gas uncertain.

Of the 4,640 fields, 4,140 reach decay on every trial and 22 reach
it on the primary grid with at least one other trial incomplete.
The remaining 478 end before primary decay. In 475 of those a
separate region holds gas from an unfinished cell. In three, the
last retained disk is already a completed face. The calculation
retains no gas from the next cycle. This happens at 100 m/s
against the jet in the [25∶1 bell at 25 km](../../../coverage/signed_inlets.html#bell-25-5.16737/alt-25/100/2/0/cut/0/same)
after 14 cycles and the 15° cone with area ratio 4 at 5 km after
15 cycles. With 50 m/s across as well, the parallel 25∶1 nozzle
at 15 km ends after eight. In each case `shock_end_m` stays blank.
See `last_cell_end_m` and `partial_cell` in the
[wind comparison](../../../coverage/wind_sizes_v1.csv).

The [axial check](../../../coverage/signed_inlet_balance_v1.json)
compares the continuous calculation with 2,088 stored straight fields.
The [profile check](../../../coverage/signed_inlet_profiles_v1.json)
uses three additional air speeds per inlet and compares 24,360
gas samples with independently evaluated solver sections.
The [mesh check](../../../coverage/signed_inlet_meshes_v1.json)
compares four exports per field, with full and cutaway geometry
for gas bands and pressure cells. Across 18,560 exports the largest
relative volume difference from a numerical region is just under
0.45%. That difference measures the mesh approximation only.

## Files and checks

- [Cases](cases.csv) gives 18 forward paths and four turn attempts
  per setting. Join on setting, axial and transverse velocity and
  the oblique turn flag. The retained length measures only the
  calculated part. The final length requires all three local
  mixing limits. An open 10% contour reaches the last disk.
- [Regions](regions.csv) includes the retained volume, core and layer,
  individual pressure cells, any unfinished part of the core, four
  concentration contours and nonoverlapping concentration bands.
  Join to cases on `input_sha256`. For a total use the five `band`
  rows or the `core` and `layer` rows. Do not add the nested
  `minimum` regions. A true `touches_last_section` on a minimum
  means gas at that concentration reaches the final disk. A
  `remainder` has gas properties but is not a completed pressure
  cycle. Refused turns contribute no gas regions.
- [Pressure](pressure.csv) gives the uncoupled history and the
  projected endpoint of each trial for each velocity. A blank
  omits an unconfirmed endpoint. Each trial keeps its own
  discharge and ring count. Report a range only if all checks
  fit inside their respective domains.
- [Handoffs](handoffs.csv) gives the locations and fluxes across
  each completed cycle. Check mass, exhaust, momentum and energy
  to 10⁻⁷ relative, including entrained air. Require the last
  outlet disk of each cycle to be the first disk of the next.
- The [mesh report](../../../coverage/signed_inlet_meshes_v1.json)
  checks the region solids for the retained fields. Open the
  viewer to save measurements, section geometry and colored GLBs.
  A cap at the end of an interrupted mesh closes the solid for
  rendering. It cannot establish where the gas stops.

Run from the project root after the four-wind study

```sh
python3 -m scripts.coverage_signed_inlets --check
node scripts/check_counterflow_meshes.cjs --inlets --check
node scripts/check_axial_balance.cjs --inlets --check
python3 -m scripts.validate_axial_profiles --inlets --check
python3 -m scripts.coverage_wind_sizes --check
python3 -m pytest tests/src/validation/test_signed_inlets.py
```

These estimates use the same gas, uniform atmosphere, local mixing
profile and pressure criterion as the parent calculation. Temperature,
exit and length warnings carry forward. Wind changes how pressure
cycles occupy space. The model omits feedback from a vehicle, wake
or opposing flow into the nozzle. The [water-jet comparisons](../../../coverage/counter_profiles.html)
show why even the forward region needs physical checks.
