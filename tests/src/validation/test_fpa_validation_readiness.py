from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from scripts.verify_fpa_validation import build_fpa_validation_readiness_report
from scripts.verify_validation_corpus import MANIFEST_ID, REQUIRED_ARCHIVES


def _zip(path: Path, members: tuple[str, ...]) -> str:
  with ZipFile(path, 'w') as archive:
    for member in members:
      archive.writestr(member, 'fixture')
    ####
  ####
  digest = sha256(path.read_bytes()).hexdigest()
  return digest
####


def _manifest(path: Path, corpus: Path, alignment: Path) -> None:
  path.write_text(json.dumps({
    'manifest_id': MANIFEST_ID,
    'validation_supplements': [],
    'archives': [
      {
        'archive_id': REQUIRED_ARCHIVES[0][0],
        'filename': REQUIRED_ARCHIVES[0][1],
        'sha256': sha256(corpus.read_bytes()).hexdigest(),
        'retrieval': {'status': 'synthetic-test-fixture'},
      },
      {
        'archive_id': REQUIRED_ARCHIVES[1][0],
        'filename': REQUIRED_ARCHIVES[1][1],
        'sha256': sha256(alignment.read_bytes()).hexdigest(),
        'retrieval': {'status': 'synthetic-test-fixture'},
      },
    ],
  }), encoding='utf-8')
####


def test_fpa_readiness_keeps_missing_measurements_blocked(tmp_path: Path) -> None:
  corpus = tmp_path / 'corpus.zip'
  alignment = tmp_path / 'alignment.zip'
  _zip(corpus, ('data/rp_bsuv2_001_uv_spectral_radiance.csv',))
  _zip(alignment, ('alignment/operator_registry.csv',))
  manifest = tmp_path / 'manifest.json'
  _manifest(manifest, corpus, alignment)

  report = build_fpa_validation_readiness_report(corpus, tmp_path / 'missing-alignment.zip', manifest_path=manifest)

  assert report['status'] == 'corpus-intake-pending'
  assert report['intake']['corpus']['status'] == 'verified'
  assert report['intake']['alignment']['status'] == 'missing'
  assert report['measurement_contract']['dataset_status'] == 'not-present-in-corpus'
  assert report['accepted_external_claim'] is False
####


def test_fpa_readiness_only_reaches_contract_review_when_all_inputs_are_declared(tmp_path: Path) -> None:
  corpus = tmp_path / 'corpus.zip'
  alignment = tmp_path / 'alignment.zip'
  _zip(corpus, ('data/fpa_detector_counts.csv', 'docs/README.md'))
  _zip(alignment, ('alignment/operator_registry.csv',))
  manifest = tmp_path / 'manifest.json'
  _manifest(manifest, corpus, alignment)

  report = build_fpa_validation_readiness_report(corpus, alignment, manifest_path=manifest)

  assert report['status'] == 'ready-for-contract-review'
  assert report['measurement_contract']['measurement_space'] == 'detector-pixel-counts'
  assert report['measurement_contract']['measurement_operator_id'] == 'operator.sensor.fpa-detector-counts'
  assert report['measurement_contract']['candidate_observation_members'] == ['data/fpa_detector_counts.csv']
  visualization = report['implemented_downstream_boundary']['visualization_contract']
  assert visualization['projection_schema'] == 'plume.visualization.fpa-view@5'
  assert visualization['static_gallery_schema'] == 'plume.visualization.fpa-gallery@2'
  assert visualization['interactive_gallery_schema'] == 'plume.visualization.fpa-interactive@2'
  assert visualization['view_specs_bind_image_noise_and_digitization_digests'] is True
  assert visualization['detector_full_well_and_adc_rail_masks_are_separate'] is True
  assert report['accepted_external_claim'] is False
####
