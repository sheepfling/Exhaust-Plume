# How far does a choked jet travel?

[Compare sizes and sections](../../../coverage/sonic_face.html) ·
[Gas and dimensions](../../../coverage/sonic_face_v1.csv) ·
[Pressure trials](trials.csv) · [Gas regions](regions.csv) ·
[Pressure cell transfers](handoffs.csv) · [Scores](comparison.json)

The direct calculation prescribes Mach 1 at the exit of a circular
converging nozzle. It resolves an entrance from the exit to a
supersonic handoff. A further section checks whether the flow
remains outgoing. Pressure cycles can begin before that handoff.
The downstream calculation carries the partial cycle forward and
uses the shared disk once.

## Two comparisons

- The [spacing protocol](protocol.json) specifies ten underexpanded
  cold-air jets. Each has a 38 mm exit, 303.15 K supply, assumed air
  at 293.15 K and 101,325 Pa, and a reservoir to ambient pressure
  ratio from 2.06 to 3.67. Both the imposed wind of 50 m/s and the
  crossflow entrainment coefficient of 0.3 are model assumptions.
- The [size guide protocol](guide.json) selects the 30 choked sources
  with exit pressure above ambient and no greater than four times
  ambient. This gives 30 still and 62 wind settings, including 1,
  5 and 50 m/s. These sources use their original air intake law,
  with a crossflow coefficient of 1.0. They also have a standard
  bulk field and three [starting expansion estimates](../../../coverage/sonic_shapes.html).
  All 92 settings are already in the size guide. Compare within
  each source to isolate the treatment of the entrance.

For each launch there are 12, 16, 24, 32, 48 and 64 pressure rings,
plus four 16-ring changes. These vary the handoff, the outlet buffer,
the axial resolution and the downstream step separately. Their ten
pressure solutions are common to all winds of the same launch. Wind
changes the air intake, core erosion, path and position of each cell.
The pressure model does not resolve asymmetric shocks.

Publish a direct region only if all ten trials meet the
[mixed-flow tests](../../../mixed_pressure.md#equations-and-numerical-checks)
and reach two consecutive cycles with every ring within 1% of ambient.
For each wind, require a nonoverlapping field at three mixing
resolutions. The retained field uses 32 pressure rings and 128 aligned
mixing rings. A blank result records a failed check. The ten-trial
range describes numerical sensitivity.

## What passed at the original budget?

Of 400 pressure trials, 370 reached decay. Eleven reached the
30,000 iteration budget, 13 encountered an axial sonic limit,
five failed the downstream buffer check and one failed at the
outer contact. A failed trial leaves the last pressure cell unknown.

| Set | All ten trials | Straight fields | Wind fields |
| --- | ---: | ---: | ---: |
| Size guide | 15 of 30 | 15 of 30 | 29 of 62 |
| 38 mm jets | 8 of 10 | 8 of 10 | 8 of 10 |

The 60 supported fields include 1,176 complete cycles on the
retained grid, 19 or 20 per field. The largest relative error in
mass, exhaust, momentum or energy across the 1,116 shared faces
is below 4.45 × 10⁻¹¹. These checks test the transfer from one
cell to the next. They cannot determine whether the predicted
damping rate matches a real jet.

## Reading a 38 mm example

At [pressure ratio 3.67](../../../coverage/sonic_face.html#sonic-face-3.67-mixed1.0-buffer0.5/50/0.1/pressure-cells/peak_departure)
the pressure calculation gives 20 complete cells, with 17–20 across
the trials. Pressure decay occurs at 0.638 m along the straight path
and 0.622 m in wind. The exhaust continues to mix beyond both points.

| Wind | Exhaust by mass | Path (m) | Width (m) | Axial (m) | Drift (m) | Mean T (K) | Mean Mach |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Still | ≥50% | 0.823 | 0.0537 | 0.823 | 0 | 249.3 | 0.995 |
| 50 m/s | ≥50% | 0.766 | 0.0538 | 0.755 | 0.106 | 249.7 | 0.994 |
| Still | ≥10% | 4.074 | 0.298 | 4.074 | 0 | 292.0 | 0.189 |
| 50 m/s | ≥10% | 3.668 | 0.268 | 2.604 | 2.243 | 292.1 | 0.230 |
| Still | Whole | 40.56 | 14.91 | 40.56 | 0 | 293.2 | 0.004 |
| 50 m/s | Whole | 82.07 | 2.03 | 9.83 | 80.15 | 293.2 | 0.145 |

Width is the widest diameter normal to the path. Temperature and
Mach are volume means. The whole envelope includes the dilute rim and
ends when local exhaust, temperature difference and relative speed
recover within the [mixing limits](../../../full_plumes.md#how-far-is-the-plume-if-i-change-the-cutoff).
The long wind path mostly measures the drift of very dilute gas.
The 10% portion is shorter in wind even though this outer path is longer.

## What can be checked against measurements?

[Mercier's thesis](https://bibliotheque.ec-lyon.fr/documents/TH_T2607_bmercier.pdf)
and the [earlier measurement record](../mercier_sonic_spacing_v1/README.md)
identify the early schlieren periods. Only nine settings have matching
labels. The 3.67 example has no paired observation. For each match
compare the average over the same three or four cycles, in exit
diameters. The 32-ring prediction is scored only when the complete
direct calculation is supported. Compare to an assumed density drop
of 0.002 only where all fifteen earlier controls support the period.
A measured period cannot validate the total count, late damping,
wind trajectory, plume width, temperature or dilution length.

All ten trials reached decay at eight of the ten nozzle settings.
At 2.06 and 2.14 the 64-ring calculation stopped after 30,000
iterations. The seven accepted settings with observations are 2.22,
2.27, 2.52, 2.84, 2.97, 3.05 and 3.42. Four of these settings also
support the earlier calculation with the prescribed density drop.

| Inlet | Settings | Geometry | Bias in D | RMS in D | Mean absolute relative error |
| --- | ---: | --- | ---: | ---: | ---: |
| Direct | 7 | With mixing | −0.0612 | 0.0738 | 5.26% |
| Direct | 7 | Reference | +0.0271 | 0.0283 | 2.86% |
| Direct, common | 4 | With mixing | −0.0557 | 0.0716 | 4.98% |
| Direct, common | 4 | Reference | +0.0316 | 0.0325 | 3.49% |
| Assumed drop, common | 4 | With mixing | −0.0595 | 0.0736 | 5.43% |
| Assumed drop, common | 4 | Reference | +0.0270 | 0.0278 | 2.96% |

D is the exit diameter. Bias is model minus measurement. Every direct
prediction is too short with mixing and too long without it. None of
the seven measured means lies within the corresponding numerical
range. The modest change from the assumed entrance on four common
settings does not account for this shift in sign. The
[continuation plan](continuation.json) tests the iteration budget and
the existing core contraction choices separately. Keep the 30,000
iteration settings as the original comparison.

## What changes with 60,000 iterations?

All 180 pressure trials on 18 selected sources now reach the decay
condition. Ten previously unresolved sources add 24 fields with
400 pressure cells. The other eight reproduce their earlier results.
Across these 40 wind fields, no reported cell balance bound exceeds
4.35 × 10⁻¹¹. See the [trial comparison](continuation_trials.csv),
[gas regions](continuation_regions.csv) and [balances](continuation_handoffs.csv).

Counting each of the 40 inlet settings once at its longer budget,
33 have a pressure solution. They include 23 of the 30 sources
from the size guide and all ten cold jets. That gives 84 wind fields,
1,576 cells and 1,492 cell boundaries. The [seven remaining settings](../sonic_entrance_v1/protocol.json)
encounter sonic, contact or outlet limits. No numerical limit is a
physical end of the plume.

On the nine measured cold jets the longer run gives the following
[spacing comparison](continuation_scores.json). The exponent
changes how the reference pressure intervals contract as the core
loses gas to the mixing layer. The unmixed reference has mean absolute
relative error of 3.20% with all nine predictions too long.

| Contraction exponent | Mean absolute relative error | Shorter than measured | Longer than measured |
| --- | ---: | ---: | ---: |
| 1 (default) | 4.17% | 8 | 1 |
| 0.5 | 2.34% | 5 | 4 |
| 0.25 | 1.91% | 4 | 5 |
| 1.5 | 7.14% | 9 | 0 |

Only two of the nine measured periods fall within the default numerical
ranges. The best choice on these nine points would need independent
evaluation. The model keeps its original exponent. The measurements
say little about the late cells, wind or dilute plume boundary.
Read the [contraction table](continuation_contraction.csv) alongside
the [direct comparison](../../../coverage/sonic_face.html#npr-sonic-2/50/0.1/pressure-cells/peak_departure/60000).

## Reproduce the comparison

Use the [saved example](../../../mixed_pressure.md#apply-the-nozzle-state-at-mach-1)
for one high-resolution plume. These commands repeat the complete
pressure and gas calculations and verify the comparison and meshes.

```sh
python3 -m scripts.validate_sonic_face --check
python3 -m scripts.validate_sonic_continuation --check
python3 -m scripts.coverage_sonic_face --check
node scripts/check_mixed_meshes.cjs --sonic --check
node scripts/check_mixed_meshes.cjs --continuation --check
```

For the period errors, add `--pdf /path/to/TH_T2607_bmercier.pdf` to
the first two commands. Each verifies the source digest before extracting
the measurement labels. The repository retains model outputs and
aggregate errors. The source document and individual observations
are excluded.
