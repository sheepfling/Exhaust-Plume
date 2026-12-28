# Product suite candidate reconciliation v1

Historical inventory started on 2026-12-15. Integration updated on 2026-12-28.

This inventory maps the integration work to product contracts, fidelity
lanes, validation evidence and remaining handoffs. The release audit is
separate. The historical evidence links below refer to the full
checkout. The source distribution includes the current roadmap and
its linked guides.

## Unified local branch — 2026-12-25

Use `integration/unified` for further work. The inventory entries below describe
earlier snapshots. The following table identifies the sources of this merge.

| Source | Commit | Disposition |
| --- | --- | --- |
| `feature/global-state-feedback` | `84881d3d` | December checkpoint and first parent. Includes all eight fetched pull request heads. |
| `upstream/feature/visualization-demo` | `4d877d38` | Independent second parent. The demo now binds mission snapshots and detector data to the matching source requests. |
| `upstream/main` | `f7c8b5ab` | Already contained in the December checkpoint. |
| Local `main` | `dd4d5761` | Already contained in the December checkpoint. |
| `work/washed-integral-visual` | `49f39a73` | Committed history already included. Reconciled the later local edits and untracked solver, product, validation and whitepaper work separately. |

The merge also includes the 38 supplemental validation files from the
December worktree. The original checkout is backed up locally in stash
`76158b5d`, including its index and untracked files. Generated review PDFs
remain outside the source tree. The original branches and tags are unchanged.

### Local integration checks on December 28

The [master matrix](product_suite_master_plan_v1.md) tracks the current
plume coverage and remaining physical evidence. The counts below describe
checks on the integrated work. The December 16 inventory is historical.

- `python3 -m scripts.test_lanes --check` assigns 324 modules to 13
  lanes. The local product checks pass with independent comparisons
  still pending. Run them with `python3 -m scripts.validate_product_lanes`.
- The earlier planar and reflected failures have been investigated.
  All 975 other tests in the planar solver group and all 395 reflected
  cases passed in the integration runs. The [global coupling study](design/moc_all_subsonic_global_coupling_adr_v1.md)
  records the unresolved physical limits.
- The [whitepaper figures](whitepaper/REPRODUCING.md) now reproduce
  the decreasing conservative residual. The failed remesh remains in
  the decision history. Its proposed vertices stay outside the accepted
  solution. The sensitivity study regenerates separately.
- The [wind and vehicle guide](full_plumes.md#reproduce-the-moving-nozzle-study)
  checks 3,321 directions in each of two pressure treatments against
  the original wind controls. Regenerate the [wind limits](coverage/rear_wind.html)
  with `python3 -m scripts.coverage_rear_wind --check`. The underlying
  pressure checks and gas thresholds use the same fixed discharge.
- The [two-way water study](validation/supplements/opposed_return_v1/README.md)
  replays the pressure, velocity and dye balances for every resolved
  return. Run `python3 -m scripts.validate_counterflow_return --replay`
  and `node scripts/check_return_meshes.cjs --check`. Its measured
  limits leave the hot plume under direct opposition open.
- Rebuild the interactive demo with
  `python3 scripts/generate_visualization_demo.py --skip-stills`.
  Open `build/visualization-demo/index.html` locally.
- To verify the source distribution and installed wheel for an exact
  committed candidate, run
  `python3 -m scripts.check_build --offline --source-commit HEAD`.
  Provider comparisons and the release audit remain open.

## Inventory refresh — 2026-12-16

The full Git status now contains 150 modified tracked paths and 161 untracked
paths. The inventory covers 727 unique paths, including the unchanged
560-path branch delta. It records 91 reviewed and 636 unreviewed paths.
The latest reviews cover installed-package checks, committed-source export,
public asset inventory, and release evidence checks. Review dispositions
describe local scope only and do not admit physical product claims. The
branch and worktree remain unintegrated.

The read-only `python -m scripts.check_candidate_inventory` check now compares
the inventory with the branch delta and full Git status. It reports missing
paths, mismatched states, and duplicate entries. Its focused regression passed.
Run it against the intended integration base before reviewing a candidate.
Use `python -m scripts.check_candidate_inventory --review-coverage` to list
paths awaiting review. Add `--require-reviewed` to fail when any disposition
is missing or marked unreviewed. A recorded disposition alone does not
establish correctness or product acceptance.

For a committed candidate, create a separate worksheet with
`python -m scripts.check_candidate_inventory --base <base-commit> --revision <code-commit> --draft-review <new-file.csv>`.
The worksheet records committed file hashes and leaves every disposition
unreviewed. Review the exact changes before placing it at
`docs/validation/release_candidate_review_v1.csv` and committing the reviewed
candidate. The release audit verifies it against the frozen code revision.

## Git and release state

| Check | Current evidence | Disposition |
| --- | --- | --- |
| Candidate | `feature/global-state-feedback` at `af5e90be12182e7721779d898b75be928e867c16`; GitHub branch ref matches `HEAD` | Dirty integration candidate, pushed to `upstream/feature/global-state-feedback` |
| Mainline | GitHub `main` is `f7c8b5ab25e6a0690b394f6adab330f3afe4044a`; it is the merge base of the candidate. GitHub compare reports `ahead_by=941`, `behind_by=0`. Local `main` has 14 unique commits and is missing 14 commits from `upstream/main`; `git diff --stat main upstream/main` shows 173 changed paths (920 insertions, 6,039 deletions). | Candidate is not integrated into GitHub `main`. Use current `upstream/main` as the integration base; review local-main-only commits before carrying any forward instead of merging the divergent local branch wholesale. The ahead count is commit ancestry, not a claim that all 941 commits are suite changes. |
| Committed branch delta | `git diff --shortstat upstream/main...HEAD`: 560 files, 1,622,871 insertions, 865 deletions. `git rev-list` reports 941 commits ahead (940 first-parent; 5 merge commits). | Review the entire branch-to-main delta; this is broader than the current worktree inventory. |
| Pull requests | Fresh repository-scoped GitHub search on 2026-12-15 found zero open PRs. The commit-associated PR lookup for `af5e90be` returned an empty list on 2026-12-12. | No outstanding PR exists to merge. The feature branch itself still needs an explicit integration path after candidate review. |
| Worktree | Current snapshot: 147 tracked modified paths and 159 untracked files (306 worktree paths), with no staged changes or unresolved index conflicts | Inventory matches all 306 worktree paths |
| Path inventory | [`candidate_path_inventory_v1.csv`](validation/candidate_path_inventory_v1.csv) is refreshed for `af5e90be`, `upstream/main`, the 560-file branch delta, and all 306 full worktree paths | The scopes overlap at 141 paths: 419 branch-only and 165 worktree-only, for 725 unique paths. It now records 86 dispositions and 639 unreviewed paths. The six planning documents were reviewed for current scope and links. The 13 mission-propagation paths were reviewed as local software or candidate-evidence scope; all external-acceptance and production gates remain open. The two Plug20 BOS/PIV candidate records remain included. |
| Large generated evidence | The branch contains a 55,338,181-byte historical MOC report. The current compact candidate manifest describes a 31,768,681-byte report stored as a 3,330,384-byte gzip payload. | Preserve the older report as historical evidence. Review whether the compressed candidate trace belongs in Git or an attached artifact, while retaining its digest, source inputs, command, and gate outcome. Do not drop either record without preserving its provenance. |
| Conflict state | `git ls-files -u` reports no unmerged index entries; `git diff --check` passes | No active index merge conflict |
| Product and release reports | Local product lanes pass; external comparison remains pending. The refreshed lane-release report records `alignment_archive_verified=false` because no archive bytes were supplied, `low_fidelity_promotion_detected=false`, and `umbrella_release.release_ready=false`. The recorded validated-code freeze is `b73cb609`, not current `af5e90be`; provider preflight is unaccepted and the candidate is dirty. | Diagnostic evidence only, not release acceptance. Regenerate against one reviewed clean exact `HEAD` after candidate integration and external comparisons. |

The untracked-file count comes from `git ls-files --others
--exclude-standard`; default status output collapses some untracked
directories. The tracked diff summary excludes untracked files.
`git diff --check` passes for tracked changes, but untracked files still
require review. A clean diff check does not establish that changes are
contract-compatible or physically valid.

## Fresh local validation and package check — 2026-12-15

`PYTHONPATH=.:src python3 scripts/validate_product_lanes.py` reports
`local_status=passed`, `external_status=comparison-pending`, and
`release_ready=false`. The separate lane-release audit keeps local lane
evidence present, but the exact alignment archive is absent, provider
preflight is unaccepted, release freeze `b73cb609` does not match `HEAD`, and
the worktree is dirty. The umbrella release remains false.

The focused source selection
`python3 -m pytest -q --tb=short tests/src/models/moc/test_planar_cauchy_net.py tests/src/models/moc/test_nozzle_lip_expansion.py tests/src/models/moc/test_physical_cell.py`
passes (`68 passed`). This covers the research-only full-height planar net,
the source-bound open nozzle-lip continuation, and bounded physical-cell
failure/adapter contracts; it does not close the global physical field.

`python3 -m pip wheel . --no-deps --no-build-isolation --wheel-dir /tmp/exhaust-plume-product-suite-check`
builds `exhaust_plume-0.1.0a2.dev0-py3-none-any.whl` with SHA-256
`b7e80d4b051dd0e6a6694102f679360f8c8b3cde38e096f4f8015716f2dbf619`.
The wheel contains 405 files, including the Visualization, mission-time,
Signature, FPA, and planar-MOC modules. Installation into an isolated target
and imports of those APIs pass. This package check comes from a dirty
candidate and cannot satisfy the exact-commit release gate.

At that inventory generation, the candidate file contained 707 unique paths
(560 branch, 281 worktree, 134 overlap), with 138 tracked changed paths and
143 untracked files. That snapshot is superseded by the current refresh below.
The inventory refresh updates path coverage; it does not change product
acceptance.

## Latest full-path inventory refresh — 2026-12-15

Reconciled the candidate inventory against `git status --porcelain
--untracked-files=all` at `af5e90be12182e7721779d898b75be928e867c16` and
`upstream/main`. The refreshed CSV contains 725 unique paths (560 branch,
306 worktree, 141 overlap), including 419 branch-only and 165 worktree-only
paths. Git status reports 147 modified tracked paths, 159 untracked paths, no
staged paths, and no unresolved index entries. All 710 prior records and
their dispositions were preserved; 13 new mission-propagation implementation,
test, and evidence paths were added as `unreviewed`. The inventory has 39
dispositions and 684 unreviewed paths. This is path accounting only: it does
not establish contract correctness, physical source admission, or product
acceptance.

## Bounded mission-time evidence review — 2026-12-15

Reviewed and dispositioned the 13 newly inventoried mission-time paths. The
mission propagator is an explicitly unvalidated vertical point-mass RK4 lane
with scheduled throttle, pressure-corrected constant engine performance,
bounded atmosphere lookup, propellant depletion, and optional constant drag.
Its focused regression module passes (`6 passed`); this establishes local
software behavior only. No flight or plume-physics claim follows.

The NASA [NTRS record](https://ntrs.nasa.gov/citations/19680007625) identifies
NASA-TM-X-1518 as public-use U.S. Government work. The report's WASP flight is
two-stage and launched at 77.7 degrees, so it does not directly validate the
vertical single-stage propagator. The report's three-percent accuracy note
applies to telemetered data, not the radar curves digitized here; radar
measurement uncertainty remains unreported. The 147 Figure 15 altitude/range
and 95 Figure 17 velocity/time points remain separate plot-derived candidate
observations.

All nine supplement hashes verify. Both red overlays were visually reviewed,
and rerunning the digitizer from the checked-in source crops reproduced both
CSV files and both overlays byte-for-byte. The recorded pixel bounds describe
digitization uncertainty only. The original report PDF is not in the
worktree, and no compatible provider comparison, uncertainty model, or
calibration/holdout split has been accepted. Keep this source candidate-only;
it provides neither plume Signature data nor FPA observations.

## Bounded characteristic-field refinement review — 2026-12-15

Reviewed the new local refinement solver, independent auditor, and regression
coverage. The solver preserves inherited C+/C- edge equations by solving
characteristic midpoints against their two half-edge compatibility relations;
other edge midpoints use bounded interpolation, with source log-pressure
lineage retained throughout.

The level-2 mesh passes the local Euler (`0.00816044`), characteristic
compatibility (`2.89e-16`), pressure-lineage (`1.23e-15`), topology, and
zero-overlap gates. The independent validation evaluator reproduces the model
Euler maximum. Level 1 fails its Euler gate at `0.0131876`, as intended. The
focused regression selection passes (`3 passed`); Ruff and Pyright are clean.
This validates the bounded fixture locally only. No physical source,
production shock-cell chain, Signature source, or FPA source is admitted.

## Bounded continuation-source review — 2026-12-15

Reviewed the continuation solver, its model Euler-flux evaluator, the
independent validation flux evaluator, the raw-state continuation audit, and
the focused regression file.
The solver converges its bounded characteristic/pressure/topology gates while
reporting the conservative Euler gate separately. The fresh calls use the
synthetic `_internal_field` verification fixture. The independent audit uses
the validation flux evaluator and reproduces the model residuals exactly.
Calls at cycle counts 4, 6, and 8 produce 7, 11, and 15 cells, but the
same seven-cell residual sequence repeats and the maximum remains
`0.018118661977`, above the `0.01` gate. Characteristic-local consistency is
true; Euler verification and physical closure are false. Production promotion
remains blocked.

A diagnostic per-equation normalization indicates that y-momentum contributes
the largest relative balance error in every source cell; this is a lead for
the next solver investigation, not a replacement acceptance metric. The
review dispositions are recorded on the five exact paths in the inventory.
An illustrative `R T0` sensitivity probe at `1`, `1,000`, and `1,000,000`
`m²/s²` changes the combined maximum from `0.01812` to `0.01450` and `0.01459`;
the maximum equationwise relative residual remains `0.05728`. These are
normalization probes, not candidate gas conditions. Agreement between the two
implementations confirms arithmetic, not the physical reference assumptions;
the continuation contract does not bind `R T0`. Next specify the thermodynamic
reference and equationwise conservation metric, then develop a solved-state
refinement that satisfies conservation and characteristic lineage together.
Do not loosen the Euler threshold or promote the barycentric projection
diagnostic.

## Five-lane model-gallery review — 2026-12-15

Reviewed the worktree changes in
`src/exhaust_plume/products/model_visualization.py`,
`src/exhaust_plume/products/workflow_model_gallery.py`, and
`tests/src/products/test_model_visualization.py`. The basic shock-cell lane
now carries `production_claim_allowed=false`, matching its quick-look utility
boundary. The gallery selects an available field/channel for its default
view, exports polygon values and masks, adds region labels, and hashes each
artifact in the gallery manifest. The five-lane integration fixture uses
distinct standardized results and verifies all seven artifacts per lane and
their recorded SHA-256 values.

Focused validation on this candidate passes: `20 passed` for
`tests/src/products/test_model_visualization.py`; Ruff passes on the three
reviewed paths; Pyright reports zero diagnostics for the two source modules.
Rendered basic-shock-cell and planar-MOC field views were inspected. This is
local gallery and contract evidence only; held-out geometry/feature
validation remains open. The exact three path dispositions are in
[`candidate_path_inventory_v1.csv`](validation/candidate_path_inventory_v1.csv).

During the same work packet, sampled the existing physical-field resolver at
the six optimized internal-field mesh vertices. Reusing those samples
directly produces a maximum cell Euler residual of `0.10358` and maximum
characteristic compatibility residual of `0.18220`, versus the required
`0.01` and `1e-8` gates. This rules out direct source-field sampling as a
replacement for the internal solve. Keep source admission false and add
source-owned degrees of freedom to the coupled refinement.

## Fresh current-candidate MOC report — 2026-12-12

The current candidate run supersedes the older checked-in MOC status for
working-gate decisions. Its compact manifest is
[`moc_primitive_validation_candidate_2026-12-12.json`](validation/moc_primitive_validation_candidate_2026-12-12.json);
the losslessly compressed full report is
[`moc_primitive_validation_candidate_2026-12-12.json.gz`](validation/moc_primitive_validation_candidate_2026-12-12.json.gz).
The manifest binds branch `feature/global-state-feedback`, `HEAD`
`af5e90be12182e7721779d898b75be928e867c16`, `upstream/main` at
`f7c8b5ab25e6a0690b394f6adab330f3afe4044a`, the command and runtime, and
SHA-256 digests for 403 source inputs. All 403 recorded inputs were rechecked
against the current worktree and matched. The compact manifest is 89,701 bytes
(SHA-256 `3bf801761f53db02ebfca48da6d348eb04a99cd67585836c8f630260f5b0a434`).
Its embedded worktree counts (125 modified tracked paths and 127 untracked
paths) describe the generation-time snapshot, not the current inventory above.

The report contains 72 geometry cases and 46 failure/diagnostic records;
`status=moc-foundation-gate-failed`, `claim_status=not_accepted`, exit code 1,
`physical_source_admitted=false`, and
`low_fidelity_promotion_detected=false`. The full report is 31,768,681 bytes
(SHA-256 `5d392485eaba67b6928bcdbe3e5d5837e6232fbb5643cf0a3697fb178eb379c9`);
the deterministic gzip is 3,330,384 bytes (SHA-256
`4b001226f84cddffbccfb48bf0f63f2d47cd043df858e0142c78284ed3472c45`) and
decompresses byte-for-byte to the full report. The solver-generated shock
boundary fit converges at 9/17/33 samples, but the next field solve still
fails at layer 0, boundary 0 as `behind_first_ray`; this run admits no source,
cell chain, or product claim. It was generated from a dirty worktree and is
diagnostic evidence only.

### Endpoint-conditioned ambient refinement control — 2026-12-12

The 65/129 `behind_second_ray` event was traced to the legacy fixture's
resolution rule: it copied the 9-sample terminal chord angle onto only the
last chord of finer meshes. The natural quadratic terminal secants differ as
the mesh is refined, so this changes the penultimate shock state and creates a
backward boundary-ray parameter. Removing the override alone completes the
ambient march but violates the centerline zero-flow-angle condition; that is
not a valid physical fix.

The reproducible smooth Hermite control derives the terminal tangent from the
attached-compression relation and centerline symmetry, and distributes that
condition over the shock curve. It closes local ambient and centerline
geometry at 9/17/33/65/129 samples. The independent maximum cell Euler
residual decreases from 0.18682 to 0.16566, still far above the 0.01 audit
tolerance. The characteristic-net and shock-jump checks pass, while cell
conservation fails, chain promotion remains blocked, and no physical source is
admitted. Exact control inputs, per-resolution outputs, and source/test hashes
are in the current candidate manifest.

The targeted regression selection passed (`7 passed, 5 deselected`); Ruff
passed and Pyright reported zero diagnostics for the test module. The current
72-case report still exits 1 with 46 failure/diagnostic records,
`claim_status=not_accepted`, and low-fidelity promotion disabled. This fixture
control refines the diagnostic boundary; it does not change a product claim
or release gate.

### Terminal-wedge residual guard — 2026-12-12

The independent Euler audit localizes the largest remaining smooth-control
residual to the terminal `post-shock-ambient-centerline` triangle. At 33 and
129 source samples, the characteristic-remesh cell residuals are `0.01689`
and `0.01710`. Entropy carry reduces compatibility residuals to approximately
`3.83e-4`, then the entropy-carry solver closes them below `1e-8`; its coarse
cell residuals remain `0.01669` and `0.01689`.

The existing level-1/2/3 projection ladder produces maximum subcell residuals
`[0.0187303, 0.0127120, 0.00731391]` at 33 source samples and
`[0.0189346, 0.0128501, 0.00739382]` at 129. The final level is below the
local `0.01` cell-residual threshold, but the ladder reports
`internal_characteristic_closure_verified=false`,
`physical_closure_verified=false`, chain promotion blocked, and
`production_claim_allowed=false`. A focused regression now locks this result
at both resolutions (`2 passed, 12 deselected`); Ruff and Pyright pass for the
test module. This is projected residual evidence only. The next physical
packet must solve connected characteristic support and close the terminal
field rather than treating projection refinement as source admission.

The validator's `--output` mode now writes the full JSON to the requested
path and emits a compact gate summary to stdout. The focused CLI regression
passes (`1 passed`), and Ruff passes for the validator and regression. The
fresh end-to-end report command correctly exits 1 because the physical gate
failed; it is not a test-suite pass. See the dated completion-ledger entry for
the command and boundaries.

The remote relationship is now explicit: there are no open PRs, and the
feature branch is 941 commits ahead of `main` from the common base. Do not
describe the product suite as merged into main. WP-0 must review and disposition
the dirty candidate, then decide whether integration is one reviewed PR or
smaller contract-aligned PRs. Keep that integration decision separate from the
physical/product acceptance gates and exact-HEAD release audit.

The candidate's GitHub branch diff is 560 files (338 under `src/exhaust_plume`,
129 under `tests/src`, and 22 under `docs/validation`), with 1,622,871
insertions and 865 deletions. The latest observed 264-path worktree delta is a separate
uncommitted scope and may overlap those paths. The single 55.3 MB MOC report
accounts for 1,173,280 added JSON lines; review it as a generated evidence
artifact rather than treating its line count as implementation scope.

## Fresh focused product and governance lanes — 2026-12-12

Re-ran the fidelity-scoped lanes on dirty candidate `af5e90be` with
`python3 scripts/test_lanes.py`. Results: `visual-product-v1` 106 passed;
`signature-product-v1` 113 passed; `mission-time-v1` 36 passed;
`focal-plane-array-v1` 61 passed; and `governance-and-validation-v1` 86
passed. No lane reported a test failure. `git diff --check` passed and the
index has no unmerged paths or staged changes at this snapshot.

These runs establish current local contract, rendering, resolver replay,
operator, and governance behavior only. They do not supply held-out physical,
spectral, ray, camera-calibration, or detector observations; do not refresh the
release manifest; and do not make the dirty branch a release candidate. The
reported physical-source gate remains `moc-foundation-gate-failed`, with 72
cases, 46 failure/diagnostic records, no source admission, and no low-fidelity
promotion.

## Axisymmetric rotational MOC planar-limit regression — 2026-12-12

Added a local consistency regression for the independent axisymmetric
rotational-characteristic update. At a fixed large radius (`1e6 m`), paired
axisymmetric and planar source states were evaluated at three successively
halved source spacings. From `0.5 m` to `0.125 m`, the absolute theta, Mach,
and entropy differences shrink from `2.60e-3`, `1.34e-2`, and `1.19e-2` to
`1.77e-4`, `8.65e-4`, and `7.35e-4`; coordinate differences also decrease
monotonically. This checks the expected local planar limit as curvature
vanishes and the discretization is refined.

The focused axisymmetric research module passes (`18 passed`); Ruff and
Pyright pass (`0 errors, 0 warnings, 0 informations`). This is a numerical
equation-consistency check on synthetic states. It does not validate a source
profile, close the axis or ambient boundary, fit a shock, resolve the live
planar `behind_first_ray` failure, or admit a physical plume source.

## Signature and optical evidence screen — 2026-12-12

The NASA/TP-2000-210075 test-21 screen is recorded in
[`nasa_fastrac_2000_measurement_intake_v1.json`](validation/nasa_fastrac_2000_measurement_intake_v1.json),
the [provider acquisition matrix](validation/provider_validation_acquisition_matrix_v1.md),
and the [source-rights audit](validation/source_rights_audit_v1.md). The
screen transcribes two FOV-averaged, band-derived apparent spectral-radiance
estimates and three detector-channel-to-radiometer lag summaries from the
primary report. It is a text/table-derived sensor-space candidate; raw
synchronized emission histories, channel/filter calibrations, exact geometry,
operating state, and radiance uncertainty remain unavailable. No provider
comparison or Signature/ray/FPA/mission-time/flow acceptance is recorded.

The current intake JSON parses and its values and explicit non-acceptance flags
were checked. `git diff --check` passes for tracked changes. This is source
screening and provenance work, not physical validation.

The new [`Planck consistency screen`](validation/nasa_fastrac_2000_measurement_intake_v1.json)
converts the report units by `1e10` to SI and calculates monochromatic
brightness-equivalent temperatures of `2230.24 K` and `2168.45 K` at 515.4 nm;
their arithmetic mean is `2199.35 K`, near the report's approximate `2200 K`
summary. The filter response curve is not staged, so the calculation does not
integrate the actual bandpass. The focused Signature regression passes
(`1 passed`), Ruff passes, JSON parses, and the test-lane partition check
assigns all 173 test modules across 13 lanes. This remains a component
consistency screen; provider comparison, physical validation, and production
eligibility stay false.

## Fresh physical-source and release checks — 2026-12-09

The active candidate and product status were refreshed against
`af5e90be12182e7721779d898b75be928e867c16`. The current product-lane
validation passes local checks but reports `external_status` as
`comparison-pending`. The lane release audit remains false. Its blockers
include unaccepted provider-specific comparisons, no disjoint split for the
reduced-order shock-train comparison, incomplete planar MOC first-cell
closure, no accepted physical solver-length comparison, a release freeze
that does not identify the current `HEAD`, a dirty candidate worktree, and
an unaccepted provider preflight. These block release even though local lane
checks pass.

The fresh MOC run used
`PYTHONPATH=.:src python3 scripts/validate_moc_primitives.py --output
/private/tmp/moc_primitives_validation_2026-12-09.json` and ended with
`moc-foundation-gate-failed`, `claim_status=not_accepted`, and
`low_fidelity_promotion_detected=false`. The exact-Euler four-cell wedge and
seven-cell variable-entropy source band pass their internal independent
audits, but the reflected/free-boundary chain stops before closure. At sample
1, the shock tangent does not point toward the centerline, so ambient
attachment cannot produce the required fitted shock boundary. Diagnose the
source state, orientation, and branch lineage under the governing physical
boundary conditions. Do not relax the geometry gate to force a closure.

The V8 corpus archive has verified integrity in the repository's intake
records, but the earlier temporary attachment path is no longer available
and redistribution-rights review remains pending. The alignment archive is
also verified; neither archive verification nor local provider fixtures
clears rights or external product-validation gates.

The ordered next packets and their gates are maintained in the
[`execution roadmap`](product_suite_execution_roadmap_v1.md). This refresh
records validation and planning evidence only; it does not accept a physical
source, a product claim, or a release candidate.

## Workspace and live lane refresh — 2026-12-10

The repository-scoped GitHub search returned no open PRs. Locally,
`upstream/main` is an ancestor of `HEAD`, and `git ls-files -u` reports no
unmerged index entries. The current path inventory is 122 modified
tracked paths and 111 untracked paths. Both content-addressed corpus ZIPs are
absent from the original attachment location and the searched `/private/tmp`
tree; prior checksum/member verification remains recorded, but no fresh full
archive preflight was possible.

The live `validate_product_lanes.py` run reports local status `passed` and
external status `comparison-pending`. Visual, Signature-table, straight
optical, cross-product, and mission-time lanes pass their local checks; FPA is
`boundary-validated-downstream`; curved optical transfer remains
`diagnostic-only`. The live lane-release audit reports
`umbrella_release.release_ready=false`. Its failing release checks include a
dirty worktree, a release freeze that does not match the current candidate,
unaccepted provider preflight, and incomplete release provenance. These are
current local software/readiness checks; none accepts an external product
claim.

## Live physical-source gate — 2026-12-10 (latest reoriented report)

The latest report is
`/private/tmp/exhaust-plume-live-moc-primitives-2026-12-10-reoriented.json`,
SHA-256 `7babbba9705db04ee85973b12de9d2dbc762f887cbe35b2da220c01bd3bcc573`.
It remains `moc-foundation-gate-failed`, `claim_status=not_accepted`, with
`low_fidelity_promotion_detected=false` and 46 diagnostic/failure records.
The exact-Euler ambient shock-field candidate and its independent local audit
pass shock jumps, ambient pressure/tangency, C+ lineage, entropy consistency,
and the source-supported local patch. The 15-case Prandtl–Meyer round-trip
check has maximum absolute residual `3.2045e-12`; this is a primitive check,
not global physical closure.

The generated shock-fit fixture was corrected to use a centerline-directed
upstream turn. Its shock boundary now converges at 9/17/33 samples, with
residuals `7.70847e-6`, `1.90770e-6`, and `4.75790e-7`, respectively. The
actual next blocker is the post-shock field: characteristic layer 0,
intersection 0 is `behind_first_ray`. The ambient shock strip stops at node
`(1,0)` for the same support reason; terminal reflection patch and reflected
remesh remain blocked. A separate synthetic entropy-characteristic fixture
still reports its sample-1 tangent orientation failure, and the ambient
pressure closure probe has an independent bad-sign bracket. These are distinct
probes and do not change the corrected generated shock-fit result.

The first-failed-pair diagnostic is now carried in
`CharacteristicPointResult`, preserved by
`MocPostShockCharacteristicFieldResult`, and serialized by the MOC validator.
Across the 9/17/33 sample refinements, the shock secant angles are
`-0.46333/-0.46171/-0.46090 rad`; the neighboring downstream C+ and C− ray
angles are approximately `+0.6822` and `-0.5822 rad`. The C+ intersection
parameter remains negative at `-0.01740/-0.00885/-0.00446 m`, or
`-12.4/-12.6/-12.7%` of the respective segment length, while the C− parameter
is positive. This shows that refinement stabilizes the fitted front but does
not provide a forward-supported first characteristic pair. The reproducible
diagnostic artifact is
[`moc_first_ray_support_diagnostic_v1.json`](validation/moc_first_ray_support_diagnostic_v1.json).

The next physical packet is to trace characteristic origins, directions,
source-state support, and the forward-intersection admissibility calculation
for the `behind_first_ray` failure. Preserve governing family and shock-side
conventions; do not interpolate missing physical support or loosen the gate.
Then close the C− frontier, shock geometry, ambient attachment, reflected
centerline, entropy, and Euler residuals in one connected solve across cases
and refinement. Owner-provided indexed shock-cell observations and an
independent comparison are also required before production fitting. Keep
source admission, production cell fitting, and promotion blocked until those
gates pass. This local result does not resolve absent corpus archives or
external product acceptance.

## Reflected-shock angle diagnosis — 2026-12-10

Added `MocFreeBoundaryShockGeometryDiagnostic` to the solver result and report
so a centerline-direction rejection records the state and angle values at the
failed sample. The internal, synthetic entropy-characteristic fixture gives
sample 1 upstream `theta=0.1655181245 rad`, `M=2.2998467301`, and
`p=62,575.6204 Pa`; the current linear-centerline reference requests
`theta=0.1708986269 rad`, a `+0.0053805024 rad` turn. The weak attached solve
then gives `beta=0.4538275687 rad` and tangent angle `+0.6193456932 rad`
(`sin(angle)=+0.5805025100`), which points away from the centerline. The
geometry gate correctly rejects it.

An exploratory caller-bound profile interpolated over the outgoing remesh
frontier and swept compression amplitudes from `1e-6` through `2e-3 rad`.
The smallest amplitudes reached sample 6 before the next orientation failure;
the largest stopped at sample 4. No shock path reached the centerline and no
physical field closed. The profile is therefore not a recovery or acceptance
result. The next physical-source task is to obtain a downstream flow-angle
condition from a connected reflected field; preserve the existing shock-side
convention and keep source admission, global reconciliation, and production
cell fitting blocked.

Focused evidence: the reflected-remesh integration regression and reflected
boundary trace-extension regression each pass (`1 passed`); Ruff passes,
Pyright reports `0 errors`, and `git diff --check` passes. These checks cover
the structured diagnostic and fail-closed behavior, not physical closure or
external validation.

## Typed spatial-capability Visualization packet — 2026-12-10

On branch `feature/global-state-feedback` at
`af5e90be12182e7721779d898b75be928e867c16`, the snapshot-bound spatial
Visualization adapters now cover `AxisymmetricZoneField`, `SpatialSupport`,
and `ProjectedAreaCapability`. The zone-field view preserves exact x-r zone
polygons, IDs, cell indices, phases, pressure, temperature, density, Mach,
axis definition, provider fidelity/applicability, provenance, termination,
and payload digest; its gallery renders four equal-scale meridional panels.
The support view preserves exact 3-D bounds and derives XY/XZ/YZ projections;
it labels the conservative flag as provider-declared and does not infer a
plume surface. The area view retains only numeric reference area and
closed-zone count. All galleries write source-bound JSON/CSV/image artifacts
with SHA-256 manifests. The three sample galleries were rendered and
visually inspected.

Focused evidence:

```sh
PYTHONPATH=.:src pytest -q \
  tests/src/api/test_spatial_capability_visualization.py \
  tests/src/products/test_spatial_capability_gallery.py \
  tests/src/api/test_canonical_api.py
```

The command passes (`27 passed`); Ruff passes; Pyright reports `0 errors`; and
the public API symbol inventory matches `__all__` for `exhaust_plume.api`
(106/106) and `exhaust_plume.products` (194/194).

This closes local adapter/gallery coverage for these three typed spatial
capabilities. It does not establish held-out geometry accuracy, physical plume
closure, solver promotion, Signature/FPA eligibility, or release readiness.
Next: admit provider-bound held-out geometry/feature comparisons and continue
the full API/view audit. Identity-only capability registrations remain
unsupported until a typed result payload supplies samples, units, masks, and
axes. The candidate remains uncommitted and dirty at this HEAD with 233
changed paths (122 tracked changes and 111 untracked files).

## Mission-state Signature visualization — 2026-12-10

Added `render_mission_signature_timeline_gallery` for `MissionSignatureEvaluator`
outputs. `MissionSignatureSample` now retains the exact public request used to
produce each result, allowing the gallery to build request/result-bound
angular timelines without reconstructing their axes. The gallery accepts
mission states only when their time, pose, dynamic-state digest,
ambient-state digest, and Signature input-state provenance match the exact
sample. It adds an exact-sample telemetry CSV and interactive state details
for altitude, throttle, propellant, operating point, and caller-supplied
dynamic/ambient values; it also renders separate time tracks for altitude,
throttle, and propellant when supplied. No vehicle or plume dynamics are
inferred.

The focused Signature-timeline and mission-evaluator selection passes
(`15 passed`); the fail-closed mismatched-state regression passes in the
focused gallery test. Ruff passes, Pyright reports zero diagnostics, and
`exhaust_plume.products.__all__` matches the public inventory at 194 symbols.
This improves exact state traceability and visualization only. It does not
establish physical evolution, provider-bound Signature accuracy, or FPA source
eligibility; those gates remain open.

## Candidate inventory and review packets

The current 2026-12-12 path inventory contains 560 committed branch-delta
paths and 262 dirty worktree paths. Only 122 paths overlap; 438 occur only in
the committed delta and 140 occur only in the worktree. The linked CSV records
both scopes and an explicit review disposition. Thirteen Visualization API
paths record focused local checks, two SABER source-screen paths are marked
candidate-only, and 685 paths remain `unreviewed`.
Ownership counts below describe the dirty worktree snapshot, not semantic
review completion. Pair each implementation packet with its related tests and
evidence.

| Inventory group | Paths | Count |
| --- | --- | ---: |
| Public APIs, contracts, product galleries, mission/signature code, and providers | `src/exhaust_plume/{__init__.py,api,contracts,products,providers}` | 24 |
| Nozzle source contracts and MOC solver/physical-closure research | `src/exhaust_plume/models/{nozzle,moc}`, including `planar_cauchy_net.py` | 35 |
| Validation runtime, including FPA observation, measurement operators, attachment-lattice and patch audits, Eggers intake, reflected C+/C− path, retained-boundary-domain, and source-strip caustic support audits | `src/exhaust_plume/validation` | 34 |
| Validation and lane-release scripts | `scripts` | 15 |
| Regression tests across API, contracts, models, products, providers, and validation | `tests/src`, including `test_planar_cauchy_net.py`, the spatial-capability adapter/gallery tests, and reflected-characteristic/domain audits | 76 |
| Validation manifests, rights and provider records, corpus supplements, data, and source excerpts | `docs/validation` | 64 |
| Cross-cutting product plans, model bridge, fidelity matrix, and handoff records | `docs` outside `docs/validation` | 12 |
| **Total** |  | **260** |

### Standard Visualization API packet — 2026-12-12

Reviewed the current worktree paths for the compatibility and canonical
Visualization APIs, typed spatial-capability views, and their paired public
contract regressions. The focused selection passes (`77 passed`); Ruff passes
for the 13 packet paths; Pyright reports zero diagnostics for the Visualization
API modules. The test-lane manifest also partitions all 173 test modules
across 13 lanes.

The packet covers request/result digest binding, renderer-neutral sectioned
tube views and display-mesh slices, source frames/units/lineage, spectral and
ray projections, and typed axisymmetric-zone, support-bound, and projected-
area views. The 13 paths are marked in the CSV as
`focused-contract-tests-and-static-checks-passed; held-out-validation-open`.
These checks establish software-contract behavior only: provider-bound
held-out geometry/features and external physical validation remain open.

## NASA-TM-84521 plotted-pressure candidate — 2026-12-10

The validation supplement digitizes one plotted mean static-pressure
trace from Appendix A, printed page 28, for the Mach-2 contoured nozzle,
`beta=2.00`, `y/d=0`. The [NASA NTRS record](https://ntrs.nasa.gov/citations/19820025274)
marks the report Public Use Permitted; the [official report PDF](https://ntrs.nasa.gov/api/citations/19820025274/downloads/19820025274.pdf)
contains the plotted curve, but no original indexed survey array was found.
The reproducible packet contains 320 traced samples, extrema, calibration and
uncertainty metadata, and a basic-solver comparison candidate.

With the x/d origin corrected on 2026-12-26, the first pressure-peak proxy
is `x/d=2.8827`. The finest quick-look shock
intercept is `x/d=4.9854`. At the first post-peak minimum, observed pressure is
`0.3269 p/p_a` while the solver gives `0.6700 p/p_a`. The peak is not an exact
shock coordinate, and the solver comparison is diagnostic-only, not a held-out
provider comparison or source-admission result. Next: obtain indexed source
values or digitize additional operating conditions, predeclare the held-out
split and measurement operator, then score without tuning on the held-out
case. The data and reproduction record are in
[`nasa_tm_84521_mach2_beta2_centerline_v1`](validation/supplements/nasa_tm_84521_mach2_beta2_centerline_v1/README.md).

## Candidate review packet: standard API Visualization — 2026-12-10

Reviewed the compatibility `ProductResult` adapters for sectioned-tube
geometry, spectral radiant intensity, spectral ray transfer, and engineering
flux; the canonical request/result-bound views for tube geometry, Signature,
and ray transfer; and the typed `AxisymmetricZoneField`, `SpatialSupport`, and
`ProjectedAreaCapability` views. The corresponding gallery selection covers
standard results, canonical-v1 exports, ray-transfer views, and typed spatial
exports. FPA images remain on their separate downstream contract and are not
folded into the plume `ProductResult` union.

This review found that compatibility ray visualization accepted negative
source radiance even though the source-interface conformance contract requires
nonnegative radiance. The compatibility result validator and renderer-neutral
adapter now reject negative values. The payload field names and shape remain
unchanged, preserving the wire layout while aligning its accepted values with
the product semantics. Regression coverage passes.

Focused evidence on the current code:

```text
PYTHONPATH=.:src pytest -q tests/src/api/test_contracts.py tests/src/api/test_visualization.py tests/src/api/test_standard_visualization.py tests/src/api/test_standard_v1_visualization.py tests/src/api/test_spatial_capability_visualization.py tests/src/products/test_spatial_capability_gallery.py
74 passed
PYTHONPATH=.:src pytest -q tests/src/products/test_visualization_gallery.py tests/src/products/test_workflow_v1_gallery.py tests/src/products/test_ray_transfer_gallery.py
51 passed
ruff check src/exhaust_plume/api/visualization.py tests/src/api/test_standard_visualization.py
All checks passed
pyright src/exhaust_plume/api/visualization.py tests/src/api/test_standard_visualization.py
0 errors, 0 warnings, 0 informations
```

Disposition: this 20-path packet has passed local API binding,
validity/mask handling, view selection, radiometric contract, and gallery
export checks. Held-out geometry/features, provider accuracy, and physical
source admission remain open. The five-lane/model-gallery review follows.

## Candidate review packet: five-lane model Visualization — 2026-12-10

The gallery integration previously rendered the same synthetic bundle five
times with different lane IDs. That test proved gallery-set layout and
manifest behavior, not that five different standardizer paths interoperate.
It is now explicitly named as a contract-fixture test. A new integration
regression feeds the five lane-specific standardized fixture results from
`standardize_all_model_visualizations` into the gallery-set renderer and
checks lane order, distinct bundle digests, `production_claim_allowed=false`,
seven artifacts per lane, and every artifact SHA-256.

The model-view/gallery and MOC Visualization selection passes (`37 passed`);
Ruff passes and Pyright reports zero diagnostics for the reviewed gallery
sources/tests. Test-generated overview, channel, projection, and region-field
renders were visually inspected. The views retain lane/fidelity/validation
labels, physical units, region labels, masks, and claim ceilings. The per-lane
results are fixture evidence (including a synthetic MOC field), not held-out
provider observations or proof of physical closure.

Reproduction:

```text
PYTHONPATH=.:src pytest -q tests/src/products/test_model_gallery.py tests/src/products/test_model_visualization.py tests/src/products/test_moc_axisymmetric_visualization.py tests/src/products/test_moc_rotational_visualization.py
37 passed
ruff check tests/src/products/test_model_gallery.py tests/src/products/test_model_visualization.py
All checks passed
pyright src/exhaust_plume/products/model_visualization.py src/exhaust_plume/products/workflow_model_gallery.py tests/src/products/test_model_gallery.py tests/src/products/test_model_visualization.py
0 errors, 0 warnings, 0 informations
```

Disposition: the five-lane local adapter-to-gallery integration is verified.
Provider-bound held-out geometry/features and real source admission remain
open. Next: admit eligible provider geometry and feature series under the
declared comparison operator and disjoint split.

## Latest R4b physical-support finding — 2026-11-18

The reusable C+ and reciprocal C− RK4 audits now classify candidate geometry
against the retained pressure-boundary domain without axial extrapolation.
For the dry-air underexpanded reference case at 17/33/65 boundary states,
all 207/764/2,934 cross-pair lattice nodes lie outside the retained domain;
all integrated paths and all reported path crossings are outside it as well.
The boundary support ends at `x=0.742861/0.742789/0.742771 m`; pair-node
support starts at `x=0.810335/0.810092/0.810090 m`. C+ crossing candidates
near `x=0.817–0.871 m` lie downstream of the boundary. The reciprocal C−
audit integrates 190/731/2,869 paths, records 1/2/8 reversed source
intervals, and finds 1/1/0 crossings; none is in-domain. The first two C−
events are below the centerline as well. These are algebraic extrapolation
candidates, not plume-region interactions or physical characteristic
evidence.

The next source task is to derive/refine a connected, source-owned free
boundary and companion-family continuation that covers the candidate
interaction region. Repeat both path audits only over that retained support;
require in-domain endpoints and paths, matched crossing identity, tangent
convergence, and connected valid cells before attempting finite shock
coupling. Physical closure, source admission, production shock-cell fitting,
product acceptance, and release remain gated.

The C+/C− path-domain subset passes (`29 passed`); its Ruff/Pyright checks
pass, the lane manifest then partitioned 169 test modules, and
`git diff --check` passed at that checkpoint.

### Source-strip remesh event support — 2026-11-18

A separate reusable audit distinguishes membership inside the outer
pressure-boundary envelope from support in the solved state-carrying MOC
zone. Across M=1.9 and M=2.0 at 9/17/33/65 source states, the geometric
remesh-edge intersection lies inside the outer boundary and converges toward
`(0.6736, 0.0767) m` and `(0.6326, 0.0596) m`, respectively. However,
`zone.state_at(event)` returns no state at every resolution. Only 2 of 6
three-point edge samples are supported by the zone; 2 of 6 are also beyond
the boundary's axial support. The source-strip event is therefore an
unsupported long-edge intersection in a failed remesh, not a resolved
characteristic caustic or shock seed.

The next physical task is to derive connected source-owned state support
through the candidate event and its incoming characteristics. Then rerun
field sampling and characteristic geometry checks before any shock coupling.

The combined source-strip model, C+/C− path/domain, cross-pair, and event
support selection passes (`44 passed`). Ruff and Pyright pass; the lane
manifest partitions 170 test modules across 13 lanes; `git diff --check`
passes. The current worktree contains 122 modified tracked paths and 98
untracked paths (220 total). These checks validate the diagnostic and its
fail-closed behavior, not physical source admission or product acceptance.

Review in this order, keeping source and its tests together:

1. Public API/product contracts and their API, contract, product, and provider
   regressions; confirm the Visualization, Signature, and FPA boundaries and
   each solver lane's claim ceiling.
2. MOC solver changes with the model regressions; classify every source and
   fixture as source-derived, test-only, or diagnostic, and preserve typed
   open-closure outcomes and disabled promotion for unsupported states.
3. Validation runtime and scripts with the validation regressions; reconcile
   measurement operators, comparison mappings, lane partitions, and reported
   gate states.
4. Validation evidence and cross-cutting documentation; verify source/member
   rights, digests, provenance, disjoint splits, and consistency between the
   plan, manifests, and implementation. Keep unresolved evidence as an
   explicit blocker.

Each packet should record its reviewed paths, exact candidate `HEAD`, focused
checks, contract/fidelity mapping, and disposition. Do not treat a successful
local regression packet as physical source admission or held-out product
acceptance.

## Latest regression baseline

### Interrupted candidate run and shared-field fixture triage — 2026-11-18

The most recent `PYTHONPATH=.:src pytest -q` attempt was intentionally
interrupted at about 89% after 515.50 seconds. The observed tally at
interruption was `1,193 passed, 350 failed, 10 errors`; it is partial and is
not a completed full-suite result. The last completed full-suite run remains
the 2026-11-17 diagnostic baseline recorded below.

The largest reproduced setup cascade enters through `_canonical_field()` in
`tests/src/models/moc/test_reflected_domain.py`. A focused consumer test fails
at fixture setup because `result.field is None`: ambient attachment returns
`ambient_attachment_failure`, and the first downstream characteristic node
`(1, 0)` is rejected as `behind_first_ray`. This is distinct from the same
helper's invalid signed-turn geometry case, where the shock tangent points
away from the required centerline direction. Neither case supplies a
source-consistent closed field, and this cluster does not explain every
failure in the partial run.

Disposition plan:

1. Trace the direct `_canonical_field()` and dependent `_patch()` consumers;
   classify each as a physical-source assertion or a downstream contract
   check.
2. Keep physical-source assertions fail-closed until source-derived
   characteristic support closes the field. Do not flip the fixture's signs,
   bypass geometry, or fabricate a `physical_closure_verified` result.
3. Where a downstream contract check needs input independent of physical
   closure, use a clearly synthetic fixture that cannot satisfy production
   admission; otherwise assert and inspect the typed stop.
4. Rerun focused checks for the affected consumers and record independent
   failure clusters before starting another full-suite run.

An AST dependency census of `test_reflected_domain.py` now finds 10 test
functions calling `_canonical_field()` directly, 35 calling `_patch()`
directly, and 246 test functions transitively depending on either helper.
This remains a broad shared-input cascade, so replacing the helper globally
would alter unrelated contract and research-lane cases. Eleven downstream
checks for alternating-source seam and pressure contracts, exact-seed
rejection, typed geometry/input rejection, measurement tamper detection, and
invalid-source rejection have been separated onto the explicitly synthetic
open-strip fixture. Its bounded source measurement passes, while physical
closure remains false, chain promotion remains blocked, and production claims
remain disallowed. Keep separating consumers only when their assertions do
not require source admission.

The focused selection for those eleven tests reports `11 passed, 275 deselected`.
Ruff and `git diff --check` pass for the changed test module. The tests retain
their original geometry and promotion assertions; the joint-target fixture
requests a `1e-6 m` position tolerance to satisfy its asserted geometry
residual. This is contract evidence only and does not resolve
`behind_first_ray`, global closure, or the rest of the shared fixture cascade.

Two fallback probes were rejected. First, the preliminary
`solve_marched_attached_shock_field` call returns `field_failure` despite
retaining a shock fit; its post-shock characteristic layer 0, intersection 0
already fails `behind_first_ray`, but `_canonical_field()` uses that fit to
derive ambient pressure. Second, `solve_uniform_attached_shock_field` returns
a `geometry_failure` field with `physical_closure_verified=False`, so it is
not a valid replacement for the closed-field fixture. Passing the preliminary
custom angle law into the ambient solver is also rejected because that path
requires an ambient-matched zero-strength attachment. None of these probes
provides a safe shortcut around the missing source support.

This triage is test-contract and failure-cluster work. It does not close the
`behind_first_ray` source-support gap, validate a physical field, or change any
product acceptance gate.

The latest correctly configured full-suite run on 2026-11-17
(`PYTHONPATH=.:src pytest -q`) ended with `1,160 passed, 404 failed, 10
errors, 18 warnings` in 660.62s. The prior recorded full run had 33 fewer
passes and the same failure/error counts. The largest repeated setup cluster
enters through the invalid physical `_canonical_field` fixture in
`test_reflected_domain.py`: its Mach 2 upstream angle is `-0.2 rad` while the
prescribed downstream turn is positive, so the signed shock tangent points
away from the centerline and the first shock fit returns `GEOMETRY_FAILURE`.
A positive-angle probe instead reaches `behind_first_ray`. Neither result is
a source-consistent connected field. Failures in dependent zone, Euler-audit,
entropy-characteristic, and MOC-measurement cases must be separated from
independent defects. This is the current diagnostic baseline, not a passing
integration or product-acceptance result. Next, cluster and reproduce the
failures, then repair the earliest shared cause without weakening physical
gates or converting a manufactured field into physical evidence.

Focused reproduction on the current worktree distinguishes two cases. The
reflected-domain canonical fixture fails before shock fitting at sample zero
because its positive turn requests an upward shock tangent while the fixture
requires descent to the centerline. The uniform negative-turn reference passes
the local shock fit but fails its first downstream characteristic intersection
as `behind_first_ray`. Record the former as invalid fixture geometry and the
latter as unresolved field support; do not combine them into one orientation
workaround.

The latest full focused `test_free_boundary.py` selection reproduces `31
failed, 11 passed` in 1.85s. One synthetic bounded-domain fixture is now
explicitly rejected by the physical chain-promotion boundary. The remaining
failures contain both source attempts and downstream handoff/planner checks
that consume the shared uniform-field helper.
A 140-case weak-branch sweep over Mach `1.4–4.0`, upstream angles
`0.1–0.7 rad`, and four linear-to-centerline turn profiles produced zero
closed fields; 80 stopped at `behind_first_ray`. At Mach 2 and a `0.15 rad`
turn, `beta - turn - mu_2 = -0.122158818 rad`. Two focused shock-only tests
pass and require a companion characteristic boundary. This evidence points
the physical-source packet toward nonuniform source-derived second-family
support, while R1 continues triaging the other repository failures.

The canonical v1 Visualization adapter, static gallery, and public-contract
review packet passes (`37 passed`). It covers request/result binding, frame and
axis preservation, channel masks and uncertainty, view bounds, mesh-plane cut
edge cases, and gallery artifact lineage. Ruff, Pyright, and the whitespace
check pass for the reviewed packet. The plane cuts are display-mesh
interpolations; they do not establish a physical flow-field slice or close the
remaining API-to-view matrix.

The reflected-domain setup regression also reproduces independently at
`tests/src/models/moc/test_reflected_domain.py::test_global_physical_field_binds_an_audited_profile_to_the_coupled_lane`.
Its `_canonical_field` uses upstream `theta=-0.2 rad` with a positive
downstream turn; the signed shock tangent points away from the required
centerline descent, so the solver returns `GEOMETRY_FAILURE` before a shock
fit exists. In a controlled inward-turn probe with negative turns explicitly
enabled, the local solver retains a shock fit but fails the first downstream
characteristic intersection as `behind_first_ray`; the ambient/centerline
attempt fails at node `(1,0)`. Treat these as separate fixture-geometry and
source-support problems. Do not invert signs, weaken the geometry gate, or
change the expected result to a blocked pass as a substitute for source-derived
support.

The focused live reproduction
`PYTHONPATH=.:src pytest -q tests/src/models/moc/test_reflected_domain.py::test_global_physical_field_binds_an_audited_profile_to_the_coupled_lane tests/src/models/moc/test_reflected_domain.py::test_global_mixed_regime_candidate_shock_fit_probe_collects_anchored_shape_residuals tests/src/validation/test_moc_reflected_wave_origin_companion_support.py`
reports `5 failed, 7 passed` in 19.41s. All five failures reach the same
`_canonical_field` assertion at `test_reflected_domain.py:744` before a shock
fit exists: the one field-binding test and four candidate-shape resolutions
share the invalid signed-turn fixture. All seven state-carrying opposite-family
support checks pass. This confirms the failure cluster and its boundary; it
does not validate the global source.

### Source-derived free-jet characteristic-domain review — 2026-11-17

A source sweep used the existing nozzle-exit, underexpanded-fan,
pressure-matched free-boundary, open-zone, and state-carrying boundary-trace
operators at 64 characteristic intervals. Six converged cases covered exit
Mach 1.9, 2.0, 2.5, and 3.0, with exit-to-ambient pressure ratios from 1.15
to 5.78. Every case assembled an open zone and reported zero adjacent
state-carrying reflected-boundary characteristic crossings inside it. In
additional high-pressure cases, the simple lip-fan solver stops when a
characteristic no longer travels toward the centerline (for example, source
indices 23 and 25); those cases are outside this fan's solved domain and were
not treated as plume solutions.

The [NASA free-jet characteristic study](https://ntrs.nasa.gov/api/citations/19640013118/downloads/19640013118.pdf)
describes the internal shock as coalescence of weak compression waves
reflected from the free boundary, with shock strength growing downstream; its
calculation handles same-family characteristic intersections. It also notes
that the apparent origin approaches the nozzle exit as source-point spacing
shrinks. This agrees with the measured near-origin support approaching zero
strength under refinement. Use this as a physical mechanism and source for a
new model; do not transplant its axisymmetric equations into the separate
planar lane without an explicit geometry derivation.

The next WP-5 packet first specifies source-owned characteristic families and
their geometry mapping, then continues the supported family beyond the current
open-zone extent with same-family intersection/coalescence states and
refinement evidence. Fit a finite responsive shock only after that growing
compression field is resolved; then reclose downstream entropy, conservation,
ambient, and centerline constraints. The current finite-front candidate API
and piecewise-linear envelope audits do not meet this condition.

### Overexpanded strong-curved-shock regime screen — 2026-11-18

Reviewed NASA [CR-142675 / NASA-CR-142675](https://ntrs.nasa.gov/citations/19750013495)
and its [full report](https://ntrs.nasa.gov/api/citations/19750013495/downloads/19750013495.pdf).
The report's two-dimensional case concerns an overexpanded nozzle jet: ambient
pressure is above exit pressure, a curved shock grows from the nozzle corner,
and a normal-shock condition occurs at the centerline. The post-shock field is
rotational and predominantly subsonic, with constant-pressure free-boundary
and asymptotic constraints; the report explicitly warns that an inverse
guessed-shock downstream march is not a viable solution method for this
problem. Its abstract describes an approximate analysis, and the report also
contains a separate axisymmetric treatment.

Disposition: this is a method-form and regime-boundary reference, not a
numerical validation corpus or evidence for the active underexpanded
reflected-compression/coalescence path. Keep the existing underexpanded lip
fan guard intact. Any overexpanded strong-curved-shock implementation needs a
separate solver/configuration and global mixed-regime closure contract, with
its own measurements and refinement/validation evidence. Do not use this
report to promote the current underexpanded source or to claim a production
shock-cell chain.

### NASA free-jet topology and geometry boundary — 2026-11-18

The [NASA TN D-2327 free-jet characteristic study](https://ntrs.nasa.gov/api/citations/19640013118/downloads/19640013118.pdf)
describes lip-origin expansion lines, a leading or diametrically opposite-lip
family, reflected weak-compression lines, and same-family intersections that
can coalesce into the internal shock. Its derivation assumes three-dimensional
irrotational, isentropic flow with constant ambient pressure and specific-heat
ratio. It informs the characteristic-family topology but does not validate or
provide equations for the separate planar rotational lane. R4b is therefore
sequenced to specify source-owned family data and derive the intended geometry
mapping before implementation, then add reflected compression support with
finite overlap, same-family interaction, and refinement evidence. The
existing axisymmetric and planar solvers remain separate pending that
derivation.

The planar source-input step has begun independently of physical admission.
`PlanarNozzleExitProfile` records signed full-height transverse stations,
source reference/digest, local thermodynamic state, and integrated mass flow
per unit span. `build_planar_nozzle_startline` binds the canonical profile
digest and maps accepted states to `MocRotationalCharacteristicState` with
entropy referenced to the centerline. It rejects subsonic stations,
gas/composition changes, and nonuniform total temperature. Its source type is
separate from the circular radial axisymmetric profile and cannot inherit its
evidence. The combined planar/axisymmetric profile, startline, and public API
contract checks pass (`41 passed`); Ruff, Pyright, and `git diff --check`
pass. Tests use synthetic fixtures, so the adapter does not admit a physical
source. The next packet must connect an admitted full-height profile to
source-owned leading/opposite-lip characteristics and finite reflected-family
support.

The report builder's closure/frontier metadata mismatch has been corrected:
it now creates a planner per requested refinement angle, retains each typed
attempt, and reports the actual frontier count. The focused orientation-stop
regression passes with zero accepted closures and production promotion false.
The long report regression now passes against the latest probe schema
(`1 passed` in 219.90s). It verifies the unsupported generated shock,
zero-closure frontier attempts, typed reflected-domain blockage, and false
promotion. The declared zero-strength endpoint regression also passes while
retaining its downstream geometry failure. Preserve orientation, support,
conservation, entropy, fidelity, and promotion checks in subsequent packets.

The full-suite failures still need disposition by shared fixture and root
cause. Several share source-invalid MOC fixtures or cascade from missing
upstream shock states and pressure samples. The post-shock module now passes
(`40 passed`), and four selected entropy-frontier tests pass. They verify
typed first-layer, path-coverage, and reflected-attachment blockers with
promotion disabled. These tests establish fail-closed behavior only; physical
closure and the full-suite baseline remain open. Review and packetize the 198
file entries using the sequence below.

### Focused source-strip and caustic-remesh reproduction — 2026-11-17

The selection
`PYTHONPATH=.:src pytest -q tests/src/models/moc/test_source_strip.py tests/src/models/moc/test_caustic_bridge.py tests/src/models/moc/test_caustic_remesh.py tests/src/models/moc/test_caustic_upstream_remesh.py`
reports `29 passed, 5 failed` in 7.51s on the current candidate. The five
failures are three caustic-remesh and two upstream-remesh expectations that
reuse a nine-sample uniform reference whose shock fit exists but whose
post-shock field stops at its first characteristic with `behind_first_ray`.
The strict coupled-chain adapter correctly rejects that nonconverged field;
the planner likewise cannot use it as a coupled seed. The same first-layer
failure persists when the uniform reference is sampled at 9, 13, 17, 25, or
33 points, so increasing shock-sample count alone does not supply the missing
source support. Keep the coupling gate intact; exercise the success path only
with a connected, upstream-coupled field, and preserve a typed blocked result
for the current fixture.

A diagnostic sweep at 16 fan divisions requested 1, 2, 4, and 8 added
centerline-reflection samples for Mach 1.9, 2.0, and 2.5 at 2 MPa total
pressure. At Mach 1.9 and 2.0, the extended boundary law supplies additional
states, but the assembled same-family strip fails at its first new row and
retains a caustic/new-family seam at the same point for each requested length
((0.688601, 0.076070) m and (0.643531, 0.058489) m, respectively). At Mach
2.5, the first new row fails `behind_first_ray` without a detected remesh
event. These results do not establish a shock or closure. The next physical
step must connect source-owned characteristic support across the new-family
seam; requesting more samples from the same strip does not do that.

### Companion-boundary origin and alignment probe — 2026-11-17

The live global two-sided interface request still carries explicit
`companion_seed_flow_angle_rad` and `companion_separation_m` values, and its
adapter passes them into `solve_euler_ambient_companion_boundary_reference`.
That generated companion remains research-only and cannot establish source
closure. A direct reuse probe against the local exact-Euler fixture
`_shaped_exact_shock` also shows why its ambient march cannot be paired by
sample index with the current aligned shock/companion strip assembler: the
shock terminates at `(2.125, 0.0) m`, while the ambient boundary terminates at
`(5.3184, 2.1400) m`; the maximum paired x mismatch is `3.1934 m`. Total
pressure is carried exactly at each source index, but the geometry is not
aligned, and the fixture's entropy-lineage flag remains false. This is one
local diagnostic fixture, not source admission. The next implementation must
obtain companion support from a connected source with geometry-aware
characteristic intersections; pairing by index, interpolating a boundary
without a declared operator, or selecting a separation/angle cannot close the
physical source.

## Change-to-contract map

| Packet | Changed implementation and evidence paths | Product contract / fidelity lane | Evidence and remaining handoff |
| --- | --- | --- | --- |
| Standard Visualization API and galleries | `src/exhaust_plume/api/{__init__.py,contracts.py,v1.py,visualization.py,visualization_v1.py}`; `src/exhaust_plume/contracts/visual_v1.py`; `src/exhaust_plume/products/{__init__.py,model_visualization.py,workflow_gallery.py,workflow_model_gallery.py,workflow_v1_gallery.py}`; `src/exhaust_plume/providers/shock_cell_visual.py`; `tests/src/api/{test_contracts.py,test_standard_visualization.py,test_standard_v1_visualization.py,test_visualization.py}`; `tests/src/contracts/test_public_v1_contracts.py`; `tests/src/products/{test_model_gallery.py,test_model_visualization.py,test_visualization_gallery.py,test_workflow_v1_gallery.py}`; `tests/src/providers/test_solver_fidelity_boundaries.py` | Renderer-neutral Visualization requests/results, canonical view lineage, five computational model lanes; quick-look and planner outputs retain their declared ceilings. Both compatibility and canonical sectioned-tube adapters support arbitrary display-mesh plane slices with aligned channel interpolation. | The canonical gallery renders a default midpoint cut and caller-specified planes with source-bound artifacts. A public field-preservation map covers four compatibility and three canonical v1 result families. Compatibility Signature direction views retain provider uncertainty metadata. Five-lane model galleries render seven artifacts per lane with numbered regions, label indexes, mask legends, and digest-bound selected field exports; all lane claims remain false. Canonical request-bound Signature projections reject boolean aliases in numeric axes, and the compatibility Signature gallery's declared numeric uncertainty parser rejects booleans and numeric strings. The canonical API module passes (`25 passed`); the compatibility gallery module passes (`38 passed`); Ruff, Pyright, and `git diff --check` pass. These checks establish renderer and software-contract behavior only; held-out geometry/feature acceptance remains open. |
| Signature and mission evolution | `src/exhaust_plume/products/{mission_timeline.py,signature_timeline.py,workflow_signature.py}`; `src/exhaust_plume/providers/signature_table.py`; `tests/src/products/{test_mission_timeline.py,test_signature_mvp.py,test_signature_timeline.py}`; `tests/src/providers/test_signature_table.py`; `docs/model_signature_bridge_v1.md` | State-bound spectral radiant intensity and mission-time evaluation. Intensity remains distinct from ray-resolved radiance. Basic shock-cell output is not eligible as a Signature source. | The refreshed table, Signature, and mission-time selection passes (`67 passed`). Table axes, values, time slices, and snapshot time now reject boolean and numeric-string coercion. The table returns unresolved spectral radiant intensity with explicit wavelength, direction-cosine, and optional time interpolation; mission state carries position and attitude separately. Provider-bound physical evidence and held-out acceptance remain open. |
| Mission-time ray-transfer gallery | `src/exhaust_plume/products/{__init__.py,workflow_ray_transfer.py}`; `tests/src/products/test_ray_transfer_gallery.py`; `docs/visualization_evaluation_plan_v1.md` | Exact-snapshot ray geometry, spectra, time-by-ray radiance, and source trajectory with explicit frame and request/result/state lineage | The gallery plus mission-timeline regressions pass (`43 passed`); Ruff and Pyright pass. Artifact hashes and invalid-sample CSV masking are covered, and representative XY/XZ/YZ views were visually inspected. The gallery is diagnostic; held-out physical ray-transfer acceptance remains open. |
| Focal-plane array | `src/exhaust_plume/validation/{fpa_operators.py,fpa_visualization.py,fpa_observation.py,measurement_operators.py}`; mission-time FPA integration in `src/exhaust_plume/products/mission_timeline.py`; `tests/src/products/{test_fpa_gallery.py,test_mission_timeline.py}`; `tests/src/validation/{test_fpa_operators.py,test_fpa_observation.py,test_fpa_visualization.py,test_measurement_operators.py}` | Explicit ray-to-camera-to-exposure-to-detector-to-pixel/ADC composition with observation-space comparison | The refreshed operator, observation, visualization, gallery, and mission-time selection passes (`82 passed`). Ideal-pinhole and Brown-Conrady pixel-center mappings preserve request and calibration digests through images and views. The Brown-Conrady inverse remains inside its declared ideal-coordinate calibration disk even when a valid distorted edge pixel lies outside that disk. Ray-result identity, exact expected-image identity, and the applied atmospheric-path operator chain are bound through comparison. Real camera calibration, vignetting/etendue, eligible source-lane evidence, and calibrated held-out FPA observations remain open. |
| Global physical flow and shock frontier | `src/exhaust_plume/models/moc/` changes, including `global_physical_closure.py`, `global_mixed_regime_upstream_characteristic_equation.py`, `euler_shock_boundary.py`, `post_shock.py`, `reflected_domain.py`, and the axisymmetric rotational characteristic/startline module; `src/exhaust_plume/validation/moc_global_mixed_regime_*`, `moc_reflected_wave_origin_companion_support.py`, and `moc_reflected_centerline_characteristic_crossing.py`; `tests/src/models/moc/test_reflected_domain.py`, the separate `test_axisymmetric_rotational_characteristics.py`, and `tests/src/validation/{test_moc_reflected_wave_origin_companion_support.py,test_moc_reflected_boundary_characteristic_crossing.py,test_moc_reflected_centerline_characteristic_crossing.py}`; related MOC validation tests | Planar and axisymmetric MOC remain separate research lanes. The nozzle-profile adapter rejects subsonic stations, changing gas/composition, and changing total enthalpy. A local characteristic point or mapped startline cannot promote a source without connected boundaries, conservation, entropy transport, coverage, and independent physical closure. | The invalid `_canonical_field` fixture remains open. At `M_e=1.9`, the adjacent-C-/shared-C+ support segment approaches the candidate origin to 0.343 mm at 256 divisions. At `M_e=2.0`, nearest support distances at 64/128/256/512 divisions are 14.865/14.265/13.965/13.815 mm; the origin x-coordinate is never bracketed while the one-sided angle, Mach, and pressure jumps shrink under refinement. This rejects a finite shock fit from the present source pairing. Global-coupling and downstream-boundary-closure flags remain false. The focused companion-support module passes (`7 passed`). The straight-ray boundary-envelope proxy is not a state-carrying caustic: an invariant-bound `C-` audit finds no adjacent boundary-origin trace crossings inside the six 64-division open zones. The new invariant-bound centerline-origin `C+` audit likewise finds no adjacent-trace intersections across the same six source-derived cases; the paired crossing-audit selection passes (`5 passed`), including synthetic-crossing detection and invalid state/geometry rejection. Both audits stop at the solved-zone boundary, so downstream crossings remain unresolved. |
| Validation intake, providers, and rights | `scripts/{verify_validation_corpus.py,validate_external_corpus_alignment.py,validate_provider_comparisons.py,validate_product_lanes.py,validate_lane_releases.py,validate_nasa_eggers_subset.py}`; `src/exhaust_plume/validation/{measurement_operators.py,nasa_eggers.py}`; `tests/src/validation/test_nasa_eggers_subset.py`; `docs/validation/*`; `docs/validation/supplements/*` | Corpus identity, source/member rights, measurement-operator mapping, disjoint data splits, provider-bound comparison | The Eggers reader verifies the staged source and parses the 30 axial/profile stations without sorting or interpolation. Its generated report explicitly blocks comparison through the current rotational MOC and top-hat integral lanes; the candidate manifest points to that eligibility report, and the focused selection passes (`5 passed`) with Ruff/Pyright clean. THX5 and Eggers still have no matched model/operator comparison. Version 8 and the alignment archive verify by digest. Provider preflight remains pending ten bindings; source rights and measured FPA payloads are incomplete. |
| Fidelity and release controls | `docs/solver_fidelity_matrix_v1.json`; `tests/src/providers/test_solver_fidelity_boundaries.py`; `docs/validation/{product_lane_validation_v1.json,provider_comparison_preflight_v1.json,lane_release_manifest_v1.json}` | Solver lanes remain independently selectable and cannot inherit another lane's evidence or eligibility | Fidelity boundaries are covered locally. The umbrella manifest is false because the candidate is dirty, external comparisons are pending, physical first-cell acceptance is open, and required provider/evidence gates are unmet. |

Canonical/compatibility Visualization review slice (2026-11-17): the ray
adapter rejects returned plume-intersection intervals outside the exact query
range, and its static gallery distinguishes requested query segments from
returned intersection overlays. Both plane slicers return only the boundary
when a cut coincides with coplanar end-cap triangles. The combined selected
API, public-contract, and gallery regressions pass (`80 passed`); Ruff passes
and Pyright reports `0 errors, 0 warnings, 0 informations`. The broader
API-to-view and held-out geometry review remains open.

The canonical and compatibility plane-slice functions and output records now
reject boolean coordinates rather than silently converting them to `0.0` or
`1.0`. Their focused API regressions pass (`35 passed` across both modules),
and the broader standard Visualization/API/gallery selection passes (`127
passed`). These checks establish request-boundary integrity, not
physical-geometry acceptance.

Canonical Signature and ray projection record review (2026-11-17): exact-axis
equality allowed booleans to compare equal to numeric `0.0`/`1.0` values in
directly constructed derived views. The canonical Signature grid, direction
spectrum, angular slice, ray visualization, and ray wavelength slice now
reject boolean numeric axes, indices, and intersection coordinates. The
focused canonical Visualization API module passes (`25 passed`); Ruff and
Pyright pass, and `git diff --check` is clean. This closes a software-contract
input-validation gap; it does not add physical evidence or close the broader
Visualization matrix.

Compatibility Signature gallery review (2026-11-17): the parser for the
declared aligned numeric uncertainty schema used `float(value)`, which treated
booleans and numeric strings as standard uncertainties. It now accepts only
numeric `int`/`float` values (excluding booleans) before checking finiteness,
nonnegativity, and sample-mask alignment. The compatibility gallery module
passes (`38 passed`); Ruff and Pyright pass, and `git diff --check` is clean.
Opaque provider uncertainty remains preserved as metadata and is not plotted
as numeric uncertainty without the declared schema.

The compatibility Signature line selector rejects boolean and fractional
direction indices; the Signature and ray-view artifacts enforce unit
directions, ordered wavelength axes, finite geometry, boolean masks, and
bounded transmittance. The Flux contract and glyph reject negative-semidefinite
second moments and invalid pose/scalar fields. Ruff and Pyright are clean, and
`git diff --check` passes. The consolidated canonical/compatibility API,
contract, and gallery selection passes (`105 passed`). Continue across
remaining visualization exports and field coverage. Ray-transfer views now
retain the standard result's continuation token. Flux glyphs preserve the
payload frame, provenance, applicability, and uncertainty alongside envelope
context. Sectioned-tube line, mesh, and slice views also preserve the source
support definition.

The five-lane model visualization selection also passes (`34 passed` across
model, gallery-set, and fidelity-boundary tests). `section_count` now rejects
fractional and boolean inputs directly rather than silently accepting or
failing later. Pyright remains clean on the refreshed candidate.

The mission/Signature timeline selection passes (`45 passed`). A timeline
sample now rejects a result whose request digest does not match its exact
spectral request, and the angular projection helper enforces the canonical
unit-direction precondition. Ruff, Pyright, and `git diff --check` pass for
this packet. These checks protect temporal and angular query integrity; they
do not establish provider-backed radiometric accuracy or held-out Signature
acceptance.

## Integration disposition

- There is no outstanding PR or `upstream/main` merge to perform. Continue on
  the existing feature branch; do not reinterpret its dirty changes as merged
  or release-frozen work.
- Keep the Visualization, Signature, FPA, MOC research, and validation-data
  packets separate during review so a local product test cannot imply physical
  source admission or another product's acceptance.
- The MOC test setup failure is not repaired by changing the sign alone. The
  previous inward-turn probe reaches a separate first-layer
  `behind_first_ray` failure. Replace the fixture only when it is derived from
  a connected physical source profile, or label a manufactured field
  explicitly as test-only and keep every promotion flag false.
- WP-0 remains in progress: this map establishes the contract/evidence
  groupings and review sequence, but line-level review and reviewable change
  packetization across the current 215 changed paths are still required before
  candidate freeze.

## WP-0/R1 review progress — 2026-11-17

Reviewed the Brown-Conrady FPA camera-mapping slice at working-tree base
`af5e90be` with its operator regression. The inverse Newton solver initially
evaluated measured distorted coordinates outside the declared ideal-space
calibration disk. It now starts at the nearest point on that disk, keeps
damped iterates inside it, and rejects forward-map inputs outside the domain.
A regression covers a valid ideal radius `0.9` that maps to distorted radius
`1.2645` and verifies the emitted camera ray.

The focused FPA operator, observation, visualization, gallery, and
mission-time selection passes (`82 passed`); Ruff and Pyright pass. This
disposition covers the Brown-Conrady inverse edge case only. It is numerical
operator evidence, not real-camera calibration or held-out FPA acceptance.
The candidate remains dirty, so these results describe the current working
tree and do not bind to `HEAD` as a release candidate.

Also reviewed the Signature table definition/provider with its Signature and
mission-time regressions at the same `HEAD`. Numeric table axes, values,
uncertainties, time slices, source conditions, and snapshot times now reject
booleans and numeric strings; time interpolation and exact mission queries
remain covered. The table still returns unresolved spectral radiant intensity,
and position is retained as mission state without applying range loss. The
Signature table, workflow, timeline, and mission-time selection passes
(`67 passed`); Ruff and Pyright pass. This closes a data-contract defect only,
not provider-bound physical Signature acceptance. That review checkpoint
recorded 166 dirty path entries (108 tracked, 58 untracked); the refreshed
current inventory is 186 entries (114 tracked, 72 untracked).

## Reflected attachment wedge search — 2026-11-17

The exact Euler attachment probe previously searched only a two-index
neighborhood and therefore missed a later forward intersection in the
constant-total-pressure fixture. Its default now searches the aligned source
pair domain in increasing index distance; callers retain an explicit bound for
diagnostic probes. The first compatible crossing is `(C+, C-) = (2, 1)` with
positive forward margin and matching source total pressure. This remains a
local characteristic patch: the exact field assembler does not yet have the
multi-cell remesher needed to connect it to the complete boundary.

The probe now also compares total pressure across each candidate source pair
before accepting the first forward crossing. The shaped-shock regression's
first geometric crossing `(1, 0)` has a relative total-pressure mismatch of
`8.206e-3`, so the result is `ENTROPY_LINEAGE_FAILURE`. The search stops there
instead of skipping a physically incompatible first wedge. Focused tests pass
(`3 passed`), the ambient physical-field validation module passes (`23
passed`), Ruff and Pyright pass, and `git diff --check` passes. The broader
Euler validation module remains at `15 passed, 4 failed`; its failures are the
known invalid signed-turn setup, a local-shock expectation mismatch, and the
independent `behind_first_ray` planner failure. No physical-source promotion
or product claim changed.

The next WP-5 packet is an attachment-aware multi-cell remesher seeded only
from the pressure-compatible first crossing. It must preserve both boundary
traces, characteristic ordering, state and total-pressure lineage, connected
topology, and independent cell conservation. For shaped sources whose first
crossing fails the pressure gate, implement and audit variable-entropy
transport before remeshing; do not skip the crossing or substitute a tuned
companion angle/separation.

### Axisymmetric Visualization lineage packet — 2026-11-17

Reviewed the axisymmetric renderer-neutral view and its source-result adapter
at `feature/global-state-feedback` / `af5e90be`. The view previously verified
the retained source digest but did not prove that displayed nodes, fronts,
cells, and profile metadata still matched that payload. The contract now
rejects detached display values and metadata. Its focused selection passes
(`4 passed`); Ruff and Pyright pass, and the whitespace check is clean.
Disposition: local Visualization lineage gap closed for this research lane;
physical closure and held-out visual acceptance remain open. This packet does
not disposition the remaining candidate paths.

## Next handoff

The typed exact-Euler attachment continuation now passes through the terminal
C+ trace, centerline-reflection patch, and alternating-family source band.
Focused integration regressions cover 6-, 9-, 13-, and 17-sample uniform fixtures,
preserve terminal source indices and gaps, verify exact total-pressure
lineage, and retain the shaped first-crossing entropy rejection. These checks
pass as part of the 65-test Euler/ambient-physical-field selection; Ruff and
Pyright are clean. The result remains an open research remesh with physical
closure and promotion false. The next physical packet is R4b: derive a
nonuniform, source-owned reflected family with finite overlapping support and
couple the shock before attempting global closure.

WP-0/R1 remains a parallel candidate-control packet: review and disposition
the remaining dirty paths, and classify full-suite failures by shared cause.
Keep invalid `_canonical_field` geometry separate from the real
`behind_first_ray` source-support failure. The zero-turn reflected-sign fixture
corrections are complete: four focused terminal/constant-turn checks pass, and
the full `test_free_boundary.py` module reports `24 failed, 18 passed`. The
last full-suite result remains a diagnostic baseline (`1,160 passed, 404
failed, 10 errors`); do not treat it as product acceptance. The latest
connected PR search found no open PRs and `main` is an ancestor, so current
work is review and stabilization rather than merging an outstanding PR.

Continue independent product/evidence work in parallel: complete the
Visualization API-to-view/export matrix; finish provider-bound Signature
evidence; map FPA-eligible source lanes and acquire calibrated observations;
resolve corpus rights, measurement operators, provider bindings, and disjoint
splits. The Version 8 and alignment archives are integrity-checked, but all
10 provider comparisons remain blocked.

The axisymmetric research lane now has a source-bound nozzle startline,
dimensional thermodynamic state, and bounded open-field marcher. Axis
reflection, ambient matching, global Euler/conservation closure, physical
source admission, and finite shock support remain open. Continue WP-5 by
deriving finite overlapping source-owned characteristic support and closing
the connected field across cases and refinements. Do not fit physical cells
from the ray-envelope proxy or zero-strength bridge. WP-6 waits for admitted
source and observations; release waits for independent held-out acceptance
for Visualization, Signature, and FPA, plus a clean exact-`HEAD` manifest
with `release_ready=true`.

## Source-strip planner seed-validation classification — 2026-11-17

Two planner tests used `_uniform_reference`, which currently yields a
nonconverged seed at `behind_first_ray`. The planner rejects that seed before
invoking the continuation callback, so the prior expectations of a caustic
or upstream-boundary chain stop were invalid. The tests now assert the
fail-closed seed result (`INVALID_INPUT`, zero cells, zero callback steps) and
confirm that the detected caustic remains in the continuation diagnostics.
The converged-strip case likewise cannot mask the invalid seed.

The focused two planner regressions plus source-strip remesh module pass
(`7 passed`); Ruff and Pyright are clean. This is test-fixture disposition,
not a physical solver repair. The `behind_first_ray` source-support defect
remains open, and a planner-level caustic handoff from a valid, closed,
upstream-coupled seed still needs a suitable converged fixture.

The complete `test_free_boundary.py` module was rerun after this disposition
and reports `27 failed, 15 passed`. Two more tests now preserve the existing
fidelity gate by rejecting `_broad_bounded_field_reference`, a synthetic open
field, before coupled-planner callbacks. These four corrected expectations
account for the change from the earlier 31-failed/11-passed snapshot; 27
failures remain, including the uniform-source `behind_first_ray` and other
boundary/zero-turn clusters. The remaining failures are not waived by this
test cleanup.

## Euler validation reflected-turn and seed disposition — 2026-11-17

Corrected the uniform reference in `tests/src/validation/test_moc_euler.py` to
use positive upstream flow angle with an explicitly enabled negative reflected
turn. Its attached shock fits, but the post-shock characteristic layer still
fails at `behind_first_ray`; ambient attachment therefore returns
`AMBIENT_ATTACHMENT_FAILURE` without a physical field. Replaced the fixture's
unsupported physical-Euler audit success expectations with a regression for
that typed failure. The planner regression now verifies that a nonconverged
uniform field is rejected as `INVALID_INPUT`, with zero cells and no
continuation steps. The Euler validation module passes (`35 passed`); Ruff,
Pyright, and `git diff --check` pass for the two touched test modules.

Applied the reflected-turn sign correction to the duplicate base fixture in
`tests/src/models/moc/test_reflected_domain.py`. The representative nine-sample
global-closure test now gets past shock fitting but fails because ambient
closure returns no field at the same `behind_first_ray` characteristic
support gap. This confirms the remaining stop is physical field support, not
the old turn-sign setup. This packet is regression triage only: the
uniform-source field is still not closed, no positive source-pair audit is
claimed for it, and physical-source admission, shock-cell fitting, and release
remain blocked.

Temporary continuation diagnostics in the completion ledger led to a typed
model adapter. It does not fill unsupported source pairs, resets, or infer
entropy: the terminal trace copies exact supported patch states and pressures;
the outgoing reflected pressure row is passed directly into the alternating
source-band solver. The shaped first-forward-crossing mismatch still returns
the typed entropy-lineage failure before either continuation stage.

The selected ambient Euler modules pass (`65 passed` together). Ruff reports
no issues, Pyright reports zero diagnostics, and `git diff --check` is clean
for the packet. The full suite was not rerun; its last recorded result remains
diagnostic (`1,160 passed, 404 failed, 10 errors`). The `behind_first_ray`
physical support gap, global closure, source admission, production shock-cell
fitting, held-out product acceptance, and release remain open.

## Exact-Euler attachment reflection adapter — 2026-11-18

Added `MocEulerAmbientAttachmentReflectionResult` and
`continue_euler_ambient_attachment_reflection` in
`src/exhaust_plume/models/moc/euler_ambient_attachment_reflection.py`, and
exported the public symbols from `exhaust_plume.models.moc`. The handoff
requires a converged exact-Euler attachment patch, creates its terminal C+
trace from the final shock state and supported terminal-row nodes, verifies
source-index accounting and total-pressure compatibility, validates the
trace, assembles the centerline reflection patch, and passes the reflection's
exact outgoing total-pressure samples into the alternating source band.
Unsupported terminal source indices remain visible in the result and report.

The integration regressions cover 6-, 9-, 13-, and 17-sample uniform fixtures, including
source gaps, exact state/pressure identity, the source-band pressure row, and
permanent open/non-promotable flags. The shaped fixture's first forward
crossing still fails closed for entropy mismatch. The two affected validation
modules pass together (`65 passed`); Ruff and Pyright pass. This closes the
typed local handoff only. The resulting source band is not a globally closed
physical plume and cannot seed production shock-cell claims.

## Source-bound nozzle-lip reflected-zone path — 2026-11-18

The current physical-source packet adds
`src/exhaust_plume/models/moc/nozzle_lip_reflected_boundary.py`, extends
`assemble_reflected_characteristic_zone` in
`src/exhaust_plume/models/moc/zone.py` to accept the exact source-fan and
audited-boundary pair, and adds focused regressions in
`tests/src/models/moc/test_nozzle_lip_expansion.py`. The new route builds a
connected open 17-source zone with 153 nodes and 152 cells. Its adjacent
state-carrying boundary C- crossing audit finds no intersections inside the
solved zone and reproduces both source invariants within `1e-10` rad. Total
pressure is bound from the exact nozzle-lip source result when the caller does
not override it.

The continuation beyond that zone remains unsupported. At 17 fan samples, the
next row fails at source pair `(17, 5)` with `behind_first_ray`; its valid
frontier intervals are `((0, 4), (16, 17))`. One-sided caustic-seed angle
jumps from source counts 9/17/33/65 are approximately
`0.03865/0.01935/0.00968/0.00484 rad`, respectively; the pressure jumps also
shrink at each refinement. These are finite-grid source-spacing measurements,
not a finite shock. The seed remains unsolved, closure remains false, and
shock-cell promotion remains blocked.

The coupled selection `test_nozzle_lip_expansion.py`, `test_zone.py`, and
`test_moc_reflected_boundary_characteristic_crossing.py` passes (`18 passed`).
The zone-coupling contract fixture now uses an explicit two-point path with a
point outside the mesh; it no longer depends on the separate trace-extension
helper, which rejects the ambient-matched fixture at sample zero because its
shock tangent points away from the centerline. Ruff and Pyright pass, and
`git diff --check` is clean. The full suite was not run. Candidate inventory
is now 117 modified tracked plus 84 untracked paths (201 total); line-level
review remains open.

## Bounded source-strip shock-start and caustic-trace disposition — 2026-11-18

Extended `solve_marched_attached_shock_from_source_strip` to forward the
existing opt-in controls for signed negative turns, zero-strength starts,
start traces, and zero-strength endpoints. Defaults remain disabled, and the
low-level marcher remains responsible for validating trace geometry and
total-pressure samples. A trace sampled from a prescribed Cauchy test strip
starts the march; the solver stops at sample 4 when the shock leaves the
bounded strip. This is contract and domain evidence only.

The current nozzle-source event does not yield a usable physical trace. The
separate constant-invariant caustic simple-wave trace is an imposed research
boundary condition. Its local bridge requests a positive turn, producing a
shock tangent away from the centerline; the terminal solver now preserves a
typed `SHOCK_FAILURE` at sample zero. The caustic upstream-remesh tests also
previously expected a chain attempt from a `behind_first_ray` nonconverged
field. Those expectations now assert rejection before continuation. The
simple-wave planner test uses an explicitly labeled test-only contract seed;
all planner production-claim flags remain false.

The focused terminal, upstream-remesh, and nozzle-lip modules pass together
(`20 passed`). Ruff, Pyright, and `git diff --check` pass. This packet opens
the generic shock-start interface for a future source-owned trace but does
not close the physical source. At that packet checkpoint, the 204-path
candidate remained dirty and unreviewed; global closure, source admission,
product acceptance, and release remain open.

## Uniform-reference downstream support discriminator — 2026-11-18

Fresh free-boundary regression evidence: `24 failed, 18 passed` in
`tests/src/models/moc/test_free_boundary.py`. The representative uniform
reference has a converged shock fit but no downstream characteristic field;
layer 0 intersection 0 fails as `behind_first_ray`, leaving no nodes or cells.
Do not reuse that result as a chain seed.

A 175-case Mach/angle sweep produced no converged post-shock field. Of those
cases, 97 reached field assembly and all stopped at the first intersection as
`behind_first_ray`; the others stopped at compression feasibility, shock
orientation, or the typed subsonic terminal. For a representative Mach 2
case, both adjacent C+/C- pairings have zero forward support: the current
ordering fails `behind_first_ray` and the reversed ordering fails
`behind_second_ray`. This is not evidence for changing pair order or relaxing
geometry gates. Continue R4b by deriving source-owned reflected-family states
with finite overlap, then solve the responsive shock and connected field.

## Shock-wrapper and adjacent ambient-strip regression update — 2026-11-18

The free-boundary, chain, and caustic-terminal selection passes (`61 passed`)
after explicit signed-turn/zero-strength option forwarding and fail-closed
fixture corrections. Ruff, Pyright, and `git diff --check` pass. The adjacent
ambient-shock-strip selection remains `13 failed, 4 passed`; every dependent
failure begins at shock/ambient characteristic node `(1, 0)` with
`behind_first_ray`. The axis shoot, ambient strip, terminal-compression,
reflection-patch, and patch-chain expectations are therefore still blocked
by source support, not cleared by this wrapper packet.

Negative-turn and zero-strength controls now pass through source-strip,
reflected-zone, terminal-patch, and ambient-attachment transition wrappers;
defaults remain strict. Synthetic meshes/results are used only for bounded
sampler, adapter, and ambient-controller contracts. No solver output from
those fixtures is admitted as a physical source or chain seed. A universal
`theta - beta` tangent trial did not fix the ambient support gap and broke
two caustic-terminal contract checks; the signed-turn orientation rule was
restored. The 175-case source-support sweep and both zero-forward-support
source orderings remain the current physical evidence. Full-suite baseline has
not been rerun; global source admission and production promotion remain false.

## Ambient-strip failure-cluster disposition and wrapper contract update — 2026-11-18

The current `test_ambient_shock_strip.py` run passes (`17 passed`) after its
downstream closure expectations were aligned with the live source-support
result. The former 13 failures cascaded from the first unsupported interior
characteristic pair `(1, 0)` (`behind_first_ray`): the source fixture produced
a fitted shock trace and an ambient boundary but no connected downstream
field. Axis shooting, strip assembly, terminal compression, reflection-patch,
and chain tests now retain their typed failure and false promotion state.
This is regression disposition, not a numerical closure repair.

`terminal_patch_solver.py` now forwards explicit zero-strength start, trace,
endpoint, and negative-turn options through both chain adapters. The terminal
patch planner exposes and forwards the same controls; every default remains
strict. A clearly synthetic seed checks planner failure recording and does
not count as source or cell evidence.

The combined ambient-strip, free-boundary, chain, and caustic-terminal
selection passes (`79 passed`). Ruff, Pyright, and `git diff --check` pass for
the reviewed packet. The full-suite baseline has not been rerun. Physical
source admission remains false; the existing 175-case sweep and both
zero-forward-support source orderings continue to block promotion.

## Source-pair support sweep — 2026-11-18

Recomputed the full `N × N` compatibility grid from the exact nozzle-lip
centerline and ambient-boundary states for Mach 1.9, 2.0, and 2.2 at 17, 33,
and 65 samples. All nine open boundary marches converged. Each grid supports
exactly `N*(N+1)/2` nodes: 153, 561, and 2,145. The complete four-corner
cell counts are 120, 496, and 2,016. All other source pairs fail the forward
geometry check. Thus widening or reindexing this pair lattice does not produce
the missing characteristic family.

NASA TN D-2327 describes a more complete free-jet topology with corner
expansion rays, sources on the leading characteristic or opposite lip, and
reflected weak-compression rays that coalesce at same-family intersections.
Its equations are three-dimensional irrotational-flow equations; use the
reported topology as a method lead, not as planar-lane evidence. The next
physical packet must specify adequate source-line/profile data and its planar
mapping before implementing reflected-family continuation and shock
interaction. The source remains open and non-promotable.

## Reflected-remesh contract slice — 2026-11-18

The first downstream-contract group is now separated from the failed physical
`_canonical_field()` setup. The remesh shape, reflection seam, single-front
reuse rejection, and measurement tests use an explicitly synthetic
open-strip fixture. It verifies the supplied characteristic trace, ambient
pressure boundary, and mesh topology, while asserting
`physical_closure_verified=false` and chain promotion blocked. The fresh
outer-source adapter test uses a pressure-matched analytic source curve and
checks that its remesh remains a bounded, non-promotable field.

The sequence-planner check uses a solver-built closed characteristic fan from
a prescribed downstream boundary. That local fan has no fitted upstream
shock state/pressure row, so the production research sequence must stop with
`STATE_NOT_CARRIED` before calling the next-remesh provider. The prior test's
attempt to exercise exact multi-remesh handoffs was not valid because its
uniform seed had `geometry_failure`; no upstream evidence should be attached
to make it pass. Exact multi-remesh handoff behavior remains an open test and
capability gate until a valid upstream-coupled seed can enter the planner.

Focused validation:

```text
pytest -q tests/src/models/moc/test_reflected_domain.py -k \
  'reflected_domain_remesh or outer_source_curve_binds or sequence_requires_upstream_coupling'
10 passed, 276 deselected
```

This closes only the selected remesh contract slice. It does not close the
shared reflected-field fixture cluster, resolve the `behind_first_ray`
source-support gap, verify physical closure, or change product acceptance.
At this checkpoint, the AST call/fixture graph reached 257 test functions:
10 direct `_canonical_field()` callers, 46 direct `_patch()` callers, plus the
helper chain through 10 helper definitions and one pytest fixture. The later
eight-test separation and current census are recorded in the active R1 entry
at the top of this report. The earlier 265-test/11-helper tally is not reproduced
by this method and remains a historical count to reconcile. The broader
shared-fixture cluster remains open.

## Closed post-shock total-pressure lineage gate — 2026-11-18

Independent audit found a pressure inconsistency in the accepted closed-field
fixture: the fitted shock carries downstream total pressure of about
`764,819 Pa`, while its boundary nodes carried `1,800,000 Pa`. The closure
validator previously checked the shock pressure-loss ratio and mesh topology
but did not reconcile node pressure with that fitted source row.

`validate_closed_post_shock_field` now requires every node pressure to remain
within the fitted downstream pressure range and checks exact shock and
centerline boundary pressure lineage within a relative `1e-8` tolerance. A
nonuniform-pressure regression verifies both row propagation and rejection
of an in-range but incorrectly bound shock sample. The closed-field fixture
now carries the pressure derived by its fitted shock.

Focused evidence:

```text
pytest -q tests/src/models/moc/test_post_shock.py
42 passed
ruff check src/exhaust_plume/models/moc/post_shock.py tests/src/models/moc/test_post_shock.py
git diff --check
All checks passed
```

This strengthens one local closure gate. It does not establish global
reflected-plume closure, admit the canonical source, or clear the downstream
product acceptance gates.

## Focused test-lane partition refresh — 2026-11-18

At candidate `af5e90be`, the first focused product-lane refresh was blocked
before pytest startup because five test modules were not assigned to a lane.
The manifest now routes axisymmetric and rotational MOC visualization tests
to `visual-product-v1`, `test_ray_transfer_gallery.py` to
`signature-product-v1`, and the NASA Eggers/THX5 intake tests to
`governance-and-validation-v1`. `python3 scripts/test_lanes.py --check`
passes: all 166 modules are partitioned across 13 lanes with no overlap or
unassigned modules.

Focused results on this dirty candidate:

| Lane | Result |
| --- | ---: |
| `visual-product-v1` | 101 passed |
| `signature-product-v1` | 112 passed |
| `mission-time-v1` | 35 passed |
| `focal-plane-array-v1` | 61 passed |
| `governance-and-validation-v1` | 86 passed |

These are local regression results. They do not establish held-out product
acceptance, external provider validity, calibrated FPA evidence, physical
closure, or release readiness.

## Bounded entropy-characteristic shock-coupling option — 2026-11-18

The bounded entropy-characteristic shock wrapper and planner now expose the
low-level `allow_negative_turn` control. It defaults to `false`; callers must
opt in explicitly. The selected policy is retained in the coupling result,
planner attempt report, chain diagnostics, and independent audit report. The
strict-default regression rejects the negative turn as a compression failure.
The opt-in regression reaches the bounded upstream-field stop without
extrapolation. Physical closure remains false, chain promotion remains
blocked, and production claims remain disallowed.

Focused evidence: the three coupling-result/audit tests and the planner probe
pass (`4 passed` across the two selections). Ruff, Pyright, and
`git diff --check` pass for the edited packet. The full
`test_moc_euler_entropy_characteristic_field.py` module reports `32 passed,
4 failed`: the four remaining tests expect a local bridge, closure chain,
frontier reconciliation, or mock closure to succeed, but the current fixture
stops before a fitted shock at bounded source support / a sample-1 tangent
orientation gate. Keep these outcomes as candidate-triage items; do not relax
the source-support or physical-promotion checks to satisfy the old assertions.

The broader completed `planar-moc-primitives-v1` lane reports `585 passed,
328 failed, 10 errors`. This is a lane result, not a full-suite run. The
dominant shared `_canonical_field()` cascade and the four independent
entropy-characteristic closure expectations must be classified separately
before broader integration can be accepted. No product acceptance or
release state changes.

## Terminal source-window sweep — 2026-11-18

The source-strip event investigation was extended across 12 terminal windows
at 65 source states: Mach 1.9 with starts `0, 32, 60`, and Mach 2.0 with
starts `0, 16, 24, 32, 38, 40, 48, 56, 60`. Every selected window ends in
`strip_assembly_failure`, retains zero cells, and provides no state at the
remesh event. For Mach 2.0, the full strip fails at node `(65, 20)`; after
windowing, the failure moves to `(65 - start, 0)`. The retained frontier is
`((0, 19), (64, 65))`, with only two remesh cells. Trimming the source window
does not recover the missing state field.

The next physical packet is to derive a connected source-owned characteristic
family with finite overlap through the candidate event, then rerun bounded
state sampling and independent geometry audits on that supported field. Do
not promote the existing event to a caustic or shock seed.

Twelve parameterized terminal-window regressions were added to
[`test_moc_reflected_source_strip_caustic_support.py`](../tests/src/validation/test_moc_reflected_source_strip_caustic_support.py).
The last confirmed combined selection passed 44 tests before these additions;
a subsequent test invocation's completion was not confirmed. Record no new
pass count until that run is conclusively observed or repeated.

## NASA Mach-2 pressure-plot validation candidate — 2026-12-10

NASA-TM-84521 was downloaded from NTRS and Appendix A, printed page 28, was
rendered and inspected. Its Mach-2, no-tab, `beta=2.00`, centerline survey is
staged as a plot-digitized candidate with source PDF SHA-256
`f326d127617fada7f86680c0b58e4a1adc921b3135e8ccf6784413b8adf7f5c4`, crop,
axis calibration, profile samples, extrema, uncertainty notes, and deterministic
reproduction scripts. The NTRS record states Public Use Permitted; no original
numeric probe array was found.

The first plotted pressure maximum is `x/d=2.8827`, `p/p_a=1.9782`. A
diagnostic `shock-cell-basic-v1` refinement ladder places its finest sampled
centerline shock intercept at `x/d=4.9854`, with a final step of `0.0371 d`.
At the first post-peak minimum, the plotted pressure is `0.3269 p/p_a` and the
piecewise model pressure is `0.6700 p/p_a`. The peak is a location proxy, not
an exact shock-front measurement. This is one exploratory case without a
predeclared holdout, and the comparison remains unaccepted. It does not change
physical-source, product-acceptance, or release status. See the
[`supplement README`](validation/supplements/nasa_tm_84521_mach2_beta2_centerline_v1/README.md)
and the [acquisition matrix](validation/provider_validation_acquisition_matrix_v1.md).
