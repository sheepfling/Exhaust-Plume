"""Verify the historical implementation packet's manifest and checksum list."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath

PACKET = Path(__file__).resolve().parents[1] / 'docs/implementation_packets/post_a1_v1'


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
  result: dict[str, object] = {}
  for key, value in pairs:
    if key in result:
      raise ValueError(f'duplicate packet manifest key: {key}')
    ####
    result[key] = value
  ####
  return result
####


def verify_packet(root: Path) -> list[str]:
  """Check both inventories and the exact bytes of every listed file."""
  errors: list[str] = []
  try:
    for name in ('MANIFEST.json', 'CHECKSUMS.sha256'):
      control = root / name
      if control.is_symlink() or not control.is_file():
        return [f'missing or unsafe packet control: {name}']
      ####
    ####
    manifest = json.loads((root / 'MANIFEST.json').read_text(encoding='utf-8'), object_pairs_hook=_unique_object)
    records = manifest['files']
    if not isinstance(records, list):
      raise ValueError('packet manifest files must be a list')
    ####
    lines = (root / 'CHECKSUMS.sha256').read_text(encoding='utf-8').splitlines()
    checksums: dict[str, str] = {}
    for line in lines:
      digest, name = line.split(maxsplit=1)
      if name in checksums:
        errors.append(f'duplicate checksum: {name}')
      ####
      checksums[name] = digest
    ####
    seen: set[str] = set()
    for record in records:
      name = record['path']
      path = PurePosixPath(name)
      if (not path.parts or path.is_absolute() or '..' in path.parts or '\\' in name
          or path.as_posix() != name or ':' in path.parts[0] or name in seen):
        errors.append(f'unsafe or duplicate packet path: {name}')
        continue
      ####
      seen.add(name)
      target = root / name
      if target.is_symlink() or not target.resolve().is_relative_to(root.resolve()) or not target.is_file():
        errors.append(f'missing or unsafe packet file: {name}')
        continue
      ####
      data = target.read_bytes()
      digest = sha256(data).hexdigest()
      if record['bytes'] != len(data) or record['sha256'] != digest or checksums.get(name) != digest:
        errors.append(f'packet size or digest differs: {name}')
      ####
    ####
    if not seen or seen != checksums.keys():
      errors.append('packet manifest and checksum inventories differ')
    ####
    controls = {'MANIFEST.json', 'CHECKSUMS.sha256'}
    for entry in sorted(root.rglob('*')):
      name = entry.relative_to(root).as_posix()
      if entry.is_symlink():
        errors.append(f'unsafe packet symlink: {name}')
      elif entry.is_file() and name not in seen and name not in controls:
        errors.append(f'unlisted packet file: {name}')
      ####
    ####
  except (OSError, ValueError, KeyError, TypeError) as error:
    errors.append(f'invalid packet inventory: {error}')
  ####
  return errors
####


def main() -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--root', type=Path, default=PACKET)
  args = parser.parse_args()
  errors = verify_packet(args.root)
  for error in errors:
    print(error)
  ####
  if not errors:
    print('implementation packet integrity verified')
  ####
  return int(bool(errors))
####


if __name__ == '__main__':
  raise SystemExit(main())
####
