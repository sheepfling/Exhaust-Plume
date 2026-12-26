# Does the train stop on the right cycle?

[38 runs and 373 cycles](../../../coverage/annular_modes_v1.csv) ·
[Verification script](../../../../scripts/validate_annular_modes.py) ·
[Plume guide](../../../full_plumes.md)

A weak, smooth wave at Mach 2 reaches the test limit in eight cycles.
A uniform exit at the same Mach number and pressure mismatch excites
several waves. It needs 14 cycles on the four finest trials. Looking
only at the largest mode would miss the continued oscillations.

These runs check the pressure solver before the conversion to physical
core lengths, bending or air uptake. They test how accurately it applies
a specified damping law. They cannot establish the right damping for an
actual jet. Compare [measured pressure](../../../coverage/pressure.html)
and the [core contraction study](../../../coverage/shrinkage.html) for
separate evidence.

## Prediction for one radial mode

Use exit radius as the unit of length, exit velocity as the unit of
speed and exit density times velocity squared as the unit of pressure.
Let X measure downstream distance, r measure radius, M be the matched
Mach number, q be the pressure perturbation and v the radial velocity.
A uniform, parallel, supersonic reference jet has pressure fixed at
ambient on the rim. Linearizing the axisymmetric equations about this
state gives

```text
(M² − 1) ∂q/∂X = −(1/r) ∂(rv)/∂r
          ∂v/∂X = −∂q/∂r − (α/M) v
```

Here α is the prescribed radial relaxation per acoustic transit.
The factor 1/M converts that rate to distance in exit radii. The
perturbation of the rim multiplies a zero background gradient so
q(X,1) = 0 to first order. The fundamental pressure mode is finite
on axis and proportional to J₀(jr), with j = 2.4048255577… the first
positive zero of J₀. The undamped modes are reviewed in
[Lui, equation 1.1](https://web.stanford.edu/group/tfsa/TF_reports/TF-083_Lui.pdf#page=37).
For the relaxation used in this solver, eliminate v and separate that
mode. With zero initial radial velocity the normalized signal is

```text
σ = α / (2 M)                         ω² = j² / (M² − 1) − σ²
A(X) = exp(−σ X) [cos(ω X) + (σ/ω) sin(ω X)]
period T = 2π / ω in exit radii       retention a = exp(−σ T)
```

For zero damping this gives a spacing of π √(M² − 1) / j exit
diameters. For positive damping the largest absolute departure in
cycle n is at its start and equals a^(n−1) of the launch amplitude.
If two complete cycles must stay at or below a fraction f, the first
valid stop is ceil(log(f) / log(a)) + 2. This prediction applies to
the smooth mode alone.

## What the solver must reproduce

Both inlet types use an initial pressure mismatch of magnitude 0.0001.
The test requires a residual no greater than 0.00002 of ambient,
or 20% of the launch perturbation, on **every ring throughout two
consecutive cycles**. The ordinary guide uses 1% of ambient, which
would already accept these tiny perturbations at launch. The solver
locates turns from the radial velocity moment and carries the same
streamtubes through all cycles.

- The smooth inlet uses exact annular area averages of J₀(jr), equal
  entropy and equal stagnation enthalpy. All 13 damped trials meet
  the analytic stopping cycle, including both mismatch signs at
  Mach 1.36, 2, 4 and 6. The counts are 10, 8, 8 and 7 respectively.
- The uniform inlet uses the ordinary nozzle launch. Its dominant
  mode can decay while other radial modes still exceed the limit.
  At Mach 2, 32 and 64 rings give 11 and 12 cycles. Runs at 128, 192
  and 256 rings and a second 192-ring run with half the step factor
  agree on 14. This example illustrates why a mesh check matters.
- With relaxation disabled all 12 runs stop at the eight-cycle cap
  without certifying decay. Artificial loss of the smooth mode per
  period falls from 0.578% at 32 rings to 0.009% at 256 rings.

Project each pressure field onto the first mode using exact integrals
of J₀ over the original annuli. Replacing the moving radii by these
inlet radii affects the pressure perturbation only at higher order in
this limit. Normalize by the initial projection. Measure the period
over three downward zero-crossing intervals and take the fourth root
of the signal at 4T for the retention per period. The projection never
enters the stopping rule.

The check allows 0.025% relative period error, 1% relative retention
error and 4% maximum absolute error in that normalized waveform over
the first four periods. At 128 rings and above the latter two limits
tighten to 0.1% and 0.4%. Reconstruct each streamtube mass flow and
section axial force and energy flow at every retained station. The
relative error limit is 10⁻⁸ and all reported bounds reach the
10⁻¹¹ reporting floor. Empty cycle columns lie beyond the stop.

Run `python3 -m scripts.validate_annular_modes --check` to remarch the
38 cases and compare the rounded results with the table.
