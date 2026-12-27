# Pressure and gas through the first compression

[Inspect the observations](../../../coverage/mixed.html#1664/pressure_ratio/radial-64//1/near) ·
[Comparison plan](protocol.json) · [Every attempt](sensitivity.csv) ·
[Inputs, readings and cycle histories](comparison.json) ·
[Model and example](../../../mixed_pressure.md)

Both pressure calculations start from the same nominal nozzle.
The **bulk** estimate smooths the pressure change when the standard
pressure trials cannot support a train. The **experimental** calculation
solves the first part of the jet in two dimensions and continues the
supersonic march where the disk and a further buffer permit it.
The mixing and bending calculations are common to both.

At 1664 the second method captures the sharp compression. The
pressure error falls and the centerline speed error rises. At 1404
the first two pressure samples are closer and the later oscillations
are out of phase. Keep both results in view when interpreting the
size or gas in any individual region.

## What the measurements can test

Use the same nozzle inputs, ambient references and positions as the
[thirteen-point THX5 comparison](../nasa_thx5_survey_v1/README.md).
The observations come from [Wernet, Georgiadis and Locke](https://ntrs.nasa.gov/citations/20205007269).
See also the [Raman analysis](https://ntrs.nasa.gov/citations/20210010691).
Both nozzles have an exit diameter D of 50.8 mm. The nominal ideal
gas model uses γ = 1.4. Each comparison uses the original measured
positions with no shift to align the peaks.

| Setting | Nozzle | Exit Mach | Supply | Exit pressure / ambient | Axial pressure pairs |
| --- | --- | ---: | --- | ---: | --- |
| 1404 | SMC015 | 1.36 | 441.24 kPa, 799 K | 1.477 | 29 on 8 Nov 2019 |
| 1664 | SMC017 | 1.63 | 298.75 kPa, 715 K | 0.677 | 65 on 20 Nov 2019 |

Divide the product of mean density and mean temperature by its ambient
counterpart to estimate static pressure relative to ambient. This
assumes a common gas constant. The magnitude of the missing covariance
term is bounded by the product of the reported standard deviations
divided by the ambient product. The largest bounds are 0.00764 at
1404 and 0.00843 at 1664. They exclude systematic errors, uncertainty
in the ambient reference and possible changes in composition.

For temperature and density use **all** 107 and 168 Raman pairs at
1404 and 1664, including the second centerline traverse at 1664.
Only 1664 has streamwise particle image velocimetry in this selection.
Use its nine radial planes and the 927 interpolated centerline speeds.
Hot radii are one-sided distances to half the local temperature
rise. Velocity width spans both sides at half the local centerline speed.
The [original measurement definitions](../nasa_thx5_survey_v1/README.md#what-the-measured-width-means)
also govern bracketing and missing measurements here.

## Agreement with the measurements

Root mean square errors at the measurement locations use the finest
baseline radial grid here, 64 rings. The bulk controls reproduce their
previous scores and sampled values. The pressure estimate for 1404 is
new in this comparison.

| Quantity | 1404 bulk | 1404 experimental | 1664 bulk | 1664 experimental |
| --- | ---: | ---: | ---: | ---: |
| Pressure / ambient | 0.310 | 0.320 | 0.205 | 0.097 |
| Hot radius, D | 0.070 | 0.075 | 0.414 | 0.436 |
| Velocity width, D | — | — | 0.240 | 0.328 |
| Temperature on axis, K | 49.93 | 48.52 | 39.47 | 48.33 |
| Density on axis, kg/m³ | 0.160 | 0.164 | 0.100 | 0.069 |
| Speed on axis, m/s | — | — | 56.96 | 95.55 |
| Temperature across jet, K | 31.89 | 27.18 | 44.41 | 46.01 |
| Density across jet, kg/m³ | 0.119 | 0.116 | 0.138 | 0.134 |
| Speed across jet, m/s | — | — | 27.64 | 35.67 |

[At 1664](../../../coverage/mixed.html#1664/pressure_ratio/radial-64//1/near)
the Raman pressure estimate rises from 0.661 to 1.667 times ambient
between 0.25 and 0.375 D. The 64-ring model gives 0.677 and 1.814.
The bulk estimate gives 0.789 and 0.879. The pressure error decreases
through the first six diameters. Farther downstream the bulk estimate
has a slightly smaller RMS error. The speed and hot gas discrepancies
remain substantial.

[At 1404](../../../coverage/mixed.html#1404/pressure_ratio/radial-64//1/near)
the estimate falls to 0.500 at 4.5 D and rises to 1.538 at 5 D.
The model gives 1.293 and 0.814. Sparse readings cannot determine how
many compressions lie between them. The following split of pressure
RMS errors by distance was made **after** reviewing the results.

| Distance in D | 1404 pairs | Bulk | Experimental | 1664 pairs | Bulk | Experimental |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Through 1 | 2 | 0.486 | 0.063 | 8 | 0.395 | 0.114 |
| Over 1 through 6 | 10 | 0.388 | 0.432 | 36 | 0.199 | 0.113 |
| Over 6 through 24 | 17 | 0.218 | 0.254 | 21 | 0.042 | 0.050 |

## Numerical sensitivity and conservation

The [plan](protocol.json) was recorded in `2c9072f8` after viewing
the data and numerical pilots. Keep all successes and failures.
Compare 8, 12, 16, 24, 32, 48 and 64 pressure rings at a fixed switch
at 1 D and a further 0.5 D buffer. The other 17 calculations per jet
vary the switch, buffer, axial resolution, inlet reconstruction,
iteration controls and downstream step. The mixing grid uses 128
rings and 1,281 tail stations throughout. Each successful field has
an independent check of the mass, momentum and energy fluxes,
the gas state at every shared pressure boundary and the count of
consecutive weak cycles.

| Setting | Baseline cycles | Decay along path in still air | Decay in 50 m/s wind |
| --- | ---: | ---: | ---: |
| 1404 | 13–19 | 0.628–0.779 m | 0.496–0.602 m |
| 1664 | 14–20 | 0.458–0.563 m | 0.347–0.417 m |

The two finest baseline calculations agree on the count at each
setting. The still-air distance changes by less than 0.4 mm in each.
The cycle count depends on resolution. It records returns of the
radial momentum moment, with the final two complete cycles within 1%
of ambient pressure in **every** ring. The relaxation rate is assumed.

At 1404 all 24 trials reach this criterion. The 16-ring runs with
handoffs between 0.25 and 2 D give 17 cycles with a spread of 0.112 mm
in still-air distance. No section in the 64-ring start is axially
subsonic. The finer [one-directional calculations](../nasa_thx5_survey_v1/README.md#where-does-the-supersonic-calculation-break-down)
still reach their axial Mach limit. The experimental result cannot
settle that discrepancy.

At 1664, 21 of the 24 trials reach decay. The 64-ring solution
has 23 sections with at least one
axially subsonic state. The minimum axial Mach is 0.669 and the
minimum from the handoff through the outlet is 1.118. An attempt to
switch at 0.25 D fails the outlet check. A switch at 0.5 D passes
that check and reaches the axial sonic limit downstream before one
complete cycle. At 12 rings without acceleration the residual is
0.00869 after 30,000 iterations. These three unsuccessful trials
supply no plume dimensions.

Across the 45 completed trials, the largest relative flux error
including the outlet buffer is below 5.32 × 10⁻¹⁰. The maximum local
deviation in stagnation enthalpy there is below 7 × 10⁻¹⁶.
Mass-weighted stagnation pressure falls over every complete cycle.
The largest local excess above reservoir pressure is 0.00731% at
1404. The wind and still-air checks include the energy and momentum
of entrained air. Their largest reported error bound is below
1.52 × 10⁻¹⁰.

## How far does the gas extend?

The table uses 64 pressure rings. The 10% region includes points
with at least 10% exhaust by mass. Temperature and Mach are volume
means inside it. Width is the widest diameter perpendicular to the
path. The whole envelope ends when all rings satisfy the 1% exhaust,
10 K and 20 m/s recovery limits. The model maps the same reference
pressure history onto the eroding core in each wind.

| Jet and wind | Pressure end | 10% path × width | Mean K | Mean Mach | Whole path × width |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1404 still | 0.779 m | 3.437 × 0.269 m | 350 | 0.309 | 33.187 × 12.184 m |
| 1404 at 50 m/s | 0.602 m | 1.316 × 0.260 m | 357 | 0.356 | 16.044 × 2.182 m |
| 1664 still | 0.562 m | 2.962 × 0.229 m | 341 | 0.260 | 28.607 × 10.499 m |
| 1664 at 50 m/s | 0.417 m | 1.042 × 0.217 m | 347 | 0.305 | 14.877 × 1.715 m |

The still-air 10% distances are 67.7 and 58.3 diameters, beyond the
24 D survey. These endpoints repeat the bulk results because the same
integral mixing model takes over. This agreement is a consequence of
the model. Neither these observations nor the wind calculations
establish the real extent of the dilute gas. All four geometries
remain outside the count of distinct atlas inputs.

## Reproduce

```sh
python3 -m scripts.extract_thx5_survey --check
python3 -m scripts.validate_thx5_survey --check
python3 -m scripts.validate_mixed_start --check
python3 -m pytest -q tests/src/validation/test_mixed_trials.py
```

The [third command](../../../../scripts/validate_mixed_start.py)
runs the two controls and 48 trials. It compares the complete local
results, trial ledger and standalone viewer. Omit `--check` to
regenerate them. The viewer can save an exact solver input for each
successful calculation in either wind. Follow the [example](../../../mixed_pressure.md#try-the-508-mm-overexpanded-nozzle)
to produce the corresponding 3D regions and native arrays.
