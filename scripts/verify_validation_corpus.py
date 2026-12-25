"""Verify the externally supplied validation archives named by the handoff."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
from stat import S_ISLNK
import sys
from typing import Any, BinaryIO, Mapping
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError

MANIFEST_PATH = Path(__file__).resolve().parents[1] / 'docs' / 'validation' / 'corpus_intake_manifest_v1.json'
MANIFEST_ID = 'exhaust-plume-validation-corpus-intake-v1'
REQUIRED_ARCHIVES = (
  ('validation-corpus-v8', 'plume_validation_data_v8.zip'),
  ('mvp-validation-alignment-v1', 'plume_mvp_validation_alignment_v1.zip'),
)
SUPPLEMENT_DIGEST_FIELDS = (
  'sha256',
  'data_member_sha256',
  'metadata_member_sha256',
  'figure_member_sha256',
  'source_pdf_sha256',
)
SUPPLEMENT_MEMBER_FIELDS = (
  'data_member',
  'metadata_member',
  'figure_member',
)


@dataclass(frozen=True, slots=True)
class ArchiveCheck:
  archive_id: str
  filename: str
  path: str | None
  expected_sha256: str
  actual_sha256: str | None
  status: str
  member_count: int = 0
  unsafe_members: tuple[str, ...] = ()
  duplicate_members: tuple[str, ...] = ()
  errors: tuple[str, ...] = ()
####


def load_manifest(path: Path = MANIFEST_PATH) -> dict[str, Any]:
  """Load and structurally validate the immutable intake manifest."""

  try:
    payload = json.loads(path.read_text(encoding='utf-8'))
  except (OSError, json.JSONDecodeError) as error:
    raise ValueError(f'could not read validation intake manifest: {error}') from error
  ####
  if not isinstance(payload, dict):
    raise ValueError('validation intake manifest must be a JSON object')
  ####
  manifest_id = payload.get('manifest_id')
  if manifest_id != MANIFEST_ID:
    raise ValueError(
      f'validation intake manifest must have manifest_id {MANIFEST_ID!r}'
    )
  ####
  archives = payload.get('archives')
  if not isinstance(archives, list):
    raise ValueError('validation intake manifest must contain an archives list')
  ####
  if len(archives) != len(REQUIRED_ARCHIVES):
    raise ValueError(
      'validation intake manifest must contain exactly the two required archives'
    )
  ####
  observed_ids: list[str] = []
  for index, archive in enumerate(archives):
    if not isinstance(archive, dict):
      raise ValueError(f'archives[{index}] must be a JSON object')
    ####
    archive_id = archive.get('archive_id')
    filename = archive.get('filename')
    digest = archive.get('sha256')
    retrieval = archive.get('retrieval')
    if not isinstance(archive_id, str) or not archive_id:
      raise ValueError(f'archives[{index}].archive_id must be non-empty')
    ####
    if not isinstance(filename, str) or not filename:
      raise ValueError(f'archives[{index}].filename must be non-empty')
    ####
    if not isinstance(digest, str) or len(digest) != 64 or any(
      character not in '0123456789abcdef' for character in digest
    ):
      raise ValueError(
        f'archives[{index}].sha256 must be a lowercase SHA-256 digest'
      )
    ####
    if not isinstance(retrieval, dict):
      raise ValueError(f'archives[{index}].retrieval must be a JSON object')
    ####
    retrieval_status = retrieval.get('status')
    if not isinstance(retrieval_status, str) or not retrieval_status:
      raise ValueError(
        f'archives[{index}].retrieval.status must be non-empty'
      )
    ####
    observed_ids.append(archive_id)
  ####
  expected_ids = tuple(archive_id for archive_id, _filename in REQUIRED_ARCHIVES)
  if tuple(observed_ids) != expected_ids:
    raise ValueError(
      'validation intake manifest archive order/IDs must be '
      f'{expected_ids!r}'
    )
  ####
  for index, (archive_id, expected_filename) in enumerate(REQUIRED_ARCHIVES):
    if archives[index]['filename'] != expected_filename:
      raise ValueError(
        f'archives[{index}] ({archive_id}) must name {expected_filename!r}'
      )
    ####
  ####
  supplements = payload.get('validation_supplements')
  if not isinstance(supplements, list):
    raise ValueError(
      'canonical validation intake manifest must contain a '
      'validation_supplements list'
    )
  ####
  supplement_ids: set[str] = set()
  for index, supplement in enumerate(supplements):
    if not isinstance(supplement, dict):
      raise ValueError(f'validation_supplements[{index}] must be a JSON object')
    ####
    supplement_id = supplement.get('supplement_id')
    filename = supplement.get('filename')
    if not isinstance(supplement_id, str) or not supplement_id:
      raise ValueError(
        f'validation_supplements[{index}].supplement_id must be non-empty'
      )
    ####
    if supplement_id in supplement_ids:
      raise ValueError(
        f'duplicate validation supplement ID {supplement_id!r}'
      )
    ####
    supplement_ids.add(supplement_id)
    if not isinstance(filename, str) or not filename:
      raise ValueError(
        f'validation_supplements[{index}].filename must be non-empty'
      )
    ####
    if '/' in filename or '\\' in filename or ':' in filename or filename in ('.', '..'):
      raise ValueError(f'validation_supplements[{index}].filename must be a safe basename')
    ####
    for field_name in SUPPLEMENT_DIGEST_FIELDS:
      digest = supplement.get(field_name)
      if not isinstance(digest, str) or len(digest) != 64 or any(
        character not in '0123456789abcdef' for character in digest
      ):
        raise ValueError(
          f'validation_supplements[{index}].{field_name} must be a '
          'lowercase SHA-256 digest'
        )
      ####
    ####
    member_names: set[str] = set()
    for field_name in SUPPLEMENT_MEMBER_FIELDS:
      member = supplement.get(field_name)
      if not isinstance(member, str) or not member:
        raise ValueError(
          f'validation_supplements[{index}].{field_name} must be non-empty'
        )
      ####
      member_path = PurePosixPath(member)
      if (
        _unsafe_member(member) or '\\' in member or not member_path.parts
        or member_path.as_posix() != member or member.endswith('/')
      ):
        raise ValueError(
          f'validation_supplements[{index}].{field_name} must be a safe ZIP member path'
        )
      ####
      member_names.add(member)
    ####
    if len(member_names) != len(SUPPLEMENT_MEMBER_FIELDS):
      raise ValueError(
        f'validation_supplements[{index}] member paths must be unique'
      )
    ####
    for field_name in ('benchmark_id', 'case_id', 'evidence_scope'):
      value = supplement.get(field_name)
      if not isinstance(value, str) or not value:
        raise ValueError(
          f'validation_supplements[{index}].{field_name} must be non-empty'
        )
      ####
    ####
    record_count = supplement.get('record_count')
    if (
      isinstance(record_count, bool)
      or not isinstance(record_count, int)
      or record_count < 1
    ):
      raise ValueError(
        f'validation_supplements[{index}].record_count must be a positive integer'
      )
    ####
    if supplement.get('product_acceptance_eligible') is not False:
      raise ValueError(
        f'validation_supplements[{index}] cannot be product-acceptance eligible'
      )
    ####
    limitations = supplement.get('limitations')
    if not isinstance(limitations, list) or not limitations or not all(
      isinstance(item, str) and item for item in limitations
    ):
      raise ValueError(
        f'validation_supplements[{index}].limitations must contain non-empty strings'
      )
    ####
  ####
  return payload
####


def sha256_file(path: Path) -> str:
  """Return the lowercase SHA-256 digest of one file."""

  digest = sha256()
  with path.open('rb') as stream:
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
      digest.update(chunk)
    ####
  ####
  return digest.hexdigest()
####


def _unsafe_member(name: str) -> bool:
  normalized = name.replace('\\', '/')
  path = PurePosixPath(normalized)
  return (
    normalized.startswith('/')
    or '..' in path.parts
    or (path.parts and ':' in path.parts[0])
  )
####


def _zip_members(source: BinaryIO) -> tuple[int, tuple[str, ...], tuple[str, ...]]:
  source.seek(0)
  with ZipFile(source) as archive:
    members = tuple(archive.infolist())
  ####
  names = tuple(info.filename for info in members)
  counts: dict[str, int] = {}
  for name in names:
    normalized = PurePosixPath(name.replace('\\', '/')).as_posix()
    counts[normalized] = counts.get(normalized, 0) + 1
  ####
  duplicates = tuple(sorted(name for name, count in counts.items() if count > 1))
  unsafe = tuple(sorted(
    info.filename for info in members
    if _unsafe_member(info.filename) or S_ISLNK(info.external_attr >> 16)
    or '\\' in info.filename
  ))
  return len(names), unsafe, duplicates
####


def _verify_zip_contents(source: BinaryIO) -> None:
  """Read each member so decompression and CRC errors cannot pass intake."""
  with ZipFile(source) as archive:
    if not any(not member.is_dir() for member in archive.infolist()):
      raise BadZipFile('archive contains no file members')
    ####
    for member in archive.infolist():
      with archive.open(member) as stream:
        for _chunk in iter(lambda: stream.read(1024 * 1024), b''):
          pass
        ####
      ####
    ####
  ####
####


def verify_archive(spec: Mapping[str, Any], path: Path) -> ArchiveCheck:
  """Verify one archive without extracting it."""

  archive_id = str(spec['archive_id'])
  filename = str(spec['filename'])
  expected = str(spec['sha256'])
  if not path.is_file():
    return ArchiveCheck(
      archive_id=archive_id,
      filename=filename,
      path=str(path),
      expected_sha256=expected,
      actual_sha256=None,
      status='missing',
      errors=('archive file does not exist',),
    )
  ####
  def digest_stream(source: BinaryIO) -> str:
    digest = sha256()
    source.seek(0)
    for chunk in iter(lambda: source.read(1024 * 1024), b''):
      digest.update(chunk)
    ####
    source.seek(0)
    return digest.hexdigest()
  ####

  actual: str | None = None
  member_count = 0
  unsafe: tuple[str, ...] = ()
  duplicates: tuple[str, ...] = ()
  try:
    with path.open('rb') as source:
      actual = digest_stream(source)
      if actual != expected:
        return ArchiveCheck(
          archive_id, filename, str(path), expected, actual, 'hash-mismatch',
          errors=('SHA-256 digest does not match the handoff manifest',),
        )
      ####
      member_count, unsafe, duplicates = _zip_members(source)
      errors = tuple(
        item for item in (
          'archive contains unsafe member paths' if unsafe else None,
          'archive contains duplicate member names' if duplicates else None,
        ) if item is not None
      )
      if not errors:
        source.seek(0)
        _verify_zip_contents(source)
      ####
      if digest_stream(source) != actual or not os.path.samestat(os.fstat(source.fileno()), path.stat()):
        return ArchiveCheck(
          archive_id, filename, str(path), expected, actual, 'changed-during-verification',
          member_count, unsafe, duplicates, ('archive bytes changed during verification',),
        )
      ####
    ####
  except (BadZipFile, OSError, RuntimeError, NotImplementedError, EOFError, ZlibError) as error:
    return ArchiveCheck(
      archive_id, filename, str(path), expected, actual, 'invalid-zip',
      member_count, unsafe, duplicates, (f'archive member integrity check failed: {error}',),
    )
  ####
  return ArchiveCheck(
    archive_id, filename, str(path), expected, actual,
    'verified' if not errors else 'unsafe-archive', member_count, unsafe, duplicates, errors,
  )
####


def verify_manifest(
    manifest: Mapping[str, Any],
    *,
    corpus_path: Path,
    alignment_path: Path,
) -> tuple[ArchiveCheck, ...]:
  """Verify the corpus and alignment archives against one manifest."""

  paths = {
    'validation-corpus-v8': corpus_path,
    'mvp-validation-alignment-v1': alignment_path,
  }
  checks = tuple(
    verify_archive(spec, paths[str(spec['archive_id'])])
    for spec in manifest['archives']
  )
  return checks
####


def _parser() -> argparse.ArgumentParser:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--corpus', required=True, type=Path, help='Path to plume_validation_data_v8.zip')
  parser.add_argument('--alignment', required=True, type=Path, help='Path to plume_mvp_validation_alignment_v1.zip')
  parser.add_argument('--manifest', default=MANIFEST_PATH, type=Path, help='Expected-digest manifest')
  parser.add_argument('--output', type=Path, help='Optional JSON report path')
  return parser
####


def main(argv: list[str] | None = None) -> int:
  arguments = _parser().parse_args(argv)
  if arguments.output is not None:
    output = arguments.output.resolve()
    for source in (arguments.corpus, arguments.alignment, arguments.manifest):
      if output == source.resolve() or (
        output.exists() and source.exists() and output.samefile(source)
      ):
        raise ValueError('report output must not overwrite an intake input')
      ####
    ####
  ####
  manifest = load_manifest(arguments.manifest)
  checks = verify_manifest(
    manifest,
    corpus_path=arguments.corpus,
    alignment_path=arguments.alignment,
  )
  report = {
    'manifest_id': manifest.get('manifest_id'),
    'status': 'verified' if all(check.status == 'verified' for check in checks) else 'not-verified',
    'archives': [asdict(check) for check in checks],
  }
  serialized = json.dumps(report, indent=2, sort_keys=True) + '\n'
  if arguments.output is not None:
    arguments.output.write_text(serialized, encoding='utf-8')
  ####
  print(serialized, end='')
  return 0 if report['status'] == 'verified' else 1
####


if __name__ == '__main__':
  raise SystemExit(main(sys.argv[1:]))
####
