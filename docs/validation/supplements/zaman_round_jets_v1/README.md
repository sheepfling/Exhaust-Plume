# Air intake and speed decay in cold round jets

[Explore the measurements](../../../coverage/round_jets.html) ·
[Reading protocol](protocol.json) · [Observations](observations.csv) ·
[Inputs and results](comparison.json) · [Plume guide](../../../full_plumes.md)

The default still-air model takes up air too slowly at all 15 measured
mass slopes and loses speed too slowly at all 16 measured velocity slopes.
Expect the model to carry a concentrated core too far in at least some
conditions. The measurements do not determine the length of a hot plume.

## What was measured

K. B. M. Q. Zaman, [Physics of Fluids 10 (1998), 2652–2660](https://doi.org/10.1063/1.869778),
[report at NASA](https://ntrs.nasa.gov/citations/20000002813), reports cold
round jets from two circular nozzles in still air. The converging nozzle
has a 12.7 mm exit. The converging–diverging nozzle has a 22.89 mm throat
and a 25.4 mm exit. Use the actual exit diameter D throughout. Jet Mach
number on the plots is the value for ideal expansion to ambient pressure.
We use it to reconstruct the pressure ratio. We compute the exit state
separately, including choking, internal shocks and pressure thrust.

- Read 20 normalized mass flows in figure 4 at the reported jet Mach
  numbers 0.31, 0.96, 1.14, 1.37, 1.63 and 1.97. These are measurements
  at finite stations downstream of the converging nozzle.
- Read 15 asymptotic slopes K of mass flow divided by exit mass flow
  against x/D in figures 5a and 6a.
- Read 16 asymptotic slopes C of exit speed divided by centerline speed
  against x/D in figures 8a and 8b.

The paper reports a strong flapping mode for the converging nozzle at
ideal Mach 1.37. At 30.19 D this jet carries 9.48 times the exit flow.
The default calculation gives 5.78. The model is steady and axisymmetric.
It does not resolve the unsteady motion. Retain this point and all other
selected markers. The curves drawn by the author are excluded.

Each symbol has a page number and pixel coordinates in the protocol.
Rectify the four corners of each scanned plotting area and repeat the
reading at ±4 pixels on each axis. At stations apply the horizontal
perturbation to x/D. For slopes perturb the pressure ratio via the
horizontal Mach reading. The error range uses the minimum and maximum of
the central and two endpoint predictions with the vertical reading
allowance. The exit branch changes in the reading range of 6a-02. This
three-point test cannot bound intermediate excursions. It is separate
from experimental repeatability, reported as about ±4% for most mass
measurements and poorer at low Mach numbers (pp. 2653–2654).

## Compare like quantities

Use 295 K for ambient and stagnation temperatures and 101,325 Pa ambient
pressure, with the guide's air properties. These fixed values represent
cold operation. They are not individual recorded laboratory conditions.
The two axial exit models use the measured diameters. They omit internal
boundary layers, nozzle separation and screech. None of these tests
specifies a temperature-dependent mixing rate.

Write z for total flow divided by jet flow, s for x/D, J for thrust divided
by jet mass flow and Ue for the actual exit velocity. Define ξ = J/Ue.
Substitution into the [still-air equations](../../../../src/exhaust_plume/models/plume/full_plume.py)
gives the derivative of z with respect to s as

```text
dz/ds = K [1 − (1 − i) exp(−s/L)]
    K = 4 α sqrt(ξ ρa/ρe)
```

Here ρa and ρe are ambient and exit densities, α is the shear coefficient,
i = 0.1 and L is six equivalent pressure-matched diameters expressed in
exit diameters. The pressure-matched radius in this law is used only
for air uptake. After the pure core and the high-concentration plateau
disappear, the peak mass fraction in the radial ramp is 2/[(1 + ε) z].
The centerline speed is J times that fraction. With rim ratio ε = 0.01,
the limiting slope of Ue/Ucenter is

```text
C = (1 + ε) K / (2 ξ)
```

Use these limits for the asymptotic rates. Independently check both with
secants of the computed field from 200 to 300 D. Reintegrate total flow
from ring areas, densities and velocities. Where a concentration boundary
closes exactly on the axis, the first finite ring samples the interior of
the ring. Interpolate inverse speed from the neighboring axis samples
there. Every finite ring remains in the mass integral.

For the station comparison, integrate through the last ring with Mach
at least 1% of centerline Mach, following the experimental probe rule.
Interpolate the integrals in x/D. Integrating the entire modeled disk
changes the result by less than 0.09% across these runs and grids. Do not
apply this probe cutoff to the analytic far-field slope.

## What changes with the mixing rate

All four coefficients use the same source and pressure treatment. Of 37
distinct launch conditions read from the plots, 14 have a subsonic exit,
19 use bulk pressure adjustment and four have a resolved train. Every
supersonic exit has seven pressure checks. Each coefficient uses three
mixing grids, with 32, 64 or 128 aligned rings and 161, 641 or 1,281 tail
stations, respectively. Station scores use the finest grid. All slopes
and station differences are dimensionless.

| Shear | RMS error in K | RMS error in C | RMS error in station mass ratio |
| ---: | ---: | ---: | ---: |
| 0.060 | 0.03114 | 0.03089 | 1.549 |
| 0.070 | 0.01310 | 0.01386 | 1.179 |
| 0.075 | 0.02603 | 0.00777 | 1.157 |
| 0.105 | 0.12799 | 0.05250 | 2.711 |

Each row pools the individual points in a column with equal weights.
The station and mass-slope data overlap. Keep their scores separate.
The guide retains 0.060. The choice 0.070 corresponds to the published
low-speed normalized mass slope 0.28. The other two settings come from
the [still-air tracer checks](../../../coverage/mixing.html#dilution).
The figures and the low-speed reference were examined before scoring.
This is a sensitivity study. No parameter was fitted to these points.

Increasing the coefficient from 0.060 to 0.070 shortens the **modeled**
10% region by 13.4–13.6% on the finest grid. Neither its length nor the
last detectable amount of exhaust was measured here. Results for the
hot, curved and low-pressure plumes remain extrapolations.

## Do the changes also help faster jets?

Replay the same four settings on the
[existing high-speed surveys](../full_plume_mixing_v1/README.md).
This follow-up uses the existing sample locations, normalizations and
both 32- and 128-ring models in the [tracer checks](../dowling_round_jets_v1/README.md).
The table gives root mean square differences for the aligned 128-ring
model. The 30 centerline speeds use the Mach 2.22 exit speed as the
normalization. The Mach 2 comparison covers 2,196 speeds and 97 locations
with temperature and density.

| Shear | Mach 2.22 centerline speed ratio | Mach 2 speed (m/s) | Temperature (K) | Density (kg/m³) |
| ---: | ---: | ---: | ---: | ---: |
| 0.060 | 0.0803 | 30.48 | 12.20 | 0.04891 |
| 0.070 | 0.1199 | 42.16 | 11.29 | 0.04320 |
| 0.075 | 0.1377 | 47.60 | 11.17 | 0.04174 |
| 0.105 | 0.2170 | 74.93 | 13.08 | 0.04256 |

The temperature and density scores improve at 0.070 and 0.075.
The speed errors rise in both high-speed jets. Keep the coefficients
as separate scenarios. A single adjustment has yet to reproduce all
of these observables.

## Reproduce

From the project root, set `PYTHONPATH=.:src` and run

```sh
python3 -m scripts.digitize_zaman_jets --check
python3 -m scripts.validate_zaman_jets --check
```

To also verify the source file and the three page rasters, append
`--pdf /path/to/20000002813.pdf` to either command using the PDF linked
in the protocol. The repository contains the numerical readings and
computed products. The article and its images stay external.
