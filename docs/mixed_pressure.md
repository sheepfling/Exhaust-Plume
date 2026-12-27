# Pressure cells through a subsonic pocket

[Coverage matrix](product_suite_master_plan_v1.md) · [Sizing guide](full_plumes.md) ·
[Original pressure limits](coverage/pressure_limits.html) · [Measurements](coverage/thx5.html#1664/pressure_ratio) ·
[Compare both pressure calculations](coverage/mixed.html)

A supersonic jet can develop a region where the axial velocity is
less than the local sound speed. The usual downstream calculation
cannot cross that region. A shock can influence the incoming gas
there. The optional calculation solves a short region in two spatial
dimensions, including the shape of the outer contact. It switches
to downstream marching only if the entire disk and a further buffer
are axially supersonic.

This is an **experimental alternative** for a circular supersonic
discharge in a continuum atmosphere. The pocket is in the undiluted
reference jet. The separate mixing and wind model erodes and bends
that jet. It cannot predict a different shock pattern on the two sides
of a bend. Results from this calculation stay separate from the
atlas's standard pressure trials.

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
