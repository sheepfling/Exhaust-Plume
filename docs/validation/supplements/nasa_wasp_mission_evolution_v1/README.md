# NASA WASP flight trajectory digitization candidate v1

This supplement contains two reproducible plot digitizations from NASA-TM-X-1518.
They are candidate observations, not the original radar records and not an
accepted validation comparison.

## Source and scope

J. F. De Pauw, L. E. Steffens, and J. A. Yuska, *Description and Flight
Performance Results of the WASP Sounding Rocket*, NASA-TM-X-1518 (1968)
([NASA NTRS record](https://ntrs.nasa.gov/citations/19680007625),
[official report PDF](https://ntrs.nasa.gov/api/citations/19680007625/downloads/19680007625.pdf)).
The NTRS record identifies the document as U.S. Government work and says
“Public Use Permitted.” The inspected figure captions identify the plots as
WASP flight results and do not list a separate source. Preserve the report
attribution and the pending source-rights disposition in
[`source_rights_audit_v1.md`](../../source_rights_audit_v1.md).

The inspected PDF SHA-256 is
`fe2f4515588d13b1c4420fc8446e9d4be18310026e0df9d68684fabb3b1012fa`. The
35-page report was downloaded temporarily for inspection; it is not bundled
here. The source crops are from PDF pages 23–24 (printed pages 21–22), rendered
at 300 dpi. They bind to the report digest in
[`digitization_metadata.json`](digitization_metadata.json).

Figure 15 is actual altitude versus range from FPQ-6/FPS-16 radar. Figure 17
is actual velocity versus flight time from the FPQ-6 radar at Wallops. Keep
these measurement spaces separate: Figure 15 does not provide paired time.
The report states transmitted telemetry data are considered accurate within
3 percent. It does not assign that uncertainty to the radar curves; no
radar-specific uncertainty was found in the inspected report pages.

The vehicle was a two-stage solid-propellant sounding rocket with two Recruit
motors in the first stage. Its actual launch elevation was 77.7 degrees and
azimuth was 85 degrees, with a reported 6.65 m/s wind from 224.8 degrees. The
current vertical, single-stage propagator is not directly comparable to this
flight.

## Files

- `altitude_range_candidate.csv` — 147 points at 2 nmi spacing over the
  digitized range 2–294 nmi.
- `velocity_time_candidate.csv` — 95 points at 1 s spacing over 1–95 s.
- `source_excerpts/figure_15_altitude_range.png` and
  `source_excerpts/figure_17_velocity_time.png` — source plot crops with axes
  and legends.
- `figure_15_flight_trace_overlay.png` and
  `figure_17_flight_trace_overlay.png` — extracted solid-flight centerlines
  overlaid in red for visual review.
- `scripts/digitize_nasa_wasp_trajectory.py` — reproducible extraction script;
  it verifies crop hashes and records axis-fit residuals and pixel bounds.
- `digitization_metadata.json` — report/crop provenance, axis calibration,
  uncertainty, method, and claim limitations.
- `checksums.sha256` — hashes for supplement assets.

The centerline digitization bound is 2.5 render pixels, corresponding to
approximately ±0.84 nmi on each Figure 15 axis and ±0.21 s / ±20.9 ft/s on
Figure 17. Axis tick-fit RMSE is recorded separately. These are plot-reading
bounds, not experimental radar uncertainty. Rows include the pixel distance
to a nearby nominal curve where one is detected; the red overlays should be
visually inspected after regeneration.

## Reported event and mass evidence

Table IV and the surrounding text report: first-stage ignition at 0 s;
Recruit ignition at 0.16 s; stage separation at 35 s; second-stage ignition
at 38.5 s; second-stage burnout at 76 s; spacecraft separation at 95 s;
housing ejection at 97 s; and apogee at 286 s. Recruit ignition/burnout were
not instrumented. First-stage burnout is only approximate because separation
occurred before thrust decayed to zero. Table I gives stage masses; first-stage
propellant includes the two Recruit motors. The report's mass history is
calculated and must not be described as a direct time-resolved measurement.

The text reports 134 nmi (248 km) apogee altitude and 295 nmi (546 km) range.
These summary values are useful cross-checks on the digitized plot, not
additional independent radar samples. The digitized Figure 15 peak is
133.311 nmi, within its ±0.838 nmi pixel bound of the reported 134 nmi; the
solid curve terminates at approximately the reported 295 nmi range. These
checks confirm the axis/curve extraction is consistent with the report
summary, not that the flight model is validated.

## Reproduction

Requires Python 3, NumPy, OpenCV, Pillow, and Poppler. The checked-in crops
make extraction repeatable without a fresh PDF download. To re-render the
source crops from the exact report PDF:

```sh
pdftoppm -f 23 -l 23 -png -r 300 -singlefile /path/to/19680007625.pdf /tmp/nasa_wasp_p23
pdftoppm -f 24 -l 24 -png -r 300 -singlefile /path/to/19680007625.pdf /tmp/nasa_wasp_p24
```

Then crop page 23 with `(540,245,1870,900)` and page 24 with
`(520,340,2160,1510)` using Pillow. Save the results under `source_excerpts/`
with the recorded filenames, then run:

```sh
python3 docs/validation/supplements/nasa_wasp_mission_evolution_v1/scripts/digitize_nasa_wasp_trajectory.py
```

To also verify the report PDF digest in the generated metadata, add
`--source-pdf /path/to/19680007625.pdf`.

The output remains candidate-only. No calibration/holdout split or provider
comparison has been accepted. Mission-evolution acceptance also requires a
separately scoped model that can represent the inclined, multi-stage flight;
this dataset does not validate plume flow, Signature, or FPA.
