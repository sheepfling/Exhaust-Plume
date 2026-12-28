# How far does a specified exhaust mass fraction reach?

[Compare profiles and gases](../../../coverage/scalar_profiles.html) ·
[Study rules](protocol.json) · [All results](comparison.json) ·
[Conservation checks](trials.csv) · [Measurement errors](scores.csv) ·
[Regions and states](regions.csv)

The [current guide](../../../full_plumes.md) estimates the length of a
gas region from the last section containing it. A model that spreads
exhaust across more of the radius can reach a given concentration over
a shorter distance, even with exactly the same entrainment. This study
checks how much length, width and gas properties can change together.

## Definitions

All three calculations have the same nozzle, pressure core, air intake,
centerline and comparison window. The window ends at the original last
disk. An exhaust level still present there is marked as censored. Its
reported extent is a lower bound. The comparison does not extrapolate
another mixing endpoint. The volume of gas in a threshold region
includes its denser or hotter parts whenever those parts also meet the
threshold. Avoid adding volumes for nested thresholds.

1. **Reference** uses the existing concentration and velocity profiles.
2. **Linear intervals** use exact averages of the linear laws on each
   mass interval. This control isolates the discretization change.
3. **Broader concentration** keeps the linear speed profile and uses
   the power 0.7 of the radial ramp for exhaust concentration. Fit the
   peak or inner plateau to the same section mean for each field.

Mass flux increases inward from the edge in this coordinate. Integrate
the speed profile through its own plateau even if that boundary falls
inside a concentration band. Recompute local enthalpy, static temperature,
density and annulus area. Check the gas law, Mach number, total mass,
exhaust mass, vector momentum and energy at each section. The geometry
and properties use the same local gas. Empty intervals have no point
ownership. The power was fixed before this comparison on previously
examined data. It has no status as a measured constant.

## Evidence

Use the original observables and locations for the
[two round jets](../dowling_round_jets_v1/README.md),
[helium](../helium_jet_v1/README.md),
[propane in coflow](../sandia_coflow_v1/README.md),
[tracer in crosswind](../su_mungal_crosswind_v1/README.md) and
[eleven THX5 controls](../nasa_thx5_survey_v1/README.md).
The tracer signal depends on density. Each error stays in the units
of the original measurement. The four pressure trains below supply a
separate size comparison with no measurement score.

Use 64, 128 and 256 mixing nodes with 641, 1,281 and 2,561 tail
stations respectively. The primary comparison uses 128 nodes. All
180 profiles passed the state and flux checks. There are 720 gas
regions across four levels and 1,044 measurement summaries. Of the
720 regions, 120 reach the end of the comparison window. The largest
relative balance error across all four conserved quantities is below
3 × 10⁻¹³. The broader profile reduces all 21 concentration or tracer comparisons
against both controls. Of 327 other comparisons, 99 improve, six tie and
222 get worse against the better control. For example, the Stanford flush pipe
10% tracer crossing moves from 24.97 to 21.09 diameters against a
measured 20.78. Yet its width error rises from 0.50 to 0.79 diameters.
The two low speed round jets still have 10% regions about 25–26
diameters longer than the measured fits. Keep the reference model.
The comparisons share data, grids and instruments and are not
independent trials.

## Sensitivity of a repeating shock train

At 14.45 kPa ambient pressure with an 800 K supply and a 9∶1
round nozzle, the model gives 14 cycles on the reference grid.
The table uses the same threshold of 10% local exhaust mass throughout.
Each pair gives the current profile first and the broader concentration
profile second. Length follows the plume. Width is the largest section
diameter of that gas. The temperature and Mach number are volume means.

| Wind along and across, m/s | Cell train, m | Length, m | Width, m | Volume, m³ | Temperature, K | Mach |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0, 0 | 9.31 | 36.92 → 31.41 | 2.94 → 2.99 | 153.84 → 134.74 | 358 → 357 | 0.440 → 0.453 |
| 0, 50 | 8.46 | 18.09 → 16.40 | 2.90 → 2.93 | 63.69 → 60.48 | 361 → 360 | 0.495 → 0.497 |
| 50, 0 | 9.54 | 45.54 → 37.82 | 2.56 → 2.60 | 147.49 → 126.38 | 352 → 350 | 0.561 → 0.579 |
| 40, 30 | 9.19 | 30.10 → 26.24 | 2.61 → 2.66 | 96.70 → 87.37 | 355 → 353 | 0.563 → 0.574 |

The reference launch uses a 0.3385 m exit, 2.0265 MPa reservoir
pressure and 300 K surrounding air. These variations cover only one
choice of radial distribution and cannot bound the physical error.

## Reproduce

Use the [original Sandia archive](../sandia_coflow_v1/README.md)
and the recorded measurements in the other supplements. The script
checks the source identities. Omit `--check` to write the tables.

```sh
PYTHONPATH=src python3 -m scripts.validate_scalar_profiles --archive SandiaPropaneJet.zip --check
PYTHONPATH=src python3 -m pytest -q tests/src/models/plume/test_scalar_profile.py tests/src/validation/test_scalar_profiles.py
```
