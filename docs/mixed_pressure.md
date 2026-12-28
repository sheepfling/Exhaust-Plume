# Pressure cells through a subsonic pocket

[Coverage matrix](product_suite_master_plan_v1.md) · [Sizing guide](full_plumes.md) ·
[Original pressure limits](coverage/pressure_limits.html) · [Measurements](coverage/thx5.html#1664/pressure_ratio) ·
[Compare both pressure calculations](coverage/mixed.html) ·
[Off-axis surveys](coverage/radial.html)

A supersonic jet can develop a region where the axial velocity is
less than the local sound speed. The usual downstream calculation
cannot cross that region. A shock can influence the incoming gas
there. The optional calculation solves a short region in two spatial
dimensions, including the shape of the outer contact. It switches
to downstream marching only if the entire disk and a further buffer
are axially supersonic.

This is an **experimental alternative** for a circular supersonic
discharge or a choked converging nozzle in continuum air. The pocket is in the undiluted
reference jet. The separate mixing and wind model erodes and bends
that jet. It cannot predict a different shock pattern on the two sides
of a bend. Results from this calculation stay separate from the
atlas's standard pressure trials.

## Compare the same nozzle with and without this calculation

Open the [4∶1 parallel nozzle](coverage/pairs.html#round-4-0/pa-101325/0.1?pressure=mixed).
The standard pressure grids disagree. **Experimental pressure** solves
the entrance differently. Choose **See pressure cells** to inspect
the 16 cycles of the retained field, or **Trial results** to see
the spread across the ten calculations. The experimental entrance
can remain supersonic throughout, as it does for this example.

At an exit diameter of 0.2257 m the air is at 101,325 Pa and 300 K.
The reservoir is at 2.0265 MPa and 800 K, with γ = 1.4. Width means
the largest diameter normal to the path. Temperatures are volume
means over gas with at least 10% exhaust by mass.

| Wind | Pressure path, 14–18 cycles | 10% path × width | 10% mean | Whole path × width |
| --- | ---: | ---: | ---: | ---: |
| Still | 3.53–4.04 m | 15.26 × 1.20 m | 363 K | 149.94 × 55.14 m |
| 50 m/s | 3.07–3.47 m | 6.90 × 1.18 m | 368 K | 66.75 × 11.19 m |

In wind the 10% region ends 6.36 m along the nozzle axis and 2.10 m
downwind. At this setting the bulk and experimental treatments give
the same 10% path to the precision shown. They differ in the core.
Only the experimental calculation here supplies individual cycles.
The near-field measurements below test different, smaller nozzles.

### How much does changing the reservoir temperature matter?

Keep the same [4∶1 nozzle](coverage/pairs.html#round-4-0/pa-101325/0.1?pressure=mixed),
pressure, γ, throat area and ambient temperature. On the 32-ring field
the pressure train has 16 cells at all three temperatures. The ten trials
give 14–18 cells at each temperature. The higher exit speed coincides
with a lower mass flow. The gas containing at least 10% exhaust occupies
a shorter and narrower region, even though its mean temperature rises.

| Reservoir | Mass flow | Exit speed | Wind | Pressure path | 10% path × width | Mean T | Mean Mach |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 K | 36.63 kg/s | 798 m/s | Still | 4.09 m | 19.03 × 1.44 m | 322 K | 0.317 |
| 500 K | 36.63 kg/s | 798 m/s | 50 m/s | 3.55 m | 8.05 × 1.39 m | 323 K | 0.370 |
| 800 K | 28.96 kg/s | 1,009 m/s | Still | 3.79 m | 15.26 × 1.20 m | 363 K | 0.384 |
| 800 K | 28.96 kg/s | 1,009 m/s | 50 m/s | 3.28 m | 6.90 × 1.18 m | 368 K | 0.437 |
| 1,500 K | 21.15 kg/s | 1,382 m/s | Still | 3.42 m | 11.43 × 0.98 m | 463 K | 0.479 |
| 1,500 K | 21.15 kg/s | 1,382 m/s | 50 m/s | 2.93 m | 5.62 × 0.97 m | 476 K | 0.531 |

All means are volume averages within the 10% region. Static pressure
averages 101.30–101.33 kPa there. Large pressure variations near the
axis occupy relatively little volume. The exit pressure is 60.36 kPa
against 101.325 kPa outside. The nozzle is overexpanded. These results
assume full discharge across the circular exit and do not resolve
separation inside the nozzle.

For the rest of the [three-temperature comparison](coverage/supply.html),
keep γ and the ambient conditions fixed. Restricting the data to cases
without a warning leaves 79 settings. In each wind, dilution sets the
full length in all 79 at 500 and 800 K. Temperature sets it in 76 of
79 at 1,500 K. Check the individual crossing distances for the
[reference case](coverage/mixed_limits_v1.csv),
[other gases](validation/supplements/mixed_supplies_v1/mixing_limits.csv)
and [other temperatures](validation/supplements/mixed_temperatures_v1/mixing_limits.csv).
The [master roadmap](product_suite_master_plan_v1.md) gives the medians.

### What does the experimental sweep cover?

The [comparison table](coverage/mixed_comparison_v1.csv) pairs the
two calculations for 397 selected launches at each of three reservoir
temperatures and two winds. All use a 0.01 m² throat and a 2.0265 MPa
reservoir. At 800 K the reference γ = 1.4 supply has 125 launches. The
[other supplies](validation/supplements/mixed_supplies_v1/README.md)
have 136 apiece at γ = 1.2 and γ = 1.67. Repeat those same operating
points at [500 and 1,500 K](validation/supplements/mixed_temperatures_v1/README.md).
The [temperature table](coverage/mixed_temperatures_v1.csv) keeps
the gas, geometry, atmosphere and wind fixed. Exit pressure ranges from
one quarter to four times ambient. A parallel, pressure-matched exit
is excluded. Each row links to the corresponding case. The
[coverage matrix](product_suite_master_plan_v1.md#where-does-the-experimental-pressure-model-give-a-train)
counts experimental outcomes separately.

- The [protocol](validation/supplements/mixed_start_v1/protocol.json)
  sets the handoff distance in exit diameters to the nearest integer
  to √(M² − 1), with a minimum of one. M is the discharge Mach number
  on the standard grid. A further half of this distance tests the
  outlet. The location is a numerical choice.
- The [pressure trials](coverage/mixed_trials_v1.csv) use 12, 16,
  24, 32, 48 and 64 rings. Four more 16-ring trials delay the handoff
  by 50%, double the buffer, double the axial resolution and halve
  the downstream step, one at a time. Every trial must reach decay
  and pass the conservation and total pressure checks. A local
  stagnation pressure gain above 1% withholds the experimental field.
- Couple the 32-ring solution to each wind independently. Keep a
  field only when the aligned 32-, 64- and 128-ring mixing grids
  all give a complete plume without overlap. Inspect the
  [regions](coverage/mixed_regions_v1.csv),
  [cell balances](coverage/mixed_handoffs_v1.csv) and
  [closed meshes](coverage/mixed_meshes_v1.json).
- **Run this setting and save the full gas field** reproduces the
  selected field. The ranges come from the full study. To repeat
  the 1,250 reference pressure trials and their wind cases, run
  `python3 -m scripts.coverage_mixed --check`. To repeat the 2,720 trials
  for the two other supplies, run
  `python3 -m scripts.coverage_mixed_supplies --check`. Use
  `python3 -m scripts.coverage_mixed_supplies --temperatures --check`
  for the remaining 7,940 trials.

### How far does the reference sweep extend?

For γ = 1.4 at 800 K, 1,247 of 1,250 trials reach pressure decay.
The 9∶1 cone at 10 kPa hits the axial sonic guard at 64 rings.
The 4∶1 cone at 10 km hits it at 48 and 64 rings. Both settings
keep their standard bulk fields. A [separate longer inlet
study](validation/supplements/mixed_cones_v1/README.md) reaches
decay in all 30 trials. The 48- and 64-ring solutions give 19 cycles
with either transfer position on each cone. This follow-up leaves
the original comparison and its counts unchanged.

The other 123 settings give the
following ranges over 123 straight and 123 curved plumes. Each
column gives the minimum, median and maximum of one quantity.
The extremes need not occur on the same nozzle.

| Quantity in the 32-ring fields | Still | Crosswind at 50 m/s |
| --- | ---: | ---: |
| Last weak cycle, m along path | 1.13 / 11.01 / 73.02 | 0.84 / 9.52 / 65.68 |
| ≥ 10% path, m | 6.95 / 35.47 / 231.78 | 2.42 / 16.51 / 115.93 |
| ≥ 10% largest diameter, m | 0.54 / 2.93 / 19.14 | 0.51 / 2.88 / 18.89 |
| ≥ 10% axial reach, m | 6.95 / 35.47 / 231.78 | 2.04 / 15.45 / 109.35 |
| ≥ 10% drift, m | 0 / 0 / 0 | 1.05 / 4.62 / 30.50 |
| ≥ 10% mean temperature, K | 287 / 356 / 373 | 291 / 358 / 381 |
| ≥ 10% mean Mach | 0.249 / 0.457 / 0.524 | 0.292 / 0.513 / 0.583 |
| ≥ 10% mean static pressure, kPa | 0.277 / 12.04 / 792.30 | 0.277 / 12.04 / 792.29 |
| Whole path, m | 66.94 / 349.18 / 2,338.79 | 34.81 / 148.90 / 970.86 |
| Whole largest diameter, m | 24.56 / 128.59 / 863.17 | 4.01 / 27.63 / 195.57 |

The gas means weight each region by volume. The whole path includes
very dilute gas and assumes spatially uniform air. Long extrapolations
can cross distances where real atmospheric conditions change. Nozzle
choices and sampled pressures determine these medians. They are not
an estimate of how often any plume will occur.

Of the 246 fields, 156 have only a bulk adjustment in the standard
guide. In the other 90 the median absolute change in pressure distance
is 2.93% relative to the standard solution. The largest is 7.98%.
The change in 10% path stays below 0.001% in all 246 comparisons.
Both calculations use the same air uptake model. The
[gas measurements](validation/supplements/helium_jet_v1/README.md)
are a separate test of this assumption.

There are 12–19 cycles per selected plume, 4,184 cycles and 3,938
transfers between consecutive cells. The largest relative error bound
on mass, exhaust flow, momentum or energy at the cells is below
9.37 × 10⁻¹¹. All 984 full and cutaway GLBs pass the mesh checks.
The largest volume error among 11,320 meshes is below 0.367%.

## Try the 50.8 mm overexpanded nozzle

Use the [16-ring example](../fixtures/products/visual_mixed_v1.json)
for the pressure-colored solids. Its nominal conditions come from
[THX5 point 1664](validation/supplements/nasa_thx5_survey_v1/README.md).
The trial uses one exit diameter for the handoff and half a diameter
of buffer. The Mach 1.63 nozzle has a uniform parallel discharge.
Choose **Shock train** and select any cell in the inspector. Choose
**Full plume** for the downstream mixing geometry.

```sh
exhaust-plume-visualize --full --config fixtures/products/visual_mixed_v1.json \
  --split-regions --channel pressure --summary --output-dir pocket-still
exhaust-plume-visualize --full --config fixtures/products/visual_mixed_v1.json \
  --crosswind 50 0 --split-regions --channel pressure --summary --output-dir pocket-wind
```

| Model output | Still air | 50 m/s transverse wind |
| --- | ---: | ---: |
| Pressure cycles, one grid | 18 | 18 |
| End of the last weak cycle along the path | 0.531 m | 0.396 m |
| Path to 10% local exhaust | 2.962 m | 1.042 m |
| Maximum width of that region | 0.229 m | 0.217 m |
| Volume mean temperature in that region | 341 K | 347 K |
| Path to all three mixing thresholds | 28.607 m | 14.877 m |
| Maximum width of the full retained gas | 10.499 m | 1.715 m |

The longest path includes dilute gas. The threshold requires every
ring after core transfer to be at or below 1% exhaust and within
10 K and 20 m/s of the surrounding air. The 50 m/s case is a modeled
extension of the inputs. The measurements are in still air. Cell
count and decay distance depend on resolution and the uncalibrated
loss model.

The first case falls to axial Mach 0.747 before recovering. Axial
Mach is at least 1.149 throughout the handoff and outlet buffer.
The first cycle spans the switch. The 18 complete cycles share 17
internal boundaries. Look in `visual_full.json` under `radial_checks`,
`cell_balances` and `gas_audit` for the checks. The output also has
`visual_full_regions.csv`, the native arrays in `visual_full.npz`,
whole and cutaway GLBs and two offline HTML inspectors.

Use `--mixed-start 1 .5` on another suitable full-plume input.
`--pressure-grids 24 12 16 32` explicitly replaces its radial grids.
The first grid supplies the field. Every additional grid must reach
decay before a complete train is reported. Without this option
the input keeps all of its grids. The short two-dimensional domain
is much more expensive at high resolution than an ordinary march.
A change of exit diameter or upstream conditions triggers a new
solution when applied in the command line.

## Apply the nozzle state at Mach 1

For an underexpanded converging exit, `--mixed-start` places the
uniform sonic discharge on the first face of a steady finite volume
calculation. Specify only the handoff and buffer distances in exit
diameters. The gas expands inside the domain. There is no prescribed
drop in exit density. A divergent nozzle keeps its supersonic discharge.
The two cases use the same stationarity, flux and outlet tests.
`--sonic-start` selects a separate initial expansion. The options
cannot be combined.

An example with a 38 mm opening, dry air at 303.15 K and reservoir to
ambient pressure ratio 3.67 reproduces the direct 32-ring calculation.
It has no matching measured spacing. Change the wind to `--crosswind 50 0`
for the companion field. The cold-jet fixture uses the spacing study’s
crossflow coefficient of 0.3. The warmer size guide uses 1.0, which
increases the modeled air uptake in wind. The upstream pressure model
remains axisymmetric.

```sh
exhaust-plume-visualize --full --config fixtures/products/visual_sonic_face_v1.json \
  --crosswind 0 0 --split-regions --channel pressure --summary \
  --output-dir direct-sonic
```

The displayed cells include the inlet and continue across the handoff.
The count of sonic or slower sections inside the entrance excludes
the imposed Mach 1 face. The buffer tests the flow through the
outlet and adds no gas to the downstream inventory. If the equations
fail to settle or the handoff remains subsonic, the direct field is
withheld. A calculation stopped by the step, space or cell budget
has no estimated decay or mixing endpoint.

[Compare the direct inlet with the original gas regions](coverage/sonic_face.html)
and check the [pressure trials and measurements](validation/supplements/sonic_face_v1/README.md).
The [registered comparison](validation/supplements/sonic_face_v1/protocol.json)
adds five radial grids and four sensitivity runs. The command above
reproduces only the displayed field. Read the trials together before
using the size or the cell count.

## How sensitive is the result?

[Compare 24 calculations per nozzle](validation/supplements/mixed_start_v1/README.md).
For 1664, the seven baseline grids span 14–20 cycles. On the 48-
and 64-ring grids the train ends at about 0.562 m in still air.
Moving the switch too far upstream can stop the calculation.
The pressure RMS error at 64 rings is about half that of the bulk
field. The centerline speed error increases from 57 to 96 m/s.
The model overestimates the first compression and gives a poorer
estimate of hot radius. For the underexpanded nozzle, the later
pressure oscillations disagree with the sparse measurements.

Use **First 6 D** in the [measurement viewer](coverage/mixed.html)
to compare the first compression, or select a radial temperature
traverse to see where the jet is too wide or too narrow. Both input
buttons use the exact selected trial. The example above uses
[16 rings](coverage/mixed.html#1664/pressure_ratio/radial-16//1/near).

## What crosses the interface?

- The inlet uses the actual exit pressure and temperature. The speed
  in each ring includes radial motion from the nozzle lip tangent.
- The outer pressure is ambient. Gas does not cross this contact in
  the reference jet. The normal direction changes with the solved radius.
- The handoff has one set of physical radii, velocities, pressures,
  temperatures and densities. Use the measured mass flux of each
  annulus there as the streamtube mass for the rest of the calculation.
  Reconstruct all eight arrays independently in the second coordinate
  system and compare them before removing the duplicate station.
- Carry completed cycles, the last sign of radial motion, the largest
  pressure departure since the last boundary and the number of
  consecutive weak cycles. This preserves a cycle spanning both methods.
- Keep the original stopping rule. A cycle completes on a return
  through zero of the signed radial momentum moment. By default **two
  whole cycles** must remain within **1% of ambient pressure in every
  ring**. A length, iteration, step or cell budget cannot establish decay.
- Reintegrate the dimensional mass, net axial momentum and stagnation
  enthalpy flux from the gas on every disk. In the washed plume the
  balance includes entrained mass, its vector momentum and its energy.
  The [cell audit](../src/exhaust_plume/products/plume_cells.py)
  includes the mixed annulus as well as the core.

## Equations and numerical checks

The [implementation](../src/exhaust_plume/models/shock_train/mixed.py)
uses exit radius, density and sound speed as units. For a single inlet
with uniform stagnation enthalpy and no external heat or work, the
steady energy flux is the mass flux times the inlet enthalpy. See
[On the Preservation of Total Enthalpy in SUPG Methods](https://www.osti.gov/servlets/purl/1140998)
for the steady constraint. Here it enters every volume and every
axial flux evaluation, including the intermediate iterations.

With velocity components $u,v$, pressure $p$, and density $\rho$,
the three independent volume variables are $U=(\rho,\rho u,\rho v)$.
The inlet Mach number is $M_e$.

$$
 H_0=\frac{1}{\gamma-1}+\frac{M_e^2}{2},\qquad
 p=\frac{\gamma-1}{\gamma}\rho
 \left[H_0-\tfrac12(u^2+v^2)\right].
$$

For a face normal $n=(n_x,n_r)$ and normal mesh speed $w$, the
transport flux is

$$
 F=U(n_xu+n_rv-w)+(0,pn_x,pn_r).
$$

A single shared flux enters adjacent volumes with opposite signs.
The mesh is uniform in $x$ and $r/R$, where $R$ is the unknown
contact radius. Store $R^2 U$ to account for moving areas and use
the same change of squared radius to form both the axial area
difference and the radial face slope. The cylindrical pressure
source cancels the radial pressure force in a uniform cylinder.
The prescribed radial relaxation converts transverse kinetic energy
to thermal energy at constant total enthalpy.

The [ideal gas shock and rarefaction curves](https://www.clawpack.org/riemann_book/html/Euler.html)
give a forward state at an axial face, including a sonic trace within
an expansion fan. To compute the flux with constant enthalpy, set
$k=H_0/H_{\mathrm{trace}}$, scale both velocities by $\sqrt{k}$
and divide the density by $k$. This preserves the pressure, both
Mach components and momentum flux. It changes the numerical mass
flux. The residual must converge **using that flux**. There is no
rescaling of a completed solution to force agreement with the nozzle.
The transverse faces use the mass and momentum components of the
[HLLC approximate Riemann solver](https://doi.org/10.1007/BF01414629)
in a moving frame.

Only the stationary result is interpreted. Pseudo-time and the optional
[Anderson acceleration](https://doi.org/10.1137/10078356X) describe
the iteration. Neither predicts elapsed plume time. A reflected wave
can keep the outer contact moving even after the upstream flow
settles. After 10 iterations per axial column, try acceleration every
10 steps if the residual is below 0.1. After 30 iterations per column,
also try it for larger residuals. Each proposal must produce a physical
state and pass the same residual safeguard before use. Two successive
checks of the maximum absolute dimensionless residual, including
boundary motion, must be at most 10⁻⁸. The complete domain must carry
forward flow. At and beyond the handoff, all axial face states and
volume states must exceed axial Mach 1.001. Discard the buffer before
continuing. Check the dimensional fluxes through the entire initial
region to 10⁻⁸ and local stagnation enthalpy to 10⁻¹⁰.

The maximum local excess in stagnation pressure over the reservoir
is a separate numerical defect. A positive excursion can occur even
when the mass-weighted mean falls. A relative gain above 10⁻⁷ in
mass-weighted stagnation pressure over any complete cycle rejects
the calculation. These checks do not qualify the physical shock
thickness, dissipation law or mixing length.
