# Validation corpus intake

The source distribution includes this guide and the rights audit. Links to
validation reports and supplements refer to the repository checkout. Some
targets are intentionally excluded from the distribution because their reuse
terms remain under review. Consult the repository and the source-specific
rights dispositions before obtaining or redistributing those assets.

The merged validation handoff describes two external, content-addressed
archives. At the previous intake audit they were recovered outside the
repository and matched the digests recorded in
[`corpus_intake_manifest_v1.json`](corpus_intake_manifest_v1.json). The
Version 8 ZIP has 138 members and 137 verified internal checksums; the
alignment ZIP has 16 members and 15 verified internal checksums. In the
2026-12-10 workspace check, neither ZIP was present at the recorded temporary
path, the original attachment path, or in the searched `/private/tmp` tree.
The manifest preserves the prior verification evidence, but the archives
cannot be reverified or used for a fresh full-corpus preflight in this
workspace. Restore the original content-addressed files before rerunning those
checks; do not reconstruct substitute archives. Archive integrity does not
establish provider validation or redistribution rights.

## NASA Fastrac optical measurement screen

The official NASA/TP-2000-210075 report supports a narrow test-21
instrument-space lead. Its two FOV-averaged, band-derived apparent
spectral-radiance estimates and channel-to-radiometer lag summaries are
captured in the [measurement intake](nasa_fastrac_2000_measurement_intake_v1.json).
The [acquisition matrix](provider_validation_acquisition_matrix_v1.md) records
the missing raw emission histories and calibration inputs. This is screening
evidence only; it does not validate intrinsic Signature, ray transfer, FPA,
mission-time evolution, or plume flow.

## NASA-CR-68540 zone-radiometry candidate

NASA-CR-68540 Figures 22–24 publish radial spectral-radiance reductions for
LO2/RP-1 model-engine firings at 4.29 μm and 1.36 μm. The
[source screen and measurement-space limits](provider_validation_acquisition_matrix_v1.md)
record the report's LTE/radial-symmetry assumptions and the distinction
between radiance per unit radius and ordinary per-ray radiance. No digitized
measurements or provider comparison have been admitted.

The radiation package now includes a source-mask-aware axisymmetric chord
operator that maps annular radial source/opacity profiles to line-of-sight
spectral radiance and transmittance. It retains the station and frame and uses
exact shell chord lengths. The implementation does not reconstruct absent
outer zones or supply measurement uncertainty; the NASA profiles remain
candidate-only pending digitization, provider matching, and an independent
case split.

The source-by-source disposition is tracked in
[`source_rights_audit_v1.md`](source_rights_audit_v1.md). It distinguishes
document-level public-use or Creative Commons terms from public access and
keeps the combined archives out of release until source-specific and
third-party-material checks are complete.

## NASA Wilkes PLIF geometry candidate

The NASA Wilkes seeded-nitrogen PLIF figures have a separate
[plot-digitized geometry-feature candidate](supplements/nasa_wilkes_plif_features_v1/README.md)
and [reproducible ZIP packet](supplements/nasa_wilkes_plif_features_v1.zip),
bound by the [candidate manifest](nasa_wilkes_plif_candidate_v1.json). It is
screening evidence only: the plotted markers lack case/Reynolds-number
identity and cross-figure correspondence, and do not validate Signature, ray
transfer, or FPA.

## NASA THX5 axisymmetric flow subset

The selected SMC020/setpoint-2001 PIV and Raman members are packaged in
[`nasa_thx5_smc020_2001_v1.zip`](supplements/nasa_thx5_smc020_2001_v1.zip).
The intake command verifies the package digest, every selected source-member
digest, the packaged checksum list, and the source table structure:

```bash
PYTHONPATH=.:src python3 scripts/validate_nasa_thx5_subset.py \
  --output docs/validation/nasa_thx5_measurement_intake_v1.json
```

The committed
[`measurement intake report`](nasa_thx5_measurement_intake_v1.json) records
the source columns, exact Raman stations, and non-interpolating spatial
selectors. The PIV selector reports the actual nearest recorded x coordinate;
Raman selection requires an exact recorded x/D station. The two PIV workbook
measurements, density, and temperature remain separate channels. This is data
integrity and measurement-access evidence only: no provider comparison,
nozzle-exit state, source admission, or physical-validation claim is implied.

The NASA Eggers Mach 2.22 axisymmetric jet tables are staged as a separate
[data-only subset](supplements/nasa_eggers_mach222_axisymmetric_v1.zip) with an
[acquisition record](nasa_eggers_mach222_validation_candidate_v1.json). The
NASA NTRS record marks the report Public Use Permitted. The profile file
includes the x/R=0 exit plane and downstream stations, while the separate
axial file contains centerline velocity and jet-width observations. The
tables describe turbulent-jet velocity/density under the report's reduction
assumptions. They lack radial velocity, a measured r=0 profile point, and
per-point uncertainty, so they do not currently bind to the axisymmetric MOC
startline contract or constitute a matched comparison.

The integrity-checked reader parses both files while retaining the exact
nondimensional column values and source row order. Profile access and axial
lookup select recorded x/R stations only; the reader does not interpolate,
sort profile rows, or synthesize missing centerline/radial-flow quantities.
Generate the reproducible intake report with:

```bash
PYTHONPATH=.:src python3 scripts/validate_nasa_eggers_subset.py \
  --output docs/validation/nasa_eggers_measurement_intake_v1.json
```

The [intake report](nasa_eggers_measurement_intake_v1.json) records all 30
axial stations, all 30 profile stations, source columns and hashes, and keeps
source admission, matched comparison, physical validation, and production
claims false. Its comparison-eligibility section records why the current
rotational MOC and straight integral lanes cannot produce the measured profile
space and identifies the requirements for a separate turbulent-air-jet
comparison. NASA's [validation archive](https://www.grc.nasa.gov/WWW/wind/valid/axinoz/axinoz.html)
defines `r5` as the radius at which local velocity is half the centerline
velocity and documents the source normalization. This remains reproducible
data-access evidence, not a model comparison or physical validation.

The rotor-outwash Figure 10 primary-source replacement is available as the
isolated [`rw_ige_001_primary_v1` supplement](supplements/rw_ige_001_primary_v1/)
and [ZIP bundle](supplements/rw_ige_001_primary_v1.zip). Its NASA provenance,
digitization flags, and figure/prose peak discrepancy are recorded in the
source-rights audit. The similarly named Version 8 CSV is unchanged and still
pending its secondary-source license review; do not treat it as the primary
replacement.

The primary supplement has its own digest-bound entry under
`validation_supplements` in the intake manifest; it is not counted as a third
external archive. The provider-comparison preflight can verify the ZIP digest,
the primary CSV/metadata/figure digests, record identity, and quality-flag
counts:

```bash
python3 scripts/validate_provider_comparisons.py \
  --corpus /path/to/plume_validation_data_v8.zip \
  --alignment /path/to/plume_mvp_validation_alignment_v1.zip \
  --validation-supplement docs/validation/supplements/rw_ige_001_primary_v1.zip \
  --output provider-comparison-preflight.json
```

The supplement is reported as supporting flow evidence only. It does not
accept a Visualization, Signature, ray-transfer, or FPA claim, and its
digitized published markers do not replace raw measurements or instrument
uncertainty.

The intake gate is:

```bash
python3 scripts/verify_validation_corpus.py \
  --corpus /path/to/plume_validation_data_v8.zip \
  --alignment /path/to/plume_mvp_validation_alignment_v1.zip \
  --output validation-intake-report.json
```

The command succeeds only when both files exist, match their recorded SHA-256
digests, are valid ZIP archives, and contain no path-traversal or duplicate
members. It never extracts or modifies the supplied archives.

After archive intake, run the corpus preflight with both content-addressed
inputs:

```bash
python3 scripts/validate_external_corpus_alignment.py \
  --corpus /path/to/plume_validation_data_v8.zip \
  --alignment /path/to/plume_mvp_validation_alignment_v1.zip \
  --output external-alignment-preflight.json
```

The preflight verifies the 17 benchmark definitions, 19 source records, 60
indexed products, 78 mappings, 20-row summary, seven cross-product rules, 11
gates, and all 137 internal checksums. It reports the exact external-versus-
internal operator namespace difference, scoped semantic-crosswalk coverage,
and provider-comparison gates rather than treating a structurally valid corpus
as product validation.

The current recovered-corpus intake evidence is recorded in
[`corpus_intake_report_v1.json`](corpus_intake_report_v1.json). It matched the
handoff SHA-256, passed safe-ZIP inspection, verified all 137 internal checksum
entries, and its bundled test suite was executed from an isolated extraction:
57 tests passed. Keep the content-addressed archives as the source of truth;
do not reconstruct substitute archives. Keep raw observations separate from
derived tables, digitized curves, modeled states, and product-alignment
records.

The earlier recovery audit for the second archive is recorded in
[`archive_recovery_audit_v1.json`](archive_recovery_audit_v1.json). It checks
the pre-recovery search of the merged handoff PR, tagged release assets, and
local structural reconstruction. Its `not-recovered` result is historical;
the later content-addressed recovery is recorded in the current intake
manifest and report. The embedded overlay remains distinct from the
separately hashed alignment archive.

The verified Version 8 archive contains 17 benchmark definitions, 19 source
records, 60 indexed products, 78 alignment mappings, 11 validation gates, and
57 source-corpus tests. These counts establish archive structure and integrity;
they do not establish provider-specific product validation.

After the archive preflight, record provider-specific comparability with:

```bash
python3 scripts/validate_provider_comparisons.py \
  --corpus /path/to/plume_validation_data_v8.zip \
  --alignment /path/to/plume_mvp_validation_alignment_v1.zip \
  --output provider-comparison-preflight.json
```

When a provider owner supplies a typed evidence handoff, pass it explicitly:

```bash
python3 scripts/validate_provider_comparisons.py \
  --corpus /path/to/plume_validation_data_v8.zip \
  --alignment /path/to/plume_mvp_validation_alignment_v1.zip \
  --provider-bound-evidence /path/to/provider-bound-evidence.json \
  --provider-asset-root /path/to/provider-assets \
  --provider-asset-manifest /path/to/provider-asset-manifest.json \
  --output provider-comparison-preflight.json
```

The handoff must be a JSON object with `schema_id` set to
`exhaust-plume.provider-bound-comparison-evidence@1` and an `evidence` list of
`ProviderBoundComparisonEvidence` records. The loader validates the record
shape, digests, case split, metrics, and claim identity, then the planner also
requires each record's provider ID to match the provider under comparison. It
does not dereference or invent the named source/output assets; their owner
must retain those artifacts for independent audit. If any record is marked
`accepted`, the asset root and the strict
`exhaust-plume.provider-bound-asset-manifest@1` manifest are required. The
preflight then verifies every source asset, provider output, and operator
manifest file against the digest recorded in the evidence envelope, rejects
path traversal, and fails closed on missing or tampered files. Diagnostic or
blocked handoff records may still be loaded without the asset manifest, but
they cannot promote a comparison.

The asset manifest is intentionally small and portable; its paths are relative
to `--provider-asset-root`:

```json
{
  "schema_id": "exhaust-plume.provider-bound-asset-manifest@1",
  "assets": [
    {
      "evidence_id": "evidence-064",
      "asset_id": "source-spectrum",
      "asset_kind": "source",
      "relative_path": "source/spectrum.csv",
      "sha256": "<64 lowercase hexadecimal characters>"
    },
    {
      "evidence_id": "evidence-064",
      "asset_id": "provider-output",
      "asset_kind": "provider_output",
      "relative_path": "provider/output.json",
      "sha256": "<64 lowercase hexadecimal characters>"
    },
    {
      "evidence_id": "evidence-064",
      "asset_id": "operator-manifest",
      "asset_kind": "operator_manifest",
      "relative_path": "operators/manifest.json",
      "sha256": "<64 lowercase hexadecimal characters>"
    }
  ]
}
```

The placeholder digests above are illustrative only; a provider handoff must
contain the actual bytes and lowercase SHA-256 values.

The committed [`provider_comparison_preflight_v1.json`](provider_comparison_preflight_v1.json)
is the result for the prior recovered attachment. It records all ten gate-eligible
VIS/SIG/RAY comparison mappings and the actual provider channels and corpus
observation shapes, while leaving every comparison explicitly blocked. A blocked comparison is not a
failed physics result: it means that the current provider does not produce the
observable or operator required for a valid comparison. No external claim is
accepted from this report. The typed spectral comparison boundary checks
declared measurement space and units before any shape residual is computed.
The intrinsic signature table is therefore blocked against the BSUV2
sensor-space radiance and EMAP relative-shape curves without producing a
residual. The gray ray provider uses the same radiance units as BSUV2, but its
synthetic 1--3 micrometre fixture has no overlap with the 0.2--0.4 micrometre
observation; that remains a non-claiming domain diagnostic.
For the non-spectral VIS gate, the preflight also records the explicit
branch-aware/no-extrapolation feature operator. The recovered HOTWAKE relation
has 606 points but no declared branch ID. The basic solver's bounded
centerline-compression endpoint proxy is labeled separately from a physical
Mach-disk position, so it cannot satisfy the required provider output. This
remains a blocked diagnostic, not an inferred comparison.

The exact provider-bound inputs, acceptance metrics, and next acquisition for
each of those ten comparisons are recorded in
[`provider_validation_acquisition_matrix_v1.md`](provider_validation_acquisition_matrix_v1.md).

The reviewed, gate-specific operator semantics for all 35 external operator
IDs are recorded in
[`operator_semantic_crosswalk_v1.json`](operator_semantic_crosswalk_v1.json).
This artifact is a complete scoped review: it documents matches, partial
pipelines, and explicit non-equivalences without treating the external
`operator.*` namespace as an exact alias of the internal `op.*` namespace.
Every entry remains `claim_status: not_accepted` until its provider-bound
measurement comparison is accepted.

The repository also implements the generic downstream composition primitives
`op.atmosphere.path-transfer`, `op.sensor.los-fov-spectrum`, and
`op.sensor.bandpass-detector`, plus the explicit spectral-density coordinate
transform `op.sensor.spectral-density-coordinate-transform`. Its forward and
inverse operations apply the absolute wavenumber/wavelength Jacobian, reorder
axes monotonically, and preserve validity masks and caller-declared units.
Focused probes verify that transform and its inverse round-trip values. The
other synthetic probes verify explicit source versus path-radiance semantics,
FOV selection and solid-angle weighting, response-domain coverage, band
integration, and invalid-sample propagation. These components do not supply a
provider-bound flight, hot-fire, atmosphere, or detector asset, so they do not
by themselves accept an external comparison.

The reproducible local lane run is preserved in
[`product_lane_validation_v1.json`](product_lane_validation_v1.json). It shows
independent VIS and SIG contract/operator acceptance, the analytic optical
boundary, the synthetic ray-to-signature check, and the downstream FPA adapter
status. It also records the prescribed mission-time composition across
Visualization, Signature, and FPA, with exact source lineage at each sample.
When the archive is not supplied, the current report records that absence
explicitly rather than treating local fixtures as external validation. Its
`release_ready` flag remains false.

Check the recorded bytes without modifying the report using
`python -m scripts.validate_product_lanes --check docs/validation/product_lane_validation_v1.json`.
Supply the same `--corpus` and `--alignment` inputs used to generate the record
if applicable. A match establishes local reproducibility only.
The standard CI run executes the local checks without comparing the saved
report. Exact byte comparison can vary with numerical libraries and platform.
Run the command in the reference environment when refreshing the record.

The fidelity-scoped release decision is preserved in
[`lane_release_manifest_v1.json`](lane_release_manifest_v1.json). It records
which active lanes have a scoped local release boundary, which lanes remain
experimental or planned, and which external comparisons are still pending.
The manifest treats a local contract/analytic release as distinct from an
externally validated product claim and verifies that advertised capabilities
remain disjoint from each lane's forbidden capabilities. It also records the
explicit local five-lane renderer-neutral Visualization check for exact lane
identity, common bundle shape, deterministic serialization, and claim
separation.

Check its recorded bytes with
`python -m scripts.validate_lane_releases --check docs/validation/lane_release_manifest_v1.json`.
Use `--require-ready` as well to require actual release acceptance.

The planar-MOC first-ray support investigation is recorded in
[`moc_first_ray_support_diagnostic_v1.json`](moc_first_ray_support_diagnostic_v1.json).
It preserves the first failed characteristic pair's signed ray parameters,
directions, shock secant, and resolution. The shock fit converges under
refinement, while its boundary-conditioned downstream field still lacks a
forward-supported first pair. This is solver diagnostic evidence only; it
does not admit a physical source or validate a plume product.

The exact-source follow-up is recorded in
[`moc_reflected_source_owned_pressure_law_v1.json`](moc_reflected_source_owned_pressure_law_v1.json).
It verifies a source-owned descending zero-strength-start trace, then rejects
pointwise ambient-pressure shock inversion as global closure: the downstream
angle crosses zero above the axis and the marched candidate leaves the open
zone at sample 8. This `CharacteristicState` simple-wave diagnostic is
separate from axisymmetric rotational MOC. The focused test preserves this
bounded support result; no post-shock field or physical-source claim is
admitted.

The first quantitative benchmark component record is
[`cj_uej_component_validation_v1.json`](cj_uej_component_validation_v1.json).
It is intentionally separate from the product preflight: `CJ-UEJ-001` is a
cold gasdynamic precursor, and the current visual product emits display
channels rather than a local flow field. The record quantifies the bounded
shock-cell component where the declared probe-line operator can be applied,
reports uncovered and ambiguous points, and keeps the claim proposed rather
than treating partial residuals as VIS validation.

The bounded gray optical lane has its own reproducible local evidence in
[`optical_transfer_validation_v1.json`](optical_transfer_validation_v1.json).
Its straight-cylinder analytic gate passes; the curved-support refinement is
recorded as nonmonotonic geometry-only evidence and is not promoted into the
provider claim.

The ray-to-signature operator is recorded separately in
[`ray_signature_consistency_v1.json`](ray_signature_consistency_v1.json). It
passes synthetic projected-area, miss, wavelength-grid, and snapshot-lineage
checks, but does not convert the gray ray provider into an externally validated
signature provider. The focal-plane-array boundary is recorded in
[`fpa_boundary_validation_v1.json`](fpa_boundary_validation_v1.json); it has no
provider. Its explicit camera/optics identity, expected-electron pixel
integration, deterministic expected-ADC expectation, and seeded Poisson-plus-
Gaussian synthetic noise sampling pass local checks. Sample outputs retain the
input image digest, seed, NumPy/PCG64 identity, and exact sample digest. An
optional integer full-well limit clips sampled stored charge and preserves a
detector-saturation mask separately from ADC rail clipping; see
[`fpa_full_well_validation_v1.json`](fpa_full_well_validation_v1.json). These
software fixtures do not establish camera or detector calibration, calibrated
full-well behavior, blooming or nonlinearity, a measured noise law, an
externally validated image or detector count, or detection performance.

The downstream FPA visualization and measurement-space readiness result is
recorded in
[`fpa_visualization_readiness_v1.json`](fpa_visualization_readiness_v1.json).
The checker can reproduce it with:

```bash
python3 scripts/verify_fpa_validation.py \
  --corpus /path/to/plume_validation_data_v8.zip \
  --alignment /path/to/plume_mvp_validation_alignment_v1.zip \
  --output fpa-validation-readiness.json
```

The recovered Version 8 archive matches its expected digest but contains no
camera, detector, pixel-image, or FPA observation member. The report therefore
keeps the future detector-pixel-count measurement operator declared and the
external comparison blocked. The interactive/static FPA views are evaluation
artifacts over deterministic expectations and optional explicitly seeded
synthetic samples, not validation evidence. Sample layers retain the exact
image, RNG realization, and digitization-policy digests; full-well detector
saturation remains separate from ADC rail clipping. Their local contract,
render, and artifact-hash evidence is recorded in
[`fpa_sample_visualization_validation_v1.json`](fpa_sample_visualization_validation_v1.json).

The later seeded Poisson-plus-Gaussian sampler is documented in
[`fpa_noise_sampling_validation_v1.json`](fpa_noise_sampling_validation_v1.json).
It adds a reproducible synthetic software path through ADC conversion; it does
not supply camera/detector calibration, measured FPA observations, or external
acceptance evidence. Its full-well clipping and saturation-lineage extension is
recorded in [`fpa_full_well_validation_v1.json`](fpa_full_well_validation_v1.json).

The typed FPA count-observation contract in
`exhaust_plume.validation.fpa_observation` can represent a calibrated integer
count frame with source digest, benchmark/case/sample/time/frame identity,
camera and detector identities, exposure, ADC policy, bit depth, masks, and
optional per-pixel count uncertainty. Its comparator requires those identities
to match the predicted pixel image and digitized expectation, returns a
renderer-neutral residual map and count-space diagnostics, and excludes
invalid or saturated observation pixels. It is labeled `diagnostic-only`:
it defines no acceptance threshold, does not turn expected counts into a
measured frame, and does not close the missing-observation gate. A provider
must supply the actual calibrated count payload and acquisition/operator
lineage before this comparator can support held-out FPA evaluation.

The reduced-order first-cell correlation and planar MOC resolution evidence is
recorded in
[`first_cell_phase_1_report.md`](first_cell_phase_1_report.md). It passes the
equation, matched-flow, scaling, and open-lattice diagnostic checks, but keeps
the physical first-cell and external-reference gates open.

The reduced-order lane's calibration contract now requires an explicit
parameter order whenever a covariance matrix is supplied. The public
`propagate_shock_train_covariance` diagnostic uses local finite differences to
propagate that covariance to continuous outputs while reporting discrete cell
counts only as perturbation observations. The recovered engineering seed has no
calibrated covariance artifact, so its report records uncertainty propagation
as unavailable rather than inventing parameter error bars.

Its calibration/validation split is also machine-checked: assigned case IDs
must be nonempty and disjoint, while recovered candidates remain explicitly
`unassigned`. The recovered archive contains one `CJ-UEJ-001` gasdynamic
precursor candidate, so it cannot satisfy the closure split by itself.

The reduced-order report also records the internal
`op.reduce.pressure-extrema-spacing` diagnostic. It compares same-phase
pressure-extrema spacing with the overlapping reduced-order cell-length
prefix, carries axial digitization uncertainty when available, and never fits
an axial origin or assigns extrema to physical cell centers. It remains
`diagnostic-only` and `not_accepted`; it does not replace the missing disjoint
calibration/validation split or establish a train-cell measurement operator.

The recovered CJ-UEJ Mach trace is also run through the standalone planar-MOC
component diagnostic in
[`moc_cj_uej_component_validation_v1.json`](moc_cj_uej_component_validation_v1.json).
It uses the declared centerline probe operator, records the explicit near-sonic
choked-nozzle adapter, and reports a 10/19 (52.6%) open-MOC support overlap with
RMSE 0.06577 and uncertainty-weighted RMSE 4.3848. This is quantitative
supporting evidence only: the comparison remains `not_accepted` because the
mesh has no physical shock closure, the source has no independent closure split,
and the observed Mach trace is author-derived.

The historical freeze in
[`release_freeze_v1.json`](release_freeze_v1.json) identifies its validated
code commit explicitly. It does not identify the current working tree.
The [completion audit](completion_requirement_audit_v1.json) separates
historical evidence from the current verification snapshot. Run the release
audit against the exact clean candidate and supplied artifacts before making
a release decision. The historical wheel evidence used
`SOURCE_DATE_EPOCH=1787670925` for two builds with the same recorded digest.

The installed-wheel check can reproduce that evidence without an index when
the runner already has the project build and runtime dependencies:

```bash
python3 scripts/check_build.py --offline
```

Offline mode uses the local build backend, a system-site-packages virtual
environment, and `pip --no-index --no-deps`; the default command retains the
isolated build and dependency-upgrade path.

The requirement-by-requirement audit is recorded in
[`completion_requirement_audit_v1.json`](completion_requirement_audit_v1.json).
It distinguishes verified local contracts and synthetic operators from the
provider-bound comparisons still required for a finished external-validation
release. Historical intake verified both archives. Their payloads were absent
in the latest workspace search, so fresh verification remains pending.
Provider-bound outputs and applicable rights review also remain open.

The intake gate is a prerequisite for external validation claims. Corpus
integrity tests are not product validation: repository contract tests and
physics regressions must still be run through the named VIS, SIG, and future
RAY/FPA measurement operators before a product claim is accepted.

## Typed claim registry

`exhaust_plume.validation.claims` loads the committed product catalog,
measurement-operator registry, and evidence-level taxonomy without importing
or rewriting experimental observations. It provides typed
`BenchmarkDefinition`, `MeasurementOperatorSpec`, and `ValidationClaim`
records. Quantitative claims require an explicit operator, uncertainty, and
provenance; an unacquired evidence level cannot be marked accepted.

Accepted quantitative claims must also carry a
`ProviderBoundComparisonEvidence` record. That envelope binds the claim to
the provider version, product and benchmark IDs, external and internal
operator IDs, measurement space, coordinate frame, source snapshot, coverage,
metric results and tolerances, source-asset digests, provider-output digests,
operator-manifest digest, applicability domain, uncertainty, and a validation
case set. If calibration cases are supplied, they must be disjoint from
validation cases. A diagnostic or blocked envelope may be recorded for handoff
purposes, but it cannot satisfy an accepted claim. This is a promotion guard
only; it does not manufacture the still-missing provider-bound data.

### Release readiness command

Run `python3 scripts/validate_lane_releases.py --require-ready` to require
umbrella release readiness in automation. Supply `--alignment-archive PATH`
when the exact alignment archive is available. Use `--output PATH` to retain
the report. The default invocation remains a diagnostic report and can exit
successfully while `release_ready` is false. Read the report's blockers before
making a release decision. A documentation follow-on must descend from the
validated code commit and change only the allowlisted evidence files.

For a release candidate, run the following from a clean checkout. Keep
generated evidence outside the checkout so its creation cannot change the
candidate fingerprint. Set `EVIDENCE_DIR` to an existing external directory
and `CODE_COMMIT` to the validated full commit ID. The artifact directory
must not already exist.

```sh
python3 -m scripts.ci --keep-going --report "$EVIDENCE_DIR/ci.json" \
  --junit "$EVIDENCE_DIR/pytest.xml"
python3 -m scripts.check_build --source-commit "$CODE_COMMIT" \
  --artifacts "$EVIDENCE_DIR/packages"
```

The CI gate requires a successful online run with matching clean checkout
fingerprints before and after testing. The offline mode is diagnostic only.
GitHub Actions retains the report and JUnit XML together as a per-interpreter
artifact, including on failed runs. Download both files into the same directory
to verify the recorded JUnit digest on another machine. For local runs, pass
`--junit "$EVIDENCE_DIR/pytest.xml"` alongside `--report` to retain the same
portable evidence.
The build command performs the isolated installed smoke check and writes
`build-evidence.json` alongside the source archive and wheel. Supply the
resulting paths with `--ci-report`, `--build-record`, `--wheel` and
`--sdist` when running the release audit. Also supply the exact alignment
archive, provider preflight and provider asset root and manifest using
`--alignment-archive`, `--provider-preflight`, `--provider-asset-root` and
`--provider-asset-manifest`. Compare the artifact digests with the release
freeze before invoking `--require-ready`. All inputs must identify the
reviewed candidate and its accepted evidence.

The umbrella audit checks independent accepted comparisons for Visualization,
Signature, and FPA against the provider-bound evidence schema and verified
source, output, and operator assets. The comparison plan includes an FPA
count-intake gate, but no calibrated FPA comparison has been accepted.

### FPA count comparison intake

Supply `--fpa-observation PATH` to `scripts/validate_provider_comparisons.py`
with a `FpaCountObservation` JSON frame. The comparison records the frame
identity, count mask coverage, source digest, and file digest. Acceptance
requires a registered eligible FPA provider, matching provider-bound evidence,
verified assets, and a complete scoped operator crosswalk. The current corpus
has no calibrated FPA frame and the comparison remains blocked.


## Supplemental component reference comparisons

The NASA CDV WIND nozzle field and the local nozzle Euler same-support screen
are recorded in
[`nasa_cdv_wind_nozzle_same_support_refinement_v1.json`](nasa_cdv_wind_nozzle_same_support_refinement_v1.json). The diagnostic remaps the node-centered
NASA conservative state onto the local solver's axisymmetric frustum volumes.
This is a nozzle component comparison; it does not replace the missing Version
8 or alignment archives and does not establish plume or product validation.
Across the 8x4/16x8/32x16/64x32 ladder, all six volume-weighted relative-L2
errors decrease; at 64x32 the pressure and Mach errors remain 7.29% and 2.61%,
and the global-balance residual is near its configured `1e-5` limit. This is
still component screening, with no accepted tolerance or asymptotic rate. The
local nozzle comparison uses the exact contour throat-to-exit domain required
by its solver contract; arbitrary axial crops would change the nozzle model.
Independent wall/entropy/source-output assessment and the globally coupled
plume field's joint mesh/domain gate remain open.


NASA's CDV WIND `.16` supersonic-isentropic reference is retained on three
source grids in `tests/fixtures/validity/nasa_cdv_wind_cp16_{coarse,medium,fine}_v1`
with exact source and fixture digests. The fixed-local-mesh source-grid screen
is recorded in
[`nasa_cdv_wind_source_grid_sensitivity_v1.json`](nasa_cdv_wind_source_grid_sensitivity_v1.json). It does not cover NASA's distinct 0.89 subsonic or
0.75 internal-shock flow regimes; the current nozzle solver does not support
those boundary conditions.
