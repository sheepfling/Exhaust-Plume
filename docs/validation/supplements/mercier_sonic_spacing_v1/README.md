# Early shock spacing after a choked exit

[Launch study](../../../coverage/sonic.html) · [Protocol](protocol.json) ·
[Model calculations](predictions.csv) · [Aggregate scores](comparison.json)

The [experiment by Mercier, Castelain and Bailly](https://doi.org/10.1017/jfm.2017.336)
used round, underexpanded air jets. Its mean periods from schlieren
images provide a check on the first three or four oscillations. The
test cannot establish a decay length, a count of visible cells or a
far-field plume diameter.

## Results

Of nine matched settings, six reach the required cycle in the primary
calculation. Only four reach it on all five ring grids and all three
starts. Compare the same four settings in both columns.

| Spacing metric | Coupled to entrainment | Before entrainment |
| --- | ---: | ---: |
| Mean signed error, in exit diameters | −0.0594 | +0.0270 |
| RMS error, in exit diameters | 0.0736 | 0.0278 |
| Mean absolute relative error | 5.43% | 2.96% |
| Predictions shorter than the measurement | 4 of 4 | 0 of 4 |
| Measurements within the range of all 15 predictions | 0 of 4 | 0 of 4 |

The mixed plume compresses the distance between the cycles too much
on these four settings. Omitting that distance correction overshoots
all four. The comparison alone cannot isolate whether the cause is
the pressure solution, entrainment, core shrinkage or how a simulated
cycle is identified in an image. The spread across numerical settings
misses the observed difference. It supplies no confidence interval.

## Inputs and measurement

The setting table gives nozzle pressure ratios. Use the measured ratio
directly with a 38 mm converging outlet, dry air and 303.15 K total
temperature. Reference ambient conditions of 101,325 Pa and 293.15 K
are assumptions. Match the setting and spacing tables by identical
fully expanded Mach labels. The last rows differ, 1.50 and 1.51. The
tenth pressure setting has a calculation but no paired score. At the
other nine, take the specified number of periods upstream of the
reported source. The model quantity is the distance from the exit to
the end of that many full oscillations, divided by the count and by
the exit diameter.

Each launch uses a short isentropic expansion followed by an independent
annular march. The primary run has 64 rings and a drop of 0.002 in log
density. The other grids have 32, 96, 128 and 192 rings. The other
drops are 0.001 and 0.004. The four-cycle cap avoids unnecessary later
cycles for this early-period test. It cannot identify dissipation. The
[full train study](../../../coverage/sonic_v1.csv) continues beyond
four cells with separate guards. The model and [scoring rules](protocol.json)
were fixed at `fa7e48b7` after inspecting the tables and before computing
these predictions. No parameters were fitted to these measurements.

## Reproduce

The [Lyon library archive](https://bibliotheque.ec-lyon.fr/documents/TH_T2607_bmercier.pdf)
includes the article. Tables 2 and 5 appear on PDF pages 126 and 143
respectively. The extractor checks the entire file against the recorded
digest, reads the tables with Poppler and verifies the join. From the
repository root run

```sh
python3 -m scripts.validate_sonic_spacing --check --pdf /path/to/TH_T2607_bmercier.pdf
```

Omitting `--pdf` recomputes all 150 model runs and checks the binding
between predictions and archived results. A fresh score requires the
source. The repository retains protocol inputs, model results and
aggregate errors. The article, its figures and individual measured
spacings remain outside the distribution.
