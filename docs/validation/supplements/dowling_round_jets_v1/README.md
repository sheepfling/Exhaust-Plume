# How far does 10% jet gas reach?

[Change the mixing rate](../../../coverage/mixing.html#dilution) ·
[Registered comparison](protocol.json) · [Model results](comparison.json) ·
[Full plume sizing](../../../full_plumes.md)

The model gives **too much length and too little spreading** in the
low-speed comparison. Increasing the shear coefficient improves this
comparison while degrading the agreement with high-speed velocity
surveys. Keep the coefficients visible when quoting a size.

## What we compared

David Russell Dowling measured mixing in two low-speed round jets at
Caltech. See [his 1988 thesis](https://thesis.caltech.edu/2571/) and
[Dowling and Dimotakis, 1990](https://authors.library.caltech.edu/records/k8vsy-53167).
The papers share these experiments. The
[thesis](https://thesis.caltech.edu/2571/3/Dowling_dr_1988.pdf#page=54)
reports centerline fits to **mass fraction**. See the conversion from
mole fraction on PDF page 242, Eq. E.2. Use Tables A-1 and A-2 on
PDF pages 201 and 202 for diameters, velocities and molecular masses.
Use the nozzle gas names in the text and the table masses. The formula
next to ethylene in Table A-1 is inconsistent with its name and mass.

The [protocol](protocol.json) was recorded in `831e10ed` before the
solver comparison. The reported fits and graphs were visible. The
model treats each flow as a uniform, pressure-matched subsonic jet into
a stationary gas at 295 K and 101,325 Pa. These are reference conditions.
We omit axial coflow, gravity, the enclosure and the wall layer. The
source file lists the assumed constant specific heat ratios and the
original coflow. A second run adjusts the uniform disk to match the
reported momentum diameter. Normalize both by the physical exit
diameter D. Re denotes the exit Reynolds number.

For position x in diameters, the fitted central mass fraction is
`K (d*/D) / (x − x₀/D)`. We use the reported momentum diameter d*,
virtual origin x₀ and decay constant K. Solve this expression for x at
10% and vary K by the reported amount. The resulting range omits
other uncertainties. It is an interpolation of each fit within the
experimental interval. There was no direct measurement of the last
10% section. None of the 50%, 5% or 1% fitted crossings is inside either
survey. Leave them out of the error calculation.

| Jet | Survey positions in D | Fitted 10% length in D | Atlas length in D | Excess length | Momentum correction |
| --- | --- | ---: | ---: | ---: | ---: |
| Ethylene into nitrogen, Re 5,000 | 20, 40, 60, 80 | 45.36 (44.88–45.84) | 83.80 | 84.8% | 77.2% |
| Propylene into argon, Re 16,000 | 30, 90 | 48.04 (47.03–49.04) | 85.80 | 78.6% | 74.9% |

For a width check, use the radius where the mean concentration falls
to half its value on the axis. The fitted curve on Figure 3-1 gives
`r₁/₂ / (x − x₀) ≈ 0.111` in consistent length units. The figure shows
a single fit to the first experiment. Figure 3-2 repeats that fit.
The protocol gives the plot coordinates for both readings on the
300 dpi image objects extracted from the original PDF pages 55 and 56.
Horizontal scale is 0 to 0.25. At the 0.5 ordinate the two readings
give about 0.1115 and 0.1109. The wider interval 0.108–0.114 accounts
for reading the line. It has no statistical confidence level. Only
compare the four positions of the first experiment. The model's
half-radius bias there is −2.52 D, with a root mean square error of
2.68 D. Point samples use the same annular owners as the plume export.

## Independent check of the numerical lengths

For this pressure-matched parallel jet in still surroundings, write
z for total flow divided by nozzle mass flow. Let L be the mixing
development scale, i the initial fraction of developed shear, α the
shear coefficient and Dₑ the exit diameter times the square root of
the jet-to-surroundings density ratio. The entraining surface grows
as the mean speed declines. Substitution in the section mass balance
cancels the mixed density and yields

```text
dz/dx = (4α/Dₑ) [1 − (1 − i) exp(−x/L)]
z(x) = 1 + (4α/Dₑ) [x − (1 − i) L (1 − exp(−x/L))]
```

Here x and L are in metres. The continuous profile's center fraction
after loss of the pure plateau is `2 / [(1 + ε) z]`, where ε is the
rim-to-peak fraction. Find the distance where this equals each cutoff
and compare with the actual aligned annuli. All 64 combinations of
source, exit correction, grid and mixing coefficient agree to within
1e−8 relative error for all four lengths. The mass, exhaust, momentum
and energy checks are within 1e−11. The method checks the numerical
implementation. Both calculations use the same entrainment law.

## Why a larger constant is insufficient

We also ran all four coefficients through the existing
[Eggers and THX5 comparisons](../full_plume_mixing_v1/README.md).
This was a follow-up after scoring the two slow jets. The observed
coordinates, reference conditions and score definitions are unchanged.
The first two error columns use the physical openings above. The
remaining columns give root mean square errors at the original NASA
survey locations. All use the aligned 128-ring grid with 1,281 requested
tail stations. The JSON also retains the earlier fixed 32-ring grid.

| Shear | Re 5,000 length | Re 16,000 length | Mach 2.22 axis speed / exit speed | Mach 2.22 half-speed radius / exit radius | Mach 2 speed | Mach 2 temperature |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.060 | +84.8% | +78.6% | 0.080 | 0.543 | 30.48 m/s | 12.20 K |
| 0.075 | +50.2% | +45.1% | 0.138 | 1.548 | 47.60 m/s | 11.17 K |
| 0.090 | +27.1% | +22.8% | 0.182 | 2.614 | 62.52 m/s | 12.10 K |
| 0.105 | +10.7% | +6.9% | 0.217 | 3.764 | 74.93 m/s | 13.08 K |

The default remains 0.060. The low-speed results give no correction
factor for hot, compressible or turning plumes. The surveys cannot
verify pressure decay or the distant mixing endpoint.

## Reproduce

```sh
python3 -m scripts.validate_scalar_spreading --check
python3 -m scripts.validate_mixing_profiles --check
python3 -m pytest -q tests/src/validation/test_scalar_spreading.py
```

Remove `--check` from both commands to rebuild the JSON and chart,
in that order. Add `--thesis path/to/Dowling_dr_1988.pdf` to the first
command to check the source digest. The [calculation](../../../../scripts/validate_scalar_spreading.py)
uses the documented fit parameters directly. The original PDFs and
plots remain with the publishers.
