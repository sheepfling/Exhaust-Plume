# A round jet that can turn and flow back

[Explore the field](../../../coverage/return_flow.html) · [Cases](cases.csv) ·
[Regions](regions.csv) · [Comparison with measurements](comparison.csv) ·
[Errors](summary.csv) · [Mesh checks](mesh_checks.json)

## What the calculation can tell us

A jet in a directly opposing stream can run out of forward momentum
while the nozzle is still supplying fluid. This comparison solves for
the water going outward and returning around a tube in the same
domain. It tests whether resolving pressure and allowing both signs
of velocity suffice to recover the measured penetration, dilution
and width.

**They do not.** At the default effective Reynolds number, 21 of 22
predicted stopping positions lie beyond the laser readings. Giving
the model a measured stopping distance still leaves no 20% contour at
two of six stations where one was observed. This is a diagnostic for
an isothermal water jet. Keep the [hot-plume cut](../../../full_plumes.md#air-blowing-back-toward-the-nozzle).
The water calculation cannot place the end of a shock train or the
end of an opposed exhaust plume.

## Inputs and measurement axes

Let D be opening diameter, W the positive magnitude of the opposing
speed and J the ratio of injection speed to W. The three source
tables are pinned by SHA-256 in the [comparison](../../../../scripts/validate_counterflow_return.py).
The numerical data come from the existing extractions. In particular,
the sources describe different experiments.

| Quantity | Observations | Comparison |
| --- | ---: | --- |
| [Bernero 2000, Fig. 3.6](../bernero_counterflow_v1/README.md) | 22 | First axial zero of mean axial velocity in D, with each laser marker retained |
| [Tsunoda 2011, Fig. 3](../tsunoda_counterflow_v1/README.md) | 204 | Centerline velocity divided by jet exit speed, including negative velocities |
| [Tsunoda 2011, Fig. 7a](../tsunoda_counterflow_v1/README.md) | 193 | Centerline dye relative to injection concentration at the measured x/D |
| [Tsunoda and Takei 2006, Figs. 5 and 6](../takei_width_v1/README.md) | 6 + 2 | Diameter of an equal-area disk at 20% dye. Keep two inferred contours separate |

The published [laser data](https://webdoc.sub.gwdg.de/ebook/diss/2003/tu-berlin/diss/2000/bernero_stefano.pdf#page=53),
[velocity and concentration study](https://www.jstage.jst.go.jp/article/kikaib/77/775/77_775_529/_article/-char/en)
and [cross-section study](https://www.jstage.jst.go.jp/article/jfst/1/2/1_2_105/_article/-char/en)
refer to time means. A steady axisymmetric scalar field cannot
resolve motion of the jet about the axis. The optical warning at
2 D and the estimated reading ranges in the source tables still
apply. The earlier forward comparison can reach four of the six
labelled widths. The two-way calculation covers the entire station
list. A missing contour in the water domain has diameter zero.
An undetermined hot-plume length remains blank.

## Equations and numerical choices

Lengths use D, velocities W and pressure offsets ρW². Density is
constant. The [solver](../../../../scripts/counterflow_return.py)
enforces steady incompressible continuity and momentum, then solves
for the mass fraction c of dyed water. In vector form,

$$
\nabla\cdot u=0, \quad
\nabla\cdot(u\otimes u)=-\nabla p+\nu\nabla^2u, \quad
\nabla\cdot(cu-\kappa\nabla c)=0.
$$

The cylindrical radial equation includes the vector Laplacian
term −uᵣ/r². The two constant diffusivities satisfy ν = J/Re and
κ = ν/Sc in these units. Re and Sc are **effective** transport
numbers chosen for sensitivity calculations. They do not reproduce
the molecular Reynolds or Schmidt numbers of the experiments.
There is no thermal equation, buoyancy, shock, vehicle interaction,
time dependence or gas equation of state.

- The opening is at x = 0, r < 0.5. Prescribe velocity (+J, 0)
  there and (−1, 0) on the far plane at x = 8 + 14J. Prescribe
  the incoming tracer flux using unit dye fraction in the jet and
  zero in the opposing water.
- The tube at x < 0 and r < 0.5 is solid. Its outer surface and
  the external cylinder at r = 4 + 3J have no normal flow and zero
  shear. The axis is symmetric. The upstream return plane is at
  x = −(4 + 3J). Its momentum flux uses the reference pressure
  and zero normal diffusive gradient. Tracer leaves by advection.
  A reversal into the domain through that outlet fails the study.
- The base mesh has eight cells across the diameter with outward
  geometric stretching. Primary volumes carry pressure and dye.
  Staggered control volumes carry axial and radial velocities.
  Pressure enters by the negative transpose of the integrated
  divergence, including the unknown outlet speeds.
- Each shared face contributes a single flux to both neighbors with
  opposite signs. For adjacent values a and b and signed flow m,
  the convective and diffusive flux is m(a+b)/2 + K(a−b).
  With diffusive conductance d, K = d t coth(t), t = m/(2d).
  Its zero-speed limit is d. The extra dissipation from K − d is
  reported. A damped Newton iteration solves for pressure and both
  velocity components together. An initial iteration can hold the
  advecting speeds fixed.
- Pressure, tracer and signed velocities use one grid. At a shared
  face the upper-index cell owns the query. The last cell includes
  the outer edge. The point query and field export use adjacent-face
  averages for velocity. The sign at each point determines the
  return volume. A point behind the lip can be moving forward.

## Two separate experiments with transport

The fixed study uses 32, 64 and 128 for effective Re and takes 64 as
its baseline. It uses Sc = 0.7 throughout and adds 0.5 and 1 at Re = 64.
The 17 ratios are the union of the three experiments.

A second, exploratory calculation uses the laser penetration as an
input at six ratios. This was added after examining the fixed results.
First take the median penetration of all laser markers at each measured
speed ratio. Interpolate those medians linearly in J. Then solve for
Re between 32 and 64, solving the pressure field again at each step.
Require the axial zero within 0.00001 D of this target. No
extrapolation or substitution is allowed. The linked calculation
uses no velocity, concentration or width readings to set its
transport, and cannot score its own input as a predicted penetration.

Repeat these six conditions on a mesh with 16 cells per diameter
and with the far boundaries twice as distant at the base resolution.
Keep the opening fixed. The two follow-up meshes use Re = 32 and 64
and repeat the linked calculation. On the six fixed Re = 64 cases,
refinement changes the axial zero by up to 2.38%. Doubling the
domain changes it by up to 4.24%. Close agreement with a prescribed
zero in the linked comparisons follows from the constraint.

## Results and boundaries

| Effective transport at Sc = 0.7 | Median absolute error in penetration | Mean absolute velocity error | Mean absolute dye error | Mean absolute relative error in labelled widths |
| --- | ---: | ---: | ---: | ---: |
| Fixed 32 | 18.3% | 8.5% | 15.0% | 56.2% |
| Fixed 64 | 63.4% | 26.8% | 12.3% | 20.3% |
| Fixed 128 | 215.2% | 43.2% | 24.9% | 26.2% |
| Linked to laser readings | Input | 8.9% | 9.8% | 43.5% |
| Linked, 16 cells per D | Input | 9.2% | 10.3% | 42.7% |
| Linked, twice the domain | Input | 8.8% | 10.2% | 43.5% |

Velocity and dye errors are fractions of the exit values. The
solver interpolates the first ring on each signal's native axial grid.
The zero is the single change from positive to nonpositive axial
velocity at the first ring. Width uses interpolation between axial
cell centers, then linear interpolation in squared radius between
rings. Sum all occupied areas including annular and returning dye.
The reported width errors use all six labelled readings. The 16-cell
linked comparison at J = 2.9 gives 3.12, 4.20, 3.45 and 0 D at
2, 4, 6 and 8 D. The four readings are 3.16, 4.58, 5.25 and 4.15 D.
At J = 5.1 the labelled 20% contour at 15 D also disappears.

The voxel inventory instead assigns every annular volume its single
stored state. It reports face extents and sums the exact ring volumes.
Selecting 10% at J = 2.9 on the linked fine mesh gives 156.50 D³
of which 105.59 D³ is moving back. The axial zero is 7.01 D and the
last occupied face is 7.16 D. All three values depend on the transport
model. Of 935 selections, 270 remain open at the back boundary. There
are 15 at 10%, 72 at 5% and 183 at 1%. Both higher thresholds close
on every mesh. No selected region reaches the front or side boundary.

## What the checks mean

The integrated divergence must vanish in every primary and staggered
volume. Axial momentum includes pressure and diffusive stresses.
Check each plane on both sides of the injector separately. Net
advective plus diffusive tracer flux must be zero ahead of the
injection and equal to the negative of the injected dye flux behind
it. Volume and tracer errors use the injection flow as denominator.
Momentum uses injected momentum. Multiplying the momentum equations
by their face velocities gives a separate balance of kinetic flux,
pressure and boundary work, and positive loss. Normalize by total
loss. None of these checks certifies thermal-energy conservation in
a hot exhaust.

All four imbalance measures are below 1.1 × 10⁻¹⁰ across the 187
fields. Numerical diffusion accounts for up to 48.7% of the kinetic
loss in the sensitivity set and about 1.0–2.2% on the six linked
fine meshes. Treat the coarse estimates with caution.

The [3D cutaway](../../../coverage/return_flow.html#cutaway) shows
the same triangles as the exported file. Drag to turn the volume or
use the arrow keys, then point at a face to read the state at the
center of the contributing ring. **Fit** or the Home key resets the
pose. The color comes from that one cell. Only the preview adds
lighting. The mesh test checks the position and color of each
triangle against its assigned cell.

The 64-segment GLBs use the retained annuli. No interior face is
drawn between occupied neighbors. A cutaway adds faces on its
symmetry plane. On an open boundary the cap shows only the edge
of the calculation. Welding identical positions in both GLBs for
all 935 selections gives two oppositely oriented triangles per
edge. Their volumes differ from the corresponding complete or
half inventory by at most 0.161%. That includes the polygonal
approximation of the circles. The mesh test measures export fidelity.

## Reproduce

From the repository root, replay the stored face velocities,
pressures and tracer fields, then check every binary mesh.

```sh
python3 -m scripts.validate_counterflow_return --replay
node scripts/check_return_meshes.cjs --check
python3 -m pytest -q tests/src/validation/test_counter_profiles.py
```

For a fresh pressure solve and comparison, run
`python3 -m scripts.validate_counterflow_return --check`. To
regenerate, run `python3 -m scripts.validate_counterflow_return`
and then `node scripts/check_return_meshes.cjs --write`. Review
the comparisons and the coverage matrix together. The cold cases
do not count as additional atmosphere or hot-plume successes.
