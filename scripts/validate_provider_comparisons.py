"""Record provider-specific validation comparability for the recovered corpus."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from typing import Any, Mapping
from zipfile import ZipFile

from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / 'src') not in sys.path:
  sys.path.insert(0, str(REPO_ROOT / 'src'))
####

try:
  from scripts.validate_external_corpus_alignment import (
    _alignment_archive_summary,
    _read_csv,
    _read_json,
    preflight_corpus,
  )
  from scripts.verify_validation_corpus import load_manifest, verify_archive
  from scripts.validate_product_lanes import (
    _run_fpa_boundary,
    _run_optical_lane,
    _run_signature_lane,
    _run_visual_lane,
  )
  from exhaust_plume.validation.spectral_comparisons import (
    INTRINSIC_SPECTRAL_RADIANT_INTENSITY_UNITS,
    RELATIVE_SPECTRAL_SHAPE_UNITS,
    SENSOR_SPACE_SPECTRAL_RADIANCE_UNITS,
    SpectralCurve,
    SpectralMeasurementSpace,
    compare_declared_peak_normalized_spectral_shape,
  )
  from exhaust_plume.validation.claims import (
    ComparisonEvidenceStatus,
    ProviderBoundComparisonEvidence,
  )
  from exhaust_plume.validation.fpa_observation import FPA_COUNT_COMPARISON_OPERATOR_ID, FpaCountObservation
  from exhaust_plume.validation.visual_comparisons import (
    MACH_DISK_FEATURE_OPERATOR_ID,
    VISUAL_FEATURE_COMPARISON_OPERATOR_ID,
    VISUAL_FEATURE_SERIES_SCHEMA,
  )
except ModuleNotFoundError:  # pragma: no cover - direct script execution
  from validate_external_corpus_alignment import (
    _alignment_archive_summary,
    _read_csv,
    _read_json,
    preflight_corpus,
  )
  from verify_validation_corpus import load_manifest, verify_archive
  from validate_product_lanes import _run_fpa_boundary, _run_optical_lane, _run_signature_lane, _run_visual_lane
  from exhaust_plume.validation.spectral_comparisons import (
    INTRINSIC_SPECTRAL_RADIANT_INTENSITY_UNITS,
    RELATIVE_SPECTRAL_SHAPE_UNITS,
    SENSOR_SPACE_SPECTRAL_RADIANCE_UNITS,
    SpectralCurve,
    SpectralMeasurementSpace,
    compare_declared_peak_normalized_spectral_shape,
  )
  from exhaust_plume.validation.claims import (
    ComparisonEvidenceStatus,
    ProviderBoundComparisonEvidence,
  )
  from exhaust_plume.validation.fpa_observation import FPA_COUNT_COMPARISON_OPERATOR_ID, FpaCountObservation
  from exhaust_plume.validation.visual_comparisons import (
    MACH_DISK_FEATURE_OPERATOR_ID,
    VISUAL_FEATURE_COMPARISON_OPERATOR_ID,
    VISUAL_FEATURE_SERIES_SCHEMA,
  )
####


VISUAL_PRODUCT = 'plume.visual.sectioned-tube@1'
SIGNATURE_PRODUCT = 'plume.signature.spectral-radiant-intensity@1'
RAY_PRODUCT = 'plume.optical.spectral-ray-transfer@1'
FPA_PRODUCT = 'plume.image.spectral-radiance@1'


def load_fpa_count_observation(path: Path) -> dict[str, Any]:
  """Read a count frame into a portable comparison summary without accepting it."""

  payload = path.read_bytes()
  observation = FpaCountObservation.model_validate_json(payload)
  comparable = sum(
    valid and not saturated
    for valid_row, saturated_row in zip(observation.validity_mask, observation.saturated_mask, strict=True)
    for valid, saturated in zip(valid_row, saturated_row, strict=True)
  )
  return {
    'benchmark_id': observation.benchmark_id,
    'observation_id': observation.observation_id,
    'case_id': observation.case_id,
    'sample_id': observation.sample_id,
    'source_id': observation.source_id,
    'source_data_sha256': observation.source_data_sha256,
    'observation_sha256': hashlib.sha256(payload).hexdigest(),
    'observation_content_sha256': observation.content_sha256,
    'frame_id': observation.frame_id,
    'time_s': observation.time_s,
    'width_px': observation.width_px,
    'height_px': observation.height_px,
    'comparable_pixel_count': comparable,
    'detector_response_id': observation.detector_response_id,
    'camera_optics_id': observation.camera_optics_id,
    'camera_mapping_model_id': observation.camera_mapping_model_id,
    'digitization_policy_id': observation.digitization_policy_id,
    'operator_chain': list(observation.operator_chain),
  }
####
PROVIDER_BOUND_EVIDENCE_SCHEMA = (
  'exhaust-plume.provider-bound-comparison-evidence@1'
)
PROVIDER_BOUND_ASSET_MANIFEST_SCHEMA = (
  'exhaust-plume.provider-bound-asset-manifest@1'
)
_PROVIDER_ASSET_KINDS = frozenset(
  {'source', 'provider_output', 'operator_manifest'}
)


def _provider_bound_evidence_source_label(path: Path | None) -> str | None:
  """Return a portable label for a provider-evidence handoff path.

  Validation reports are compared across machines and CI jobs.  Retaining the
  absolute path would make an otherwise identical report differ by checkout
  location and would expose a local filesystem layout.  The handoff itself is
  still read from the caller-supplied path; only the report label is reduced to
  its stable filename.
  """

  return None if path is None else Path(path).name
####


def load_provider_bound_evidence(
  path: Path,
) -> dict[str, ProviderBoundComparisonEvidence]:
  """Load a strict, content-addressed provider-evidence handoff.

  The loader validates the typed envelope and indexes one record per
  comparison claim.  It intentionally does not dereference source or provider
  output digests: those assets belong to the provider handoff and are checked
  by the owner of the measurement operator.  Missing or malformed records
  fail closed before the comparison planner can mark anything accepted.
  """

  try:
    payload = json.loads(path.read_text(encoding='utf-8'))
  except (OSError, json.JSONDecodeError) as error:
    raise ValueError(f'could not read provider-bound evidence from {path}: {error}') from error
  ####
  if not isinstance(payload, dict):
    raise ValueError('provider-bound evidence document must be a JSON object')
  ####
  if set(payload) != {'schema_id', 'evidence'}:
    raise ValueError(
      'provider-bound evidence document must contain only schema_id and evidence'
    )
  ####
  if payload.get('schema_id') != PROVIDER_BOUND_EVIDENCE_SCHEMA:
    raise ValueError(
      'provider-bound evidence document has an unsupported schema_id'
    )
  ####
  records = payload.get('evidence')
  if not isinstance(records, list) or not all(isinstance(record, dict) for record in records):
    raise ValueError('provider-bound evidence document evidence must be a list of objects')
  ####
  evidence_by_claim: dict[str, ProviderBoundComparisonEvidence] = {}
  evidence_ids: set[str] = set()
  for index, record in enumerate(records):
    try:
      evidence = ProviderBoundComparisonEvidence.model_validate(record)
    except ValidationError as error:
      raise ValueError(
        f'provider-bound evidence record {index} failed typed validation: {error}'
      ) from error
    ####
    if evidence.evidence_id in evidence_ids:
      raise ValueError(
        f'provider-bound evidence contains duplicate evidence_id {evidence.evidence_id!r}'
      )
    ####
    if evidence.claim_id in evidence_by_claim:
      raise ValueError(
        f'provider-bound evidence contains duplicate claim_id {evidence.claim_id!r}'
      )
    ####
    evidence_ids.add(evidence.evidence_id)
    evidence_by_claim[evidence.claim_id] = evidence
  ####
  return evidence_by_claim
####


def _sha256_file(path: Path) -> str:
  """Return the lowercase SHA-256 digest of one bounded asset file."""

  digest = hashlib.sha256()
  try:
    with path.open('rb') as stream:
      for chunk in iter(lambda: stream.read(1024 * 1024), b''):
        digest.update(chunk)
      ####
    ####
  except OSError as error:
    raise ValueError(f'could not read provider-bound asset {path}: {error}') from error
  ####
  return digest.hexdigest()
####


def _validation_supplement_summary(path: Path | None) -> dict[str, Any]:
  """Verify registered supporting datasets without promoting product claims."""

  manifest = load_manifest()
  supplements = manifest.get('validation_supplements', [])
  if not isinstance(supplements, list):
    raise ValueError('validation_supplements must be a list')
  ####
  matches = [
    item for item in supplements
    if isinstance(item, dict)
    and item.get('supplement_id') == 'rw-ige-001-primary-v1'
  ]
  if len(matches) != 1:
    raise ValueError(
      'intake manifest must register exactly one rw-ige-001-primary-v1 supplement'
    )
  ####
  spec = matches[0]
  if spec.get('product_acceptance_eligible') is not False:
    raise ValueError(
      'RW-IGE-001 supplement is supporting data and cannot be product-acceptance eligible'
    )
  ####
  report: dict[str, Any] = {
    'supplement_id': spec['supplement_id'],
    'filename': spec['filename'],
    'expected_sha256': spec['sha256'],
    'actual_sha256': None,
    'status': 'not-provided',
    'benchmark_id': spec['benchmark_id'],
    'case_id': spec['case_id'],
    'record_count': 0,
    'member_count': 0,
    'data_member_sha256': None,
    'metadata_member_sha256': None,
    'figure_member_sha256': None,
    'evidence_scope': spec['evidence_scope'],
    'product_acceptance_eligible': False,
    'claim_status': 'not_accepted',
    'limitations': list(spec['limitations']),
    'errors': [],
  }
  if path is None:
    report['errors'] = ['validation supplement path was not supplied']
    return report
  ####
  check = verify_archive(
    {
      'archive_id': spec['supplement_id'],
      'filename': spec['filename'],
      'sha256': spec['sha256'],
    },
    path,
  )
  report.update({
    'actual_sha256': check.actual_sha256,
    'member_count': check.member_count,
    'errors': list(check.errors),
  })
  if check.status != 'verified':
    report['status'] = check.status
    return report
  ####
  try:
    with ZipFile(path) as archive:
      members = {
        'data_member': spec['data_member'],
        'metadata_member': spec['metadata_member'],
        'figure_member': spec['figure_member'],
      }
      contents: dict[str, bytes] = {}
      for key, member in members.items():
        if member not in archive.namelist():
          raise ValueError(f'registered supplement member is missing: {member}')
        ####
        contents[key] = archive.read(member)
      ####
    ####
    actual_member_digests = {
      key: hashlib.sha256(content).hexdigest()
      for key, content in contents.items()
    }
    digest_fields = {
      'data_member': 'data_member_sha256',
      'metadata_member': 'metadata_member_sha256',
      'figure_member': 'figure_member_sha256',
    }
    for member_key, digest_field in digest_fields.items():
      actual_digest = actual_member_digests[member_key]
      report[digest_field] = actual_digest
      if actual_digest != spec[digest_field]:
        raise ValueError(f'{member_key} SHA-256 does not match intake manifest')
      ####
    ####
    metadata = json.loads(contents['metadata_member'].decode('utf-8'))
    if (
      metadata.get('benchmark_id') != spec['benchmark_id']
      or metadata.get('case_id') != spec['case_id']
      or metadata.get('record_count') != spec['record_count']
    ):
      raise ValueError('supplement metadata identity or record count mismatch')
    ####
    primary_source = metadata.get('primary_source')
    if not isinstance(primary_source, dict) or (
      primary_source.get('source_pdf_sha256') != spec['source_pdf_sha256']
      or primary_source.get('source_figure_raster_sha256')
      != spec['figure_member_sha256']
    ):
      raise ValueError('supplement primary source digest mismatch')
    ####
    ground_pressure = metadata.get('ground_pressure_status')
    if not isinstance(ground_pressure, dict) or ground_pressure.get('status') != (
      'pending_primary_or_high_resolution_figure_acquisition'
    ):
      raise ValueError('supplement must retain the pending ground-pressure limitation')
    ####
    csv_text = contents['data_member'].decode('utf-8-sig')
    rows = list(csv.DictReader(io.StringIO(csv_text, newline='')))
    if len(rows) != spec['record_count']:
      raise ValueError(
        f"supplement expected {spec['record_count']} rows, found {len(rows)}"
      )
    ####
    if any(
      row.get('benchmark_id') != spec['benchmark_id']
      or row.get('case_id') != spec['case_id']
      for row in rows
    ):
      raise ValueError('supplement rows contain a mismatched benchmark or case')
    ####
    quality_counts: dict[str, int] = {}
    for row in rows:
      quality_flag = row.get('quality_flag')
      if not quality_flag:
        raise ValueError('supplement row is missing quality_flag')
      ####
      quality_counts[quality_flag] = quality_counts.get(quality_flag, 0) + 1
    ####
    if quality_counts != metadata.get('quality_flag_counts'):
      raise ValueError('supplement quality-flag counts do not match metadata')
    ####
    report.update({
      'status': 'verified-supporting-data-only',
      'record_count': len(rows),
      'quality_flag_counts': quality_counts,
      'product_acceptance_eligible': bool(
        spec['product_acceptance_eligible']
      ),
      'errors': [],
    })
  except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
    report['status'] = 'invalid-content'
    report['errors'] = [str(error)]
  ####
  return report
####


def _validate_provider_asset_digest(value: object, *, field_name: str) -> str:
  digest = str(value)
  if len(digest) != 64 or any(character not in '0123456789abcdef' for character in digest):
    raise ValueError(f'{field_name} must be a lowercase SHA-256 digest')
  ####
  return digest
####


def _load_provider_asset_manifest(path: Path) -> tuple[dict[str, str], ...]:
  """Load the strict, portable manifest that binds evidence IDs to files."""

  try:
    payload = json.loads(path.read_text(encoding='utf-8'))
  except (OSError, json.JSONDecodeError) as error:
    raise ValueError(f'could not read provider asset manifest from {path}: {error}') from error
  ####
  if not isinstance(payload, dict) or set(payload) != {'schema_id', 'assets'}:
    raise ValueError(
      'provider asset manifest must contain only schema_id and assets'
    )
  ####
  if payload.get('schema_id') != PROVIDER_BOUND_ASSET_MANIFEST_SCHEMA:
    raise ValueError('provider asset manifest has an unsupported schema_id')
  ####
  assets = payload.get('assets')
  if not isinstance(assets, list) or not all(isinstance(asset, dict) for asset in assets):
    raise ValueError('provider asset manifest assets must be a list of objects')
  ####
  records: list[dict[str, str]] = []
  identities: set[tuple[str, str, str]] = set()
  for index, asset in enumerate(assets):
    required = {'evidence_id', 'asset_id', 'asset_kind', 'relative_path', 'sha256'}
    if set(asset) != required:
      raise ValueError(
        f'provider asset manifest record {index} must contain only '
        f'{sorted(required)}'
      )
    ####
    evidence_id = str(asset['evidence_id'])
    asset_id = str(asset['asset_id'])
    asset_kind = str(asset['asset_kind'])
    relative_path = str(asset['relative_path'])
    if not evidence_id or not asset_id:
      raise ValueError('provider asset manifest identifiers must be non-empty')
    ####
    if asset_kind not in _PROVIDER_ASSET_KINDS:
      raise ValueError(
        f'provider asset manifest record {index} has unsupported asset_kind '
        f'{asset_kind!r}'
      )
    ####
    relative = Path(relative_path)
    if (
      not relative_path
      or relative.is_absolute()
      or '..' in relative.parts
      or relative == Path('.')
    ):
      raise ValueError(
        f'provider asset manifest record {index} relative_path must be a '
        'non-empty relative path without parent traversal'
      )
    ####
    identity = (evidence_id, asset_kind, asset_id)
    if identity in identities:
      raise ValueError(
        f'provider asset manifest contains duplicate binding {identity!r}'
      )
    ####
    identities.add(identity)
    records.append({
      'evidence_id': evidence_id,
      'asset_id': asset_id,
      'asset_kind': asset_kind,
      'relative_path': relative_path,
      'sha256': _validate_provider_asset_digest(
        asset['sha256'],
        field_name=f'assets[{index}].sha256',
      ),
    })
  ####
  return tuple(records)
####


def verify_provider_bound_evidence_assets(
  evidence_by_claim: Mapping[str, ProviderBoundComparisonEvidence],
  *,
  asset_root: Path,
  asset_manifest_path: Path,
) -> dict[str, Any]:
  """Verify every evidence digest against a portable asset manifest.

  The evidence envelope intentionally stores digests rather than machine-local
  paths.  This verifier is the release-facing bridge: the caller supplies a
  root directory and a manifest whose paths are relative to that root.  Every
  source asset, provider output, and operator manifest named by every evidence
  record must appear exactly once with the expected digest.  No path escapes
  the supplied root, and no accepted evidence is usable without this check.
  """

  if not isinstance(asset_root, Path):
    raise TypeError('asset_root must be a Path')
  ####
  records = _load_provider_asset_manifest(asset_manifest_path)
  expected: dict[tuple[str, str, str], str] = {}
  evidence_ids: set[str] = set()
  for claim_id, evidence in evidence_by_claim.items():
    if claim_id != evidence.claim_id:
      raise ValueError('provider-bound evidence mapping key must match claim_id')
    ####
    if evidence.evidence_id in evidence_ids:
      raise ValueError(f'duplicate provider-bound evidence_id {evidence.evidence_id!r}')
    ####
    evidence_ids.add(evidence.evidence_id)
    source_pairs = zip(
      evidence.source_asset_ids,
      evidence.source_asset_sha256,
      strict=True,
    )
    output_pairs = zip(
      evidence.provider_output_ids,
      evidence.provider_output_sha256,
      strict=True,
    )
    for asset_id, digest in source_pairs:
      expected[(evidence.evidence_id, 'source', asset_id)] = digest
    ####
    for asset_id, digest in output_pairs:
      expected[(evidence.evidence_id, 'provider_output', asset_id)] = digest
    ####
    expected[(evidence.evidence_id, 'operator_manifest', 'operator-manifest')] = (
      evidence.operator_manifest_sha256
    )
  ####
  actual_keys = {
    (record['evidence_id'], record['asset_kind'], record['asset_id'])
    for record in records
  }
  expected_keys = set(expected)
  missing = sorted(expected_keys - actual_keys)
  unexpected = sorted(actual_keys - expected_keys)
  if missing or unexpected:
    details = []
    if missing:
      details.append(f'missing bindings: {missing!r}')
    ####
    if unexpected:
      details.append(f'unexpected bindings: {unexpected!r}')
    ####
    raise ValueError('provider asset manifest bindings do not match evidence: ' + '; '.join(details))
  ####
  root = asset_root.resolve()
  verified: list[dict[str, str]] = []
  for record in records:
    path = (root / record['relative_path']).resolve()
    try:
      path.relative_to(root)
    except ValueError as error:
      raise ValueError(
        f'provider asset manifest path escapes asset_root: {record["relative_path"]!r}'
      ) from error
    ####
    if not path.is_file():
      raise ValueError(f'provider-bound asset file does not exist: {record["relative_path"]!r}')
    ####
    actual_digest = _sha256_file(path)
    expected_digest = expected[
      (record['evidence_id'], record['asset_kind'], record['asset_id'])
    ]
    if record['sha256'] != expected_digest:
      raise ValueError(
        f'provider asset manifest digest disagrees with evidence for '
        f'{record["evidence_id"]}:{record["asset_kind"]}:{record["asset_id"]}'
      )
    ####
    if actual_digest != expected_digest:
      raise ValueError(
        f'provider-bound asset digest mismatch for '
        f'{record["evidence_id"]}:{record["asset_kind"]}:{record["asset_id"]}'
      )
    ####
    verified.append({
      'evidence_id': record['evidence_id'],
      'asset_id': record['asset_id'],
      'asset_kind': record['asset_kind'],
      'relative_path': record['relative_path'],
      'sha256': actual_digest,
    })
  ####
  return {
    'schema_id': PROVIDER_BOUND_ASSET_MANIFEST_SCHEMA,
    'status': 'verified',
    'asset_count': len(verified),
    'evidence_count': len(evidence_by_claim),
    'assets': verified,
  }
####


def _summarize_csv(
    archive: ZipFile,
    relative_path: str,
    *,
    categorical_fields: tuple[str, ...] = (),
) -> dict[str, Any]:
  rows = _read_csv(archive, relative_path)
  columns = tuple(sorted(rows[0])) if rows else ()
  return {
    'relative_path': relative_path,
    'row_count': len(rows),
    'columns': list(columns),
    'categorical_values': {
      field: sorted({row.get(field, '') for row in rows})
      for field in categorical_fields
    },
    'uncertainty_fields': [field for field in columns if 'uncertainty' in field],
  }
####


def _summarize_metadata(metadata: Mapping[str, Any]) -> dict[str, Any]:
  source = metadata.get('source')
  source_summary = dict(source) if isinstance(source, dict) else {}
  for key in ('source_id', 'source_url', 'source_pdf_sha256'):
    if key in metadata:
      source_summary[key] = metadata[key]
    ####
  ####
  return {
    'benchmark_id': metadata.get('benchmark_id'),
    'source': source_summary,
    'evidence_limits': list(metadata.get('evidence_limits', ())),
    'validation_role': metadata.get('validation_role'),
  }
####


def summarize_corpus_observations(archive: ZipFile) -> dict[str, Any]:
  """Summarize available observation shapes without copying raw observations."""

  return {
    'CJ-UEJ-001': {
      'metadata': _summarize_metadata(_read_json(archive, 'data/cj_uej_001_metadata.json')),
      'profiles': _summarize_csv(
        archive,
        'data/cj_uej_001_profiles.csv',
        categorical_fields=('observable', 'measurement_kind', 'profile_id'),
      ),
      'mach_estimates': _summarize_csv(
        archive,
        'data/cj_uej_001_mach_estimates.csv',
        categorical_fields=('method', 'measurement_kind', 'profile_id'),
      ),
    },
    'RP-HOTWAKE-001': {
      'metadata': _summarize_metadata(_read_json(archive, 'data/rp_hotwake_001_metadata.json')),
      'mach_disk_relation': _summarize_csv(
        archive,
        'data/rp_hotwake_001_mach_disk_pressure_relation.csv',
        categorical_fields=('temporal_order_available', 'measurement_kind', 'run_id'),
      ),
      'frequency_features': _summarize_csv(
        archive,
        'data/rp_hotwake_001_frequency_features.csv',
        categorical_fields=('diagnostic', 'mode_name', 'symmetry'),
      ),
    },
    'RP-BSUV2-001': {
      'metadata': _summarize_metadata(_read_json(archive, 'data/rp_bsuv2_001_metadata.json')),
      'spectral_radiance': _summarize_csv(
        archive,
        'data/rp_bsuv2_001_uv_spectral_radiance.csv',
        categorical_fields=('measurement_kind', 'evidence_layer', 'quality_flag'),
      ),
    },
    'RP-EMAP-RAD-001': {
      'metadata': _summarize_metadata(_read_json(archive, 'data/rp_emap_rad_001_metadata.json')),
      'uvvis_relative_spectrum': _summarize_csv(
        archive,
        'data/rp_emap_rad_001_uvvis_relative_spectrum.csv',
        categorical_fields=('measurement_kind', 'evidence_layer'),
      ),
      'ftir_relative_envelopes': _summarize_csv(
        archive,
        'data/rp_emap_rad_001_ftir_relative_envelopes.csv',
        categorical_fields=('measurement_kind', 'evidence_layer'),
      ),
      'gardon_time_history': _summarize_csv(
        archive,
        'data/rp_emap_rad_001_gardon_time_history.csv',
        categorical_fields=('measurement_kind', 'evidence_layer'),
      ),
    },
    'RP-ALSI-001': {
      'metadata': _summarize_metadata(_read_json(archive, 'data/rp_alsi_001_metadata.json')),
      'thermal_comparison': _summarize_csv(
        archive,
        'data/rp_alsi_001_thermal_comparison.csv',
        categorical_fields=('measurement_kind', 'evidence_layer'),
      ),
    },
  }
####


def _local_provider_inventory() -> dict[str, Any]:
  visual = _run_visual_lane()
  signature = _run_signature_lane()
  optical = _run_optical_lane()
  fpa = _run_fpa_boundary()
  visual_channels = sorted({
    channel
    for provider in visual['provider_reports']
    for channel in provider['output_channels']
  })
  visual_feature_outputs = sorted({
    output
    for provider in visual['provider_reports']
    for output in provider.get('feature_outputs', ())
  })
  visual_diagnostic_feature_outputs = sorted({
    output
    for provider in visual['provider_reports']
    for output in provider.get('diagnostic_feature_outputs', ())
  })
  diagnostic_feature_series = [
    provider['diagnostic_feature_series']
    for provider in visual['provider_reports']
    if provider.get('diagnostic_feature_series') is not None
  ]
  return {
    'visual': {
      'lane_id': visual['lane_id'],
      'provider_ids': visual['provider_ids'],
      'output_channels': visual_channels,
      'feature_outputs': visual_feature_outputs,
      'diagnostic_feature_outputs': visual_diagnostic_feature_outputs,
      'diagnostic_feature_series': diagnostic_feature_series,
      'status': visual['status'],
      'local_geometry_invariants': visual['local_geometry_invariants'],
      'claim_ceiling': visual['claim_ceiling'],
    },
    'signature': {
      'lane_id': signature['lane_id'],
      'provider_id': signature['provider_id'],
      'output_units': signature['output_units'],
      'output_shape': signature['output_shape'],
      'status': signature['status'],
      'asset_source': signature['asset_source'],
      'asset_id': signature['asset_id'],
      'asset_sha256': signature['asset_sha256'],
      'local_contract_invariants': signature['local_contract_invariants'],
      'claim_ceiling': signature['claim_ceiling'],
      'measurement_space_operator_ids': signature['measurement_space_operators']['operator_ids'],
      'measurement_space_operator_status': signature['measurement_space_operators']['status'],
      'measurement_space_guard': signature['measurement_space_operators']['measurement_space_guard'],
      'wavelength_domain_m': [
        min(signature['wavelengths_m']),
        max(signature['wavelengths_m']),
      ],
      'measurement_probe': signature['measurement_probe'],
    },
    'optical': {
      'provider_ids': [optical['provider_id']],
      'output_units': SENSOR_SPACE_SPECTRAL_RADIANCE_UNITS,
      'status': optical['status'],
      'claim_ceiling': optical['claim_ceiling'],
      'analytic_transfer_passed': optical['analytic_slab_and_chord_passed'],
      'output_fields': [
        'source_spectral_radiance',
        'background_transmittance',
        'optical_depth',
      ],
      'wavelength_domain_m': [
        min(optical['wavelengths_m']),
        max(optical['wavelengths_m']),
      ],
      'measurement_probe': optical['measurement_probe'],
    },
    'curved_optical': {
      'provider_ids': ['plume.curved-gray-ray-transfer'],
      'product_id': RAY_PRODUCT,
      'status': 'local-analytic-provider-validation-pending',
      'claim_ceiling': 'Gray engineering transfer through conservative piecewise capsule supports only; no resolved curved-flow radiation or detector claim.',
      'required_external_evidence': [
        'curved-support path/operator comparison',
        'provider-bound observer and scenario asset',
        'external validation metric and uncertainty treatment',
      ],
    },
    'focal_plane_array': {
      'provider_ids': [],
      'status': fpa['status'],
      'claim_ceiling': fpa['claim_ceiling'],
    },
  }
####


def _read_spectral_curve(
    archive: ZipFile,
    relative_path: str,
    *,
    wavelength_field: str,
    wavelength_scale: float,
    value_field: str,
    measurement_space: SpectralMeasurementSpace,
    units: str,
    source_semantics: str,
) -> SpectralCurve:
  rows = _read_csv(archive, relative_path)
  wavelengths = tuple(float(row[wavelength_field]) * wavelength_scale for row in rows)
  values = tuple(float(row[value_field]) for row in rows)
  return SpectralCurve(
    wavelengths_m=wavelengths,
    values=values,
    measurement_space=measurement_space,
    units=units,
    source_semantics=source_semantics,
  )
####


def _not_executed(reason: str) -> dict[str, Any]:
  return {
    'status': 'not-executed',
    'reason': reason,
  }
####


def execute_visual_feature_probe(
    observations: Mapping[str, Any],
    providers: Mapping[str, Any],
) -> dict[str, Any]:
  """Record whether the visual Mach-disk feature contract can execute."""

  observed = observations['RP-HOTWAKE-001']['mach_disk_relation']
  available_outputs = sorted({
    *providers['visual'].get('output_channels', ()),
    *providers['visual'].get('feature_outputs', ()),
  })
  diagnostic_feature_series = list(
    providers['visual'].get('diagnostic_feature_series', ())
  )
  diagnostic_feature_outputs = sorted(set(
    providers['visual'].get('diagnostic_feature_outputs', ())
  ))
  required_outputs = ['mach_disk_position_m']
  missing_outputs = [output for output in required_outputs if output not in available_outputs]
  observed_columns = list(observed.get('columns', []))
  return {
    'operator_id': MACH_DISK_FEATURE_OPERATOR_ID,
    'comparison_operator_id': VISUAL_FEATURE_COMPARISON_OPERATOR_ID,
    'visual_feature_series_schema': VISUAL_FEATURE_SERIES_SCHEMA,
    'status': 'blocked-missing-provider-feature' if missing_outputs else 'not-executed-provider-sample-not-bound',
    'claim_status': 'not_accepted',
    'comparison_method': 'branch-aware-no-extrapolation',
    'available_provider_outputs': available_outputs,
    'diagnostic_provider_outputs': diagnostic_feature_outputs,
    'required_provider_outputs': required_outputs,
    'missing_provider_outputs': missing_outputs,
    'observed_point_count': observed.get('row_count', 0),
    'observed_columns': observed_columns,
    'observed_branch_id_field_present': 'branch_id' in observed_columns,
    'diagnostic_provider_feature_series': diagnostic_feature_series,
    'required_series_metadata': [
      'feature_id',
      'coordinate_id_and_unit',
      'feature_unit',
      'source_id_and_digest',
      'scenario_id',
      'coordinate_frame_id',
      'measurement_space',
      'operator_id',
      'validity_mask',
      'branch_ids_for_hysteretic_features',
      'one_sigma_uncertainty_when_available',
    ],
    'uncertainty_policy': (
      'report uncertainty coverage and normalized residuals when both series '
      'supply nonzero one-sigma uncertainties; never treat missing uncertainty '
      'as zero'
    ),
    'reason': (
      'the available centerline-compression endpoint is diagnostic-only and '
      'does not supply a physical Mach-disk position'
      if missing_outputs and diagnostic_feature_outputs else
      'current visual providers do not emit a physical Mach-disk position'
      if missing_outputs else
      'diagnostic model feature series is available, but it is not bound to the '
      'provider-specific observed scenario, branch crosswalk, and external '
      'measurement semantics'
    ),
  }
####


def execute_spectral_shape_probes(path: Path, providers: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
  """Run domain/shape diagnostics against recovered spectral curves.

  These probes use the current synthetic provider fixtures only to expose
  coverage and metric behavior.  They never change a comparison's blocked or
  claim-status fields and therefore cannot promote a scenario-mismatched
  fixture into external validation.
  """

  with ZipFile(path) as archive:
    bsuv2 = _read_spectral_curve(
      archive,
      'data/rp_bsuv2_001_uv_spectral_radiance.csv',
      wavelength_field='wavelength_um',
      wavelength_scale=1.0e-6,
      value_field='spectral_radiance_w_m2_sr_m',
      measurement_space=SpectralMeasurementSpace.SENSOR_SPACE_RADIANCE,
      units=SENSOR_SPACE_SPECTRAL_RADIANCE_UNITS,
      source_semantics='digitized published sensor-space LOS/FOV radiance markers',
    )
    uvvis = _read_spectral_curve(
      archive,
      'data/rp_emap_rad_001_uvvis_relative_spectrum.csv',
      wavelength_field='wavelength_nm',
      wavelength_scale=1.0e-9,
      value_field='relative_intensity_recommended',
      measurement_space=SpectralMeasurementSpace.RELATIVE_SHAPE,
      units=RELATIVE_SPECTRAL_SHAPE_UNITS,
      source_semantics='digitized published relative UV-visible spectral shape',
    )
    ftir = _read_spectral_curve(
      archive,
      'data/rp_emap_rad_001_ftir_relative_envelopes.csv',
      wavelength_field='wavelength_nm',
      wavelength_scale=1.0e-9,
      value_field='relative_intensity_recommended',
      measurement_space=SpectralMeasurementSpace.RELATIVE_SHAPE,
      units=RELATIVE_SPECTRAL_SHAPE_UNITS,
      source_semantics='digitized published relative FTIR spectral envelope',
    )
  ####
  signature_probe = providers['signature']['measurement_probe']
  optical_probe = providers['optical']['measurement_probe']
  signature_model = SpectralCurve(
    wavelengths_m=tuple(signature_probe['wavelengths_m']),
    values=tuple(signature_probe['spectral_radiant_intensity_w_sr_m']),
    measurement_space=SpectralMeasurementSpace.INTRINSIC_RADIANT_INTENSITY,
    units=INTRINSIC_SPECTRAL_RADIANT_INTENSITY_UNITS,
    source_semantics='synthetic signature-table provider output',
  )
  optical_model = SpectralCurve(
    wavelengths_m=tuple(optical_probe['wavelengths_m']),
    values=tuple(optical_probe['source_spectral_radiance_w_m2_sr_m']),
    measurement_space=SpectralMeasurementSpace.SENSOR_SPACE_RADIANCE,
    units=SENSOR_SPACE_SPECTRAL_RADIANCE_UNITS,
    source_semantics='synthetic gray-ray source spectral radiance before FOV reduction',
  )

  def run(model: SpectralCurve, observed: SpectralCurve) -> dict[str, Any]:
    result = compare_declared_peak_normalized_spectral_shape(model, observed)
    return asdict(result)
  ####

  return {
    'VIS-MVP-A-061': _not_executed(
      'visual Mach-disk feature extraction is not a spectral-shape comparison',
    ),
    'SIG-MVP-A-043': run(
      signature_model,
      bsuv2,
    ),
    'SIG-MVP-A-064': run(
      signature_model,
      uvvis,
    ),
    'SIG-MVP-A-066': run(
      signature_model,
      ftir,
    ),
    'SIG-MVP-A-073': _not_executed(
      'ALSI corpus record is a band-integrated thermal table without a spectral curve',
    ),
    'RAY-MVP-A-044': run(optical_model, bsuv2),
    'RAY-MVP-A-065': run(optical_model, uvvis),
    'RAY-MVP-A-067': run(optical_model, ftir),
    'RAY-MVP-A-068': _not_executed(
      'Gardon corpus record is a time history without a spectral curve',
    ),
    'RAY-MVP-A-074': _not_executed(
      'ALSI corpus record is a band-integrated thermal table without a spectral curve',
    ),
  }
####


def _comparison(
    *,
    comparison_id: str,
    product_id: str,
    provider_ids: list[str],
    benchmark_id: str,
    alignment_id: str,
    measurement_operator_id: str,
    measurement_space: str,
    metric_ids: list[str],
    observed_data: Mapping[str, Any],
    available_provider_outputs: list[str],
    required_provider_outputs: list[str],
    blockers: list[str],
) -> dict[str, Any]:
  return {
    'comparison_id': comparison_id,
    'product_id': product_id,
    'provider_ids': provider_ids,
    'benchmark_id': benchmark_id,
    'alignment_id': alignment_id,
    'measurement_operator_id': measurement_operator_id,
    'required_measurement_space': measurement_space,
    'metric_ids': metric_ids,
    'observed_data': dict(observed_data),
    'available_provider_outputs': available_provider_outputs,
    'required_provider_outputs': required_provider_outputs,
    'comparison_status': 'blocked',
    'claim_status': 'not_accepted',
    'evidence_status': ComparisonEvidenceStatus.BLOCKED.value,
    'provider_bound_evidence': None,
    'blockers': blockers,
  }
####


def build_comparison_plan(
    *,
    observations: Mapping[str, Any],
    providers: Mapping[str, Any],
    operator_crosswalk_status: str,
    operator_executions: Mapping[str, Mapping[str, Any]] | None = None,
    provider_bound_evidence: Mapping[str, ProviderBoundComparisonEvidence] | None = None,
) -> list[dict[str, Any]]:
  """Build explicit comparison blockers without guessing operator aliases."""

  crosswalk_blocker = (
    'external measurement-operator namespace is not reconciled with the committed registry'
    if operator_crosswalk_status not in {'reconciled', 'complete-scoped'}
    else None
  )
  visual_ids = list(providers['visual']['provider_ids'])
  visual_outputs = list(providers['visual']['output_channels'])
  signature_id = providers['signature']['provider_id']
  signature_outputs = ['spectral_radiant_intensity']
  ray_ids = list(providers['optical']['provider_ids'])
  ray_outputs = list(providers['optical']['output_fields'])
  fpa_ids = list(providers.get('focal_plane_array', {}).get('provider_ids', []))
  fpa_observation = observations.get('FPA-COUNT-OBS-001', {})
  if not isinstance(fpa_observation, dict):
    raise ValueError('FPA count observation summary must be an object')
  ####
  fpa_benchmark = fpa_observation.get('benchmark_id')
  fpa_blockers = [
    'calibrated resolved radiance, camera, detector, and digitization lineage are required',
    'held-out measured ADC counts and an accepted count-space comparison are required',
  ]
  if not fpa_ids:
    fpa_blockers.append('no eligible FPA provider is registered')
  ####
  if not isinstance(fpa_benchmark, str) or not fpa_benchmark:
    fpa_benchmark = 'unassigned-fpa-count-benchmark'
    fpa_blockers.append('no calibrated FPA count benchmark is admitted')
  ####
  visual_blockers = [
    'current visual providers emit display channels only; no mach_disk_position observable is produced',
    'the bounded construction endpoint is not a physical Mach-disk endpoint',
    'the external relation is an unordered hysteretic point cloud and requires branch-aware operator semantics',
  ]
  if crosswalk_blocker is not None:
    visual_blockers.append(crosswalk_blocker)
  ####
  comparisons = [
    _comparison(
      comparison_id='VIS-MVP-A-061',
      product_id=VISUAL_PRODUCT,
      provider_ids=visual_ids,
      benchmark_id='RP-HOTWAKE-001',
      alignment_id='MVP-A-061',
      measurement_operator_id='operator.extract.sectioned_tube_mach_disk_position',
      measurement_space='physical-geometry',
      metric_ids=['metric.geometry.mach_disk_position_rmse'],
      observed_data=observations['RP-HOTWAKE-001']['mach_disk_relation'],
      available_provider_outputs=visual_outputs,
      required_provider_outputs=['mach_disk_position_m'],
      blockers=visual_blockers,
    ),
    _comparison(
      comparison_id='SIG-MVP-A-043',
      product_id=SIGNATURE_PRODUCT,
      provider_ids=[signature_id],
      benchmark_id='RP-BSUV2-001',
      alignment_id='MVP-A-043',
      measurement_operator_id='operator.sensor.bsuv2_los_fov',
      measurement_space='sensor-space-radiance',
      metric_ids=['metric.signature.log_spectral_rmse'],
      observed_data=observations['RP-BSUV2-001']['spectral_radiance'],
      available_provider_outputs=signature_outputs,
      required_provider_outputs=['bsuv2_los_fov_sensor_space_radiance'],
      blockers=[
        'the provider asset is a synthetic table fixture, not the BSUV2 operating point',
        'generic LOS/FOV and path-transfer operators are implemented, but the signature-table provider is not bound to the BSUV2 observer, source, or detector scenario',
        'the corpus contains 13 digitized sensor-space markers, not intrinsic J_lambda truth',
        *([crosswalk_blocker] if crosswalk_blocker is not None else []),
      ],
    ),
    _comparison(
      comparison_id='SIG-MVP-A-064',
      product_id=SIGNATURE_PRODUCT,
      provider_ids=[signature_id],
      benchmark_id='RP-EMAP-RAD-001',
      alignment_id='MVP-A-064',
      measurement_operator_id='operator.spectrum.peak_normalize_after_sensor_sampling',
      measurement_space='relative-shape',
      metric_ids=['metric.signature.relative_shape_rmse', 'metric.signature.band_location_error'],
      observed_data=observations['RP-EMAP-RAD-001']['uvvis_relative_spectrum'],
      available_provider_outputs=signature_outputs,
      required_provider_outputs=['sensor_sampled_peak_normalized_spectral_shape'],
      blockers=[
        'the provider has no corpus-backed EMAP source asset or operating point',
        'the local spectral sampling and peak-normalization operators do not provide a corpus-backed EMAP source asset or operating point',
        'normalized spectral shape cannot validate the provider absolute-radiance claim',
        *([crosswalk_blocker] if crosswalk_blocker is not None else []),
      ],
    ),
    _comparison(
      comparison_id='SIG-MVP-A-066',
      product_id=SIGNATURE_PRODUCT,
      provider_ids=[signature_id],
      benchmark_id='RP-EMAP-RAD-001',
      alignment_id='MVP-A-066',
      measurement_operator_id='operator.spectrum.peak_normalize_after_sensor_sampling',
      measurement_space='relative-shape',
      metric_ids=['metric.signature.relative_shape_rmse', 'metric.signature.band_location_error'],
      observed_data=observations['RP-EMAP-RAD-001']['ftir_relative_envelopes'],
      available_provider_outputs=signature_outputs,
      required_provider_outputs=['sensor_sampled_peak_normalized_spectral_shape'],
      blockers=[
        'the provider has no corpus-backed EMAP FTIR source asset or operating point',
        'the local spectral sampling and peak-normalization operators do not provide the FTIR measurement volume or relative-calibration provenance',
        'the FTIR product is a raster envelope and cannot validate absolute intrinsic J_lambda',
        *([crosswalk_blocker] if crosswalk_blocker is not None else []),
      ],
    ),
    _comparison(
      comparison_id='SIG-MVP-A-073',
      product_id=SIGNATURE_PRODUCT,
      provider_ids=[signature_id],
      benchmark_id='RP-ALSI-001',
      alignment_id='MVP-A-073',
      measurement_operator_id='operator.sensor.alsi_thermal_band',
      measurement_space='band-integrated-radiance',
      metric_ids=['metric.signature.band_power_relative_error', 'metric.signature.composition_trend'],
      observed_data=observations['RP-ALSI-001']['thermal_comparison'],
      available_provider_outputs=signature_outputs,
      required_provider_outputs=['band_integrated_radiance', 'formulation_sweep'],
      blockers=[
        'the signature contract emits wavelength-resolved intensity, not the ALSI band-integrated observable',
        'generic bandpass integration is implemented, but no ALSI detector-response asset or formulation-sweep provider input is available',
        *([crosswalk_blocker] if crosswalk_blocker is not None else []),
      ],
    ),
    _comparison(
      comparison_id='RAY-MVP-A-044',
      product_id=RAY_PRODUCT,
      provider_ids=ray_ids,
      benchmark_id='RP-BSUV2-001',
      alignment_id='MVP-A-044',
      measurement_operator_id='operator.sensor.bsuv2_los_fov',
      measurement_space='sensor-space-radiance',
      metric_ids=['metric.ray.sensor_space_log_rmse'],
      observed_data=observations['RP-BSUV2-001']['spectral_radiance'],
      available_provider_outputs=ray_outputs,
      required_provider_outputs=['bsuv2_los_fov_sensor_space_radiance'],
      blockers=[
        'generic LOS/FOV and path-transfer operators are implemented, but the gray provider has no BSUV2 plume field, observer, or calibrated detector scenario',
        'the external observable combines source, path, and sensor effects; the current provider only supplies homogeneous support transfer',
        *([crosswalk_blocker] if crosswalk_blocker is not None else []),
      ],
    ),
    _comparison(
      comparison_id='RAY-MVP-A-065',
      product_id=RAY_PRODUCT,
      provider_ids=ray_ids,
      benchmark_id='RP-EMAP-RAD-001',
      alignment_id='MVP-A-065',
      measurement_operator_id='operator.spectrum.peak_normalize_after_los_transfer',
      measurement_space='relative-shape',
      metric_ids=['metric.ray.relative_spectral_shape_rmse'],
      observed_data=observations['RP-EMAP-RAD-001']['uvvis_relative_spectrum'],
      available_provider_outputs=ray_outputs,
      required_provider_outputs=['line_of_sight_peak_normalized_spectral_shape'],
      blockers=[
        'the provider has no EMAP field or path-extinction scenario; generic LOS/FOV, path-transfer, spectral sampling, and peak-normalization helpers cannot create the missing provider-bound field',
        'the corpus records a normalized source-plus-path shape, not independent source radiance and transmittance',
        *([crosswalk_blocker] if crosswalk_blocker is not None else []),
      ],
    ),
    _comparison(
      comparison_id='RAY-MVP-A-067',
      product_id=RAY_PRODUCT,
      provider_ids=ray_ids,
      benchmark_id='RP-EMAP-RAD-001',
      alignment_id='MVP-A-067',
      measurement_operator_id='operator.spectrum.peak_normalize_after_los_transfer',
      measurement_space='relative-shape',
      metric_ids=['metric.ray.relative_spectral_shape_rmse'],
      observed_data=observations['RP-EMAP-RAD-001']['ftir_relative_envelopes'],
      available_provider_outputs=ray_outputs,
      required_provider_outputs=['line_of_sight_peak_normalized_spectral_shape'],
      blockers=[
        'the gray provider has no EMAP field, path-extinction scenario, or FTIR measurement-volume model; generic LOS/FOV and path-transfer helpers cannot create those provider-bound inputs',
        'the FTIR product is a raster envelope and does not separately identify source radiance and transmittance',
        *([crosswalk_blocker] if crosswalk_blocker is not None else []),
      ],
    ),
    _comparison(
      comparison_id='RAY-MVP-A-068',
      product_id=RAY_PRODUCT,
      provider_ids=ray_ids,
      benchmark_id='RP-EMAP-RAD-001',
      alignment_id='MVP-A-068',
      measurement_operator_id='operator.surface.gardon_band_integral',
      measurement_space='surface-band-flux',
      metric_ids=['metric.ray.surface_flux_log_rmse'],
      observed_data=observations['RP-EMAP-RAD-001']['gardon_time_history'],
      available_provider_outputs=ray_outputs,
      required_provider_outputs=['surface_detector_band_integrated_flux_time_history'],
      blockers=[
        'the gray provider has no time-dependent source state, surface pose, detector response, or conjugate thermal model',
        'generic bandpass integration is available, but no time-dependent surface pose, Gardon response, or surface-flux provider is implemented',
        'the corpus trace is a digitized published display and is not a per-ray source-radiance truth set',
        *([crosswalk_blocker] if crosswalk_blocker is not None else []),
      ],
    ),
    _comparison(
      comparison_id='RAY-MVP-A-074',
      product_id=RAY_PRODUCT,
      provider_ids=ray_ids,
      benchmark_id='RP-ALSI-001',
      alignment_id='MVP-A-074',
      measurement_operator_id='operator.image.integrate_alsi_band_and_area',
      measurement_space='band-integrated-projected-power',
      metric_ids=['metric.ray.band_radiance_relative_error'],
      observed_data=observations['RP-ALSI-001']['thermal_comparison'],
      available_provider_outputs=ray_outputs,
      required_provider_outputs=['alsi_band_integrated_radiance_and_projected_power'],
      blockers=[
        'generic bandpass integration is available, but no ALSI detector response, image integration, or projected-area scenario operator is implemented',
        'the thermal corpus is band-integrated and is not a per-ray source-spectrum truth set',
        *([crosswalk_blocker] if crosswalk_blocker is not None else []),
      ],
    ),
  ]
  comparisons.append(_comparison(
    comparison_id='FPA-COUNT-OBS-001',
    product_id=FPA_PRODUCT,
    provider_ids=fpa_ids,
    benchmark_id=fpa_benchmark,
    alignment_id='FPA-COUNT-OBS-001',
    measurement_operator_id=FPA_COUNT_COMPARISON_OPERATOR_ID,
    measurement_space='adc-count-image',
    metric_ids=['metric.fpa.count_rmse'],
    observed_data=fpa_observation,
    available_provider_outputs=[],
    required_provider_outputs=['calibrated_expected_adc_counts'],
    blockers=fpa_blockers,
  ))
  if operator_executions is not None:
    for comparison in comparisons:
      execution = operator_executions.get(comparison['comparison_id'])
      if execution is not None:
        comparison['operator_execution'] = dict(execution)
      ####
    ####
  ####
  evidence_by_comparison = {} if provider_bound_evidence is None else dict(provider_bound_evidence)
  comparison_ids = {str(comparison['comparison_id']) for comparison in comparisons}
  unknown_evidence_ids = set(evidence_by_comparison) - comparison_ids
  if unknown_evidence_ids:
    raise ValueError(
      'provider-bound evidence contains unknown comparison IDs: '
      + ', '.join(sorted(unknown_evidence_ids))
    )
  ####
  for comparison in comparisons:
    evidence = evidence_by_comparison.get(str(comparison['comparison_id']))
    if evidence is None:
      continue
    ####
    if evidence.claim_id != comparison['comparison_id']:
      raise ValueError(
        'provider-bound evidence claim_id must match comparison_id'
      )
    ####
    if evidence.provider_id not in comparison['provider_ids']:
      raise ValueError(
        'provider-bound evidence provider_id must match a comparison provider'
      )
    ####
    for field_name in ('product_id', 'benchmark_id', 'measurement_operator_id'):
      evidence_field = (
        'external_operator_id' if field_name == 'measurement_operator_id'
        else field_name
      )
      if getattr(evidence, evidence_field) != comparison[field_name]:
        raise ValueError(
          f'provider-bound evidence {evidence_field} must match comparison {field_name}'
        )
      ####
    ####
    if not set(comparison['metric_ids']) <= set(evidence.metric_ids):
      raise ValueError(
        'provider-bound evidence must include every comparison metric'
      )
    ####
    if (
      evidence.status is ComparisonEvidenceStatus.ACCEPTED
      and operator_crosswalk_status != 'complete-scoped'
    ):
      raise ValueError(
        'accepted provider-bound evidence requires a complete-scoped operator crosswalk'
      )
    ####
    comparison['evidence_status'] = evidence.status.value
    comparison['provider_bound_evidence'] = evidence.model_dump(mode='json')
    if evidence.status is ComparisonEvidenceStatus.ACCEPTED:
      if evidence.measurement_space != comparison['required_measurement_space']:
        raise ValueError(
          'accepted provider-bound evidence measurement_space must match '
          f"comparison {comparison['comparison_id']} requirement "
          f"{comparison['required_measurement_space']!r}"
        )
      ####
      if comparison['product_id'] == FPA_PRODUCT:
        observed = comparison['observed_data']
        digest = observed.get('source_data_sha256')
        observation_digest = observed.get('observation_sha256')
        if (
          observed.get('benchmark_id') != evidence.benchmark_id
          or not isinstance(digest, str)
          or digest not in evidence.source_asset_sha256
          or not isinstance(observation_digest, str)
          or observation_digest not in evidence.source_asset_sha256
          or type(observed.get('comparable_pixel_count')) is not int
          or observed['comparable_pixel_count'] <= 0
        ):
          raise ValueError('accepted FPA evidence must bind the measured count benchmark and source digest and observation')
        ####
      ####
      comparison['comparison_status'] = 'accepted'
      comparison['claim_status'] = 'accepted'
    elif evidence.status is ComparisonEvidenceStatus.DIAGNOSTIC:
      comparison['comparison_status'] = 'diagnostic'
    ####
  ####
  return comparisons
####


def build_unimplemented_boundaries(providers: Mapping[str, Any]) -> list[dict[str, Any]]:
  """Keep downstream product boundaries explicit in the same validation record."""

  curved_optical = providers.get('curved_optical', {
    'provider_ids': ['plume.curved-gray-ray-transfer'],
    'required_external_evidence': ['curved-support path/operator comparison'],
  })
  return [
    {
      'product_id': RAY_PRODUCT,
      'provider_ids': list(providers['optical']['provider_ids']),
      'status': 'external-validation-pending' if providers['optical']['provider_ids'] else 'blocked_no_provider',
      'claim_status': 'not_accepted',
      'required_prerequisites': [
        'source radiance and transmittance separation',
        'provider-bound sensor-space comparison scenario and accepted metrics',
      ],
    },
    {
      'product_id': RAY_PRODUCT,
      'provider_ids': list(curved_optical['provider_ids']),
      'status': 'external-validation-pending',
      'claim_status': 'not_accepted',
      'required_prerequisites': list(curved_optical['required_external_evidence']),
    },
    {
      'product_id': 'plume.image.spectral-radiance@1',
      'provider_ids': list(providers['focal_plane_array']['provider_ids']),
      'status': 'blocked_upstream_ray_and_external_detector',
      'claim_status': 'not_accepted',
      'required_prerequisites': [
        RAY_PRODUCT,
        'camera and optics model',
        'op.sensor.fpa-pixel-detector expected-electron adapter',
        'op.sensor.fpa-digitization deterministic expected-ADC adapter',
        'external detector calibration, measured-count, and detection policy',
      ],
    },
  ]
####


def build_provider_comparison_preflight(
  path: Path,
  *,
  alignment_path: Path | None = None,
  validation_supplement_path: Path | None = None,
  provider_bound_evidence_path: Path | None = None,
  provider_asset_root: Path | None = None,
  provider_asset_manifest_path: Path | None = None,
  fpa_observation_path: Path | None = None,
) -> dict[str, Any]:
  """Validate the archive, probe current providers, and record blocked gates."""

  corpus_report = preflight_corpus(path)
  archive_summary = {
    key: value for key, value in corpus_report.get('archive', {}).items()
    if key != 'path'
  }
  alignment_summary = _alignment_archive_summary(alignment_path)
  supplement_summary = _validation_supplement_summary(
    validation_supplement_path
  )
  report: dict[str, Any] = {
    'report_id': 'exhaust-plume-provider-comparison-preflight-v1',
    'archive': archive_summary,
    'alignment_archive': alignment_summary,
    'validation_supplements': [supplement_summary],
    'corpus_status': corpus_report['status'],
    'operator_reconciliation': corpus_report.get('operator_reconciliation', {}),
    'provider_bound_evidence_schema': PROVIDER_BOUND_EVIDENCE_SCHEMA,
    'provider_bound_evidence_source': _provider_bound_evidence_source_label(
      provider_bound_evidence_path
    ),
    'provider_bound_asset_manifest_source': _provider_bound_evidence_source_label(
      provider_asset_manifest_path
    ),
    'provider_bound_asset_verification': {
      'status': 'not-required',
      'reason': 'no provider-bound evidence handoff was supplied',
    },
    'release_ready': False,
  }
  if corpus_report['status'] != 'preflight-valid-pending-release-gates':
    report.update({
      'status': 'blocked-invalid-corpus',
      'errors': corpus_report.get('errors', []),
      'comparisons': [],
      'release_blockers': ['recovered corpus did not pass the structural preflight'],
    })
    return report
  ####

  provider_bound_evidence: dict[str, ProviderBoundComparisonEvidence] | None = None
  if provider_bound_evidence_path is not None:
    try:
      provider_bound_evidence = load_provider_bound_evidence(
        provider_bound_evidence_path
      )
    except ValueError as error:
      report.update({
        'status': 'blocked-invalid-provider-evidence',
        'errors': [str(error)],
        'comparisons': [],
        'release_blockers': [
          'provider-bound evidence handoff failed strict schema validation',
        ],
      })
      return report
    ####
    accepted_evidence = tuple(
      evidence
      for evidence in provider_bound_evidence.values()
      if evidence.status is ComparisonEvidenceStatus.ACCEPTED
    )
    if accepted_evidence and (
      provider_asset_root is None or provider_asset_manifest_path is None
    ):
      report.update({
        'status': 'blocked-invalid-provider-evidence',
        'errors': [
          'accepted provider-bound evidence requires both '
          '--provider-asset-root and --provider-asset-manifest so every '
          'source, provider output, and operator manifest digest can be verified',
        ],
        'comparisons': [],
        'release_blockers': [
          'accepted provider-bound evidence was supplied without a verified asset manifest',
        ],
        'provider_bound_asset_verification': {
          'status': 'blocked',
          'reason': 'accepted evidence requires content-addressed asset verification',
        },
      })
      return report
    ####
    if (provider_asset_root is None) != (provider_asset_manifest_path is None):
      report.update({
        'status': 'blocked-invalid-provider-evidence',
        'errors': [
          '--provider-asset-root and --provider-asset-manifest must be supplied together',
        ],
        'comparisons': [],
        'release_blockers': [
          'provider-bound asset verification arguments were incomplete',
        ],
      })
      return report
    ####
    if provider_asset_root is not None and provider_asset_manifest_path is not None:
      try:
        report['provider_bound_asset_verification'] = (
          verify_provider_bound_evidence_assets(
            provider_bound_evidence,
            asset_root=provider_asset_root,
            asset_manifest_path=provider_asset_manifest_path,
          )
        )
      except (OSError, TypeError, ValueError) as error:
        report.update({
          'status': 'blocked-invalid-provider-evidence',
          'errors': [str(error)],
          'comparisons': [],
          'release_blockers': [
            'provider-bound asset manifest or digest verification failed',
          ],
          'provider_bound_asset_verification': {
            'status': 'blocked',
            'reason': str(error),
          },
        })
        return report
      ####
    ####
  elif provider_asset_root is not None or provider_asset_manifest_path is not None:
    report.update({
      'status': 'blocked-invalid-provider-evidence',
      'errors': [
        'provider asset verification arguments require --provider-bound-evidence',
      ],
      'comparisons': [],
      'release_blockers': [
        'provider-bound asset verification was supplied without evidence records',
      ],
    })
    return report
  ####

  with ZipFile(path) as archive:
    observations = summarize_corpus_observations(archive)
  ####
  if fpa_observation_path is not None:
    try:
      observations['FPA-COUNT-OBS-001'] = load_fpa_count_observation(fpa_observation_path)
    except (OSError, ValueError) as error:
      report.update({
        'status': 'blocked-invalid-fpa-observation',
        'errors': [str(error)],
        'comparisons': [],
        'release_blockers': ['FPA observation failed strict schema validation or could not be read'],
      })
      return report
    ####
  ####
  providers = _local_provider_inventory()
  operator_status = corpus_report['operator_reconciliation'].get(
    'semantic_crosswalk_status',
    corpus_report['operator_reconciliation']['crosswalk_status'],
  )
  operator_executions = execute_spectral_shape_probes(path, providers)
  visual_feature_execution = execute_visual_feature_probe(observations, providers)
  operator_executions['VIS-MVP-A-061'] = visual_feature_execution
  comparisons = build_comparison_plan(
    observations=observations,
    providers=providers,
    operator_crosswalk_status=operator_status,
    operator_executions=operator_executions,
    provider_bound_evidence=provider_bound_evidence,
  )
  unaccepted_comparisons = [
    comparison for comparison in comparisons
    if comparison['claim_status'] != 'accepted'
  ]
  report.update({
    'status': 'comparisons-recorded-pending-provider-bindings',
    'providers': providers,
    'corpus_observations': observations,
    'operator_executions': operator_executions,
    'visual_feature_operator': visual_feature_execution,
    'comparisons': comparisons,
    'unimplemented_product_boundaries': build_unimplemented_boundaries(providers),
    'release_blockers': [
      *(['external operator semantic crosswalk is incomplete'] if operator_status != 'complete-scoped' else []),
      *([
        'provider-specific external comparisons remain unaccepted because provider-bound measurement-space outputs, physical scenario assets, or accepted product-specific measurement-operator mappings are still missing'
      ] if unaccepted_comparisons else []),
      'separately named MVP alignment archive is not yet verified'
      if alignment_summary['status'] != 'verified' else None,
    ],
  })
  report['release_blockers'] = [
    item for item in report['release_blockers'] if item is not None
  ]
  if report['provider_bound_asset_verification']['status'] != 'verified':
    report['release_blockers'].append('provider-bound assets have not been verified')
  ####
  report['release_ready'] = not report['release_blockers'] and bool(comparisons)
  if report['release_ready']:
    report['status'] = 'comparisons-accepted'
  ####
  return report
####


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--corpus', required=True, type=Path)
  parser.add_argument(
    '--alignment',
    type=Path,
    help='optional path to plume_mvp_validation_alignment_v1.zip',
  )
  parser.add_argument(
    '--validation-supplement',
    type=Path,
    help=(
      'optional path to a registered supporting validation supplement ZIP; '
      'verification does not accept any plume product claim'
    ),
  )
  parser.add_argument(
    '--provider-bound-evidence',
    type=Path,
    help=(
      'optional strict JSON evidence handoff using '
      f'{PROVIDER_BOUND_EVIDENCE_SCHEMA}'
    ),
  )
  parser.add_argument(
    '--provider-asset-root',
    type=Path,
    help=(
      'root directory for files referenced by accepted provider-bound '
      'evidence; must be supplied with --provider-asset-manifest'
    ),
  )
  parser.add_argument(
    '--provider-asset-manifest',
    type=Path,
    help=(
      'strict content-addressed asset manifest using '
      f'{PROVIDER_BOUND_ASSET_MANIFEST_SCHEMA}'
    ),
  )
  parser.add_argument('--output', type=Path)
  parser.add_argument('--fpa-observation', type=Path, help='typed calibrated FPA count observation JSON')
  parser.add_argument(
    '--require-ready', action='store_true',
    help='fail unless external comparison release readiness has been established',
  )
  args = parser.parse_args(argv)
  if args.output is not None:
    destination = args.output.resolve()
    inputs = (args.corpus, args.alignment, args.validation_supplement, args.provider_bound_evidence,
              args.provider_asset_manifest, args.fpa_observation)
    if args.provider_asset_root is not None and destination.is_relative_to(args.provider_asset_root.resolve()):
      parser.error('--output must be outside the provider asset directory')
    ####
    for source in inputs:
      if source is not None and (destination == source.resolve() or (
        destination.exists() and source.exists() and destination.samefile(source)
      )):
        parser.error('--output would overwrite an evidence input')
      ####
    ####
  ####
  report = build_provider_comparison_preflight(
    args.corpus,
    alignment_path=args.alignment,
    validation_supplement_path=args.validation_supplement,
    provider_bound_evidence_path=args.provider_bound_evidence,
    provider_asset_root=args.provider_asset_root,
    provider_asset_manifest_path=args.provider_asset_manifest,
    fpa_observation_path=args.fpa_observation,
  )
  serialized = json.dumps(report, indent=2, sort_keys=True) + '\n'
  if args.output is not None:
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
  if args.require_ready and report.get('release_ready') is not True:
    return 1
  ####
  return 0 if report['status'] in {
    'comparisons-recorded-pending-provider-bindings', 'comparisons-accepted',
  } else 1
####


if __name__ == '__main__':
  raise SystemExit(main())
####
