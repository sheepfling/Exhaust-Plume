"""Check candidate inventory coverage against the current Git checkout."""

from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import io
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / 'docs/validation/candidate_path_inventory_v1.csv'
RELEASE_REVIEW = ROOT / 'docs/validation/release_candidate_review_v1.csv'


def _git(*arguments: str) -> bytes:
  return subprocess.check_output(['git', '-C', str(ROOT), *arguments], stderr=subprocess.PIPE)
####


def review_coverage(path: Path) -> dict[str, list[str]]:
  """List paths with recorded dispositions and paths awaiting review."""
  with path.open(newline='', encoding='utf-8', errors='surrogateescape') as stream:
    rows = list(csv.DictReader(stream))
  ####
  if not rows or any('review_disposition' not in row or not row.get('path') for row in rows):
    raise ValueError('review coverage requires paths and disposition columns')
  ####
  pending = []
  dispositioned = []
  for row in rows:
    disposition = (row.get('review_disposition') or '').strip()
    if not disposition or disposition.casefold() == 'unreviewed':
      pending.append(row['path'])
    else:
      dispositioned.append(row['path'])
    ####
  ####
  return {'pending': sorted(pending), 'dispositioned': sorted(dispositioned)}
####


def verify_committed_review(base: str | None = None, *, revision: str = 'HEAD') -> list[str]:
  """Verify dispositions against the committed release tree and integration base.

  The inventory itself is reviewed by disposition because it cannot contain
  its own content hash. Other entries bind to the exact committed bytes.
  """
  inventory_name = RELEASE_REVIEW.relative_to(ROOT).as_posix()
  try:
    resolved = _git('rev-parse', '--verify', '--end-of-options', f'{revision}^{{commit}}').decode().strip()
    _git('merge-base', '--is-ancestor', resolved, 'HEAD')
    content = _git('show', f'{resolved}:{inventory_name}').decode('utf-8', errors='surrogateescape')
    reader = csv.DictReader(io.StringIO(content))
    if not {'path', 'base_ref', 'review_disposition', 'review_sha256'} <= set(reader.fieldnames or ()):
      return ['committed review inventory lacks required columns']
    ####
    rows = list(reader)
    bases = {row.get('base_ref') for row in rows}
    if len(bases) != 1:
      return ['committed review must identify one integration base']
    ####
    recorded_base = bases.pop()
    if not isinstance(recorded_base, str) or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', recorded_base):
      return ['committed review must identify an immutable integration commit']
    ####
    if base is not None and _git('rev-parse', '--verify', f'{base}^{{commit}}').decode().strip() != recorded_base:
      return ['committed review integration base differs from requested base']
    ####
    base = recorded_base
    _git('merge-base', '--is-ancestor', base, resolved)
    changed = {os.fsdecode(name) for name in _git(
      'diff', '--name-only', '--no-renames', '-z', f'{base}...{resolved}',
    ).split(b'\0') if name}
  except (OSError, UnicodeError, subprocess.CalledProcessError) as error:
    return [f'cannot read committed review evidence for revision {revision!r}: '
            f'{type(error).__name__}']
  ####
  errors = []
  by_path = {row.get('path'): row for row in rows}
  if len(by_path) != len(rows) or set(by_path) != changed:
    errors.append('committed review inventory differs from the integration delta')
  ####
  if not changed:
    errors.append('committed integration delta is empty')
  ####
  for name in sorted(changed):
    row = by_path.get(name, {})
    disposition = (row.get('review_disposition') or '').strip()
    decision, separator, rationale = disposition.partition(':')
    if (row.get('base_ref') != base or not separator
        or decision.casefold() not in ('reviewed', 'include') or not rationale.strip()):
      errors.append(f'committed path lacks review for {base}: {name}')
      continue
    ####
    if name == inventory_name:
      continue
    ####
    if row.get('review_sha256') == 'deleted':
      if _git('--literal-pathspecs', 'ls-tree', resolved, '--', name):
        errors.append(f'committed reviewed file is not deleted: {name}')
      ####
      continue
    ####
    if not row.get('review_sha256'):
      errors.append(f'committed path lacks a review digest: {name}')
      continue
    ####
    try:
      digest = sha256(_git('show', f'{resolved}:{name}')).hexdigest()
    except (OSError, subprocess.CalledProcessError):
      errors.append(f'committed reviewed file is unavailable: {name}')
      continue
    ####
    if row.get('review_sha256') != digest:
      errors.append(f'committed review digest differs: {name}')
    ####
  ####
  return errors
####


def draft_committed_review(base: str, revision: str, output: Path) -> None:
  """Create an unapproved review worksheet for a committed integration delta."""
  def resolve(ref: str) -> str:
    return _git('rev-parse', '--verify', '--end-of-options', f'{ref}^{{commit}}').decode().strip()
  ####
  base_commit, candidate = resolve(base), resolve(revision)
  _git('merge-base', '--is-ancestor', base_commit, candidate)
  changed = {os.fsdecode(name) for name in _git(
    'diff', '--name-only', '--no-renames', '-z', f'{base_commit}...{candidate}',
  ).split(b'\0') if name}
  if not changed:
    raise ValueError('committed integration delta is empty')
  ####
  review_name = RELEASE_REVIEW.relative_to(ROOT).as_posix()
  changed.add(review_name)
  rows = []
  for name in sorted(changed):
    if name == review_name:
      digest = ''
    elif not _git('--literal-pathspecs', 'ls-tree', candidate, '--', name):
      digest = 'deleted'
    else:
      digest = sha256(_git('show', f'{candidate}:{name}')).hexdigest()
    ####
    rows.append((name, base_commit, 'unreviewed', digest))
  ####
  with output.open('x', encoding='utf-8', errors='surrogateescape', newline='') as stream:
    writer = csv.writer(stream)
    writer.writerow(('path', 'base_ref', 'review_disposition', 'review_sha256'))
    writer.writerows(rows)
  ####
####


def check_inventory(path: Path = INVENTORY, base: str = 'upstream/main') -> list[str]:
  """Return coverage and state discrepancies without changing the inventory."""
  with path.open(newline='', encoding='utf-8', errors='surrogateescape') as stream:
    reader = csv.DictReader(stream)
    fields = set(reader.fieldnames or ())
    rows = list(reader)
  ####
  by_path = {row['path']: row for row in rows}
  errors = []
  if len(by_path) != len(rows):
    errors.append('inventory contains duplicate paths')
  ####

  # Small caller-supplied inventories may contain only coverage fields.
  # The release inventory also binds every review to its Git snapshot.
  if path.resolve() == INVENTORY.resolve() or fields & {
    'snapshot_head', 'base_ref', 'ownership_group', 'review_disposition',
  }:
    required = {'snapshot_head', 'base_ref', 'ownership_group', 'review_disposition'}
    if not required <= fields:
      errors.append('inventory lacks review provenance columns')
    else:
      head = _git('rev-parse', 'HEAD').decode().strip()
      for row in rows:
        name = row.get('path', '')
        if row.get('snapshot_head') != head:
          errors.append(f'inventory snapshot HEAD mismatch: {name}')
        ####
        if row.get('base_ref') != base:
          errors.append(f'inventory base ref mismatch: {name}')
        ####
        if not (row.get('ownership_group') or '').strip():
          errors.append(f'inventory lacks ownership group: {name}')
        ####
        if not (row.get('review_disposition') or '').strip():
          errors.append(f'inventory lacks review disposition: {name}')
        ####
      ####
    ####
  ####
  branch = {os.fsdecode(name) for name in _git('diff', '--name-only', '-z', f'{base}...HEAD').split(b'\0') if name}
  status = iter(_git('status', '--porcelain=v1', '-z', '--untracked-files=all').split(b'\0'))
  worktree = {}
  for entry in status:
    if not entry:
      continue
    ####
    code, name = entry[:2], os.fsdecode(entry[3:])
    if b'R' in code or b'C' in code:
      # Porcelain -z puts the destination first and the source in the next
      # NUL-delimited record, without a status prefix.
      source = os.fsdecode(next(status, b''))
      errors.append(f'rename or copy requires explicit review: {source} -> {name}')
      continue
    ####
    if b'D' in code or code in {b'DD', b'AA', b'AU', b'UD', b'UA', b'DU', b'UU'}:
      errors.append(f'deletion or conflict requires explicit review: {name}')
      continue
    ####
    worktree[name] = 'untracked' if code == b'??' else 'modified'
  ####
  for name in sorted(branch | worktree.keys() | by_path.keys()):
    row = by_path.get(name)
    if row is None:
      errors.append(f'missing inventory path: {name}')
      continue
    ####
    if name not in branch and name not in worktree:
      errors.append(f'inventory path is outside the candidate: {name}')
    ####
    if row.get('branch_delta') not in {'yes', 'no'}:
      errors.append(f'invalid branch delta value: {name}')
    ####
    if row.get('worktree_state') not in {'clean', 'modified', 'untracked'}:
      errors.append(f'invalid worktree state value: {name}')
    ####
    if (row.get('branch_delta') == 'yes') != (name in branch):
      errors.append(f'branch delta mismatch: {name}')
    ####
    if row.get('worktree_state') != worktree.get(name, 'clean'):
      errors.append(f'worktree state mismatch: {name}')
    ####
  ####
  return errors
####



def review_snapshot(path: Path = INVENTORY) -> dict[str, int]:
  """Count the inventory's branch and expanded worktree scopes."""
  with path.open(newline='', encoding='utf-8', errors='surrogateescape') as stream:
    rows = list(csv.DictReader(stream))
  ####
  pending = sum((row.get('review_disposition') or '').strip().casefold() in ('', 'unreviewed')
                for row in rows)
  return {
    'unique': len(rows),
    'branch': sum(row['branch_delta'] == 'yes' for row in rows),
    'worktree': sum(row['worktree_state'] != 'clean' for row in rows),
    'shared': sum(row['branch_delta'] == 'yes' and row['worktree_state'] != 'clean' for row in rows),
    'modified': sum(row['worktree_state'] == 'modified' for row in rows),
    'untracked': sum(row['worktree_state'] == 'untracked' for row in rows),
    'reviewed': len(rows) - pending,
    'pending': pending,
  }
####


def check_roadmap_snapshot(path: Path, inventory: Path = INVENTORY) -> list[str]:
  """Check the machine-readable snapshot in the live roadmap section."""
  import json

  match = re.search(r'<!-- review-snapshot: (\{[^\n]+\}) -->', path.read_text(encoding='utf-8'))
  if match is None:
    return ['roadmap lacks a review snapshot']
  ####
  try:
    recorded = json.loads(match.group(1))
  except ValueError:
    return ['roadmap review snapshot is invalid JSON']
  ####
  current = review_snapshot(inventory)
  if recorded != current:
    return [f'roadmap review snapshot differs from inventory: expected {current}']
  ####
  return []
####


def main() -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--inventory', type=Path, default=INVENTORY)
  parser.add_argument('--base', help='integration base (default upstream/main for worktree checks)')
  parser.add_argument('--check-roadmap', action='store_true', help='verify the live roadmap review snapshot')
  parser.add_argument('--review-coverage', action='store_true', help='list paths awaiting review')
  parser.add_argument('--require-reviewed', action='store_true', help='fail if any path lacks a disposition')
  parser.add_argument('--committed-review', action='store_true', help='verify the committed release review and file hashes')
  parser.add_argument('--draft-review', type=Path, help='create a new unapproved worksheet for the committed delta')
  parser.add_argument('--revision', default='HEAD', help='commit to inspect for a draft or committed review')
  args = parser.parse_args()
  if args.draft_review:
    try:
      draft_committed_review(args.base or 'upstream/main', args.revision, args.draft_review)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
      print(f'cannot draft committed review: {error}')
      return 1
    ####
    print(f'unapproved review worksheet written to {args.draft_review}')
    return 0
  ####
  if args.committed_review:
    errors = verify_committed_review(args.base, revision=args.revision)
    for error in errors:
      print(error)
    ####
    if not errors:
      print('committed candidate review verified')
    ####
    return int(bool(errors))
  ####
  errors = check_inventory(args.inventory, args.base or 'upstream/main')
  if args.check_roadmap:
    errors.extend(check_roadmap_snapshot(ROOT / 'docs/product_suite_execution_roadmap_v1.md', args.inventory))
  ####
  if args.review_coverage or args.require_reviewed:
    coverage = review_coverage(args.inventory)
    print(f"dispositioned: {len(coverage['dispositioned'])}; pending: {len(coverage['pending'])}")
    if args.review_coverage:
      for name in coverage['pending']:
        print(f'pending review: {name}')
      ####
    ####
    if args.require_reviewed and coverage['pending']:
      errors.append('candidate has paths awaiting review')
    ####
  ####
  for error in errors:
    print(error)
  ####
  if not errors:
    print('candidate inventory matches the branch delta and worktree')
  ####
  return int(bool(errors))
####


if __name__ == '__main__':
  raise SystemExit(main())
####
