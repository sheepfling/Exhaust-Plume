# Radial properties of a sonic free jet

[Compare profiles](../../../coverage/expansion_reference.html) ·
[Individual samples](../../../coverage/expansion_reference_v1.csv) ·
[Original protocol](protocol.json) · [Reading coordinates](markers.json) ·
[Probe data](observations.csv) · [Uniform results](uniform.json) ·
[Angular results](angular.json)

The uniform expansion conserves section fluxes but gives the same
temperature, pressure, density and speed at all radii. This makes the
whole section qualify at half the centerline density. In the sonic
comparison that diameter is about 2.34 times the reference on average.
Giving different rings different expansion histories brings the dense
region closer to the reference. It still misses part of the variation
near the exit.

## What was compared

Use [Ashkenas and Sherman, NTRS 19660017917](https://ntrs.nasa.gov/citations/19660017917).
The [source scan](https://ntrs.nasa.gov/api/citations/19660017917/downloads/19660017917.pdf)
has SHA-256 `95ead6f25287e7664382754007cd8dc00c3afe23276a500ca71e1585a72c4317`.
The files here contain the extraction coordinates and derived values.
The original study supplies descriptions of orifices, instruments and
reference calculations. There are two different kinds of evidence.

- Equations 1 and 4 on pages 3 and 5 and the γ = 1.4 row of Table 1
  give a fit to a method-of-characteristics calculation. We use the
  two-term form beyond six nominal diameters. At x/D = 7, 8, 10, 12,
  16, 20 and 24 compare centerline Mach, density relative to the sonic
  state and diameter at half the centerline density. The fit starts
  from an approximately Mach 1.10 calculation. The modeled plane is
  sonic. No effective diameter is fitted. Use the same virtual origin
  for axial Mach and the half-density cone.
- [Figure 4, PDF page 24](https://ntrs.nasa.gov/api/citations/19660017917/downloads/19660017917.pdf#page=24)
  shows Mach inferred from probe surveys at four axial stations. Read
  all ten symbols per station and exclude the drawn lines. The 400 dpi
  pixel crop and tick positions are in `markers.json`. Interpolate in
  local tick intervals on both sides to allow for skew and uneven scan
  scale. Recompute with an eight-pixel shift in each direction. The
  resulting ranges measure sensitivity to reading the figure. They
  do not quantify probe, interpretation or model uncertainty.

Use the 0.01 m² circular sonic throat at 2.0265 MPa and 800 K in vacuum.
The project uses dry air at γ = 1.4. The two other sizes repeat the
dimensionless solution at 0.001 and 0.1 m². They are controls for scale.
Experimental Reynolds number, chamber pressure, transonic profile and
gas preparation differ. No absolute vacuum length, gas temperature or
physical plume edge is validated here.

## How the models were scored

The [preregistered procedure](protocol.json) was frozen in local commit
`a775742d` for the **uniform model** before calculating its scores.
The angular alternative was developed after reviewing the discrepancies.
It uses the same reference locations and denominators. The comparisons
with that alternative are development evidence and still require a new
independent evaluation. The measured Mach rise at x/D = 1.35 is about
2.49, compared with 1.42 for the angular model and zero for the uniform
calculation. The reading interval for that observed change is 2.39–2.59.

For each requested x, interpolate scalar fields and annulus boundaries
linearly between neighboring sections. Use the first ring containing the
requested radius. For the angular half-density width take twice the last
qualifying radius and verify the inner rings form a disk. No values are
extrapolated. The CSV also includes the product's nearest-station Mach
where available. The signed error is prediction divided by reference
minus one. The table gives its root mean square.

| Comparison | Samples | Uniform 64 | Angular 64 | Angular 128 | Angular 256 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Diameter at half density, fit | 7 | 133.71% | 8.54% | 6.59% | 7.11% |
| Axis density relative to sonic, fit | 7 | 54.88% | 11.64% | 11.70% | 11.71% |
| Centerline Mach, fit | 7 | 18.28% | 2.68% | 2.67% | 2.67% |
| Radial Mach, probe symbols | 40 | 18.19% | 4.35% | 4.30% | 4.33% |

The columns correspond to 64, 128 and 256 rings with 97, 193 and 385
axial stations. A discrete half-density width can shift by one annulus
when a threshold is close to a ring value. The three grids quantify
resolution effects. The range of scores does not bound error on a
different flow.

Run `python3 -m scripts.validate_free_expansion --check` to recompute the
derived observations, both summaries, comparison table and viewer.
See the [sizing guide](../../../full_plumes.md#radial-expansion) for
the free-jet assumptions and the separate local flow limits.
