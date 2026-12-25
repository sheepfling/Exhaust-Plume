import json
from hashlib import sha256

from scripts.check_implementation_packet import PACKET, verify_packet


def test_historical_packet_matches_both_inventories() -> None:
  assert verify_packet(PACKET) == []
####


def test_packet_rejects_changed_bytes_and_unsafe_paths(tmp_path) -> None:
  data = b'example'
  digest = sha256(data).hexdigest()
  (tmp_path / 'example.txt').write_bytes(data)
  (tmp_path / 'MANIFEST.json').write_text(json.dumps({
    'files': [{'path': 'example.txt', 'bytes': len(data), 'sha256': digest}],
  }))
  (tmp_path / 'CHECKSUMS.sha256').write_text(f'{digest}  example.txt\n')
  assert verify_packet(tmp_path) == []
  (tmp_path / 'example.txt').write_bytes(b'changed')
  assert verify_packet(tmp_path)
  (tmp_path / 'MANIFEST.json').write_text(json.dumps({
    'files': [{'path': '../example.txt', 'bytes': len(data), 'sha256': digest}],
  }))
  assert any('unsafe' in error for error in verify_packet(tmp_path))
####


def test_packet_rejects_unlisted_files_and_symlinks(tmp_path) -> None:
  data = b'example'
  digest = sha256(data).hexdigest()
  (tmp_path / 'example.txt').write_bytes(data)
  (tmp_path / 'MANIFEST.json').write_text(json.dumps({
    'files': [{'path': 'example.txt', 'bytes': len(data), 'sha256': digest}],
  }))
  (tmp_path / 'CHECKSUMS.sha256').write_text(f'{digest}  example.txt\n')
  (tmp_path / 'extra.txt').write_text('unlisted')
  (tmp_path / 'link').symlink_to('example.txt')
  errors = verify_packet(tmp_path)
  assert 'unlisted packet file: extra.txt' in errors
  assert 'unsafe packet symlink: link' in errors
####


def test_packet_rejects_symlinked_control_files(tmp_path) -> None:
  external = tmp_path / 'external.json'
  external.write_text('{"files": []}', encoding='utf-8')
  packet = tmp_path / 'packet'
  packet.mkdir()
  (packet / 'MANIFEST.json').symlink_to(external)
  (packet / 'CHECKSUMS.sha256').write_text('', encoding='utf-8')
  assert verify_packet(packet) == ['missing or unsafe packet control: MANIFEST.json']
####


def test_packet_rejects_duplicate_manifest_keys(tmp_path) -> None:
  (tmp_path / 'MANIFEST.json').write_text('{"files": [], "files": []}', encoding='utf-8')
  (tmp_path / 'CHECKSUMS.sha256').write_text('', encoding='utf-8')
  assert any('duplicate packet manifest key' in error for error in verify_packet(tmp_path))
####
