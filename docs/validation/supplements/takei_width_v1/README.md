# Width of a round jet in an opposing current

[Inspect the widths](../../../coverage/counter_profiles.html#opposedWidths) ·
[Reading protocol](protocol.json) · [Measured contours](readings.csv) ·
[Predictions and limits](comparison.csv) · [Errors](summary.csv)

A forward calculation can be too narrow **before** the last computed section.
In four labelled sections of two water jets, the diameter of the 20% dye region
is 60.7% too small on average. The calculation is exploratory. Do not
use the difference here as a correction factor for a hot gas.

## Measurement

[H. Tsunoda and J. Takei, 2006](https://doi.org/10.1299/jfst.1.105)
measured cross sections normal to a round jet directed into a nearly
uniform current. The 5 mm opening discharged dyed water into water.
The current speed was about 0.16 m/s. Figure 5 on printed page 108
shows the mean concentration at exit to current speed ratio 2.9.
Figure 6 shows it at 5.1. The authors put the mean stagnation points
at about 8.1 and 14.3 diameters. The two other ratios of the
[centerline study](../tsunoda_counterflow_v1/README.md) nearest these
settings do not represent the same runs.

Use the time mean concentration divided by the exit concentration.
For the pixels inside the 20% contour compute the diameter of a disk
with the same area. This is a diameter at a specified station along
the original axis. The largest width anywhere along the jet can be
different. These images can include returning dye and fluctuations
of the jet position.

| Panel | Speed ratio | Station in D | Measured diameter in D | Default model | Full uptake |
| --- | ---: | ---: | ---: | ---: | ---: |
| 5a | 2.9 | 2 | 3.16 | 1.19 | 1.83 |
| 5b | 2.9 | 4 | 4.58 | 1.56 | — |
| 5c | 2.9 | 6 | 5.25 | 2.11 | — |
| 5d | 2.9 | 8 | 4.15 | — | — |
| 6a | 5.1 | 2 | 2.57* | 1.16 | 1.63 |
| 6b | 5.1 | 6 | 3.99 | 1.80 | 2.91 |
| 6c | 5.1 | 9 | 5.22* | 2.49 | — |
| 6d | 5.1 | 15 | 4.91 | — | — |

The dash leaves unsupported sections empty. Stars identify two
contours inferred from the neighboring colors. Their errors stay
separate from the six explicitly labelled contours. At 2 D the
authors report a possible optical contribution from the nozzle and
the upstream dye. Omitting those images leaves three labelled
sections within the default calculation. They average 60.2% low.

The default model reaches four labelled sections. Full uptake
from the exit reaches only two. On those same two sections the
mean diameter shortfall changes from 58.6% to 34.5%.
Both predictions remain below both reading intervals.
A shorter reach cannot demonstrate a better fit at the other stations.

## Reading intervals

The [extractor](../../../../scripts/digitize_takei_width.py) reads the
original color rasters from page 4 of the [journal PDF](https://www.jstage.jst.go.jp/article/jfst/1/2/1_2_105/_pdf).
It checks the positions of the five printed ticks on each axis. The
two axes have separate pixel scales. At the chosen contour the two
fills are shades of blue or cyan. Remove the neutral gray component
and classify the color by its green to blue ratio. The midpoint
between the two reference fills sets the nominal threshold. Include
warmer interior colors. Close two-pixel gaps, keep the largest connected
component and fill holes caused by overprinted numerals. Check that
the center is inside and the entire component lies clear of the crop.

Repeat at 35% and 65% of the transition between colors. Allow two
pixels inward or outward for the edge and one pixel on each end tick.
The minimum and maximum across these variants define a reading range.
The range describes sensitivity to the extraction choices. It cannot
quantify the precision of the experiment. The additional digits in
the CSV allow reproduction of the reading.

## The forward model

Use the same [opposing mass balance](../../../../scripts/validate_counterflow.py)
and two development laws as in the centerline check. Normalize speed by
the opposing speed and lengths by the nozzle diameter $D$. Let $a$ be
the exit speed ratio, $b$ the imported mass per unit discharge and
$f$ the local exhaust fraction. At equal density the velocity law is
$u=(a-b)f$. In the mass flux coordinate $w$ of the whole disk,
$E[f]=1/(1+b)$. Conservation of mass gives the squared width at
threshold $c$.

$$
(W_c/D)^2 = \frac{a(1+b)}{a-b}
  \int_{\{f\ge c\}}\frac{dw}{f}.
$$

Here $w$ goes from zero to one. A possible pure central plateau
has length $1-h$, and the rest of the mass coordinate lies on a
linear ramp from $p$ to $rp$, with $r=0.01$.

$$
h=\min(1,2b/[(1+b)(1-r)]),\qquad
p=\min(1,2/[(1+r)(1+b)]).
$$

For $0<c\le p$ the integral is
$1-h+h\log(p/\max(c,rp))/[p(1-r)]$. At larger thresholds the
section is empty. The [implementation](../../../../scripts/validate_counterflow_width.py)
checks the low-speed limit against concentration-aligned gas rings
in the native solver.

## Can a change in entrainment account for the discrepancy?

We derived these limits after examining the contours. They diagnose
the model and are separate from the planned station comparisons.

The forward speed cut requires $b\le(a-1)/2$. For $c=0.20$ and
both speed ratios the integral above increases up to this cut.
While a plateau exists, $\log(1/c)/(1-r)>1$. When the entire
section lies on the ramp, $p>e c$ even at the cut. Then
$\log(p/c)/p$ increases as $p$ falls. The prefactor increases too.
The maximum diameters before the cut are therefore 2.16 D at 2.9
and 3.06 D at 5.1. **All four labelled widths within the default
forward interval exceed these limits**, including their lower reading
bounds. Changing the development rate can move the cut without
increasing either maximum.

A second bound removes the assumption of a linear ramp. Retain
$u=(a-b)f$ and a nonnegative mass flux measure. For $f\ge c$,
convexity gives $1/f\le(1+c-f)/c$ and also $1/f\le f/c^2$.
Below the threshold use a zero integrand, which still satisfies
both bounds. The resulting bounds on area increase with $b$.
At the speed cut, writing $\mu=2/(1+a)$ yields

$$
W_c/D\le\sqrt{a\min\left((1+c-\mu)/c,\ \mu/c^2\right)}.
$$

At ratio 2.9 this gives 3.16 D. The lower readings at 4 D and
6 D are 4.44 D and 5.10 D. A different radial profile alone still
cannot give those widths. The assumption of forward transport,
the relation between local speed and tracer and the use of a fixed
axis for a time mean require further testing.

## Reproduce

Poppler provides the pdfimages command for the first step. The rest
of the checks use the stored numbers.

```bash
python3 -m scripts.digitize_takei_width article.pdf --check
python3 -m scripts.validate_counterflow_width --check
python3 -m scripts.validate_counterflow_profiles --check
python3 -m pytest -q tests/src/validation/test_counter_profiles.py
```
