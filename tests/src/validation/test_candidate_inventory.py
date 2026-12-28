import csv
from hashlib import sha256
import subprocess

from scripts import check_candidate_inventory as inventory


def test_inventory_reports_missing_and_mismatched_paths(tmp_path, monkeypatch) -> None:
  path = tmp_path / 'inventory.csv'
  with path.open('w', newline='', encoding='utf-8') as stream:
    writer = csv.DictWriter(stream, fieldnames=['path', 'branch_delta', 'worktree_state'])
    writer.writeheader()
    writer.writerow({'path': 'a.py', 'branch_delta': 'yes', 'worktree_state': 'clean'})
  ####

  def git(*args: str) -> bytes:
    if args[0] == 'diff':
      return b'a.py\0'
    ####
    return b' M a.py\0?? b.py\0'
  ####

  monkeypatch.setattr(inventory, '_git', git)
  assert inventory.check_inventory(path) == [
    'worktree state mismatch: a.py', 'missing inventory path: b.py',
  ]
####


def test_inventory_requires_review_for_renames_and_deletions(tmp_path, monkeypatch) -> None:
  path = tmp_path / 'inventory.csv'
  path.write_text('path,branch_delta,worktree_state\n', encoding='utf-8')

  def git(*args: str) -> bytes:
    if args[0] == 'diff':
      return b''
    ####
    return b'R  new.py\0old.py\0 D deleted.py\0?? other.py\0'
  ####

  monkeypatch.setattr(inventory, '_git', git)
  assert inventory.check_inventory(path) == [
    'rename or copy requires explicit review: old.py -> new.py',
    'deletion or conflict requires explicit review: deleted.py',
    'missing inventory path: other.py',
  ]
####


def test_inventory_rejects_stale_paths_and_invalid_states(tmp_path, monkeypatch) -> None:
  path = tmp_path / 'inventory.csv'
  path.write_text(
    'path,branch_delta,worktree_state\nstale.py,no,clean\nactive.py,maybe,unknown\n',
    encoding='utf-8',
  )

  def git(*args: str) -> bytes:
    return b'' if args[0] == 'diff' else b' M active.py\0'
  ####

  monkeypatch.setattr(inventory, '_git', git)
  assert inventory.check_inventory(path) == [
    'invalid branch delta value: active.py',
    'invalid worktree state value: active.py',
    'worktree state mismatch: active.py',
    'inventory path is outside the candidate: stale.py',
  ]
####


def test_inventory_rejects_stale_review_provenance(tmp_path, monkeypatch) -> None:
  path = tmp_path / 'inventory.csv'
  path.write_text(
    'snapshot_head,base_ref,path,branch_delta,worktree_state,ownership_group,review_disposition\n'
    'old,other,a.py,yes,clean,,\n',
    encoding='utf-8',
  )

  def git(*args: str) -> bytes:
    if args[0] == 'rev-parse':
      return b'current\n'
    ####
    return b'a.py\0' if args[0] == 'diff' else b''
  ####

  monkeypatch.setattr(inventory, '_git', git)
  assert inventory.check_inventory(path) == [
    'inventory snapshot HEAD mismatch: a.py',
    'inventory base ref mismatch: a.py',
    'inventory lacks ownership group: a.py',
    'inventory lacks review disposition: a.py',
  ]
####


def test_inventory_rejects_partial_provenance_columns(tmp_path, monkeypatch) -> None:
  path = tmp_path / 'inventory.csv'
  path.write_text(
    'path,branch_delta,worktree_state,snapshot_head\na.py,yes,clean,current\n',
    encoding='utf-8',
  )
  monkeypatch.setattr(inventory, '_git', lambda *args: b'a.py\0' if args[0] == 'diff' else b'')
  assert inventory.check_inventory(path) == ['inventory lacks review provenance columns']
####


def test_review_coverage_distinguishes_pending_from_recorded_dispositions(tmp_path) -> None:
  path = tmp_path / 'inventory.csv'
  path.write_text(
    'path,review_disposition\na.py,unreviewed\nb.py,\nc.py,reviewed: contract checks\n'
    'd.py,  UNREVIEWED  \n',
    encoding='utf-8',
  )
  assert inventory.review_coverage(path) == {
    'pending': ['a.py', 'b.py', 'd.py'], 'dispositioned': ['c.py'],
  }
####


def test_committed_review_binds_exact_delta_and_bytes(tmp_path, monkeypatch) -> None:
  def git(*args: str) -> str:
    return subprocess.run(
      ['git', '-C', str(tmp_path), *args], check=True, capture_output=True, text=True,
    ).stdout.strip()
  ####

  git('init', '-q')
  git('config', 'user.name', 'Test')
  git('config', 'user.email', 'test@example.invalid')
  git('commit', '--allow-empty', '-qm', 'base')
  base = git('rev-parse', 'HEAD')
  review = tmp_path / 'review.csv'
  monkeypatch.setattr(inventory, 'ROOT', tmp_path)
  monkeypatch.setattr(inventory, 'RELEASE_REVIEW', review)
  (tmp_path / 'example.txt').write_bytes(b'reviewed')
  with review.open('w', newline='') as stream:
    writer = csv.writer(stream)
    writer.writerow(['path', 'base_ref', 'review_disposition', 'review_sha256'])
    writer.writerow(['example.txt', base, 'reviewed: example', sha256(b'reviewed').hexdigest()])
    writer.writerow(['review.csv', base, 'reviewed: inventory', ''])
  ####
  git('add', '.')
  git('commit', '-qm', 'reviewed')
  reviewed = git('rev-parse', 'HEAD')
  assert inventory.verify_committed_review(base) == []
  with review.open(newline='') as stream:
    original = list(csv.reader(stream))
  ####
  for decision in ('reviewed:', 'include:   ', 'unreviewed: pending'):
    with review.open('w', newline='') as stream:
      writer = csv.writer(stream)
      writer.writerows([original[0], [*original[1][:2], decision, original[1][3]], original[2]])
    ####
    git('add', '.')
    git('commit', '-qm', 'invalid review decision')
    assert 'committed path lacks review' in '\n'.join(inventory.verify_committed_review(base))
  ####
  git('restore', f'--source={reviewed}', '--', 'review.csv')
  git('add', '.')
  git('commit', '-qm', 'restore review decision')
  (tmp_path / 'example.txt').write_bytes(b'changed')
  git('add', '.')
  git('commit', '-qm', 'changed')
  assert 'committed review digest differs: example.txt' in inventory.verify_committed_review(base)
  assert inventory.verify_committed_review(base, revision=reviewed) == []
  assert inventory.verify_committed_review(reviewed, revision=reviewed) == [
    'committed review integration base differs from requested base',
  ]
  assert inventory.verify_committed_review(base, revision='missing')
  (tmp_path / 'extra.txt').write_text('extra')
  git('add', '.')
  git('commit', '-qm', 'extra')
  assert 'committed review inventory differs from the integration delta' in inventory.verify_committed_review(base)
####


def test_draft_review_never_approves_and_records_deletions(tmp_path, monkeypatch) -> None:
  def git(*args: str) -> str:
    return subprocess.run(
      ['git', '-C', str(tmp_path), *args], check=True, capture_output=True, text=True,
    ).stdout.strip()
  ####

  git('init', '-q')
  git('config', 'user.name', 'Test')
  git('config', 'user.email', 'test@example.invalid')
  (tmp_path / 'removed.txt').write_text('old')
  git('add', '.')
  git('commit', '-qm', 'base')
  base = git('rev-parse', 'HEAD')
  (tmp_path / 'removed.txt').unlink()
  (tmp_path / 'new.txt').write_bytes(b'new')
  git('add', '-A')
  git('commit', '-qm', 'candidate')
  monkeypatch.setattr(inventory, 'ROOT', tmp_path)
  monkeypatch.setattr(inventory, 'RELEASE_REVIEW', tmp_path / 'review.csv')
  output = tmp_path / 'draft.csv'
  inventory.draft_committed_review(base, 'HEAD', output)
  with output.open(newline='') as stream:
    rows = {row['path']: row for row in csv.DictReader(stream)}
  ####
  assert set(rows) == {'new.txt', 'removed.txt', 'review.csv'}
  assert all(row['review_disposition'] == 'unreviewed' for row in rows.values())
  assert rows['new.txt']['review_sha256'] == sha256(b'new').hexdigest()
  assert rows['removed.txt']['review_sha256'] == 'deleted'
  import pytest
  with pytest.raises(FileExistsError):
    inventory.draft_committed_review(base, 'HEAD', output)
  ####
####


def test_committed_review_checks_deleted_paths_literally(tmp_path, monkeypatch) -> None:
  def git(*args: str) -> str:
    return subprocess.run(
      ['git', '-C', str(tmp_path), *args], check=True, capture_output=True, text=True,
    ).stdout.strip()
  ####

  git('init', '-q')
  git('config', 'user.name', 'Test')
  git('config', 'user.email', 'test@example.invalid')
  (tmp_path / 'example[1].txt').write_text('removed')
  (tmp_path / 'example1.txt').write_text('kept')
  git('add', '.')
  git('commit', '-qm', 'base')
  base = git('rev-parse', 'HEAD')
  (tmp_path / 'example[1].txt').unlink()
  review = tmp_path / 'review.csv'
  monkeypatch.setattr(inventory, 'ROOT', tmp_path)
  monkeypatch.setattr(inventory, 'RELEASE_REVIEW', review)
  with review.open('w', newline='') as stream:
    writer = csv.writer(stream)
    writer.writerow(['path', 'base_ref', 'review_disposition', 'review_sha256'])
    writer.writerow(['example[1].txt', base, 'reviewed: deletion', 'deleted'])
    writer.writerow(['review.csv', base, 'reviewed: inventory', ''])
  ####
  git('add', '-A')
  git('commit', '-qm', 'reviewed deletion')
  assert inventory.verify_committed_review(base) == []
####


def test_review_preserves_non_utf8_git_paths(tmp_path, monkeypatch) -> None:
  import os
  import pytest

  if os.name != 'posix':
    pytest.skip('raw byte filenames require POSIX')
  ####
  def git(*args: str) -> str:
    return subprocess.run(
      ['git', '-C', str(tmp_path), *args], check=True, capture_output=True, text=True,
    ).stdout.strip()
  ####
  git('init', '-q')
  git('config', 'user.name', 'Test')
  git('config', 'user.email', 'test@example.invalid')
  git('commit', '--allow-empty', '-qm', 'base')
  base = git('rev-parse', 'HEAD')
  name = os.fsdecode(b'raw-\xff.txt')
  # Exercise a committed Git path even on filesystems that reject its bytes.
  payload = tmp_path / 'payload'
  payload.write_bytes(b'content')
  blob = git('hash-object', '-w', payload.name)
  git('update-index', '--add', '--cacheinfo', '100644', blob, name)
  git('commit', '-qm', 'candidate')
  monkeypatch.setattr(inventory, 'ROOT', tmp_path)
  review = tmp_path / 'review.csv'
  monkeypatch.setattr(inventory, 'RELEASE_REVIEW', review)
  inventory.draft_committed_review(base, 'HEAD', review)
  with review.open(newline='', encoding='utf-8', errors='surrogateescape') as stream:
    rows = list(csv.DictReader(stream))
  ####
  assert {row['path']: row['review_sha256'] for row in rows}[name] == sha256(b'content').hexdigest()
  for row in rows:
    row['review_disposition'] = 'reviewed: test fixture'
  ####
  with review.open('w', newline='', encoding='utf-8', errors='surrogateescape') as stream:
    writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
  ####
  git('add', '--', review.name)
  git('commit', '-qm', 'review')
  assert inventory.verify_committed_review(base) == []
####


def test_inventory_decodes_git_paths_with_filesystem_policy(tmp_path, monkeypatch) -> None:
  import os

  raw = b'raw-\xff.txt'
  name = os.fsdecode(raw)
  path = tmp_path / 'inventory.csv'
  with path.open('w', newline='', encoding='utf-8', errors='surrogateescape') as stream:
    writer = csv.writer(stream)
    writer.writerows([('path', 'branch_delta', 'worktree_state'), (name, 'yes', 'modified')])
  ####
  monkeypatch.setattr(inventory, '_git', lambda *args: raw + b'\0' if args[0] == 'diff' else b' M ' + raw + b'\0')
  assert inventory.check_inventory(path) == []
####


def test_roadmap_snapshot_matches_inventory(tmp_path) -> None:
  import json

  inventory_path = tmp_path / 'inventory.csv'
  inventory_path.write_text(
    'branch_delta,worktree_state,review_disposition\n'
    'yes,modified,reviewed\nno,untracked,unreviewed\n'
  )
  snapshot = inventory.review_snapshot(inventory_path)
  assert snapshot == {
    'unique': 2, 'branch': 1, 'worktree': 2, 'shared': 1,
    'modified': 1, 'untracked': 1, 'reviewed': 1, 'pending': 1,
  }
  roadmap = tmp_path / 'roadmap.md'
  roadmap.write_text('<!-- review-snapshot: ' + json.dumps(snapshot) + ' -->')
  assert inventory.check_roadmap_snapshot(roadmap, inventory_path) == []
  roadmap.write_text('<!-- review-snapshot: {} -->')
  assert inventory.check_roadmap_snapshot(roadmap, inventory_path)
  roadmap.write_text('no snapshot')
  assert inventory.check_roadmap_snapshot(roadmap, inventory_path)
####


def test_repository_roadmap_snapshot_matches_recorded_inventory() -> None:
  roadmap = inventory.ROOT / 'docs/product_suite_execution_roadmap_v1.md'
  assert inventory.check_roadmap_snapshot(roadmap, inventory.INVENTORY) == []
####


def test_committed_review_errors_do_not_expose_checkout_paths(tmp_path, monkeypatch) -> None:
  monkeypatch.setattr(inventory, 'ROOT', tmp_path)
  monkeypatch.setattr(inventory, 'RELEASE_REVIEW', tmp_path / 'review.csv')
  errors = inventory.verify_committed_review(revision='missing-revision')
  assert len(errors) == 1
  assert 'missing-revision' in errors[0]
  assert str(tmp_path) not in errors[0]
####
