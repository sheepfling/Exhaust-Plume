# What remains in the center of an opposed jet?

[View measured and calculated profiles](../../../coverage/counter_profiles.html) ·
[Readings](readings.csv) · [Station comparisons](comparison.csv) ·
[Error table](summary.csv) · [Comparison plan](protocol.json)

[H. Tsunoda (2011), JSME Series B 77, 529–536](https://doi.org/10.1299/kikaib.77.529)
measured a 5 mm water jet directed upstream in a channel. The opposing
speed was about 0.17 m/s. The nozzle was near mid-depth. Particle image
velocimetry measured velocity. Fluorescence measured dye concentration.
The two centerline profiles provide different station sets. Preserve
the velocity readings downstream of mean stagnation, including the
negative values. They describe a part of the flow omitted by the model.

## Reading the graphs

Use [the journal PDF](https://www.jstage.jst.go.jp/article/kikaib/77/775/77_775_529/_pdf).
Figure 3 on printed page 531 gives velocity normalized by current
speed versus distance in diameters. Figure 7a on page 533 gives
concentration relative to its value at the exit versus distance
divided by **measured** penetration. The four values marked in
Figure 3 are 4.9, 7.4, 14.1 and 18.4 diameters in order of increasing
speed ratio. Multiplication puts the latter graph on the same
distance axis without using a prediction to locate a reading.

The [extractor](../../../../scripts/digitize_tsunoda_counterflow.py)
uses Poppler to convert the two pages to SVG. It checks the axes and
symbol shapes and reads the centers of the circles and squares and
the centroids of the triangles. The stroke numbers in the readings
are zero based among elements with a stroke width on each PDF page.
There are 204 velocity and 193 concentration symbols. Four decimals
allow repeated extraction checks. The graphs cannot establish this
many significant figures.

Reading ranges extend over the symbol, including a rounding allowance
in the recovered coordinates. For Figure 7a, the horizontal interval
also allows ±0.05 D in the printed stagnation location. This is a
sensitivity check on reading the graph. It omits sampling uncertainty,
instrument error and uncertainty in the inlet conditions.

## What can the forward model predict?

Use the same uniform, density-matched discharge and shear law as
the [penetration comparison](../bernero_counterflow_v1/README.md).
This is the no-pressure-core limit. The gas study uses an ideal gas.
Only the dimensionless transport equations with equal inlet densities
are tested here. They supply no prediction of water temperature or
hot-gas recirculation.

Let $a$ be the ratio of exit speed to opposing speed, $b$ the mass of
entrained current per unit jet mass, and $r=0.01$ the ratio of outer
to peak tracer. The model's linear ramp in mass coordinates and its
plateau give the following centerline values scaled by their exits.

$$
F=\min\!\left(1,\frac{2}{(1+r)(1+b)}\right),
\qquad \frac{V_c}{V_j}=F\left(1-\frac{b}{a}\right).
$$

Both functions decrease or stay constant as mass enters. Compare
the default shear coefficient of 0.06, starting at 10% of its value
and developing over six diameters, with the same coefficient at full
strength from the lip. Neither coefficient was adjusted using these
measurements. The plot ends each curve at the earlier of measured
zero centerline velocity and the calculation's speed cut. In the
latter, **section mean** speed equals the magnitude of the opposing
speed. The later return branch receives no calculated state.

| Speed ratio | Measured zero, D | Default cut, D | Full uptake cut, D | Default velocity error | Default dye error |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 2.4 | 4.9 | 4.92 | 1.90 | 21.6% | 32.0% |
| 3.4 | 7.4 | 7.30 | 3.50 | 29.8% | 35.5% |
| 5.5 | 14.1 | 11.69 | 7.06 | 22.5% | 31.1% |
| 7.8 | 18.4 | 16.10 | 11.07 | 22.2% | 32.0% |

The last two columns are mean absolute differences as a percentage
of the exit value. Each measurement carries equal weight within
its series. Default uptake covers 134 velocity and 143 concentration
points. Full uptake covers 77 and 75. **Compare uptake models at
shared stations** restricts both errors to those same 77 and 75.
At speed ratio 7.8 the concentration error then drops from 32.0%
to 13.7% with full uptake, but the calculated curve ends 5.03 D
earlier. At ratio 2.4 the velocity error increases from 2.6% to 14.2%
on shared stations. Keep the same model in the sizing calculation
until further evidence resolves this trade-off.

## A limit that changing the uptake rate cannot remove

After examining the residuals, we checked whether changing uptake
alone could give all the lower observed values inside the forward
region. The speed cut gives $b\le(a-1)/2$, hence

$$
F_{\min}=\min\!\left(1,\frac{4}{(1+r)(1+a)}\right),
\qquad (V_c/V_j)_{\min}=\frac{1+a}{2a} F_{\min}.
$$

These minima are the same for every development rate. A different rate
can exclude a station by stopping sooner. It cannot give a smaller value
while still covering the station. This diagnostic was added after the
planned comparison and does not constitute a holdout test.

| Speed ratio | Minimum speed | Speed markers below | Minimum dye | Dye markers below |
| ---: | ---: | ---: | ---: | ---: |
| 2.4 | 70.8% | 6 / 15 | 100.0% | 25 / 29 |
| 3.4 | 58.2% | 12 / 24 | 90.0% | 17 / 23 |
| 5.5 | 36.0% | 13 / 42 | 60.9% | 22 / 39 |
| 7.8 | 25.4% | 17 / 49 | 45.0% | 24 / 47 |

Here the denominator includes only readings whose entire horizontal
range remains in the default interval, allowing 0.05 D rounding at
the measured zero. The numerator requires the entire vertical range
to lie below the calculated minimum. **48 of 130 velocity markers
and 88 of 138 dye markers** meet that test. This limits the use of
the one-way mixing profile even before its speed cut. The next
physical check should resolve returning mass and the radial velocity
and tracer distributions together.

## Reproduce the check

From the repository root, install Poppler for the extraction step.
The profile calculations themselves use the stored readings.

```sh
python3 -m scripts.digitize_tsunoda_counterflow 77_775_529.pdf --check
python3 -m scripts.validate_counterflow_profiles --check
python3 -m pytest -q tests/src/validation/test_counter_profiles.py
```
