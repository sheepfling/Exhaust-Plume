# Subsonic gas returning around an injector

[Open the 3D cutaway](../../../coverage/gas_return.html#cutaway) ·
[Compare 13 discharges](vehicle.csv) ·
[Coverage roadmap](../../../product_suite_master_plan_v1.md)

An aft-facing nozzle travels at 30 m/s. Air from behind travels at
80 m/s in the same ground direction. In the nozzle frame the air
moves at −50 m/s along the exhaust axis. This separate, steady model
starts at the exit and solves the forward and returning flow together.
The tube has no vehicle attached. It supplies experimental sizes for
selected concentrations and temperature rises. It does not establish a
final plume endpoint.

## What size is the region?

At 10% exhaust by mass all 13 reference regions close on the eight-cell
grid. The 13 nozzle and atmosphere settings give four different uniform
discharges to the precision used in the grouping test. Each retains its
original input, digest and independently checked fluxes. No conical wall
or divergence angle is carried outside a pressure-matched, uniform exit.

| Representative | Forward reach (m) | Back past lip (m) | Outer width (m) | Mean K | Mean Pa | Mean Mach |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| round-64-0/alt-0 | 1.082 | 4.870 | 2.744 | 401.5 | 101028 | 0.0719 |
| round-64-0/pa-101325 | 1.082 | 4.870 | 2.744 | 411.8 | 101034 | 0.0712 |
| round-64-0/alt-5 | 6.144 | 0.355 | 4.122 | 381.5 | 53692 | 0.0791 |
| round-1-0/over | 2.329 | 0.014 | 0.799 | 383.8 | 1254528 | 0.1190 |

Positive x follows the exhaust. Width is twice the largest occupied
radius. The equivalent diameter uses the maximum occupied cross-sectional
area and excludes the tube and gaps. Means weight complete annuli by
volume. For the first setting, 17.18 of the selected 19.80 cubic metres
move back past or toward the exit. The centerline velocity vanishes
0.979 m from the lip. This point differs from the greatest reach of gas
containing at least 10% exhaust. The region at 10 K above ambient still
crosses the back of the domain.

Refining the first setting to 16 cells per exit diameter changes the
10% distances to 1.108 m forward and 4.954 m back, with a width of
2.780 m. At eight cells per diameter, doubling the domain changes the
backward distance to 4.905 m. Doubling the outside diameter of the tube
reduces it to 3.849 m. Varying only the Schmidt number from 0.5 to 1
changes that distance from 2.980 to 7.998 m. This sensitivity dominates
the small grid difference. Neither the reference mixing rate nor the
tube geometry is qualified for a vehicle.

## What is conserved?

One pressure field couples axial and radial mass flux on a staggered
axisymmetric grid. The energy equation transports excess total enthalpy
at unit effective Prandtl number. A second transport equation follows
exhaust mass fraction with a reference Schmidt number of 0.7. The
perfect-gas model uses a common specific heat ratio of 1.4. Static
temperature follows from absolute pressure, density and the local
mixture gas constant. The central stream and opposing air enter on
different faces. The returning annulus leaves through the back plane.

For the reference discharges the three prescribed nozzle fluxes are mass,
advective axial momentum and total enthalpy. Their largest relative
difference from the original nozzle results is below 2 × 10⁻¹³. Pressure
and stress add a separate lip reaction, about −12.8% of the incident
jet momentum flux in the first case. Omitting this term would spoil
the axial momentum budget. The pressure-responsive alternative permits
the inlet mass to change and carries no fixed-discharge claim.

The [field audit](fields.csv) reports the numerical balance residuals,
inlet pressure changes, reactions, extrema and stagnation distances.
It includes local and plane-integrated mass and transport checks. Across
the 113 fields, peak relative residuals for mass, axial momentum and
total energy are below 8 × 10⁻¹¹. This checks the discretized equations.
It cannot establish the accuracy of the pressure, mixing or wall model.

## What was measured?

The [opposed-flow experiments by Elghobashi and colleagues](https://escholarship.org/uc/item/87r5q6wz)
used a confined duct. See the [apparatus, Table 1 and discussion of Figure 2](https://escholarship.org/content/qt87r5q6wz/qt87r5q6wz.pdf#page=5).
The reconstructed duct is 51 mm across and 240 mm long, with a 1.3 mm
opening on a 6.4 mm tube at 180 mm from the opposing inlet. The air
enters at 295 K at either 7.5 or 15 m/s. One injection is CO at 135 m/s
and 295 K. The other is air at 153 m/s and 327 K. The CO gas constant
uses the [NIST molar mass](https://webbook.nist.gov/cgi/cbook.cgi?ID=C630080&Mask=1).
The calculation assumes an ambient pressure of 101325 Pa. Additional
air controls vary speed, temperature and species separately.

At 15 m/s the authors place the cold turn between stations 3.15 and
2.95 duct diameters from the inlet, with the warm jet passing both.
Using their rounded lip position of 3.54 gives distances of 15.30
and 23.15 opening diameters. These are indirect bounds. The velocity
survey did not cover the central fifth of the radius. The small cold
miss on the finest mesh is also smaller than the uncertainty implied
by the rounded station locations.

| Injection at 15 m/s opposition | 4 cells per diameter | 8 | 16 | Interpretation |
| --- | ---: | ---: | ---: | --- |
| CO | 17.294 | 15.741 | 15.285 | Crosses the near bound as the grid changes |
| Warm air | 19.152 | 17.490 | 17.023 | Stops short of the far station on all three grids |

The [station table](stations.csv) reports these penetration distances
and sensitivity trials. Only those two inlet pairs carry a station test.
The reference effective Reynolds number of 38.631 is the median of six
fine-grid fits from the [water study](../opposed_return_v1/README.md).
This is an assumed transport coefficient. Results at 32, 48 and 64
show dependence on this choice. There is no measured calibration for
the hot discharges. Velocity, dilution, temperature, pressure and width
data on both sides of the turn are still needed. Shock interaction,
unsteady recirculation, vehicle wake and combustion are outside the model.

## Geometry and reproduction

The [region table](regions.csv) includes five exhaust thresholds and
seven temperature rises per field. Of 1,356 selections, 741 close within
the grid, 446 intersect a boundary and 169 have no occupied cells.
Temperature thresholds add the selected rise to the individual ambient
temperature. Selections are different queries on one state field. Their
volumes overlap by design and must never be summed. A cell owns its
lower axial and radial faces and the final interval owns its outer face.
There is no fluid state in the tube or outside the domain.

Each nonempty selection exports a solid and a half GLB. A display cap
on a truncated region carries no physical closure claim. The [mesh checks](mesh_checks.json)
cover all 2,374 exports, including winding, paired edges, cell ownership,
color and volume. The 64-sided rings change the volume by less than
0.161%. The JSON and CSV retain the fluid state throughout the grid.

Run these checks from the repository root with the project installed.
Replay rebuilds all inventories from the archived arrays and the original
nozzle controls. The final command also repeats the numerical solves.

```sh
python3 -m scripts.validate_gas_return --replay
node scripts/check_gas_return_meshes.cjs --check
python3 -m scripts.validate_gas_return --check
```

To regenerate, run `python3 -m scripts.validate_gas_return` and then
`node scripts/check_gas_return_meshes.cjs --write`. Review the [moving
vehicle inputs](../../../coverage/vehicle_standard_v1.csv) if a control
changes. All results retain `production_claim_allowed=false`. No complete
endpoint or shock train is added to the main coverage matrix.
