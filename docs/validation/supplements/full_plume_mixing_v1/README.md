# Full-plume mixing comparison

[Inspect the profiles](../../../coverage/mixing.html) · [Protocol](protocol.json) ·
[Model inputs, scores and samples](comparison.json)

This diagnostic asks how well a circular plume with a growing mixed layer
represents two pressure-matched air jets. The [protocol](protocol.json) was
recorded in `b8c2375c` before scoring. It lists the data already inspected.
Neither survey is a blind acceptance test. The ideal exit, shear coefficient,
development law and concentration rule stay fixed across both nozzles.
No observation sets the end of a plume.

## Measurement coordinates

- For the Mach 2.22 case we use the [NASA Glenn Eggers tables](https://www.grc.nasa.gov/WWW/wind/valid/axinoz/axinoz.html)
  from [NASA TN D-3601](https://ntrs.nasa.gov/citations/19660027743).
  The exit radius is 0.5035 in. Ambient pressure is 14.7 psia. Reservoir
  and ambient temperatures are both 525 °R. The measured normalization
  uses 1,765 ft/s and 0.1501 lbm/ft³. We keep 30 axial stations and all
  919 radial entries, including repeated radii, in source order. The
  half-speed radius is the outermost edge whose axial speed is at least
  half the modeled axial speed on the centerline. The ideal exit lacks
  the measured boundary layer. Local errors there exceed one exit speed.
- The transfer case uses the SMC020 nozzle at setpoint 2001 from
  [NASA THX5](https://ntrs.nasa.gov/citations/20205007269). We use the
  50.8 mm diameter and nominal Mach 2, 776.85 kPa and 520 K conditions
  in [NASA/TM-20205007269, Table 2](https://ntrs.nasa.gov/api/citations/20205007269/downloads/TM-20205007269.pdf#page=27).
  The first Raman ambient temperature reference is 280.3521 K. At
  1, 2, 4, 6, 8, 10, 12, 16 and 20 diameters downstream, the comparison
  uses all 97 temperature and 97 density observations. For axial velocity
  it uses the nearest measured PIV plane to each survey, with its actual
  downstream coordinate and absolute transverse distance. The largest
  plane offset is below 0.013 diameters. All 2,196 rows have positive
  sample counts.

In both calculations, the nominal Mach number determines the area ratio
and ideal total-to-ambient pressure ratio at γ = 1.4. This determines
reservoir pressure for Eggers and ambient pressure for THX5. The reported
ambient density is separate from the ideal-gas calculation. Each case
uses 1,601 tail stations and the [same point-query rules](../../../full_plumes.md)
as the exported regions. For comparison only, observations outside the
represented jet see stationary ambient air. All points contribute equally,
including the 1,015 PIV and two Raman points per field outside the radial
model. The score is the square root of the mean squared model-minus-data
difference in each channel. The report also includes signed mean and
maximum absolute errors.

## Root mean square errors

| Survey and quantity | Points | Uniform | 16 rings | 32 rings | 64 rings |
| --- | ---: | ---: | ---: | ---: | ---: |
| Eggers centerline speed / exit speed | 30 | 0.30065 | 0.08011 | 0.08011 | 0.08011 |
| Eggers half-speed radius / exit radius | 30 | 3.92157 | 0.72106 | 0.48096 | 0.54742 |
| Eggers local speed / exit speed | 919 | 0.22509 | 0.09295 | 0.08947 | 0.08889 |
| Eggers local speed / centerline speed | 919 | 0.44811 | 0.11463 | 0.10809 | 0.10598 |
| Eggers ρu, normalized | 919 | 0.22135 | 0.10316 | 0.10006 | 0.09910 |
| Eggers ρur, normalized | 919 | 0.23907 | 0.10664 | 0.10222 | 0.10095 |
| Eggers ρu²r, normalized | 919 | 0.20550 | 0.10575 | 0.10187 | 0.10006 |
| THX5 axial speed, m/s | 2,196 | 111.28 | 32.14 | 30.58 | 30.15 |
| THX5 temperature, K | 97 | 23.40 | 12.46 | 12.11 | 12.12 |
| THX5 density, kg/m³ | 97 | 0.07112 | 0.04989 | 0.04848 | 0.04876 |

The 32-ring model reduces all ten errors compared with a uniform layer.
The half-speed radius changes nonmonotonically with refinement. The
largest THX5 speed and temperature errors remain 162.51 m/s and 47.52 K.
No pointwise uncertainty or quantitative provider acceptance is asserted.
These tests cover nearby mean flow in still air. They do not test the 1%
endpoint, crosswind, curved shock surfaces, chemistry or weakly collisional
expansion.

## Reproduce offline

Run these commands from the repository root with the project installed.

```sh
python3 -m scripts.validate_mixing_profiles --check
python3 -m pytest -q tests/src/validation/test_mixing_profiles.py
```

The loaders verify [Eggers](../../nasa_eggers_mach222_validation_candidate_v1.json)
and [THX5](../../nasa_thx5_mach2_2001_validation_v1.json) archive and
member digests. See the [source rights audit](../../source_rights_audit_v1.md).
Run the first command without `--check` to regenerate both the chart and
comparison report.
