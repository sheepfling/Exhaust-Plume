"""Run the same repository checks locally and in GitHub Actions."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]


def ci_commands(
    python: str = sys.executable, *, offline_build: bool = False,
) -> tuple[tuple[str, ...], ...]:
  """Return the ordered, platform-independent CI commands."""
  return (
      (python, "-m", "pytest", "-q"),
      (python, "-m", "scripts.test_lanes", "--check"),
      (python, "-m", "ruff", "check", "src", "scripts", "tests"),
      (python, "-m", "scripts.check_scope_markers"),
      (python, "-m", "scripts.check_rumdl"),
      (python, "-m", "scripts.check_implementation_packet"),
      (python, "-m", "scripts.check_pyright"),
      (python, "scripts/check_public_contract_assets.py"),
      (python, "-m", "scripts.validate_product_lanes"),
      (python, "-m", "scripts.check_build", *(("--offline",) if offline_build else ())),
  )
####


def run_command(command: Sequence[str]) -> int:
  """Run one check from the repository root with source imports enabled."""
  environment = os.environ.copy()
  source_path = str(ROOT / "src")
  existing_pythonpath = environment.get("PYTHONPATH")
  environment["PYTHONPATH"] = os.pathsep.join(
      path for path in (source_path, existing_pythonpath) if path
  )
  try:
    completed = subprocess.run(command, cwd=ROOT, env=environment, check=False)
  except OSError as error:
    print(f"CI command could not start: {' '.join(command)}: {error}", file=sys.stderr)
    return 1
  ####
  return completed.returncode
####


def _candidate_state() -> dict[str, str | bool | None]:
  """Identify the checkout used for a diagnostic CI record."""
  try:
    head = subprocess.check_output(
      ['git', '-C', str(ROOT), 'rev-parse', '--verify', 'HEAD'], text=True,
    ).strip()
    status = subprocess.check_output(
      ['git', '-C', str(ROOT), 'status', '--porcelain=v1', '--untracked-files=all'],
    )
    paths = subprocess.check_output(
      ['git', '-C', str(ROOT), 'ls-files', '-z', '--cached', '--others', '--exclude-standard'],
    ).split(b'\0')
    content = sha256()
    for raw in sorted(set(paths) - {b''}):
      path = ROOT / os.fsdecode(raw)
      content.update(len(raw).to_bytes(8, 'big') + raw)
      if path.is_symlink():
        data = os.fsencode(os.readlink(path))
        content.update(b'link' + sha256(data).digest())
      elif path.is_file():
        digest = sha256()
        with path.open('rb') as stream:
          for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
          ####
        ####
        content.update(b'file' + bytes([bool(path.stat().st_mode & 0o111)]) + digest.digest())
      elif not path.exists():
        content.update(b'missing')
      else:
        raise OSError(f'unsupported candidate entry: {path}')
      ####
    ####
  except (OSError, subprocess.CalledProcessError):
    return {'head': None, 'clean': None, 'status_sha256': None, 'content_sha256': None}
  ####
  return {
    'head': head, 'clean': not status, 'status_sha256': sha256(status).hexdigest(),
    'content_sha256': content.hexdigest(),
  }
####


def main(argv: Sequence[str] = ()) -> int:
  """Run each CI command in order, stopping at the first failure."""
  parser = argparse.ArgumentParser(
      description="Run the repository checks in the same order as CI.",
  )
  parser.add_argument(
      "--keep-going", action="store_true",
      help="run every check and report failures at the end",
  )
  parser.add_argument(
      "--offline-build", action="store_true",
      help="use installed build dependencies for diagnostics; ineligible for release",
  )
  parser.add_argument(
      '--report', type=Path,
      help='write a diagnostic JSON record of commands, results and checkout state',
  )
  parser.add_argument(
      '--junit', type=Path,
      help='write pytest JUnit XML for individual failure triage',
  )
  arguments = parser.parse_args(argv)
  requested_outputs = [path for path in (arguments.report, arguments.junit) if path is not None]
  if any(path.is_symlink() for path in requested_outputs):
    parser.error('diagnostic output files must not be symlinks')
  ####
  if any(not path.parent.is_dir() for path in requested_outputs):
    parser.error('diagnostic output parent directories must exist')
  ####
  outputs = [path.resolve() for path in requested_outputs]
  if len(set(outputs)) != len(outputs):
    parser.error('--report and --junit must name different files')
  ####
  if any(path.exists() for path in outputs):
    parser.error('diagnostic output files must not already exist')
  ####
  failures: list[tuple[tuple[str, ...], int]] = []
  commands = ci_commands(offline_build=True) if arguments.offline_build else ci_commands()
  before = _candidate_state() if arguments.report else None
  results = []
  started_at = datetime.now(timezone.utc).isoformat()
  for command in commands:
    executed = command
    if arguments.junit and tuple(command[1:3]) == ('-m', 'pytest'):
      executed = (*command, f'--junitxml={arguments.junit.resolve()}')
    ####
    print(f"$ {' '.join(executed)}", flush=True)
    started = monotonic()
    return_code = run_command(executed)
    results.append({
      'command': list(executed), 'return_code': return_code,
      'elapsed_seconds': round(monotonic() - started, 6),
    })
    if return_code:
      failures.append((command, return_code))
      if not arguments.keep_going:
        break
      ####
    ####
  ####
  if arguments.report:
    report = {
      'schema': 'exhaust-plume.ci-diagnostic@1',
      'started_at': started_at,
      'finished_at': datetime.now(timezone.utc).isoformat(),
      'candidate_before': before,
      'candidate_after': _candidate_state(),
      'offline_build': arguments.offline_build,
      'junit_path': str(arguments.junit.resolve()) if arguments.junit else None,
      'junit_artifact': (
        arguments.junit.name if arguments.junit and
        arguments.junit.resolve().parent == arguments.report.resolve().parent else None
      ),
      'junit_sha256': (
        sha256(arguments.junit.read_bytes()).hexdigest()
        if arguments.junit and arguments.junit.is_file() else None
      ),
      'planned_commands': [list(command) for command in commands],
      'results': results,
      'all_commands_passed': len(results) == len(commands) and not failures,
      'release_acceptance': False,
    }
    report['candidate_unchanged'] = (
      before is not None and before.get('content_sha256') is not None
      and before == report['candidate_after']
    )
    try:
      with arguments.report.open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(report, indent=2) + '\n')
      ####
    except OSError as error:
      print(f'CI report could not be created: {error}', file=sys.stderr)
      return 1
    ####
  ####
  if failures:
    for command, return_code in failures:
      print(f"FAILED ({return_code}): {' '.join(command)}", file=sys.stderr)
    ####
    return 1 if arguments.keep_going else failures[0][1]
  ####
  return 0
####


if __name__ == "__main__":
  raise SystemExit(main(sys.argv[1:]))
####
