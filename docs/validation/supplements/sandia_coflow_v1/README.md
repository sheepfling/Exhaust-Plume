# Jet length and width in following air

For a 5.2 mm propane jet at 53 m/s in a 9.2 m/s air stream, the
calculated 50% centerline crossing is 135 mm from the exit. The
measured crossing is 83 mm. The model keeps the center too rich.
Across the same jet, the 10% boundary is too narrow near the outlet
and too wide at the last transverse survey.

The [data archive](https://tnfworkshop.org/data-archives/simplejet/propanejet/)
and [Sandia report](https://tnfworkshop.org/wp-content/uploads/2019/02/SandiaPropaneJet.pdf)
describe a nonreacting experiment. Use it to check dilution in a
following stream. It provides no direct test of a pressure train,
a transverse turn, hot exhaust, a vacuum expansion or a visible flame.

## What the measurements cover

All distances below use the tube inner diameter D. Width is the full
distance between outer crossings of the same mass fraction, including
both sides of the axis. Station labels are nominal. The comparisons
use the recorded positions. The [protocol](protocol.json) specifies
the columns, interpolation rules and controls. Its choices were
recorded before scoring, after examining the source and its layout.

| Location | Jet fraction by mass | Measured in D | Modeled in D |
| --- | ---: | ---: | ---: |
| Centerline distance | 50% | 15.879 | 25.939 |
| Width at 15 D | 50% | 0.378 | 1.257 |
| Width at 15 D | 10% | 3.065 | 2.461 |
| Width at 30 D | 10% | 4.285 | 3.580 |
| Width at 50 D | 10% | 4.019 | 4.437 |
| Width at 15 D | 5% | 3.485 | 2.661 |
| Width at 50 D | 5% | 6.874 | 5.223 |

The last centerline sample, at 62.42 D, contains 11.2% propane by
mass. The calculation gives 24.1%. There is no measured 10% crossing.
The modeled 10% distance of 191.86 D (1.00 m) and the 1% tail of
4,971 D (25.85 m) extend beyond these data. Only the six widths above
have a measured crossing on each side. Zero predicted width means the
cut has already closed. Missing measured widths stay open in the
[results](comparison.json).

| Quantity | Axial samples | Axial RMS error | Transverse samples | Transverse RMS error |
| --- | ---: | ---: | ---: | ---: |
| Mixture mass fraction | 15 | 0.1737 | 101 | 0.1125 |
| Density, kg/m³ | 15 | 0.1338 | 80 | 0.0460 |
| Axial speed with jet seeding, m/s | 28 | 6.276 | 80 | 6.246 |
| Axial speed with air seeding, m/s | 24 | 5.017 | 111 | 4.142 |

Velocity measurements are conditional on which stream was seeded.
These are two comparisons with a single modeled speed at each point.
Do not pool the observations or interpret either as an unconditional
mean. The model supplies the ambient value outside its outer rim.
This includes 38 of the 101 transverse fraction samples. The first
radial table gives fraction and fluctuation, with no density.

## Which choices matter?

- Follow Table 1 for the primary 9.2 m/s stream. The 9.5 m/s value
  in the Rayleigh files gives 26.15 D for the 50% crossing and
  194.94 D for the 10% crossing.
- At 9.2 m/s, raising the shear coefficient from 0.060 to 0.075
  lowers the centerline fraction RMS error to 0.1154 and the RMS
  error over the six widths from 0.932 D to 0.716 D. It increases
  the jet-seeded axial speed RMS error to 6.616 m/s. The 50%
  crossing still lies at 21.74 D. The default stays at 0.060.
- The model's 50% and 10% axial distances agree to 0.001 D on all
  four aligned radial grids. Across 36 runs, the maximum flux
  residual is below 3.0 × 10⁻¹³. The stationwise error against
  the integrated entrainment equation is below 7 × 10⁻¹⁰. These
  tests isolate numerical behavior from differences with the jet.
- The [Dowling jets](../dowling_round_jets_v1/README.md) provide
  another check. Adding the reported small air speed moves the
  predicted 10% crossing from 83.80 to 86.43 D at Reynolds number
  5,000 and from 85.80 to 86.60–86.76 D at 16,000. The corresponding
  fits give 45.36 and 48.04 D. Accounting for the ambient air speed
  increases the discrepancy in both cases.

## Reproduce the comparison

Use a uniform discharge, constant heat capacities with [propane
properties from NIST](https://webbook.nist.gov/cgi/cbook.cgi?ID=C74986&Mask=1),
dry air at 294 K and assumed ambient pressure of 101,325 Pa. Gravity,
the tube profile, walls and streamwise pressure gradients are omitted.
For a pressure-matched, unchoked jet, write B for total mass flow divided
by source mass flow, j for jet speed and w for the axial air speed.
The independent check integrates √(j + w(B − 1)) with respect to B
from 1 to the section mass ratio and compares it with the integrated
shear term at every station.

Download the original [ZIP](https://tnfworkshop.org/wp-content/uploads/2019/02/SandiaPropaneJet.zip)
and report above. The replay verifies the recorded hashes before
processing the observations. The repository keeps aggregate results.

```bash
python3 -m scripts.validate_coflow --archive SandiaPropaneJet.zip \
  --report SandiaPropaneJet.pdf --check
```
