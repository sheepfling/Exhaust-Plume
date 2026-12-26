# Wind turning and center speed in subsonic air jets

[Inspect each probe](../../../coverage/crosswind.html) · [Inputs](observations.csv) ·
[Protocol](protocol.json) · [Predictions](comparison.json) · [Plume model](../../../full_plumes.md)

The reference curve turns too slowly. At a given distance downwind it
overshoots measured penetration by 2.20 outlet diameters on average. The
earlier curve overshoots by 9.12 diameters. This checks the first part
of the turn. It gives no measurement of the end of the mixed plume.

## Measurements

Fearn and Weston report the positions, directions and speeds of air jets
in [NASA TP-1506](https://ntrs.nasa.gov/citations/19790024329).
We transcribed all 16 observations from the 90° panels of
[Table II, printed page 114](https://ntrs.nasa.gov/api/citations/19790024329/downloads/19790024329.pdf#page=116).
D is the 101.6 mm exit diameter. The first digit of a row ID is the
nominal effective velocity ratio R, 4 or 8. L and R identify the left and
right panels at that ratio. The remaining digit gives the source row.

Use the reported center coordinates. Keep nominal rake positions separately.
Preserve repeats, readings near the nozzle and starred entries excluded
from the authors' fit. Cold entries 4L4 and 8L5 use a jet to ambient
temperature ratio of 0.9. Hot entries 4R2 and 8R2 use 1.2. Use 1 for
other rows. The alternate equal-temperature run shows the effect of this
interpretation of the marks. The protocol and transcription were saved
at `94aa548d` before running the comparison. It was possible to see the
observations when specifying the protocol.

## From a reading to a model input

Take the integer wind speed W as printed. At matched pressure in the same
perfect gas, R is the ratio of jet Mach to wind Mach. For a temperature
ratio θ this gives jet speed R W √θ. The dimensional reference values
are 101325 Pa and 300 K. Recover total pressure and temperature from the
static jet state. Use a nearly parallel exit with area ratio 1.0001 as
in the registered experiment, and check that the resulting discharge is
unchoked and recovers the requested speed, pressure, temperature and Mach.

The plot uses X downwind and Z in the injection direction. These are y
and x in the nozzle frame. At the measured location form a plane normal
to (cos φ, sin φ), where φ is the reported angle from the wind. Intersect
it with the model axis and project the displacement onto (−sin φ, cos φ).
Positive displacement indicates too much penetration. Project the local
center velocity onto the measured direction for the speed comparison.
A second geometric test compares Z at the same X. Each reading uses its
own source and its own wind. The chart draws both paths for the selected
reading. A center within the rim has an owned model state there. This
alone says nothing about the accuracy of that state.

## Results

| Error or count, 1601 tail stations | Earlier 0.30 | Projected width 1.00 |
| --- | ---: | ---: |
| Measured-plane displacement RMS, D | 7.725 | 2.157 |
| Displacement RMS at R = 4, D | 8.132 | 1.547 |
| Displacement RMS at R = 8, D | 7.393 | 2.532 |
| Penetration RMS at fixed X, D | 10.381 | 2.547 |
| Direction RMS, degrees | 27.37 | 9.38 |
| Speed divided by W, RMS | 0.783 | 0.345 |
| Reported centers within the rim | 5 of 16 | 16 of 16 |

The coefficient multiplies the mass flux intercepted across the width of
the equivalent pressure-matched jet. The projected-area hypothesis has
precedent for buoyant jets in [this review of crossflow models](https://ir.canterbury.ac.nz/server/api/core/bitstreams/1c90b0ee-b8b5-426a-a244-67e1d78aa146/content#page=28).
Applying it to the present effective width and a compressible jet is a
model choice. We tried 1.00 after seeing this experiment's errors. The
report retains the original 0.30 candidates, the 0.15 and 0.60 controls,
and the equal-temperature run. The other experiment supplied a
[separate transfer check](../nasa_tm_20210024918_trajectory_v1/README.md)
before changing the atlas.

The plate, approach boundary layer, nonuniform discharge, paired vortices
and lateral asymmetry are absent from both models. Nominal ratios and
rounded speeds limit precision. The center trajectory is a proxy for the
surveyed velocity maximum. This is a diagnostic of air jets only.

## Reproduction

From a checkout with the package installed, run the sonic comparison first
and then rebuild this report and the two-panel chart.

```sh
python3 -m scripts.validate_sonic_crosswind --check
python3 -m scripts.validate_crosswind --check
```

Use `--pdf path/to/19790024329.pdf` on the second command to verify the
document digest. The table was read manually. The offline check verifies
the registered observations digest and reproduces all predictions. Remove
`--check` to write the results.
