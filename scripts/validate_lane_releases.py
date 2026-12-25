"""Build the fidelity-scoped lane release manifest.

The manifest intentionally separates a lane's local release boundary from an
externally validated product claim.  A local contract/analytic release is
useful for consumers of that exact lane, but it must not inherit validation or
capabilities from another solver lane.
"""

from __future__ import annotations

import argparse
from email.parser import BytesParser
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path, PureWindowsPath
import re
from shutil import copyfileobj
import subprocess
import sys
import tarfile
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Any
from zipfile import BadZipFile

from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
  sys.path.insert(0, str(REPO_ROOT))
####
if str(REPO_ROOT / 'src') not in sys.path:
  sys.path.insert(0, str(REPO_ROOT / 'src'))
####

from exhaust_plume.validation.claims import ComparisonEvidenceStatus, ProviderBoundComparisonEvidence  # noqa: E402
from scripts.validate_provider_comparisons import verify_provider_bound_evidence_assets  # noqa: E402
from scripts.check_build import (  # noqa: E402
  verify_distribution_metadata, verify_package_parity, verify_source_contract_assets, verify_wheel_contents,
)
from scripts.check_candidate_inventory import verify_committed_review  # noqa: E402
from scripts.verify_validation_corpus import MANIFEST_ID, REQUIRED_ARCHIVES, verify_archive  # noqa: E402

MATRIX_PATH = REPO_ROOT / 'docs' / 'solver_fidelity_matrix_v1.json'
PRODUCT_REPORT_PATH = REPO_ROOT / 'docs' / 'validation' / 'product_lane_validation_v1.json'
RELEASE_FREEZE_PATH = REPO_ROOT / 'docs' / 'validation' / 'release_freeze_v1.json'
PROVIDER_PREFLIGHT_PATH = REPO_ROOT / 'docs' / 'validation' / 'provider_comparison_preflight_v1.json'
CORPUS_INTAKE_MANIFEST_PATH = REPO_ROOT / 'docs' / 'validation' / 'corpus_intake_manifest_v1.json'
ALIGNMENT_ARCHIVE_ID = 'mvp-validation-alignment-v1'
ALIGNMENT_ARCHIVE_NOT_VERIFIED_BLOCKER = (
  'separately named MVP alignment archive is not yet verified'
)
MISSION_TIME_LANE_ID = 'mission-time-product-composition-v1'
MISSION_TIME_SCHEDULE_S = (0.0, 5.0, 10.0)
REQUIRED_PRODUCT_ACCEPTANCE_IDS = {
  'visualization': 'plume.visual.sectioned-tube@1',
  'signature': 'plume.signature.spectral-radiant-intensity@1',
  'focal_plane_array': 'plume.image.spectral-radiance@1',
}
STANDARDIZED_VISUAL_MODEL_LANES = frozenset({
  'shock-cell-basic-v1',
  'shock-cell-reduced-order-v1',
  'straight-integral-v1',
  'washed-integral-v1',
  'planar-moc-primitives-v1',
})
RELEASE_EVIDENCE_FOLLOW_ON_PATHS = frozenset({
  'docs/product_suite_completion_plan_v1.md',
  'docs/validation/lane_release_manifest_v1.json',
  'docs/validation/release_freeze_v1.json',
})


def _git_head_commit() -> str | None:
  """Return the committed candidate HEAD when this runs inside a checkout."""

  try:
    completed = subprocess.run(
      (
        'git',
        '-C',
        str(REPO_ROOT),
        'rev-parse',
        '--verify',
        'HEAD',
      ),
      capture_output=True,
      check=True,
      text=True,
    )
  except (OSError, subprocess.CalledProcessError):
    return None
  ####
  commit = completed.stdout.strip()
  return commit or None
####


def _git_worktree_clean() -> bool | None:
  """Return whether the checkout has no staged, unstaged, or untracked files."""

  try:
    completed = subprocess.run(
      (
        'git',
        '-C',
        str(REPO_ROOT),
        'status',
        '--porcelain',
        '--untracked-files=all',
      ),
      capture_output=True,
      check=True,
      text=True,
    )
  except (OSError, subprocess.CalledProcessError):
    return None
  ####
  return completed.stdout == ''
####


def _git_changed_paths(
  base_commit: str,
  candidate_head_commit: str,
) -> set[str] | None:
  """Return committed paths changed after a validated code snapshot."""

  try:
    completed = subprocess.run(
      (
        'git',
        '-C',
        str(REPO_ROOT),
        'diff',
        '--name-only',
        '--no-renames',
        '-z',
        '--diff-filter=ACDMRTUXB',
        f'{base_commit}..{candidate_head_commit}',
      ),
      capture_output=True,
      check=True,
    )
  except (OSError, subprocess.CalledProcessError):
    return None
  ####
  return {
    os.fsdecode(path)
    for path in completed.stdout.split(b'\0')
    if path
  }
####


def _git_is_ancestor(base_commit: str, candidate_commit: str) -> bool:
  """Require the validated code commit to belong to the candidate history."""

  try:
    completed = subprocess.run(
      ('git', '-C', str(REPO_ROOT), 'merge-base', '--is-ancestor', base_commit, candidate_commit),
      capture_output=True,
      check=False,
    )
  except OSError:
    return False
  ####
  return completed.returncode == 0
####


def _integration_base_evidence(base: Any, candidate: Any) -> dict[str, Any]:
  """Check the frozen integration base against the local upstream tracking ref."""
  if not isinstance(base, str) or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', base):
    return {'verified': False, 'upstream_main': None, 'reason': 'invalid frozen base'}
  ####
  try:
    result = subprocess.run(
      ['git', '-C', str(REPO_ROOT), 'rev-parse', '--verify', 'refs/remotes/upstream/main^{commit}'],
      capture_output=True, text=True, check=True,
    )
  except (OSError, subprocess.CalledProcessError):
    return {'verified': False, 'upstream_main': None, 'reason': 'upstream tracking ref unavailable'}
  ####
  upstream = result.stdout.strip()
  included = _git_is_ancestor(base, upstream)
  integrated = isinstance(candidate, str) and _git_is_ancestor(upstream, candidate)
  return {
    'verified': included and integrated, 'upstream_main': upstream, 'matches_upstream': base == upstream,
    'upstream_in_candidate': integrated,
    'reason': None if included and integrated else 'candidate does not include current upstream tracking history',
  }
####


def _documentation_only_follow_on(
  candidate_head_commit: str | None,
  recorded_freeze_head_commit: Any,
  validated_code_commit: Any,
) -> bool:
  """Allow only the named release-evidence files after code is frozen.

  A tracked freeze cannot contain the hash of the commit that contains that
  same freeze.  The release contract therefore treats a later commit as an
  acceptable follow-on only when its committed tree differs from the
  validated code snapshot in the explicitly allowlisted evidence files.
  """

  if not (
    isinstance(candidate_head_commit, str)
    and isinstance(recorded_freeze_head_commit, str)
    and isinstance(validated_code_commit, str)
  ):
    return False
  ####
  if candidate_head_commit == validated_code_commit:
    return False
  ####
  if not _git_is_ancestor(validated_code_commit, candidate_head_commit):
    return False
  ####
  if not (
    _git_is_ancestor(validated_code_commit, recorded_freeze_head_commit)
    and _git_is_ancestor(recorded_freeze_head_commit, candidate_head_commit)
  ):
    return False
  ####
  changed_paths = _git_changed_paths(
    validated_code_commit,
    candidate_head_commit,
  )
  return bool(changed_paths) and changed_paths <= RELEASE_EVIDENCE_FOLLOW_ON_PATHS
####


def _read_json(path: Path) -> dict[str, Any]:
  def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
      if key in result:
        raise ValueError('duplicate JSON object key')
      ####
      result[key] = value
    ####
    return result
  ####

  def reject_constant(value: str) -> Any:
    raise ValueError(f'invalid JSON numeric constant: {value}')
  ####

  payload = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_object,
                       parse_constant=reject_constant)
  if not isinstance(payload, dict):
    raise ValueError(f'{path} must contain a JSON object')
  ####
  return payload
####


def _package_artifact_evidence(
  freeze: dict[str, Any],
  wheel_path: Path | None,
  source_path: Path | None,
  build_record: dict[str, Any] | None = None,
) -> dict[str, Any]:
  """Verify private copies so digest and archive checks inspect the same bytes."""
  try:
    with TemporaryDirectory(prefix='exhaust-release-packages-') as temporary:
      def snapshot(path: Path | None, kind: str) -> Path | None:
        if path is None or not path.is_file():
          return None
        ####
        directory = Path(temporary) / kind
        directory.mkdir()
        destination = directory / path.name
        with path.open('rb') as source, destination.open('wb') as output:
          copyfileobj(source, output)
        ####
        return destination
      ####
      return _verify_package_artifact_evidence(
        freeze, snapshot(wheel_path, 'wheel'), snapshot(source_path, 'source'), build_record,
      )
    ####
  except OSError as error:
    return {'verified': False, 'artifacts': {}, 'errors': [f'cannot snapshot package artifacts: {error}']}
  ####
####


def _verify_package_artifact_evidence(
  freeze: dict[str, Any],
  wheel_path: Path | None,
  source_path: Path | None,
  build_record: dict[str, Any] | None = None,
) -> dict[str, Any]:
  """Verify the actual release artifacts against the frozen digests."""
  quality = freeze.get('repository_quality')
  if not isinstance(quality, dict):
    quality = {}
  ####
  errors: list[str] = []
  artifacts: dict[str, Any] = {}
  for kind, path, digest_key in (
    ('wheel', wheel_path, 'wheel_sha256'),
    ('source', source_path, 'sdist_sha256'),
  ):
    expected = quality.get(digest_key)
    actual = None
    if path is None or not path.is_file():
      errors.append(f'{kind} artifact was not supplied or is missing')
    else:
      try:
        digest = sha256()
        with path.open('rb') as stream:
          for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
          ####
        ####
        actual = digest.hexdigest()
        if kind == 'wheel':
          package_metadata = verify_wheel_contents(path)
        else:
          verify_source_contract_assets(path)
          with tarfile.open(path, 'r:gz') as archive:
            metadata = [
              member for member in archive.getmembers()
              if len(member.name.split('/')) == 2 and member.name.endswith('/PKG-INFO')
              and member.isfile()
            ]
            if len(metadata) != 1:
              raise ValueError('source distribution requires one root package metadata file')
            ####
            stream = archive.extractfile(metadata[0])
            if stream is None:
              raise ValueError('source package metadata is unreadable')
            ####
            with stream:
              package_metadata = stream.read()
            ####
          ####
        ####
        message = BytesParser().parsebytes(package_metadata)
        names = message.get_all('Name', [])
        versions = message.get_all('Version', [])
        expected_version = quality.get('wheel_package_version')
        if (
          len(names) != 1 or re.sub(r'[-_.]+', '-', names[0]).lower() != 'exhaust-plume'
          or len(versions) != 1 or not isinstance(expected_version, str)
          or versions[0] != expected_version
        ):
          raise ValueError('package name or version does not match the freeze')
        ####
      except (OSError, ValueError, KeyError, TypeError, BadZipFile, tarfile.TarError) as exc:
        errors.append(f'{kind} artifact cannot be verified: {exc}')
      ####
      if not isinstance(expected, str) or actual != expected:
        errors.append(f'{kind} artifact digest does not match the freeze')
      ####
    ####
    artifacts[kind] = {'expected_sha256': expected, 'actual_sha256': actual}
  ####
  if wheel_path is not None and source_path is not None and wheel_path.is_file() and source_path.is_file():
    try:
      verify_distribution_metadata(verify_wheel_contents(wheel_path), source_path)
      verify_package_parity(wheel_path, source_path)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, tarfile.TarError) as exc:
      errors.append(f'package artifact parity failed: {exc}')
    ####
  ####
  if not isinstance(build_record, dict):
    errors.append('build provenance record was not supplied')
  else:
    validated_commit = freeze.get('validated_code_commit')
    if (not isinstance(validated_commit, str)
        or build_record.get('source_commit') != validated_commit
        or build_record.get('clean_source_checkout') is not True
        or build_record.get('source_mode') != 'git-archive'):
      errors.append('build record does not identify the clean validated code commit')
    ####
    if build_record.get('installed_smoke') != 'passed' or build_record.get('offline') is not False:
      errors.append('release build requires an online isolated installed smoke check')
    ####
    from scripts.check_build import _commit_timestamp
    try:
      expected_epoch = _commit_timestamp(validated_commit) if isinstance(validated_commit, str) else None
    except (OSError, ValueError, subprocess.CalledProcessError):
      expected_epoch = None
    ####
    if expected_epoch is None or str(build_record.get('source_date_epoch')) != expected_epoch:
      errors.append('build source date epoch does not match the validated commit')
    ####
    for kind, key, path in (('wheel', 'wheel', wheel_path), ('source', 'sdist', source_path)):
      record = build_record.get(key)
      if (not isinstance(record, dict) or path is None
          or record.get('filename') != path.name
          or record.get('sha256') != artifacts[kind]['actual_sha256']):
        errors.append(f'{kind} build record does not match the supplied artifact')
      ####
    ####
  ####
  return {'verified': not errors, 'artifacts': artifacts, 'errors': errors}
####


def _alignment_archive_evidence(
  provider_preflight: dict[str, Any],
  intake_manifest: dict[str, Any],
  archive_path: Path | None,
) -> dict[str, Any]:
  """Bind alignment preflight evidence to archive bytes present in this run."""

  archives = intake_manifest.get('archives')
  if not isinstance(archives, list):
    archives = []
  ####
  matching_records = [
    record for record in archives
    if isinstance(record, dict) and record.get('archive_id') == ALIGNMENT_ARCHIVE_ID
  ]
  intake_record = matching_records[0] if len(matching_records) == 1 else None
  preflight_record = provider_preflight.get('alignment_archive')
  expected_sha256 = (
    intake_record.get('sha256') if isinstance(intake_record, dict) else None
  )
  expected_filename = (
    intake_record.get('filename') if isinstance(intake_record, dict) else None
  )
  retrieval = intake_record.get('retrieval') if isinstance(intake_record, dict) else None
  actual_sha256: str | None = None
  errors: list[str] = []

  if intake_manifest.get('manifest_id') != MANIFEST_ID:
    errors.append('intake manifest has an unexpected manifest identity')
  ####
  if expected_filename != dict(REQUIRED_ARCHIVES)[ALIGNMENT_ARCHIVE_ID]:
    errors.append('intake manifest has an unexpected alignment archive filename')
  ####
  if len(matching_records) != 1:
    errors.append('intake manifest must contain exactly one alignment archive record')
  ####
  if not isinstance(expected_sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', expected_sha256):
    errors.append('intake manifest has no valid expected archive digest')
  ####
  if not isinstance(retrieval, dict) or retrieval.get('status') != 'verified':
    errors.append('intake manifest does not record a verified archive retrieval')
  ####
  if not isinstance(preflight_record, dict):
    errors.append('provider preflight has no alignment-archive record')
  ####
  if archive_path is None:
    errors.append('alignment archive path was not supplied for this release run')
  elif not archive_path.is_file():
    errors.append('alignment archive payload is not a file at the supplied path')
  elif isinstance(expected_filename, str) and archive_path.name != expected_filename:
    errors.append('supplied archive filename does not match the intake manifest')
  else:
    try:
      if not isinstance(intake_record, dict):
        raise ValueError('alignment intake record is missing')
      ####
      check = verify_archive(intake_record, archive_path)
      actual_sha256 = check.actual_sha256
      if check.status != 'verified':
        errors.append(f'alignment archive verification failed: {check.status}')
      ####
    except (OSError, ValueError, KeyError) as error:
      errors.append(f'alignment archive payload could not be read: {error}')
    ####
  ####

  if actual_sha256 is not None and actual_sha256 != expected_sha256:
    errors.append('supplied archive digest does not match the intake manifest')
  ####
  if isinstance(preflight_record, dict):
    if preflight_record.get('archive_id') != ALIGNMENT_ARCHIVE_ID:
      errors.append('provider preflight archive ID does not match')
    ####
    if preflight_record.get('filename') != expected_filename:
      errors.append('provider preflight filename does not match the intake manifest')
    ####
    if preflight_record.get('status') != 'verified':
      errors.append('provider preflight does not report a verified archive')
    ####
    if preflight_record.get('expected_sha256') != expected_sha256:
      errors.append('provider preflight expected digest does not match the intake manifest')
    ####
    if preflight_record.get('actual_sha256') != actual_sha256:
      errors.append('provider preflight digest does not match the supplied archive bytes')
    ####
    for field in ('errors', 'unsafe_members', 'duplicate_members'):
      if preflight_record.get(field) != []:
        errors.append(f'provider preflight {field} is not empty')
      ####
    ####
  ####

  verified = not errors
  return {
    'archive_id': ALIGNMENT_ARCHIVE_ID,
    'filename': expected_filename,
    'expected_sha256': expected_sha256,
    'actual_sha256': actual_sha256,
    'payload_supplied': archive_path is not None,
    'verified_for_this_run': verified,
    'status': 'verified' if verified else 'unverified',
    'errors': errors,
  }
####


def _product_report_lanes(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
  lanes = report.get('lanes')
  if not isinstance(lanes, dict):
    raise ValueError('product lane report must contain a lanes object')
  ####
  return {
    str(lane_id): value
    for lane_id, value in lanes.items()
    if isinstance(value, dict)
  }
####


def _product_acceptance(preflight: dict[str, Any]) -> dict[str, bool]:
  """Require accepted provider-bound comparisons for each suite product."""

  comparisons = preflight.get('comparisons')
  if not isinstance(comparisons, list):
    comparisons = []
  ####
  verification = preflight.get('provider_bound_asset_verification')
  if not isinstance(verification, dict) or verification.get('status') != 'verified':
    return dict.fromkeys(REQUIRED_PRODUCT_ACCEPTANCE_IDS, False)
  ####
  assets = verification.get('assets')
  if not isinstance(assets, list):
    return dict.fromkeys(REQUIRED_PRODUCT_ACCEPTANCE_IDS, False)
  ####
  verified_assets = {
    (item.get('evidence_id'), item.get('asset_kind'), item.get('asset_id'), item.get('sha256'))
    for item in assets if isinstance(item, dict)
  }
  accepted_ids: set[str] = set()
  for comparison in comparisons:
    if not isinstance(comparison, dict) or any(
      comparison.get(field) != 'accepted'
      for field in ('comparison_status', 'claim_status', 'evidence_status')
    ):
      continue
    ####
    metric_ids = comparison.get('metric_ids')
    provider_ids = comparison.get('provider_ids')
    if (
      not isinstance(metric_ids, (list, tuple)) or not metric_ids
      or not all(isinstance(item, str) and item for item in metric_ids)
      or len(set(metric_ids)) != len(metric_ids)
      or not isinstance(provider_ids, (list, tuple))
      or not all(isinstance(item, str) and item for item in provider_ids)
    ):
      continue
    ####
    try:
      evidence = ProviderBoundComparisonEvidence.model_validate(comparison.get('provider_bound_evidence'))
    except ValidationError:
      continue
    ####
    if evidence.product_id == REQUIRED_PRODUCT_ACCEPTANCE_IDS['focal_plane_array']:
      observed = comparison.get('observed_data')
      if not isinstance(observed, dict):
        continue
      ####
      count = observed.get('comparable_pixel_count')
      if (
        observed.get('benchmark_id') != evidence.benchmark_id
        or observed.get('source_data_sha256') not in evidence.source_asset_sha256
        or observed.get('observation_sha256') not in evidence.source_asset_sha256
        or type(count) is not int
        or count <= 0
      ):
        continue
      ####
    ####
    required_assets = {
      (evidence.evidence_id, 'source', asset_id, digest)
      for asset_id, digest in zip(evidence.source_asset_ids, evidence.source_asset_sha256, strict=True)
    } | {
      (evidence.evidence_id, 'provider_output', output_id, digest)
      for output_id, digest in zip(evidence.provider_output_ids, evidence.provider_output_sha256, strict=True)
    } | {(evidence.evidence_id, 'operator_manifest', 'operator-manifest', evidence.operator_manifest_sha256)}
    if (
      evidence.status is ComparisonEvidenceStatus.ACCEPTED
      and required_assets <= verified_assets
      and evidence.claim_id == comparison.get('comparison_id')
      and evidence.product_id == comparison.get('product_id')
      and evidence.benchmark_id == comparison.get('benchmark_id')
      and evidence.external_operator_id == comparison.get('measurement_operator_id')
      and evidence.measurement_space == comparison.get('required_measurement_space')
      and evidence.provider_id in provider_ids
      and set(metric_ids) <= set(evidence.metric_ids)
    ):
      accepted_ids.add(evidence.product_id)
    ####
  ####
  return {product: product_id in accepted_ids for product, product_id in REQUIRED_PRODUCT_ACCEPTANCE_IDS.items()}
####


def _provider_preflight_consistent(preflight: dict[str, Any]) -> bool:
  """Check the underlying release conditions as well as the readiness flag."""
  reconciliation = preflight.get('operator_reconciliation')
  comparisons = preflight.get('comparisons')
  blockers = preflight.get('release_blockers')
  return (
    preflight.get('release_ready') is True
    and preflight.get('status') == 'comparisons-accepted'
    and preflight.get('corpus_status') == 'preflight-valid-pending-release-gates'
    and isinstance(reconciliation, dict)
    and reconciliation.get('semantic_crosswalk_status', reconciliation.get('crosswalk_status')) == 'complete-scoped'
    and blockers == []
    and isinstance(comparisons, list)
    and bool(comparisons)
    and all(isinstance(item, dict) and item.get('claim_status') == 'accepted' for item in comparisons)
  )
####


def _reverify_provider_assets(
  preflight: dict[str, Any], root: Path | None, manifest: Path | None,
) -> dict[str, Any]:
  """Recheck the bytes behind accepted comparisons in the release environment."""
  if root is None or manifest is None:
    return {'status': 'blocked', 'errors': ['provider asset root and manifest are required']}
  ####
  comparisons = preflight.get('comparisons')
  if not isinstance(comparisons, list):
    return {'status': 'blocked', 'errors': ['provider comparisons are missing']}
  ####
  evidence_by_claim: dict[str, ProviderBoundComparisonEvidence] = {}
  try:
    for comparison in comparisons:
      if not isinstance(comparison, dict) or comparison.get('provider_bound_evidence') is None:
        continue
      ####
      evidence = ProviderBoundComparisonEvidence.model_validate(comparison.get('provider_bound_evidence'))
      if evidence.claim_id != comparison.get('comparison_id') or evidence.claim_id in evidence_by_claim:
        raise ValueError('comparison has mismatched or duplicate evidence')
      ####
      evidence_by_claim[evidence.claim_id] = evidence
    ####
    if not any(item.status is ComparisonEvidenceStatus.ACCEPTED for item in evidence_by_claim.values()):
      raise ValueError('no accepted provider comparisons')
    ####
    verified = verify_provider_bound_evidence_assets(evidence_by_claim, asset_root=root, asset_manifest_path=manifest)
    if verified != preflight.get('provider_bound_asset_verification'):
      raise ValueError('reverified assets differ from the preflight record')
    ####
    return verified
  except (OSError, ValueError, TypeError) as error:
    return {'status': 'blocked', 'errors': [str(error)]}
  ####
####


def _standardized_visual_claims(
  product_lanes: dict[str, dict[str, Any]],
) -> dict[str, bool | None]:
  """Read every standardized visualization bundle claim, failing closed."""

  visual = product_lanes.get('visual')
  standardized = None if visual is None else visual.get('standardized_model_lanes')
  claims = standardized.get('production_claim_allowed') if isinstance(standardized, dict) else None
  declared_lanes = standardized.get('lanes') if isinstance(standardized, dict) else None
  complete_bundle_set = (
    isinstance(standardized, dict)
    and isinstance(declared_lanes, list)
    and set(declared_lanes) == STANDARDIZED_VISUAL_MODEL_LANES
    and standardized.get('bundle_count') == len(STANDARDIZED_VISUAL_MODEL_LANES)
    and standardized.get('status') == 'passed'
  )
  if not isinstance(claims, dict) or not complete_bundle_set:
    claims = {}
  ####
  return {
    lane_id: value if isinstance(value, bool) else None
    for lane_id in STANDARDIZED_VISUAL_MODEL_LANES
    for value in (claims.get(lane_id),)
  }
####


def _local_release_status(
  *,
  lane_id: str,
  matrix_status: str,
  product_report: dict[str, Any] | None,
) -> tuple[str, bool]:
  if matrix_status == 'planned':
    return 'planned', False
  ####
  if matrix_status in {'experimental', 'foundation-validated-provider-pending'}:
    return 'not-released-validation-pending', False
  ####
  if product_report is None:
    return 'not-released-missing-lane-evidence', False
  ####
  status = product_report.get('status')
  if status == 'boundary-validated-downstream':
    return 'scoped-downstream-boundary', True
  ####
  if status == 'passed':
    if lane_id == 'shock-cell-basic-v1':
      return 'scoped-quick-look-only', True
    ####
    return 'scoped-local-release', True
  ####
  return 'not-released-local-evidence-failed', False
####


def _external_status(product_report: dict[str, Any] | None) -> str:
  if product_report is None:
    return 'not-applicable'
  ####
  comparison = product_report.get('external_comparison')
  if not isinstance(comparison, dict):
    return 'not-recorded'
  ####
  return str(comparison.get('status', 'not-recorded'))
####


def _mission_time_composition_status(
  product_report: dict[str, Any],
) -> tuple[dict[str, Any] | None, bool]:
  """Validate the committed three-product mission-time composition record."""

  record = product_report.get('lanes', {}).get('mission_time')
  if not isinstance(record, dict):
    return None, False
  ####
  if record.get('lane_id') != MISSION_TIME_LANE_ID:
    return record, False
  ####
  times = record.get('mission_times_s')
  if (
    not isinstance(times, (list, tuple))
    or any(type(time) not in (int, float) for time in times)
    or tuple(times) != MISSION_TIME_SCHEDULE_S
  ):
    return record, False
  ####
  if record.get('status') != 'passed':
    return record, False
  ####
  visualization = record.get('visualization')
  signature = record.get('signature')
  focal_plane_array = record.get('focal_plane_array')
  if not isinstance(visualization, dict):
    return record, False
  ####
  if not isinstance(signature, dict):
    return record, False
  ####
  if not isinstance(focal_plane_array, dict):
    return record, False
  ####
  return record, all(
    value.get('status') == 'passed'
    for value in (visualization, signature, focal_plane_array)
  )
####


def _lane_record(
  lane: dict[str, Any],
  *,
  product_report: dict[str, Any] | None,
  product_evidence_source: str | None = None,
  standardized_visual_claims: dict[str, bool | None] | None = None,
) -> dict[str, Any]:
  lane_id = str(lane['lane_id'])
  local_status, local_release_ready = _local_release_status(
    lane_id=lane_id,
    matrix_status=str(lane.get('status', 'missing')),
    product_report=product_report,
  )
  advertised = [str(value) for value in lane.get('advertised_capabilities', [])]
  forbidden = [str(value) for value in lane.get('forbidden_capabilities', [])]
  product_status = None if product_report is None else product_report.get('status')
  visual_claim = (
    None
    if standardized_visual_claims is None
    else standardized_visual_claims.get(lane_id)
  )
  is_standardized_visual_lane = lane_id in STANDARDIZED_VISUAL_MODEL_LANES
  return {
    'lane_id': lane_id,
    'matrix_status': lane.get('status'),
    'provider_ids': list(lane.get('provider_ids', [])),
    'advertised_capabilities': advertised,
    'forbidden_capabilities': forbidden,
    'promotion_guard': {
      'advertised_disjoint_from_forbidden': not bool(set(advertised) & set(forbidden)),
      'production_claim_allowed': visual_claim,
      'production_claim_declaration_passed': (
        not is_standardized_visual_lane or visual_claim is False
      ),
      'low_fidelity_promotion_detected': visual_claim is True,
    },
    'product_report_status': product_status,
    'product_evidence_source': product_evidence_source,
    'external_validation_status': _external_status(product_report),
    'local_release_status': local_status,
    'local_release_ready': local_release_ready,
    'claim_ceiling': (
      lane.get('claim_ceiling')
      if lane.get('claim_ceiling') is not None
      else (product_report.get('claim_ceiling') if product_report is not None else None)
    ),
    'complexity_policy': lane.get('complexity_policy'),
  }
####


def _product_report_for_lane(
  product_lanes: dict[str, dict[str, Any]],
  product_key: str | None,
) -> tuple[dict[str, Any] | None, str | None]:
  """Resolve direct evidence or an explicitly scoped visual-bundle record."""

  if product_key is None:
    return None, None
  ####
  direct = product_lanes.get(product_key)
  if direct is not None:
    return direct, f'committed-product-report.lanes.{product_key}'
  ####
  if product_key != 'washed_integral':
    return None, None
  ####
  visual = product_lanes.get('visual')
  if visual is None:
    return None, None
  ####
  standardized = visual.get('standardized_model_lanes')
  if not isinstance(standardized, dict):
    return None, None
  ####
  standardized_lanes = standardized.get('lanes', [])
  if (
    standardized.get('status') != 'passed'
    or 'washed-integral-v1' not in standardized_lanes
  ):
    return None, None
  ####
  return {
    'status': 'passed',
    'external_comparison': standardized.get('external_comparison'),
    'claim_ceiling': (
      'Common renderer-neutral visualization evidence for the washed-integral '
      'lane; the source lane retains its declared engineering-approximate '
      'claim ceiling.'
    ),
  }, 'committed-product-report.lanes.visual.standardized_model_lanes'
####


def _umbrella_release_ready(checks: dict[str, Any], blockers: list[str]) -> bool:
  """Require every release gate explicitly, even if blocker reporting changes."""
  required = (
    'all_active_lanes_have_local_release_evidence',
    'standardized_visual_claims_passed',
    'fpa_provider_guard_passed',
    'mission_time_composition_passed',
    'provider_preflight_release_ready',
    'provider_assets_reverified',
    'alignment_archive_verified',
    'release_provenance_ready',
    'candidate_worktree_clean',
    'package_artifacts_verified',
    'ci_evidence_verified',
    'committed_candidate_review_verified',
    'integration_base_verified',
  )
  products = checks.get('product_acceptance')
  return (
    not blockers
    and all(checks.get(key) is True for key in required)
    and checks.get('low_fidelity_promotion_detected') is False
    and isinstance(products, dict)
    and all(products.get(key) is True for key in REQUIRED_PRODUCT_ACCEPTANCE_IDS)
  )
####


def _ci_evidence(path: Path | None) -> dict[str, Any]:
  """Verify a complete online CI record against the current clean checkout."""
  from scripts.ci import _candidate_state, ci_commands

  errors: list[str] = []
  if path is None:
    return {'verified': False, 'errors': ['CI report was not supplied']}
  ####
  try:
    report = _read_json(path)
  except (OSError, ValueError) as error:
    return {'verified': False, 'errors': [f'CI report cannot be read: {error}']}
  ####
  current = _candidate_state()
  if current.get('clean') is not True or not current.get('content_sha256'):
    errors.append('current checkout is not clean and fingerprinted')
  ####
  if (
    report.get('schema') != 'exhaust-plume.ci-diagnostic@1'
    or report.get('offline_build') is not False
    or report.get('all_commands_passed') is not True
    or report.get('candidate_unchanged') is not True
    or report.get('candidate_before') != current
    or report.get('candidate_after') != current
  ):
    errors.append('CI report does not identify a passing online run of the current checkout')
  ####
  # Interpreter locations can differ across CI and release hosts.
  expected = [list(command[1:]) for command in ci_commands()]
  planned = report.get('planned_commands')
  results = report.get('results')
  junit_path = report.get('junit_path')
  junit_digest = report.get('junit_sha256')
  junit_artifact = report.get('junit_artifact')
  if not isinstance(junit_path, str) or not junit_path or not isinstance(junit_digest, str):
    errors.append('release CI requires JUnit path and digest evidence')
  ####
  if not isinstance(junit_artifact, str) or not junit_artifact:
    errors.append('release CI requires a portable JUnit artifact reference')
  ####
  evidence_junit = Path(junit_path) if isinstance(junit_path, str) else None
  if junit_artifact is not None:
    recorded_name = (
      PureWindowsPath(junit_path).name if isinstance(junit_path, str) and '\\' in junit_path
      else evidence_junit.name if evidence_junit is not None else None
    )
    if (not isinstance(junit_artifact, str) or not junit_artifact
        or Path(junit_artifact).name != junit_artifact
        or junit_artifact in ('.', '..') or '\\' in junit_artifact or ':' in junit_artifact
        or any(ord(character) < 32 or ord(character) == 127 for character in junit_artifact)
        or recorded_name != junit_artifact):
      errors.append('CI JUnit artifact reference is invalid')
      evidence_junit = None
    else:
      evidence_junit = path.parent / junit_artifact
    ####
  ####
  if junit_path is not None or junit_digest is not None:
    if evidence_junit is None or not isinstance(junit_digest, str):
      errors.append('CI JUnit evidence is incomplete')
    else:
      try:
        junit_bytes = evidence_junit.read_bytes()
        actual = sha256(junit_bytes).hexdigest()
        if actual != junit_digest:
          errors.append('CI JUnit digest does not match')
        else:
          from scripts.summarize_pytest_junit import summarize
          from xml.etree.ElementTree import ParseError

          try:
            summary = summarize(BytesIO(junit_bytes))
            counts = summary['counts']
            if not isinstance(counts, dict) or counts.get('passed', 0) <= 0 or summary['issues']:
              errors.append('CI JUnit evidence does not show a successful test run')
            ####
          except (ValueError, ParseError):
            errors.append('CI JUnit evidence is invalid')
          ####
        ####
      except OSError:
        errors.append('CI JUnit evidence is unavailable')
      ####
    ####
  ####
  def command_tail(command: Any, *, executed: bool = False) -> list[str] | None:
    if not isinstance(command, list) or not command or not all(isinstance(x, str) for x in command):
      return None
    ####
    tail = command[1:]
    if executed and isinstance(junit_path, str) and tail[:2] == ['-m', 'pytest']:
      if tail[-1:] != [f'--junitxml={junit_path}']:
        return None
      ####
      return tail[:-1]
    ####
    return tail
  ####
  if (
    not isinstance(planned, list) or [command_tail(command) for command in planned] != expected
    or not isinstance(results, list) or len(results) != len(expected)
    or any(
      not isinstance(result, dict) or command_tail(result.get('command'), executed=True) != command
      or type(result.get('return_code')) is not int or result['return_code'] != 0
      for result, command in zip(results, expected, strict=True)
    )
  ):
    errors.append('CI report does not contain every successful required command in order')
  ####
  return {'verified': not errors, 'errors': errors}
####



def _matrix_lane_inventory(matrix: dict[str, Any]) -> list[dict[str, Any]]:
  """Require unique lane identities and the lanes used by release checks."""
  lanes = matrix.get('lanes')
  if not isinstance(lanes, list):
    raise ValueError('solver fidelity matrix must contain a lanes list')
  ####
  seen: set[str] = set()
  for lane in lanes:
    if not isinstance(lane, dict) or not isinstance(lane.get('lane_id'), str):
      raise ValueError('every solver matrix lane must have a string lane_id')
    ####
    identity = lane['lane_id']
    if not identity.strip() or identity != identity.strip() or identity in seen:
      raise ValueError(f'invalid or duplicate solver matrix lane_id: {identity!r}')
    ####
    seen.add(identity)
  ####
  required = {'focal-plane-array-v1', 'signature-table-mvp-v1', 'optical-transfer-v1',
              'curved-optical-transfer-v1', 'shock-cell-basic-v1', 'washed-integral-v1',
              'shock-cell-reduced-order-v1', 'planar-moc-primitives-v1'}
  if missing := required - seen:
    raise ValueError(f'solver fidelity matrix lacks required lanes: {sorted(missing)}')
  ####
  return lanes
####


def build_lane_release_manifest(
  *,
  alignment_archive_path: Path | None = None,
  wheel_path: Path | None = None,
  source_path: Path | None = None,
  build_record_path: Path | None = None,
  provider_preflight_path: Path | None = None,
  provider_asset_root: Path | None = None,
  provider_asset_manifest: Path | None = None,
  ci_report_path: Path | None = None,
) -> dict[str, Any]:
  """Build a deterministic release record from committed lane evidence."""

  matrix = _read_json(MATRIX_PATH)
  product_report = _read_json(PRODUCT_REPORT_PATH)
  release_freeze = _read_json(RELEASE_FREEZE_PATH)
  build_record = None
  build_record_error = None
  if build_record_path is not None:
    try:
      build_record = _read_json(build_record_path)
    except (OSError, ValueError) as error:
      build_record_error = f'build provenance record is unreadable or invalid: {type(error).__name__}'
    ####
  ####
  package_artifacts = _package_artifact_evidence(release_freeze, wheel_path, source_path, build_record)
  if build_record_error is not None:
    package_artifacts['errors'].append(build_record_error)
    package_artifacts['verified'] = False
  ####
  ci_evidence = _ci_evidence(ci_report_path)
  validated_code_commit = release_freeze.get('validated_code_commit', release_freeze.get('head_commit'))
  integration_base = release_freeze.get('base_main_commit')
  review_errors = (
    verify_committed_review(base=integration_base, revision=validated_code_commit)
    if all(isinstance(commit, str) and re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', commit)
           for commit in (validated_code_commit, integration_base))
    else ['release freeze lacks an immutable validated code commit or integration base']
  )
  provider_preflight = _read_json(provider_preflight_path or PROVIDER_PREFLIGHT_PATH)
  if provider_preflight.get('report_id') != 'exhaust-plume-provider-comparison-preflight-v1':
    raise ValueError('provider preflight has an unexpected report_id')
  ####
  provider_assets = _reverify_provider_assets(provider_preflight, provider_asset_root, provider_asset_manifest)
  intake_manifest = _read_json(CORPUS_INTAKE_MANIFEST_PATH)
  alignment_archive = _alignment_archive_evidence(
    provider_preflight,
    intake_manifest,
    alignment_archive_path,
  )
  alignment_archive_verified = alignment_archive['verified_for_this_run'] is True
  product_lanes = _product_report_lanes(product_report)
  standardized_visual_claims = _standardized_visual_claims(product_lanes)
  standardized_visual_claim_violations = sorted(
    lane_id
    for lane_id, claim_allowed in standardized_visual_claims.items()
    if claim_allowed is not False
  )
  mission_time, mission_time_passed = _mission_time_composition_status(product_report)
  matrix_lanes = _matrix_lane_inventory(matrix)
  report_key_by_lane = {
    'shock-cell-basic-v1': 'visual',
    'washed-integral-v1': 'washed_integral',
    'signature-table-mvp-v1': 'signature',
    'optical-transfer-v1': 'optical',
    'curved-optical-transfer-v1': 'curved_optical',
    'ray-to-signature-consistency-v1': 'cross_product',
    'focal-plane-array-v1': 'focal_plane_array',
  }
  lane_records = []
  for lane in matrix_lanes:
    if not isinstance(lane, dict) or 'lane_id' not in lane:
      raise ValueError('every solver matrix lane must be an object with lane_id')
    ####
    product_key = report_key_by_lane.get(str(lane['lane_id']))
    product_report_for_lane, evidence_source = _product_report_for_lane(
      product_lanes,
      product_key,
    )
    lane_records.append(_lane_record(
      lane,
      product_report=product_report_for_lane,
      product_evidence_source=evidence_source,
      standardized_visual_claims=standardized_visual_claims,
    ))
  ####
  violations = [
    record['lane_id']
    for record in lane_records
    if not record['promotion_guard']['advertised_disjoint_from_forbidden']
    or record['promotion_guard']['low_fidelity_promotion_detected']
    or not record['promotion_guard']['production_claim_declaration_passed']
  ]
  violations.extend(standardized_visual_claim_violations)
  violations = sorted(set(violations))
  active_local_failures = [
    record['lane_id']
    for record in lane_records
    if record['matrix_status'] == 'active' and not record['local_release_ready']
  ]
  fpa = next(record for record in lane_records if record['lane_id'] == 'focal-plane-array-v1')
  fpa_provider_guard = fpa['provider_ids'] == [] and fpa['local_release_status'] == 'scoped-downstream-boundary'
  blockers = [
    str(blocker)
    for blocker in release_freeze.get('release_blockers', [])
    if not (
      blocker == ALIGNMENT_ARCHIVE_NOT_VERIFIED_BLOCKER
      and alignment_archive_verified
    )
  ]
  if review_errors:
    blockers.append('committed candidate review is incomplete or does not match the integration delta')
  ####
  if (
    not alignment_archive_verified
    and ALIGNMENT_ARCHIVE_NOT_VERIFIED_BLOCKER not in blockers
  ):
    blockers.append(ALIGNMENT_ARCHIVE_NOT_VERIFIED_BLOCKER)
  ####
  candidate_head_commit = _git_head_commit()
  candidate_worktree_clean = _git_worktree_clean()
  integration_evidence = _integration_base_evidence(integration_base, validated_code_commit)
  if not integration_evidence['verified']:
    blockers.append('candidate does not include the current upstream tracking history')
  ####
  if not package_artifacts['verified']:
    blockers.append('release package artifacts are not verified against the freeze')
  ####
  if not ci_evidence['verified']:
    blockers.append('complete current online CI evidence is not verified')
  ####
  recorded_freeze_head_commit = release_freeze.get('head_commit')
  freeze_matches_candidate_head = bool(
    candidate_head_commit is not None
    and isinstance(recorded_freeze_head_commit, str)
    and candidate_head_commit == recorded_freeze_head_commit
  )
  candidate_matches_validated_code_commit = bool(
    candidate_head_commit is not None
    and isinstance(validated_code_commit, str)
    and candidate_head_commit == validated_code_commit
  )
  documentation_only_follow_on = _documentation_only_follow_on(
    candidate_head_commit,
    recorded_freeze_head_commit,
    validated_code_commit,
  )
  if candidate_head_commit is None:
    blockers.append('candidate HEAD could not be resolved from the release checkout')
  elif not (
    (freeze_matches_candidate_head and candidate_matches_validated_code_commit)
    or documentation_only_follow_on
  ):
    blockers.append(
      'release freeze does not identify the current candidate HEAD and the '
      'follow-on commit is not documentation-only release evidence'
    )
  ####
  if candidate_worktree_clean is not True:
    blockers.append(
      'candidate worktree is not clean; release evidence must be generated '
      'from a committed candidate'
    )
  ####
  if not _provider_preflight_consistent(provider_preflight):
    blockers.append('provider comparison preflight is not externally accepted')
  ####
  if provider_assets.get('status') != 'verified':
    blockers.append('provider-bound asset bytes were not reverified for this release run')
  ####
  product_acceptance = _product_acceptance({
    **provider_preflight, 'provider_bound_asset_verification': provider_assets,
  })
  for product, accepted in product_acceptance.items():
    if not accepted:
      blockers.append(f'{product} has no accepted provider-bound product comparison')
    ####
  ####
  if not mission_time_passed:
    blockers.append(
      'mission-time product composition is missing or failed in the committed '
      'local product-lane evidence'
    )
  ####
  if standardized_visual_claim_violations:
    blockers.append(
      'standardized visualization lanes must each explicitly forbid '
      'production claims: '
      + ', '.join(standardized_visual_claim_violations)
    )
  ####
  release_provenance_ready = bool(
    ((freeze_matches_candidate_head and candidate_matches_validated_code_commit) or documentation_only_follow_on)
    and candidate_worktree_clean is True
  )
  checks = {
    'all_active_lanes_have_local_release_evidence': not active_local_failures,
    'low_fidelity_promotion_detected': bool(violations),
    'standardized_visual_claims_passed': not standardized_visual_claim_violations,
    'fpa_provider_guard_passed': fpa_provider_guard,
    'mission_time_composition_passed': mission_time_passed,
    'provider_preflight_release_ready': _provider_preflight_consistent(provider_preflight),
    'provider_assets_reverified': provider_assets.get('status') == 'verified',
    'product_acceptance': product_acceptance,
    'alignment_archive_verified': alignment_archive_verified,
    'release_freeze_matches_candidate_head': freeze_matches_candidate_head,
    'documentation_only_follow_on_verified': documentation_only_follow_on,
    'release_provenance_ready': release_provenance_ready,
    'candidate_worktree_clean': candidate_worktree_clean is True,
    'package_artifacts_verified': package_artifacts['verified'],
    'ci_evidence_verified': ci_evidence['verified'],
    'committed_candidate_review_verified': not review_errors,
    'integration_base_verified': integration_evidence['verified'],
  }
  return {
    'report_id': 'exhaust-plume-lane-release-manifest-v1',
    'schema_version': 'plume.lane-release-manifest@1',
    # A release freeze may receive documentation-only provenance refreshes
    # after the code and wheel evidence are produced. Keep the manifest tied
    # to the validated code tranche while retaining the actual branch HEAD in
    # the freeze record.
    'source_commit': validated_code_commit,
    'release_provenance': {
      'candidate_head_commit': candidate_head_commit,
      'recorded_freeze_head_commit': recorded_freeze_head_commit,
      'validated_code_commit': validated_code_commit,
      'candidate_head_matches_recorded_freeze': freeze_matches_candidate_head,
      'candidate_head_matches_validated_code_commit': (
        candidate_matches_validated_code_commit
      ),
      'documentation_only_follow_on_verified': documentation_only_follow_on,
      'candidate_worktree_clean': candidate_worktree_clean,
    },
    'alignment_archive_evidence': alignment_archive,
    'wheel_sha256': release_freeze.get('repository_quality', {}).get('wheel_sha256'),
    'package_artifact_evidence': package_artifacts,
    'ci_evidence': ci_evidence,
    'provider_asset_evidence': provider_assets,
    'release_policy': {
      'local_release_definition': 'versioned lane evidence plus an explicit claim ceiling; it is not an external validation claim',
      'external_validation_required_for_product_claim': True,
      'low_fidelity_promotion_forbidden': True,
      'fpa_is_downstream_adapter_only_until_provider_validation': True,
    },
    'provider_capability_scope': matrix.get('provider_capability_scope'),
    'downstream_signature_compositions': matrix.get(
      'downstream_signature_compositions',
      [],
    ),
    'checks': checks,
    'committed_candidate_review_errors': review_errors,
    'integration_base_evidence': integration_evidence,
    'lanes': lane_records,
    'standardized_visual_claim_audit': {
      'lane_claims': standardized_visual_claims,
      'all_declared_non_production': not standardized_visual_claim_violations,
      'violations': standardized_visual_claim_violations,
    },
    'mission_time_composition': mission_time,
    'umbrella_release': {
      'release_ready': _umbrella_release_ready(checks, blockers),
      'blockers': blockers,
    },
  }
####


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument(
    '--alignment-archive',
    type=Path,
    help=(
      'path to the exact MVP alignment ZIP; a prior JSON preflight record '
      'does not prove that the archive bytes are present in this run'
    ),
  )
  destination_options = parser.add_mutually_exclusive_group()
  destination_options.add_argument('--output', type=Path, help='write the release diagnostic')
  destination_options.add_argument('--check', type=Path, help='compare with a recorded diagnostic without writing it')
  parser.add_argument('--wheel', type=Path, help='release wheel to verify against the freeze')
  parser.add_argument('--sdist', type=Path, help='release source archive to verify against the freeze')
  parser.add_argument('--build-record', type=Path, help='build-evidence.json from the checked release build')
  parser.add_argument('--ci-report', type=Path, help='diagnostic report from a complete online CI run')
  parser.add_argument(
    '--provider-preflight', type=Path,
    help='current provider comparison preflight report; defaults to the committed report',
  )
  parser.add_argument('--provider-asset-root', type=Path)
  parser.add_argument('--provider-asset-manifest', type=Path)
  parser.add_argument(
    '--require-ready', action='store_true',
    help='exit with failure unless the umbrella release is ready',
  )
  args = parser.parse_args(argv)
  if args.output is not None:
    inputs = (
      args.alignment_archive, args.wheel, args.sdist, args.build_record, args.ci_report,
      args.provider_preflight, args.provider_asset_manifest,
      MATRIX_PATH, PRODUCT_REPORT_PATH, RELEASE_FREEZE_PATH, PROVIDER_PREFLIGHT_PATH,
      CORPUS_INTAKE_MANIFEST_PATH,
    )
    output = args.output.resolve()
    if args.provider_asset_root is not None and output.is_relative_to(args.provider_asset_root.resolve()):
      parser.error('--output must be outside the provider asset directory')
    ####
    # The portable JUnit artifact is resolved beside the supplied CI report.
    if args.ci_report is not None:
      try:
        ci_record = _read_json(args.ci_report)
      except (OSError, ValueError):
        ci_record = {}
      ####
      artifact = ci_record.get('junit_artifact')
      if (isinstance(artifact, str) and artifact not in ('', '.', '..')
          and Path(artifact).name == artifact and '\\' not in artifact):
        inputs += (args.ci_report.parent / artifact,)
      ####
    ####
    for source in inputs:
      if source is None:
        continue
      ####
      if output == source.resolve() or (
        output.exists() and source.exists() and output.samefile(source)
      ):
        parser.error(f'--output would overwrite evidence input: {source}')
      ####
    ####
  ####
  report = build_lane_release_manifest(
    alignment_archive_path=args.alignment_archive,
    wheel_path=args.wheel,
    source_path=args.sdist,
    build_record_path=args.build_record,
    provider_preflight_path=args.provider_preflight,
    provider_asset_root=args.provider_asset_root,
    provider_asset_manifest=args.provider_asset_manifest,
    ci_report_path=args.ci_report,
  )
  serialized = json.dumps(report, indent=2, sort_keys=True) + '\n'
  if args.check is not None:
    try:
      recorded = args.check.read_bytes()
    except OSError as error:
      print(f'cannot read release diagnostic: {error}', file=sys.stderr)
      return 1
    ####
    if recorded != serialized.encode('utf-8'):
      print(f'release diagnostic differs from {args.check}', file=sys.stderr)
      return 1
    ####
    if args.require_ready and report['umbrella_release']['release_ready'] is not True:
      return 1
    ####
    return 0 if report['checks']['low_fidelity_promotion_detected'] is False else 1
  ####
  if args.output is not None:
    destination = args.output.resolve()
    temporary = None
    try:
      with NamedTemporaryFile(mode='w', encoding='utf-8', dir=destination.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(serialized)
      ####
      os.replace(temporary, destination)
    finally:
      if temporary is not None:
        temporary.unlink(missing_ok=True)
      ####
    ####
  ####
  print(serialized, end='')
  if args.require_ready and report['umbrella_release']['release_ready'] is not True:
    return 1
  ####
  return 0 if report['checks']['low_fidelity_promotion_detected'] is False else 1
####


if __name__ == '__main__':
  raise SystemExit(main(sys.argv[1:]))
####
