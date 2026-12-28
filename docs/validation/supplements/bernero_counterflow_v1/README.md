# Mean penetration into an opposing stream

[Stefano Bernero, *A Turbulent Jet in Counterflow* (TU Berlin, 2000)](https://webdoc.sub.gwdg.de/ebook/diss/2003/tu-berlin/diss/2000/bernero_stefano.pdf#page=53)
reports axial penetration for opposed round jets. Use the filled laser
Doppler anemometry markers in Figure 3.6 on printed page 41. Take the
10, 5 and 2 mm nozzles separately. The abscissa is jet speed divided
by the magnitude of the opposing velocity. The ordinate is the distance
to mean centerline stagnation in nozzle diameters. The figure applies
a confinement screen. Neither a concentration boundary nor the maximum
reach of a fluctuating jet is measured by this ordinate.

## Read the measurements

[The table](lda.csv) has 22 distinct markers. Use panel a up to a
speed ratio of five and panel b above five. The two panels share
points. Do not append overlapping observations. The extraction uses
the centers of the vector symbols and the four corners of each plot
in the coordinates produced by Poppler. It checks path types, marker
shapes, fill and symbol sizes. The path numbers are zero based among
stroked paths on PDF page 53. The input digest and the expected
observations are pinned separately. The plotted coordinates are
approximate. Two decimal places distinguish the readings and carry
no claim of measurement accuracy.

Run the check with a local copy of the cited PDF and `pdftocairo`.

```bash
python3 -m scripts.digitize_bernero_counterflow bernero_stefano.pdf --check
python3 -m scripts.validate_counterflow --check
```

## What the test measures

[The comparison](comparison.csv) applies the standard uptake law
without fitting any constants. In an equal-density, pressure-matched
jet with a uniform exit and speed ratio $a$, the integral of the
development factor through zero net forward impulse is
$a^2/[6\alpha(a+1)]$ diameters. The default uses $\alpha=0.06$,
a starting factor of 0.1 and a development length of six diameters.
The second calculation uses full uptake from the lip. The numerical
errors compare this bulk impulse distance with the measured zero of
the axial velocity on the centerline. Those definitions may differ.
Compare the earlier drawing limit separately.

The speed ratio rounded to 1.00 supplies no forward interval. At
the remaining 21 points the developing-jet estimate lies above the
observed distance every time. The median absolute relative error is
22.1%. Even the earlier drawing limit passes the measured stagnation
point at ratios 1.30 and 1.60. At the 15 points with speed ratio
at least five, the median absolute relative error is 16.5% with
development and 5.94% with full uptake from the lip. No closure is
selected on this comparison. It was designed after inspecting the
published results. These measurements supply neither a correction
factor for hot compressible exhaust nor an upper or lower bound on
its extent. Pressure interaction, returning gas, width, dilution and
the off-axis velocity field require separate evidence.
