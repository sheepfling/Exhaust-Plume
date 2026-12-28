# Is the assumed exit area credible?

[Check a condition](../../../coverage/attachment.html) ·
[Method](protocol.json) · [All settings](conditions.csv) ·
[Upstream gas at candidate sections](wall_points.csv) ·
[Totals and source hashes](comparison.json)

A plume can conserve mass and energy downstream of an incorrect
nozzle exit. If overexpanded gas separates from the wall upstream,
its actual discharge may have a smaller core and a recirculating
region. No separated flow is computed here. The check identifies
conditions that need an independently measured or calculated exit
profile before relying on the size or shock cells.

## Source and limits

Use E. Leon Morrisette and Theodore J. Goldberg, [NASA TP-1207](https://ntrs.nasa.gov/citations/19780022611),
August 1978. The [report](https://ntrs.nasa.gov/api/citations/19780022611/downloads/19780022611.pdf)
and its identifier and digest in the protocol fix the source. Compare
equations 8 to 10, figures 6, 7 and 10 and the example in the appendix.
Assume a turbulent boundary layer. The guide does not establish
transition or resolve the pressure at the wall.

Restrict the study to choked, divergent nozzles in still air at γ = 1.4
with an overexpanded design. Distinguish the ideal design pressure
from the back-pressure-adjusted state, including an internal normal
shock. Keep both in the [table](conditions.csv). Treat an equivalent
circular exit as a design reference without a known wall. Never
transfer the still-air result to the wind case.

1. **Exit pressure limit.** Divide supply pressure by ambient and
   compare to 1 + 0.39 times the design total-to-static pressure
   ratio. Repeat with the parallel exit at the same area ratio.
   The columns `margin` and `axial_margin` are ratios to the two
   limits. Require both above one for an above-limit classification.
   Both at or below one flag possible separation. Treat disagreement
   separately. Apply the test only if both design pressure ratios
   are between 4 and 300. These limits are our working interval
   within the data plotted in figure 7. They exclude extrapolation.
2. **Candidate section on a bell.** Solve equation 10 for the upstream
   Mach number using the associated isentropic pressure ratio. The
   fitted static-to-ambient ratio is 1.082 − 0.363 M + 0.0386 M².
   Require Mach between 2.4 and 4.5. Use the area relation for the
   ideal flow and exclude the interval near the exit from equation 8.
   The section area divided by throat area must be strictly below
   1 + 0.8 times the excess of the exit area ratio over one.
   Invert the actual piecewise cubic contour to recover the distance
   from the throat. The reported length fraction is axial. Check
   pressure, mass flow, enthalpy and the Mach number at the recovered
   area. This calculation has its own range independent of the exit
   pressure check.

The appendix uses a 15° cone with an area ratio of 8.125. At γ = 1.4
the calculated pressure ratio at point B is 40.06, consistent with the
graphical value of about 40 in figure A3. This checks the formula.
The number is not an additional observation of a plume.

## Results

Use the [size guide](../../../coverage/sizes.html) with its pressure
refinements applied. The generation check compares the gas fields and
dimensions against the published size table for all 9,732 conditions.
It also verifies the exact calculation inputs. There are 7,826 finite
sizes, 1,221 initial expansion windows and 685 withheld turns. The
sample includes settings with the same physical conditions.

Of 421 eligible settings, 258 lie outside the chosen range of design
pressure ratios. The exit test gives 91 above the limit, 72 at or
below and no disagreement. Among the 72, the usual guide has 52 bulk
pressure estimates and 20 internal shocks. None carries a resolved
external train. Of the 91 above the limit, only 12 have a standard
resolved train. The exit check alone cannot supply a cell count.

The independent contoured wall test gives 28 candidate sections.
There are eight among the 72 and twenty outside the exit pressure
test range. Eleven of the 28 coincide with a modeled internal shock
branch and seventeen with a supersonic discharge. No above-limit case
has an interior candidate. The two tests should not be added together.

The [25∶1 example at 5 km](../../../coverage/attachment.html#alt-bell25-05km-still?min=10)
has a section of diameter 0.369 m at 0.284 m from the throat. The
ideal upstream state there is about 191 K at 13.38 kPa and Mach 4.
The reported 0.564 m exit and the corresponding 10% exhaust path
of 22.71 m in still air still assume full discharge. At 10 km this
nozzle is outside both correlations. A missing point does not
establish attachment.

## Reproduce

After regenerating the size and pressure tables, run the following
checks. The optional `--paper` verifies a local copy of the original
report. Remove `--check` to write the study files.

```sh
PYTHONPATH=src python3 -m scripts.validate_nozzle_attachment --check --paper 19780022611.pdf
PYTHONPATH=src python3 -m pytest -q tests/src/validation/test_nozzle_attachment.py
```
