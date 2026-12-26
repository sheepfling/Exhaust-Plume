# Provider-bound validation acquisition matrix

This matrix is the handoff for the remaining external-validation work. It is
deliberately separate from the local lane contracts and from the recovered
corpus-intake result. The machine-readable comparison status remains the source
of truth in [`provider_comparison_preflight_v1.json`](provider_comparison_preflight_v1.json);
this document makes each missing provider-bound input and its acceptance
condition explicit.

## Current workspace availability — 2026-12-12

The Version 8 corpus and MVP alignment archive passed earlier content-addressed
and member-checksum checks. Neither ZIP is present at the recorded temporary
or original attachment paths, in the searched temporary directories, or among
the repository's reachable Git objects; the Git object search found only the
two checksum-manifest files. A review comment on merged handoff PR #5 also
records that the archive payloads, benchmark definitions, inventory, and
experimental tables were not present in that handoff. The exact current
payloads therefore remain unavailable, and no fresh full-corpus intake or
provider-comparison preflight can be claimed. Historical verification is not
current byte availability. Restore the exact content-addressed archives
before rerunning those gates; do not reconstruct substitutes. Repository
supplements remain available only for their narrower, explicitly scoped
integrity checks.

## Global prerequisites

The previous Version 8 corpus and separately named MVP alignment archive
matched their content-addressed manifests:

- `plume_validation_data_v8.zip`: SHA-256
  `79c2a34dd4c43bd976ceb8773fdccd78a2592d903bf03ca57c2aef82f882e9aa`, 138
  members, 137 internal checksum entries, and 57 isolated corpus tests
  passing.
- `plume_mvp_validation_alignment_v1.zip`: SHA-256
  `569aa7f0572f454a1a539b2fbecd977107aced9cab8eb2e65f01c814f8494ceb`, 16
  members and 15 internal checksum entries passing; the 78-record alignment
  structure is valid.

The archive payloads were kept outside the repository while derived-corpus
redistribution review was pending. Prior integrity checks passed; provider-bound
model outputs, product-specific operator reconciliation, held-out splits, and
FPA observations are still release gates. The recorded machine-readable result
is [`provider_comparison_preflight_v1.json`](provider_comparison_preflight_v1.json).

The repository already has generic LOS/FOV, path-transfer, spectral sampling,
peak-normalization, bandpass, ray-to-signature, and FPA boundary operators.
Those operators are local/synthetic evidence until they receive the
provider-bound fields, observer, detector, and scenario inputs below.

### Screened source: X-34 Fastrac 515 nm plume-emission measurements

Dobson, Eskridge, and Lee's NASA/TP-2000-210075 reports a test-21 pair of
instrument-filtered apparent-radiance estimates: 1.2 and 0.84
W cm^-2 sr^-1 um^-1 for channels 1 and 2. The reduction uses detector signals
of 0.515/0.683 V, estimated powers of 2.49/3.18 mW, circular on-axis field
of views with 14/19 cm FWHM, an effective filter width of about 20 nm centered
at 515.4 nm, and an accepted solid angle of 6.7e-4 sr. The report also gives
test-21 detector-channel emission lags relative to a separate broadband
radiometer. The receiver sampled at 20 kHz per channel with a 12-bit ADC, but
the report does not include raw synchronized emission-radiance histories.
NASA NTRS marks the report
Public Use Permitted. See the [official record](https://ntrs.nasa.gov/citations/20000044344),
[report PDF](https://ntrs.nasa.gov/api/citations/20000044344/downloads/20000044344.pdf),
and the machine-readable [measurement intake](nasa_fastrac_2000_measurement_intake_v1.json).

This is a useful narrow Signature/optical measurement-operator candidate, not
an accepted comparison. The reported values are band- and FOV-integrated
FOV-averaged, band-derived apparent spectral-radiance estimates, not intrinsic spectral radiant intensity,
resolved per-ray radiance, or a wavelength-resolved spectrum. The four
photodiode channels do not form an FPA, and the published time lags do not
replace raw emission-radiance histories. A comparison requires the original
emission time histories,
calibration and filter-response records, exact view geometry, operating state,
and observation uncertainty. Until those inputs and a provider-bound model
arrive, retain the data as screening evidence and keep Signature, ray, FPA,
mission-time, and physical-source gates open.

### Screened source: NASA-CR-68540 radial zone-radiometry profiles

Herget et al., NASA-CR-68540 / Rocketdyne R-6288, describes radiance and
transmittance measurements of LO2/RP-1 model-engine exhaust using a spatially
scanned spectroradiometer. The [NASA NTRS record](https://ntrs.nasa.gov/citations/19660003875)
marks the report “Work of the US Gov. Public Use Permitted”; the [official
PDF](https://ntrs.nasa.gov/api/citations/19660003875/downloads/19660003875.pdf)
is available for review. Figures 22–24 (printed pages 49–51) show radial
profiles at 4.29 μm for mixture ratios 2.4 and 1.0 and at 1.36 μm for mixture
ratio 1.0. The report says its demonstration runs used an Atlas vernier
engine modified for a 25:1 expansion ratio and fired into a supersonic
diffuser.

These are candidate Signature observations with unusually direct relevance
to the product's spectral/radial quantities. The report's `N_r` is spectral
radiance per unit radial distance, reconstructed from line-of-sight
radiance/transmittance under local thermodynamic-equilibrium and radial-
symmetry assumptions. It is not intrinsic radiant intensity or a resolved
ray-radiance sample. Only plotted reduced profiles are identified here; raw
arrays, pointwise uncertainty, a reproducible instrument spatial-response
correction, and a provider-compatible full source state have not been
obtained. The source cannot validate flow geometry, mission-time evolution,
atmospheric ray transfer, or FPA pixels by itself.

The local `op.radiation.axisymmetric-radial-chord-v1` operator now forward-
projects annular `N_r` and absorption profiles through exact circular chords,
returning line-of-sight radiance, transmittance, and optical depth. It does not
model the report's instrument spatial response or recover missing outer-zone
coverage. The `absorption_coefficients_from_zone_emissivity` helper applies
the report's finite-zone relation `alpha = -ln(1 - epsilon) / a` and retains
the transformed mask and operator ID.

**Next evidence step:** manually digitize the three profiles with
page/crop hashes, calibrated axes, and pointwise digitization bounds. Retain
the radial-zone width and convert the reported emissivity to absorption with
the implemented helper; document any instrument-response correction that can
be recovered. Bind the candidate profile to a compatible source
provider and independent operating-condition split. Keep all points
candidate-only until their uncertainty and comparison eligibility are
defensible.

**Retrieval note — 2026-12-15:** the NASA PDF text layer exposes the figure
captions, axis ranges, and approximate curve descriptions, but the available
PDF preview renders blank and the page-image endpoint is not accessible from
the current review tools. No pixel coordinates or digitized points were
collected. Treat the extracted curve descriptions as navigation aids only;
they do not replace a calibrated, visually reviewed digitization.

### Screened source: TIMED/SABER STS-112 upper-atmosphere H2O radiance

The public [TIMED/SABER Level 1B archive](https://cdaweb.gsfc.nasa.gov/pub/data/timed/saber/level1b_netCDF/)
contains the exact orbit file used for this screen:
[`SABER_L1B_2002281_04507_02.0.nc.gz`](https://cdaweb.gsfc.nasa.gov/pub/data/timed/saber/level1b_netCDF/2002/281/SABER_L1B_2002281_04507_02.0.nc.gz).
Its archive SHA-1 is `46bb5eddd0235e88cb112321c437bc0bfac820d3`; a downloaded copy
matched that value and has SHA-256
`857a678df048e0cfab9c5f86839054ba3c57fa4bf8deaffd92ec452e0a1f6af1`.
The file identifies itself as a preliminary Level 1B product, software and
calibration version 02.0. The reproducible
[`source-screen report`](nasa_saber_sts112_orbit_04507_signature_candidate_v1.json)
is generated by
[`validate_nasa_saber_sts112_subset.py`](../../scripts/validate_nasa_saber_sts112_subset.py).

In event 42, the H2O channel peaks at `2.17945e-4 W/m^2/sr` at 97.99 km,
27.0604° N, 299.1291° E, and 2002-10-08 01:26:15.812 UTC. Eighteen consecutive
samples exceed the 2003 paper's `8e-5 W/m^2/sr` detection threshold from
94.26–100.59 km; samples across ±1 km around the peak remain above the
threshold. The peak is 10.38 times the paper's stated mean noise level of
`2.1e-5 W/m^2/sr`. This reproduces one published detection criterion in the
archived file. The paper's Table 2 prints an STS-112 launch date of October 6,
while NASA's mission record and the paper's surrounding text give October 7;
using NASA's 2002-10-07 19:45:51.018 UTC launch time yields a 5.6736-hour lag,
consistent with the paper's 5.7-hour value. Preserve the table discrepancy
rather than silently correcting the source.

This is a broadband, line-of-sight channel radiance measurement in
`W/m^2/sr`, not wavelength-resolved spectral radiance or intrinsic radiant
intensity. The H2O channel is centered at 6.812 μm with 5% response edges at
6.382 and 7.305 μm. The observation is a transported upper-atmosphere
water-vapor plume hours after launch; it does not measure near-nozzle shock
cells. A valid model comparison needs atmospheric transport, H2O/O3 radiative
transfer, limb geometry, instrument response, and a matching uncertainty
model. The file's `sigma` value has no units or descriptive attributes and is
not treated as an uncertainty. No current provider satisfies that comparison,
and the file's asset-specific redistribution terms have not been separately
reviewed. Keep this as a Signature/time-position visualization and data
operator candidate only; do not promote it to spectral, ray, FPA, physical
source, or production evidence. Its scope and rights disposition are in the
[source-rights audit](source_rights_audit_v1.md).

### Screened source: LACE/UVPI calibrated rocket-plume imagery and radiometry (`lace_uvpi_rocket_plume_observations_1990_1993`)

The Naval Research Laboratory's UVPI flew on the LACE spacecraft and was
designed to obtain calibrated ultraviolet images of rocket plumes. The
[NASA NTRS UVPI record](https://ntrs.nasa.gov/citations/19930019595) says the
instrument collected rocket-plume and background imagery; the associated
[NASA workshop paper](https://ntrs.nasa.gov/api/citations/19930019595/downloads/19930019595.pdf)
reports more than 150 seconds of calibrated plume images across four rocket
launches. It says the processed plume observations were archived at the SDIO
Plumes Data Center and the background observations at the SDIO Backgrounds
Data Center. The separate [NASA NTRS Backgrounds Data Center record](https://ntrs.nasa.gov/citations/19930019625)
describes the NRL center as a prime SDIO archive with catalogs and remote
access planned for unclassified data. The NRL calibration report's data-
disposition section gives a historical contact: Backgrounds Data Center, Code
7604, NRL, Washington, DC 20375-5352, phone (202) 767-1760. These 1993 records
make the archive traceable, but do not establish that the organization,
contact, data, or service remain available. Current custody and a working
raw-data access path remain unverified.

The source-backed [NRL Nihka report](https://citeseerx.ist.psu.edu/document?doi=f03d7bb4af1a018f1720d6a2713f9f5b03c47ca8&repid=rep1&type=pdf)
records a Black Brant X third-stage observation on 1990-08-25: 96 plume-camera
images over a 3.23-second interval, filter PC-I (220–320 nm), and a mean
spacecraft-to-target range of 450.7 km. The report presents a superposed
spatial image, radiance contours, radiometric summaries, calibration
parameters, and trajectory tables. It marks the report approved for public
release with unlimited distribution. The [NTRL Strypi report record](https://ntrl.ntis.gov/NTRL/dashboard/searchResults/titleDetail/ADA270967.xhtml)
describes a separate 1991-02-18 observation of the Antares and Star 27 stages
at about 110 km altitude and 450–550 km range, with four filter-band plume
images and extracted radiance/intensity summaries. The report record is
available, but its raw frame payload was not located.

This is a high-value **acquisition lead**, not admitted product evidence. The
Nihka report's radiometric reduction assumes a reference spectral shape, so
its filter-band estimates do not constitute a wavelength-resolved spectrum.
The images measure line-of-sight-integrated signal; they are not resolved
ray-radiance observations and their roughly 45 m resolution at 500 km does not
establish shock-cell geometry. The original digitized frames, frame-level
gain/exposure/filter records, response and calibration functions, point-spread
function, background, pointing/attitude, ephemerides, range, and uncertainty
are needed for a defensible image/pixel comparison. The source reports' public
release markings do not establish access or reuse terms for the archived raw
image payload.

Potential scope after acquisition: FPA pixel/operator validation using the
actual UVPI image chain, and a separate broad-band, line-of-sight Signature
comparison with the reported filter response and reference-spectrum
assumptions reproduced. Mission-time work additionally requires exact frame
timestamps and synchronized vehicle/observer state. No current Exhaust-Plume
provider is compared, no held-out split is defined, and no VIS/SIG/RAY/FPA
gate changes status. See the machine-readable
[`UVPI acquisition record`](nasa_lace_uvpi_measurement_intake_v1.json) and the
[source-rights audit](source_rights_audit_v1.md).

### Screened source: NASA Langley Mach 2 contoured-jet static-pressure survey

Norum and Seiner's NASA-TM-84521, *Measurements of Mean Static Pressure and
Far Field Acoustics of Shock-Containing Supersonic Jets*, includes Appendix A
axial static-pressure surveys for contoured nozzles, including Mach 2.0,
no-tab centerline cases. The [NASA NTRS record](https://ntrs.nasa.gov/citations/19820025274)
marks the report Public Use Permitted and identifies it as U.S. Government
work. The report plots `p/p_a` against `x/d`, labels each survey's printed
shock parameter and `y/d`, and says these surveys were used to assess shock
strength and spacing. Its Mach 2.0 centerline series spans multiple operating
conditions, so it can support an independent, scoped axial-pressure and
pressure-extrema spacing comparison for an eligible comparable air-jet lane.
The official NTRS record links the report PDF; no separate numeric survey
archive was found. A plot-digitized supplement now records the Mach-2,
`beta=2.00`, `y/d=0` curve from printed page 28, its pixel crop, calibration,
uncertainty, and extrema. The first prominent pressure maximum is at
`x/d=2.8827`; the accompanying comparison with `shock-cell-basic-v1` is
diagnostic-only and reports a centerline pressure mismatch at the following
trough. See the
[`plot-digitized candidate`](supplements/nasa_tm_84521_mach2_beta2_centerline_v1/README.md)
and its machine-readable comparison.

The report describes dry, unheated air; nozzle-pressure setpoint control
within 0.3%; probe positioning accuracy of 0.03 mm; transducer accuracy and
data scatter of 0.2%; a calculated probe-recovery error below 1% for local
free-stream Mach 1.45–2.5; and downstream traverse increments of 1–2 mm.
Appendix A publishes plotted traces, not a machine-readable sample table. Any derivative
must therefore be labeled **plot-digitized**, retain the PDF/page/crop digest,
axis calibration, source-curve identity, digitization and measurement
uncertainty, and the reported `x/d`, `p/p_a`, `y/d`, nozzle, and operating
condition. It must not claim recovered raw sample indices or treat plotted
curve pixels as exact probe readings.

This remains a candidate for centerline static-pressure and pressure-extrema
spacing evidence, not a measured shock-boundary map or a complete two-dimensional
flow field. The first digitized case is a screening comparison only; it does
not admit the reflected MOC source, validate rocket propellant chemistry or
Signature radiation, or qualify ray transfer or FPA. Request or locate the
original point arrays and an operator-specific uncertainty estimate.

#### Seven-case pressure screen · 2026-12-26

The [full plume comparison](supplements/nasa_tm_84521_mach2_series_v1/README.md)
adds six no-tab Mach 2 pressure traces. The split, operator and exclusions
were fixed before scoring them. Only three runs reach pressure decay on
every grid. Four are unresolved. The [plots](../coverage/pressure.html)
show pressure errors, missing peaks and limited sample support. This
diagnostic leaves external acceptance open. Independent width, dilution,
trajectory and thermal measurements remain necessary.

### Screened source: NASA TN D-2327 Mach-2.22 contoured-nozzle free jet

Vick et al., NASA TN D-2327, reports an unheated-air free-jet study with a
Mach-2.22 contoured nozzle designed for parallel exit flow. The report includes
the nozzle contour coordinates, schlieren photographs with computed boundary
and internal-shock overlays at `p_j/p_∞ = 14.4` and `37.7`, and an explicit
statement of good agreement for those two displayed cases. Its [NASA NTRS
record](https://ntrs.nasa.gov/citations/19640013118) marks the report Public
Use Permitted; the [official PDF](https://ntrs.nasa.gov/api/citations/19640013118/downloads/19640013118.pdf)
contains the source figures and case description.

This is a candidate for a narrow Visualization comparison of plume-boundary
and internal-shock features after reproducing the source figure calibration,
case conditions, digitization uncertainty, and a disjoint operating-case
decision. First establish that the compared solver uses compatible
axisymmetric equations and nozzle geometry. The report's free-jet computation
uses three-dimensional irrotational equations; its characteristic topology
is method context and does not validate the planar or rotational MOC lane.
The figures do not provide a complete measured radial thermodynamic/velocity
profile, wavelength-resolved radiation, observer-resolved radiance, detector
images, or calibrated FPA pixels. They cannot alone admit a high-fidelity
source or close Signature, ray-transfer, or FPA gates. Review figure credits
and derivative terms before packaging digitized assets.

The report also contains Figure 15(b), PDF page 103 (printed page 101), which
plots the nondimensional axial distance from the nozzle exit to the Riemann
wave against `p_j/p_∞` for `M_j=2.22`, `θ_N=0°`, and `γ=1.4`. Its legend
distinguishes circles at ambient pressure 2.16 psid from squares at 0.51 psia;
the extrapolated curve is not experimental data. The official PDF was acquired
for screening (SHA-256
`f01aa3fdcc44f5394516071802e4804dc8917dfd62d79e4be3bedf1598bba039`). A
600-dpi crop is available in the current work session only (4300 × 3000 px;
SHA-256
`0de5ea9e130c54fdf4db50bced02d9914dd54b1a7189320389fd0d789befd2d6`). Its
log-axis transform is still a visual estimate, and a Hough pass returned
candidate marker locations that could not be consistently classified against
the printed grid and trend lines. No point values are admitted or packaged.
Next, manually review the two marker series, fit the axes from labeled ticks,
record digitization uncertainty, and preserve source/page/crop lineage. Until
that review and source-compatible provider mapping are complete, Figure 15(b)
remains an acquisition/digitization lead rather than a comparison dataset.

The report describes the plotted locations as average distances and notes
high-frequency Riemann-wave pulsation with amplitude roughly comparable to
the apparent shock thickness. Thus pixel-center error alone cannot serve as
the observation uncertainty; the physical spread must be recovered or
explicitly left unquantified. The current `axisymmetric-moc-research-v1` is an
open-field primitive with no product capability, closed plume, or reflected
shock fit, so no current provider is eligible for a Figure 15(b) comparison.
The `shock-cell-basic-v1` lane is a separate quick-look construction and does
not match the report's axisymmetric contoured-nozzle case. Do not run a
provider score until the shock observable, source-compatible provider, and
measurement uncertainty are all bound.

### Screened source: Black Brant flight spectrum

The [IOP article](https://doi.org/10.1088/1742-6596/676/1/012020) reports a
measured apparent spectrum at 7.9 km in Figure 8, with 4 cm⁻¹ measurement
resolution and a 5 cm⁻¹ modeled curve over 1900–5000 cm⁻¹. The plotted
abscissa is usable, but the ordinate has no numeric tick labels. Figures 9–10
also lack numeric y-axis ticks. The article describes 51 spectral-image frames
over 20 seconds, but those original calibrated frames are not present in the
recovered corpus.

The isolated [Figure 8 supplement](supplements/black_brant_1997_ir_primary_v1.zip)
contains 1,284 measured-curve vector vertices, normalized to a peak of 1, with
a source/crop hash, overlay, and figure-trace uncertainty bounds. Its SHA-256
is `e7b03904e0d93006d734de39c2f321f469f568975e88da82191037fee706efd9`; a
second generation produced the same archive hash. It supports shape-level
review of apparent spectral intensity only. Before scoring a provider,
reproduce the same measurement space: atmospheric path, line of sight,
spectral response/resolution, and instrument processing. This figure cannot
close absolute spectral-radiance, time-series, resolved ray-radiance, or FPA
pixel gates. The artifact and license scope are recorded in
[`source_rights_audit_v1.md`](source_rights_audit_v1.md); provider acceptance
remains pending.

The curve is a spectral density on a wavenumber axis. The validation layer now
provides `op.sensor.spectral-density-coordinate-transform`, applying the
absolute Jacobian in either direction between cm⁻¹ and wavelength metres
before any shape normalization. This prevents an axis-only conversion from
changing the represented spectral shape. It is one math component, not the
Black Brant measurement operator: Figure 8 compares spatially integrated
measurements, and the complete image footprint, pixel calibration, spectral
line-spread response, and atmospheric/instrument lineage are not available.
The 1,284-point vector trace also retains 191 repeated abscissae, so it needs a
source-resolution-aware sampling policy before a strict-grid comparison. The
crosswalk correctly remains `no-safe-equivalent` and the provider claim remains
unaccepted.

### Screened source: Artemis I radiometer presentation

The official [NASA TFAWS 2024 presentation](https://ntrs.nasa.gov/citations/20240009400)
reports 21 radiometers and compares flight plume-radiation heating with
design-model traces. Its reader notice states that absolute plot values were
removed because SLS information is CUI. The rendered radiation slide has no
numeric ordinate or time ticks, so its plotted trace cannot support a
quantitative residual or uncertainty calculation. The deck also notes
filtering/clipping, line-of-sight/FOV limits, and sensor contamination. Treat
it as qualitative context only.

If the flight data become available, map calibrated radiometer output through
its spectral response, view geometry, and obstruction/contamination state
before comparing it in sensor space. Do not compare measured radiometer
heating directly with intrinsic spectral radiant intensity or per-ray radiance. The
presentation contains no spatial pixel array, so it does not close the FPA
observation gate. This disposition is recorded with the source digest in
[`source_rights_audit_v1.md`](source_rights_audit_v1.md).

### Screened source: NASA Ames APU infrared image survey

NASA-TM-110382 reports a five-day axisymmetric auxiliary-power-unit exhaust
survey with MWB, filtered-MWB, and LWB images, camera-response plots,
uncertainty discussion, and measured temperature/pressure/velocity fields.
The Agema 880 scanning system produced 140-by-280 frames at 6.25 frames/s by
interlacing four 140-by-70 fields. The report states that the camera was
recalibrated before the survey and quotes approximately 2% scanner accuracy.
It also says more than 130 image files were stored on magnetic media and that
electronic image and flow data may be obtained by contacting NASA Ames.

The downloadable NASA report includes selected published image figures but
not the electronic pixel arrays. Its source record states U.S. Government
work and Public Use Permitted. The raw-data contact route is recorded as an
acquisition lead; no request has been sent and no image payload has been
received. This is a jet APU case, and the instrument is a scanning camera, not
an FPA detector. If its electronic data are obtained, first bind the scan
field timing, interlace map, band response, camera geometry, and calibration;
it may support a measured image/pixel-operator comparison, but cannot by
itself validate FPA-specific detector noise or ADC behavior. It does not
change the current FPA blocker or establish a rocket-plume Signature claim.
The structured intake is
[`nasa_ames_apu_ir_signature_candidate_v1.json`](nasa_ames_apu_ir_signature_candidate_v1.json).
For Signature, this is a band-integrated infrared image/radiance lead, not
wavelength-resolved spectral radiance or intrinsic spectral radiant
intensity. For ray transfer it could support an image-space comparison only
after the source fields, viewing path, scan operator, and camera response are
matched. The report PDF does not contain the original electronic images or
field arrays, and no provider comparison is created.
The source-rights and scope disposition is recorded in
[`source_rights_audit_v1.md`](source_rights_audit_v1.md).

### Screened source: NASA Plug20 background-oriented schlieren and nozzle geometry

The [NASA NTRS record for NASA/TM-20210010291](https://ntrs.nasa.gov/citations/20210010291)
states Public Use Permitted and identifies four downloadable appendix ZIPs.
The report describes seven dual-stream turbofan configurations with internal
mixers and external plugs, nozzle pressure ratios from 1.5 to 2.3, and a Mach
0.3 flight stream. Appendix A contains configuration STEP CAD; Appendix B
contains far-field acoustic spectra and `Plug20_Database.txt` with per-reading
rig-flow and ambient conditions; Appendix C contains axial/vertical BOS
displacement maps in image pixels, with flow right-to-left; Appendix D
contains phased-array acoustic source-distribution TIFFs. The source record
is public, but the appendix bytes and member-level credits have not been
inspected; a browser download attempt timed out and nothing was staged. The
candidate manifest is
[`nasa_plug20_bos_visualization_candidate_v1.json`](nasa_plug20_bos_visualization_candidate_v1.json).

This may support a separate Visualization evaluation of registered image-space
features if the appendix provides usable image scale, configuration identity,
and uncertainty. It is not presently matched to the rocket quick-look or MOC
providers, and a single schlieren projection cannot establish a 3-D flow field.
The report does not establish spectral-radiance or calibrated FPA observations;
Signature and FPA remain out of scope for this source. No observations are
admitted and no provider comparison is created. Acquire and inspect the
appendix archives, verify their credits and member inventory, then decide
whether a dual-stream provider contract exists before defining a held-out
comparison.

### Screened source: NASA Plug20 PIV velocity fields and nozzle geometry

The companion [NASA NTRS record for NASA/TM-20230006779](https://ntrs.nasa.gov/citations/20230006779)
reports Public Use Permitted and links two supplements: hot/cold nozzle CAD
and ASCII PIV velocity fields. The [official report](https://ntrs.nasa.gov/api/citations/20230006779/downloads/TM-20230006779.pdf)
documents two-component streamwise and three-component cross-stream PIV data,
separate cross-stream planes, header-described variables/grid dimensions, and
quality masks. Mean velocity comparisons are generally consistent on shared
lines; cross-stream turbulent quantities have documented inconsistencies and
must be handled cautiously. The supplement downloads timed out and no bytes
are staged. See
[`nasa_plug20_piv_visualization_candidate_v1.json`](nasa_plug20_piv_visualization_candidate_v1.json).

This is a candidate for vector-field, scalar-field, slice, mask, and geometry
overlay views in a separate dual-stream plug-nozzle Visualization provider.
It does not directly validate the rocket quick-look or MOC solver, and the
available report does not establish Signature radiance or calibrated FPA
observations. Parse and preserve the provided coordinates and masks without
interpolation; bind each field to configuration, plane, setpoint, units, and
geometry before selecting held-out cases. Keep observations and provider
comparison unadmitted until the assets, terms, and provider match are checked.

### Screened source: WASP sounding-rocket flight evolution

NASA-TM-X-1518, *Description and Flight Performance Results of the WASP
Sounding Rocket*, reports a 1966 two-stage flight with radar-derived
altitude/range/velocity, telemetry, motor-performance curves, mass histories,
and event times. The [NASA NTRS record](https://ntrs.nasa.gov/citations/19680007625)
and [official report PDF](https://ntrs.nasa.gov/api/citations/19680007625/downloads/19680007625.pdf)
identify the source; the record permits public use. The structured screen is
[`nasa_wasp_flight_mission_candidate_v1.json`](nasa_wasp_flight_mission_candidate_v1.json).

This is a mission-evolution candidate only. The official 35-page PDF was
temporarily staged, hashed, and visually inspected; the screen and digest are
in [`nasa_wasp_flight_mission_candidate_v1.json`](nasa_wasp_flight_mission_candidate_v1.json).
Figures 15 and 17 now have reproducible solid-flight digitizations in
[`nasa_wasp_mission_evolution_v1`](supplements/nasa_wasp_mission_evolution_v1/README.md)
(147 altitude/range points and 95 velocity/time points). The radar measurement
uncertainty is not reported; the report's separate 3% telemetry statement is
not applied to radar curves. Raw trajectory arrays are not attached to the
NTRS record. The actual launch elevation was 77.7 degrees, the vehicle used
two stages and Recruit motors, and the report's histories are plots rather
than acquired raw arrays. That does not directly match the current vertical
single-stage point-mass propagator. Review the selected source credits and
determine whether raw histories are obtainable. Then either extend the
propagator in a separate multi-stage/inclined fidelity lane or restrict any
comparison to observables the current model can represent. No provider
comparison is created, and this source does not validate plume geometry,
Signature, or FPA.

### Screened source: AFIT/Telops SR-30 Hyper-Cam plume measurements

The AFIT Scholar record for Moore et al., “Characterizing and overcoming
spectral artifacts in imaging Fourier-transform spectroscopy of turbulent
exhaust plumes,” identifies the 2009 SPIE paper and states that SPIE copyright
applies; the full paper is available from SPIE by subscription or purchase.
The screened RTO-MP-SET-151 report copy is marked approved for public release
and distribution unlimited. Treat that distribution statement separately
from permission to redistribute figures or derived data.

The report describes a 320-by-256, 14-bit InSb focal-plane array and an SR-30
turbojet measurement using a 200-by-64 pixel window, 50 μs integration,
1 cm⁻¹ resolution, and about 0.3 hyperspectral cubes per second. It reports
approximately 200 interferogram cubes per fuel/RPM configuration and
blackbody calibration before and after each set. The report shows normalized
and cropped figure panels and raw uncalibrated spectra; the screened report
does not supply the raw calibrated image/interferogram cubes or blackbody
calibration records.

This is a stronger FPA acquisition lead than a scanning imager because it
uses an actual 2-D InSb array and describes the measurement chain. No cube or
calibration payload has been acquired, and reuse terms for derived figure data
are unresolved. Do not digitize its display panels as detector counts or
calibrated radiance. If the original data are obtained with suitable terms,
first bind pixel coordinates, optical path/interferogram processing,
spectral response, exposure, background, scene variability, and calibration.
The experiment is a turbojet, not a rocket; it could support a scoped FPA
measurement-chain comparison but cannot validate rocket-plume flow or
Signature physics. The source-rights disposition is recorded in
[`source_rights_audit_v1.md`](source_rights_audit_v1.md).

### Screened source: AIRIS hyperspectral flame/exhaust imaging

The official [NASA NTRS record and preprint](https://ntrs.nasa.gov/archive/nasa/casi.ntrs.nasa.gov/20020025450.pdf)
report spectrally scanned infrared images from 3.7–5.0 μm using a 128×128
liquid-nitrogen-cooled InSb FPA, with 0.043 μm spectral resolution and 1 mm
spatial resolution. The report describes a 6.4×6.4 cm field at the flame and
images above a laboratory CH4/air flame. The record is public-use permitted,
but its linked download is the preprint PDF; it does not link calibrated raw
image cubes or detector calibration files.

This is a candidate for a narrowly scoped FPA measurement-chain study if the
original cubes, spectral scan timing/response, exposure, and radiometric
calibration can be acquired. The source is not established as a rocket plume,
and the published figures are not detector-count or calibrated-radiance
payloads. It cannot qualify rocket Signature physics or close the current FPA
observation gate. The rights and reuse scope are recorded in
[`source_rights_audit_v1.md`](source_rights_audit_v1.md).

### Screened source: GASL N2O/propane rocket optical measurements

GASL TR No. 387, [*The Nitrous Oxide – Propane Rocket Engine*](https://www.ibb.ch/publication/N2O/a393448.pdf),
reports a 2001-03-27 rocket test series with MWIR/LWIR imagers, an infrared
spectrometer, and UV/VIS spectrometers. The report describes NIST-traceable
blackbody calibration for the imagers and shows selected sample imagery and
spectral plots. Its cover marks the report approved for public release with
unlimited distribution.

The available report has not been shown to contain raw calibrated image arrays
or calibration records. The report's distribution statement does not by
itself settle reuse rights for extracted figures or derived data. Keep this
as an acquisition lead: seek any original array/calibration package and
source-specific reuse terms before creating a corpus supplement. If obtained,
first identify detector pixel format, imager spectral response, timing,
view geometry, background, and calibration lineage. It may support scoped
rocket-plume image/Signature measurement-chain work; it does not yet qualify
any provider or close the FPA pixel-observation gate.

### Screened source: Saturn IB SA-203 flight spectrum

The official [NASA NTRS record for NASA CR-61390](https://ntrs.nasa.gov/citations/19720023245)
reports Public Use Permitted. The handbook describes Saturn base-heating
model and flight data. Section 3.5.6 says infrared radiant spectra were
measured from the S-IB plumes during SA-203 and identifies Figure 3.5-13 as a
spectrum from the outboard engine plume at 1,400 feet. The handbook says the
flight spectra were analyzed in its reference 3-10, Chrysler Space Division
report CCSD TN-AP-67-161, *Infrared Spectra of the Saturn IB Rocket Exhaust
Plumes Measured During Flight*.

This is a promising historical Signature-source lead, not admitted validation
data. The NASA handbook is a secondary report and its published figure is not
the raw spectral-bin payload or an instrument package. The cited Chrysler
report has not been located in NTRS, and its reuse terms are not established.
Before any digitization, review the figure's axes and units, source attribution,
instrument response/resolution, viewing geometry, and altitude/time meaning;
keep any figure-derived result at its demonstrated apparent-spectrum scope.
It does not provide an angular map, a resolved ray field, calibrated FPA
pixels, or a full burn/trajectory time series. No supplement has been created
and no provider comparison is enabled by this lead.

A follow-up screen of the official [NASA CR-61390 PDF](https://ntrs.nasa.gov/api/citations/19720023245/downloads/19720023245.pdf)
confirms that the SA-203 spectra are described as a continuum whose intensity
level falls with altitude, with reported H2O, CO2, and CH absorption below
30,000 feet. The handbook says Figure 3.5-13 includes 5,000°R through 2,500°R
blackbody curves as intensity references. The machine-readable PDF text does
not expose the plot's axis labels or spectral-bin values. A targeted search for
the cited CCSD TN-AP-67-161 report located the handbook citation but no
retrievable primary report. No figure-derived values have been extracted.
Keep this as an acquisition lead until the plot axes and instrument/operator
details can be verified from the source image or primary report.

### Acquired support source: NASA Eggers Mach 2.22 axisymmetric jet

The official [NASA Glenn validation archive](https://www.grc.nasa.gov/WWW/wind/valid/axinoz/axinoz.html)
links Eggers's NASA TN D-3601 radial velocity/density profile data and an
axial centerline data file. Its [NASA NTRS record](https://ntrs.nasa.gov/citations/19660027743)
reports Public Use Permitted. NASA documents a Mach 2.22 circular nozzle,
quiescent air, exit radius 0.5035 in, exit velocity 1765 ft/s, and perfect
expansion. The profiles are reported in normalized axial/radial coordinates
and contain local axial velocity and density derived from total-pressure
surveys under constant-total-temperature, symmetric-profile, and ambient-static-
pressure assumptions, as documented in the [NASA source report](https://ntrs.nasa.gov/api/citations/19660027743/downloads/19660027743.pdf)
and [NASA jet-validation case summary](https://ntrs.nasa.gov/api/citations/19730018486/downloads/19730018486.pdf).

The data-only subset is staged at
[`nasa_eggers_mach222_axisymmetric_v1.zip`](supplements/nasa_eggers_mach222_axisymmetric_v1.zip).
Its outer digest, original member hashes, reference scales, and measured
station inventory are recorded in
[`nasa_eggers_mach222_validation_candidate_v1.json`](nasa_eggers_mach222_validation_candidate_v1.json).
The digest-verifying reader and its reproducible output are documented in
[`nasa_eggers_measurement_intake_v1.json`](nasa_eggers_measurement_intake_v1.json).
It preserves all dimensionless source columns and original radial row order,
including repeated or nonmonotonic radial coordinates, and selects only exact
recorded axial stations. This enables traceable data access; it does not
create a matched model/operator comparison.

This is a candidate for a scoped axisymmetric velocity/density component
comparison. It is not a complete nozzle-exit state profile for the current
rotational MOC lane: the profile data do not report radial velocity, omit a
centerline radius-zero sample, and include a subsonic outer layer; the lane
requires all radial stations to be supersonic. The table also has no
per-point experimental uncertainty. The measurements describe a turbulent
air jet and cannot independently validate the inviscid rocket-plume field,
spectral Signature, or FPA chain. Do not convert the dataset into an admitted
`NozzleExitProfile` by silently filling missing flow angle or discarding its
measured subsonic region. A future scoped comparison must preserve the NASA
reduction assumptions and restrict its acceptance claim to the observed
velocity/density measurement space.

#### Comparison eligibility decision — 2026-11-17

The source-to-solver audit found no eligible current model output for a
matched Eggers comparison. The rotational MOC startline cannot represent the
measured exit profile under its declared contract, and its current marcher
returns an open inviscid characteristic field without turbulent mixing or
ambient/global closure. The straight integral lane returns bulk top-hat
conserved states rather than radial velocity and density profiles, and its
pressure-matched handoff is not the measured Eggers initial condition. A
residual against either current lane would compare different physical and
measurement spaces.

The next valid path is a separately specified axisymmetric turbulent-air-jet
model and observation operator. It must bind the documented Mach 2.22, air,
quiescent-ambient operating condition; preserve the source's constant-total-
temperature, symmetric-profile, and ambient-static-pressure reductions; and
evaluate the published velocity and density-derived profile quantities only
at recorded coordinates, retaining the native `rho*u`, `rho*u*r`, and
`rho*u^2*r` columns where used. NASA normalizes distance by exit radius,
velocity by exit velocity, and density by exit density. The staged tables
contain no pointwise uncertainty, so they cannot
yet support quantitative acceptance; recover or justify an uncertainty model
and independent held-out cases first. This pathway does not admit the current
nozzle MOC source and does not validate Signature, ray transfer, FPA, or
rocket-plume behavior. The machine-readable decision is recorded in
[`nasa_eggers_measurement_intake_v1.json`](nasa_eggers_measurement_intake_v1.json).

#### Full-plume diagnostic — 2026-12-26

The separate radial mixing model now has an [Eggers comparison](supplements/full_plume_mixing_v1/README.md).
It keeps the measured radii, normalizations and source order. The
pressure-matched ideal exit omits the measured boundary layer. Local
errors and the sensitivity of half-speed radius to ring count still
preclude an acceptance claim. The earlier MOC decision remains in force.

### Acquired support source: NASA THX5 SMC020 setpoint 2001

NASA's [NTRS record](https://ntrs.nasa.gov/citations/20205007269) for
*Velocity, Temperature and Density Measurements in Supersonic Jets*
(NASA/TM-20205007269) makes the THX5 public data ZIP available and reports
Public Use Permitted. The official record describes three round
convergent-divergent nozzles with design exit Mach numbers 1.36, 1.63, and
2.0, and spatially resolved PIV velocity plus Raman temperature/density
measurements. The report's test program includes mean and RMS quantities; the
complete archive is 1.21 GB, so only the needed source members were fetched by
HTTP byte range.

The isolated
[`nasa_thx5_smc020_2001_v1.zip`](supplements/nasa_thx5_smc020_2001_v1.zip)
subset has SHA-256
`eccfde233fc3d3275845b7b99ad46643d4f98547cdfb6ec688ff02a7085dcf75` and
contains the original 236,924-point SMC020/setpoint-2001 streamwise PIV grid,
the two exit-velocity summary workbooks, and radial Raman density and
temperature profiles at `x/D = 1, 2, 4, 6, 8, 10, 12, 16, 20`. Member-level
source paths, archive CRCs, byte sizes, and SHA-256 digests are recorded in
[`nasa_thx5_mach2_2001_validation_v1.json`](nasa_thx5_mach2_2001_validation_v1.json).
The streamwise workbook reports a 679.2 m/s potential-core statistic; the
stereo-PIV workbook reports 656.6 m/s for its separate exit-velocity
measurement. Preserve them separately.

This is a scoped axisymmetric air-jet flow-comparison candidate, not an
admitted nozzle startline or an accepted Exhaust-Plume provider comparison.
The PIV field begins 1.15 mm downstream of the nominal exit plane, and the
Raman radial series begins at `x/D=1`; neither is a complete nozzle-exit
radial thermodynamic state. Turbulent mixing and measurement averaging also
need an explicit comparison operator. The package does not validate rocket
chemistry, Signature, ray transfer, or FPA. Keep the axisymmetric MOC lane
research-only until a source-compatible profile, matched operating state,
measurement operator, uncertainty, and refinement/case study are established.

#### Transfer to a second nozzle — 2026-12-26

The [full-plume diagnostic](supplements/full_plume_mixing_v1/README.md)
uses the same radial model at the nine Raman surveys and nearest PIV
planes. It retains exterior ambient samples and reports the plane offsets.
This comparison uses nominal pressure matching. The initial profile,
measurement uncertainty and extrapolation to the far field remain open.

### Screened source lead: NASA Mach 2 rectangular-nozzle exit survey

NASA/CR-1999-209842, *Effects of Jet Swirl on Mixing of a Light Gas Jet in a
Supersonic Airstream*, includes a Mach 2 rectangular wind-tunnel nozzle exit
survey. The exit is reported as 87.88 mm by 38.61 mm; the measured exit Mach
number is 1.975 ± 0.01 and exit static pressure is 105.5 ± 1.4 kPa. Table 2-1
reports mean main-duct total pressure 794 ± 5 kPa, static pressure 105.4 ± 1.7
kPa, and total temperature 299 ± 6 K. Appendix A plots exit-plane pitot and
cone-static-pressure surveys across the half-height. The official [NASA NTRS
record](https://ntrs.nasa.gov/citations/20000013718) links the report PDF and
reports Public Use Permitted; it does not link a separate numerical data file.

The report describes a four-probe rake and a reduction method for Mach,
pressure, temperature, composition, and density in its duct-flow surveys, and
says the acquisition program wrote per-position data to disk. However,
Appendix A itself provides shifted pitot/cone-pressure plots, not a
machine-readable exit profile. Its profiles use vertical offsets by z/h, and
the report identifies probe-wave effects within 5.59 mm of the side walls for
the cone probe and within 3.28 mm for the pitot probe. The listed total
conditions are means, not point-resolved exit-plane total-temperature,
composition, or flow-angle records. No raw survey arrays or profile payload
have been admitted.

This remains a possible planar startline intake case, not a rocket-plume
validation case. Before creating an artifact, either recover the original
per-position survey data with source identity or digitize the high-resolution
figures with explicit z/h offsets, wall exclusions, and digitization
uncertainty. Establish whether the exit-plane records supply enough local
thermodynamic state; document any axial-flow or uniform-total-temperature
assumption rather than presenting it as measured. If the assumptions cannot
be supported, close the source screen as insufficient and keep the planar
startline synthetic/research-only. This source cannot validate the rocket
plume field, Signature, ray transfer, or FPA products.

### Screened source: NASA Inman low-pressure PLIF feature cases

Shurtz and West's NASA paper, *Simulating Underexpanded Plumes in Martian and
Lunar Environments*, reports measured plume-feature outputs from Jennifer
Inman's 2007 dissertation. The paper identifies three baseline cases and
additional cases in the continuing assessment. For the laminar free sonic
nozzle case Run 78, it reports Mach-disk axial position, diameter, and primary
wavelength from manually identified features in NO PLIF images. The reported
image scale gives a stated lower-bound uncertainty of about 3% of nozzle
diameter. The experimental feed is 99.5% nitrogen and 0.5% nitric oxide; the
sonic nozzle exit diameter is 0.095 in. See the [NASA NTRS record](https://ntrs.nasa.gov/citations/20210024922),
the [NASA paper PDF](https://ntrs.nasa.gov/api/citations/20210024922/downloads/FinalPaper.pdf),
and the [cited William & Mary dissertation record](https://scholarworks.wm.edu/etd/1539623513).

This is a promising geometry-feature source for Visualization: the measurement
operator can target normalized Mach-disk position, diameter, and cell spacing
from the same planar feature definitions. It is not admitted. The NASA record
warns that portions of the paper may contain copyright-protected material, the
dissertation and original PLIF image/data assets have not been acquired or
rights-reviewed, and this repository contains no observations from the source.
Do not digitize or redistribute its tables, figures, or image material until
the applicable terms are resolved.

No current provider is eligible for direct acceptance. The existing MOC
research lane starts from a supersonic nozzle profile, while this case starts
at a sonic orifice; the quick-look shock-cell provider also does not expose the
same measured Mach-disk observable or an NO-PLIF feature operator. A future
comparison needs a separately contracted sonic-throat-to-plume lane (or a
provider with a demonstrated equivalent input/output contract), a calibrated
feature operator, original data or a rights-cleared digitization, uncertainty,
and disjoint operating-point splits. Keep the evidence scoped to planar plume
geometry. PLIF brightness is not spectral radiance and does not validate
Signature, ray transfer, or FPA.

### Screened source lead: NASA Langley underexpanded-jet PLIF feature survey

Wilkes, Glass, Danehy, and Nowak's AIAA Paper 2006-0910, *Fluorescence
Imaging of Underexpanded Jets and Comparison with CFD*, reports approximately
100 seeded-nitrogen free-jet cases at jet pressure ratios (JPR) from 2 to 35.
The jets issue from a sonic orifice, contain 0.5% nitric oxide seed, and are
imaged with planar laser-induced fluorescence. The paper reports Mach-disk
location, Mach-disk diameter, and primary wavelength as functions of JPR; its
NTRS record states Public Use Permitted ([record](https://ntrs.nasa.gov/citations/20060004779),
[paper PDF](https://ntrs.nasa.gov/api/citations/20060004779/downloads/20060004779.pdf)).

This is a possible geometry-feature comparison for a separate sonic-orifice,
axisymmetric visualization lane. A source-attributed, reproducible candidate
digitization now exists in
[`nasa_wilkes_plif_features_v1`](supplements/nasa_wilkes_plif_features_v1/README.md):
the detector marks 35, 40, and 38 blue-circle centers in figures 9, 10, and 11
(113 panel detections total), with crop/PDF hashes, axis transforms, overlays,
and a stated pixel-location envelope. The
[candidate manifest](nasa_wilkes_plif_candidate_v1.json) binds the reproducible
ZIP digest and comparison blockers. These are plotted-marker candidates, not
raw tabular observations or a count of unique operating points.

The paper does not give per-marker Reynolds number or case identity, pointwise
experimental uncertainty, or correspondence between markers across figures;
multiple Reynolds numbers were tested. Do not infer holdout cases from JPR or
marker order. A provider comparison still requires a separately contracted
sonic-orifice input/output lane, a calibrated feature operator, case mapping
or indexed source data, and a predeclared independent split. The PLIF images
are planar slices rather than path-integrated radiance. This source does not
validate the current supersonic-startline MOC lane, rocket chemistry,
Signature radiance, ray transfer, or FPA pixels; no observations are admitted
for product acceptance.

### Screened source lead: NASA SSME time-sequenced emission spectra

Madzsar's NASA-TM-103135 reports SSME emission spectra for engine 0208,
A-2 test 750-314, including a stacked wavelength/time figure. The report gives
a 0.10-second subfile exposure and 10 scans per second; it describes the
recorded spectra as arbitrary-unit irradiance and notes that the spectrometer
resolution was insufficient to quantify line-extraction error. The NASA
[NTRS record](https://ntrs.nasa.gov/citations/19900016754) marks the report
Public Use Permitted. The report itself also identifies AIAA copyright and
reserves other rights, so digitization and redistribution terms still need
asset-specific review.

This is a potential Signature **relative spectral-shape/time** screen only.
It has no calibrated absolute radiance, source angular distribution, resolved
line-of-sight radiance, or camera pixel data. The plotted frame sequence is not
raw synchronized detector data, and its time/frame labels, instrument response,
spectral calibration, operating-state history, and uncertainties are
insufficient for a held-out physical comparison. Do not infer spectral
radiant intensity or FPA eligibility from the arbitrary-unit curves. Keep the
lead unadmitted until rights, raw arrays or rights-cleared digitization,
response/calibration, frame identity, and uncertainty are established and a
matching provider/operator is available.

### Primary source

[NASA-TM-103135: Digital Filtering of Plume Emission Spectra](https://ntrs.nasa.gov/api/citations/19900016754/downloads/19900016754.pdf)

## Additional public-source acquisition leads (not ingested or accepted)

These NASA Technical Reports Server records identify potentially useful
measurement programs. The reports and summaries do not by themselves provide
the raw, calibrated, source-bound arrays needed by the comparison gates.

- [Experimental determination of plume properties in full-scale
  hydrogen-oxygen rockets (1989)](https://ntrs.nasa.gov/citations/19890059540)
  describes an H2O-band measurement near 3.0 µm using a 1×256 platinum-silicide
  detector array and emission/absorption methods. NTRS lists no downloadable
  files. Request the raw radiance/absorption samples, calibration, detector
  response, geometry, and engine-condition mapping; until obtained, this is a
  lead for Signature/FPA evidence only.
- [Space Shuttle Main Engine plume spectral monitoring preliminary results
  (1987)](https://ntrs.nasa.gov/citations/19870057932) reports multi-instrument
  observations from 220 nm to 15 µm, including spectral features and shock
  structure images. NTRS lists no downloadable files. Seek the original data,
  calibration records, instrument geometry, and operating-state logs from the
  NASA Marshall source; the report abstract is not a comparison dataset.
- [Infrared Imagery of Solid Rocket Exhaust Plumes
  (2011)](https://ntrs.nasa.gov/citations/20120002972) describes IR imaging in
  18 firings of a 5%-scale Ares I solid-motor acoustic test, with plume size
  and shape considered alongside water-suppression conditions. The paper is
  downloadable, but calibrated raw image arrays, camera response, and full
  case metadata still need to be established. Treat extracted figures as
  qualitative visualization evidence unless source data and measurement
  operators are recovered.
- [Study of Dual-Channel Infrared Spectroradiometer Systems, R-9183
  (1973)](https://ntrs.nasa.gov/api/citations/19730012660/downloads/19730012660.pdf?attachment=true)
  includes measurements for several propellant/test conditions. Its own
  abstract reports that the data-reduction results were inconsistent and
  yielded physically unrealistic plume properties because measurement
  accuracy did not meet the narrow requirements. Use it to guide acquisition
  and uncertainty analysis; do not treat its derived plume properties as an
  accepted validation target without a fresh quality assessment.

For every lead, record retrieval location, rights, exact files and hashes,
instrument calibration, source conditions, frames, units, uncertainty, and the
product-specific measurement operator before adding it to a calibration or
validation split. These leads do not change any blocked comparison or claim.

## Gate matrix

| Product gate | Provider/corpus evidence already present | Required provider-bound output or input | Why the current lane cannot close it | Acceptance condition for a future lane |
| --- | --- | --- | --- | --- |
| VIS `VIS-MVP-A-061` | `RP-HOTWAKE-001`: 606 digitized chamber-pressure/Mach-disk-position points, pressure trace, and source uncertainty; the relation is explicitly hysteretic and unordered | Physical `mach_disk_position_m`; operating-point identity plus explicit branch/time/plateau semantics | The basic solver exposes only a separately named centerline-compression endpoint proxy, not a physical Mach-disk output. The corpus has no temporal branch ID | A dedicated visual provider emits a physical Mach-disk observable in metres with operating-point/branch semantics. Compare with a branch-aware, no-extrapolation operator using declared digitization uncertainty. Keep the outer-envelope claim separate; a frequency match cannot close this gate |
| SIG `SIG-MVP-A-043` | `RP-BSUV2-001`: 13 digitized markers over 0.2–0.4 micrometres, 4° line of sight, 2° FOV, altitude/time/flight state | Sensor-space radiance after the same LOS/FOV, source/path, and detector mapping | `signature.table-lookup` is an intrinsic synthetic table and has no BSUV2 source field, observer, path, or detector calibration. Direct comparison would mix measurement spaces | Bind an independent signature/source case to the BSUV2 observer and detector operator, then score sensor-space log residuals with digitization uncertainty. Do not label the result intrinsic `J_lambda` validation |
| SIG `SIG-MVP-A-064` | `RP-EMAP-RAD-001` UV-visible relative curve, approximately 500–850 nm, arbitrary/peak-normalized intensity | Sensor-sampled, peak-normalized spectral shape plus source case and applicable wavelength domain | The corpus is relative raster evidence; it does not supply an absolute source/calibration case. Normalization cannot validate absolute radiance | Bind a provider source/operating point and apply the declared spectral sampling/normalization operator only over the calibrated domain. Accept shape/features separately from absolute magnitude |
| SIG `SIG-MVP-A-066` | `RP-EMAP-RAD-001` FTIR relative raster envelope, approximately 2.5–5.5 micrometres | Sensor-sampled relative shape with measurement volume and calibration provenance | The FTIR product is an envelope from a published raster, not raw bins or independent source radiance/transmittance | Bind a provider field and FTIR measurement-volume/calibration model; score relative shape only and preserve the envelope uncertainty. No intrinsic absolute-radiance claim |
| SIG `SIG-MVP-A-073` | `RP-ALSI-001`: five averaged thermal-image runs, 2.5–5.5 and 3.5–5.0 micrometre bands, formulation labels, power/radiance/temperature rows | Band-integrated radiance plus formulation-sweep input and detector response | The signature contract is wavelength-resolved; the current table has no ALSI detector/image operator or formulation-bound provider input | Apply the actual bandpass/response and projected-area/image reduction to a formulation-bound provider. Score band power and composition sensitivity separately; retain the emissivity and Mach-disk caveats |
| RAY `RAY-MVP-A-044` | Same BSUV2 sensor-space markers and geometry metadata | Source spectral radiance, background transmittance/optical depth, plume field, observer, and detector binding | The gray provider only transfers through a homogeneous support; it has no BSUV2 plume field or calibrated detector scenario | Run the provider through the declared BSUV2 LOS/FOV/path/detector operator and compare the integrated sensor-space radiance. Source/path separation is not claimed unless independently observed |
| RAY `RAY-MVP-A-065` / `RAY-MVP-A-067` | EMAP UV/FTIR relative source-plus-path traces | Provider field, extinction/path model, measurement volume, and relative-calibration mapping | Generic ray helpers cannot infer a missing EMAP field or decompose a normalized source-plus-path trace into source and transmittance | Validate normalized line-of-sight shape after a provider-bound path operator. Keep source radiance and transmittance non-identifiable where the experiment does not separate them |
| RAY `RAY-MVP-A-068` | EMAP Gardon heat-flux trace digitized from a published display | Time-dependent source state, surface pose, detector response, conjugate thermal model, and flux operator | The current ray lane has no time-dependent source or surface/detector model; the corpus trace is not per-ray source-radiance truth | Bind a surface-flux provider and Gardon response, then score the detector-space time history. Do not infer radiation from total heat transfer |
| RAY `RAY-MVP-A-074` | ALSI band-integrated thermal/radiance table and measurement area | ALSI detector response, projected-area/image integration, source spectrum, path, and formulation case | Band integration alone cannot create the missing image geometry or source spectrum | Validate the declared band/image observable with a provider-bound detector response and projected-area operator |
| Axisymmetric flow support | NASA THX5 SMC020/setpoint-2001 PIV field and separate Raman density/temperature profiles | Matched axisymmetric flow field, source state, and velocity/temperature/density measurement operators with uncertainty | The digest-verified loader and non-interpolating PIV/Raman selectors are available, but the data do not supply a complete nozzle-exit radial thermodynamic state and the [radial comparison](supplements/full_plume_mixing_v1/README.md) uses an ideal source | Define uncertainty and model discrepancy, split cases and evaluate independent refinement. Keep this scoped to measured air-jet quantities; do not use it to admit rocket flow, Signature, ray, or FPA claims. See [`nasa_thx5_measurement_intake_v1.json`](nasa_thx5_measurement_intake_v1.json) |
| FPA boundary | Synthetic camera/optics identity, expected-electron integration, and deterministic ADC adapter | Validated upstream ray transfer, camera/optics calibration, detector response, measured counts/images, and an explicit noise/detection policy | V8 has no simultaneous visual/signature/ray/FPA truth set and the current FPA lane has no provider ID | Keep FPA downstream-only until an upstream ray provider and detector dataset close their own gates. Accept expected counts/ADC deterministically first; claim measured images/noise/detection only with external detector evidence |

## Lane policy

1. The basic shock-cell visual lane remains frozen at its engineering-approximate
   straight-geometry ceiling. A new Mach-disk or curved-flow model gets a new
   provider/lane and its own calibration and validation split.
2. The signature table remains an independent intrinsic-table provider. It is
   not backfilled from the visual lane or used to erase sensor-space and
   relative-calibration mismatches.
3. Optical transfer and FPA remain downstream composition lanes. Generic
   operators may be tested synthetically, but they do not create provider data.
4. A comparison is accepted only when its product, measurement space, operator,
   metric, uncertainty, provenance, applicability domain, and limitation are
   all recorded. A blocked comparison is an evidence gap, not a physics
   residual and not permission to relax the fidelity boundary.
