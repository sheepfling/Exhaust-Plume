# How much does radial damping affect shock length?

[Compare pressure and size](../../../coverage/relaxation.html) ·
[200 trials](trials.csv) · [Pressure errors](scores.csv) ·
[Paired summary](paired.csv) · [All data](comparison.json)

The gas model transfers transverse kinetic energy to heat at fixed
total enthalpy. Its radial relaxation coefficient is a modeling
choice. Test zero, half, the reference value of 0.25 and twice that
value on the same jets. Zero imposed relaxation still permits losses
through shock waves, mixing and numerical diffusion.

The [protocol](protocol.json) records what was known when the test
was designed. Use every unmodified nozzle and nonzero offset in the
[original off-axis comparison](../radial_tm84521_v1/README.md).
The source is [Norum and Seiner, NASA TM-84521](https://ntrs.nasa.gov/citations/19820025274),
Appendix A. The results can help locate pressure errors in unheated
jets in still air. They cannot establish the pressure endpoint of
a hot jet or the extent of a plume in wind.

## Reading the results

Recompute the stationary entrance and the downstream pressure
march on 32 and 64 rings. Keep the closure for the shrinking core,
the discharge, atmosphere and other numerical controls unchanged.
Check both reference trials against the original calculation.
A finite cycle count at an early stop records progress only.

For inclusion in the summary a nozzle and pressure setting must
have all ten earlier trials and all eight sensitivity calculations.
Require convergence of the inlet, positive forward flow, a
supersonic outlet, conservation, the original pressure loss checks
and two successive complete cycles with every core ring within 1%
of ambient pressure. Keep the other trials and their reasons for
exclusion. Individual numerical trials can be inspected even if a
different grid or coefficient fails.

Read distances and widths in exit diameters. For each same-grid
pair, subtract the reference count and divide each distance or width
by its own reference value before subtracting one. Report
the minimum, median and maximum over the common set of launches.
The 10% width and path apply to gas containing at least 10% local
exhaust by mass. The complete envelope uses the original temperature,
speed and exhaust limits.

The core and the mixing boundary respond differently. The model uses
the discharge and the surrounding air to calculate how fast air
enters the jet. Once the pure core has mixed away, a later
concentration crossing follows that same mixing law. Close agreement
on the dilute tail across damping rates is expected in those cases.
It gives no independent check of the tail length.

The pressure comparison uses the same positions as the published
traverses. Calculate the standard deviation around the local mean
separately for each half of the measured interval. Give every
profile equal weight when calculating root mean square errors and
the root mean square of the standard deviations. The trial and
score tables mark membership in this common set with `paired`.
No calculation in this study changes the reference damping or
adds a field to the guide.

For the Mach 2 launch at β = 1.85, see [what happens beyond 64
cycles](../cell_limit_tm84521_v1/README.md). The longer zero-damping
histories leave the original selection unchanged.

## Outcome and additional comparison

All 200 trials are complete. No launch passed all four rates.
Of the 50 zero-rate trials, 28 reached the 64-cycle limit, 13
encountered a sonic limit, seven stopped at contact and two failed
the outlet check. Retain the [empty comparison](paired.csv).

The [supplementary comparison](positive_rates.csv)
selects the 15 launches that passed all ten earlier checks and
all six trials with positive rates. This choice follows inspection
of the failures. On 64 rings the three median pressure lengths are
22.28 D, 15.35 D and 11.09 D at rates 0.125, 0.25 and 0.5. The
median cycle counts are 34, 19 and 11. The root mean square errors
across 19 traverses are 9.57%, 9.60% and 9.76% of ambient. Even
at 0.125 the second-half pressure variation is 1.50% against
5.12% measured. Keep the reference coefficient at 0.25. The
pressure amplitude and the distance to the 1% cutoff need
independent checks.

The [viewer](../../../coverage/relaxation.html) keeps the two
comparisons separate. Download the positive-rate table for
the full ranges. At 64 rings the median relative change in
pressure length from the reference is +42.5% when halving the
rate and −28.7% when doubling it. The corresponding median
changes in 10% path are below 0.001%. This is conditional on
the mixing model shared by all trials.

## Reproduce

Run the original off-axis study first. The last command checks
the registered inputs, comparison sets, and pressure and size tables.

```sh
PYTHONPATH=src python3 -m scripts.validate_radial_pressure
PYTHONPATH=src python3 -m scripts.validate_pressure_relaxation --check
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_pressure_relaxation.py
```
