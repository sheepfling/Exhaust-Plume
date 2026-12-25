"""Regression checks for the repository CI runner."""

import scripts.ci as ci


def test_hosted_ci_retains_diagnostic_evidence() -> None:
  import yaml

  workflow = yaml.safe_load((ci.ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8'))
  job = workflow['jobs']['test']
  steps = job['steps']
  run = next(step for step in steps if step.get('name') == 'Run repository CI')
  summary = next(step for step in steps if step.get('name') == 'Summarize test evidence')
  upload = next(step for step in steps if step.get('uses') == 'actions/upload-artifact@v4')
  assert '--report "$RUNNER_TEMP/exhaust-ci/ci.json"' in run['run']
  assert '--junit "$RUNNER_TEMP/exhaust-ci/pytest.xml"' in run['run']
  assert 'scripts.summarize_pytest_junit' in summary['run']
  assert summary['if'] == upload['if'] == 'always()'
  assert steps.index(run) < steps.index(summary) < steps.index(upload)
  assert upload['with']['path'] == '${{ runner.temp }}/exhaust-ci/'
  assert '${{ matrix.python-version }}' in upload['with']['name']
####


def test_hosted_ci_retains_exact_commit_distribution_evidence() -> None:
  import yaml

  workflow = yaml.safe_load((ci.ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8'))
  steps = workflow['jobs']['test']['steps']
  build = next(step for step in steps if step.get('name') == 'Build exact-commit distribution evidence')
  upload = next(step for step in steps if step.get('name') == 'Retain exact-commit distribution evidence')
  assert '--source-commit "$GITHUB_SHA"' in build['run']
  assert '--artifacts "$RUNNER_TEMP/exhaust-release-build"' in build['run']
  assert build['if'] == upload['if'] == "success() && matrix.python-version == '3.12'"
  assert steps.index(build) < steps.index(upload)
  assert upload['with']['path'] == '${{ runner.temp }}/exhaust-release-build/'
  assert upload['with']['if-no-files-found'] == 'error'
  assert '${{ github.sha }}' in upload['with']['name']
####


def test_ci_stops_on_first_failure(monkeypatch) -> None:
  commands = (('first',), ('second',), ('third',))
  called = []

  def run(command):
    called.append(command)
    return 7 if command == commands[1] else 0
  ####

  monkeypatch.setattr(ci, 'ci_commands', lambda: commands)
  monkeypatch.setattr(ci, 'run_command', run)
  assert ci.main(()) == 7
  assert called == list(commands[:2])
####


def test_ci_keep_going_reports_all_failures(monkeypatch, capsys) -> None:
  commands = (('first',), ('second',), ('third',))
  called = []

  def run(command):
    called.append(command)
    return 0 if command == commands[1] else 3
  ####

  monkeypatch.setattr(ci, 'ci_commands', lambda: commands)
  monkeypatch.setattr(ci, 'run_command', run)
  assert ci.main(('--keep-going',)) == 1
  assert called == list(commands)
  stderr = capsys.readouterr().err
  assert 'FAILED (3): first' in stderr
  assert 'FAILED (3): third' in stderr
  assert 'FAILED (3): second' not in stderr
####


def test_ci_keep_going_success(monkeypatch) -> None:
  monkeypatch.setattr(ci, 'ci_commands', lambda: (('ok',),))
  monkeypatch.setattr(ci, 'run_command', lambda command: 0)
  assert ci.main(('--keep-going',)) == 0
####


def test_offline_build_is_explicit_and_does_not_change_default() -> None:
  default = ci.ci_commands('python')
  offline = ci.ci_commands('python', offline_build=True)
  assert default[:-1] == offline[:-1]
  assert default[-1] == ('python', '-m', 'scripts.check_build')
  assert offline[-1] == (*default[-1], '--offline')
####


def test_ci_report_records_partial_failure_and_checkout(tmp_path, monkeypatch) -> None:
  import json

  monkeypatch.setattr(ci, 'ci_commands', lambda: (('first',), ('second',)))
  monkeypatch.setattr(ci, 'run_command', lambda command: 7)
  monkeypatch.setattr(ci, '_candidate_state', lambda: {'head': 'abc', 'clean': False})
  path = tmp_path / 'report.json'
  assert ci.main(('--report', str(path))) == 7
  report = json.loads(path.read_text())
  assert report['planned_commands'] == [['first'], ['second']]
  assert len(report['results']) == 1
  assert report['results'][0]['return_code'] == 7
  assert report['candidate_before'] == report['candidate_after']
  assert report['all_commands_passed'] is False
  assert report['release_acceptance'] is False
####


def test_candidate_state_detects_changes_with_unchanged_git_status(tmp_path, monkeypatch) -> None:
  import subprocess

  subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
  subprocess.run([
    'git', '-C', str(tmp_path), '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
    'commit', '--allow-empty', '-qm', 'initial',
  ], check=True)
  monkeypatch.setattr(ci, 'ROOT', tmp_path)
  path = tmp_path / 'untracked.txt'
  path.write_text('first')
  first = ci._candidate_state()
  path.write_text('second')
  second = ci._candidate_state()
  assert first['status_sha256'] == second['status_sha256']
  assert first['content_sha256'] != second['content_sha256']
  assert second['clean'] is False
####


def test_ci_report_marks_changed_candidate(tmp_path, monkeypatch) -> None:
  import json

  states = iter(({'content_sha256': 'first'}, {'content_sha256': 'second'}))
  monkeypatch.setattr(ci, '_candidate_state', lambda: next(states))
  monkeypatch.setattr(ci, 'ci_commands', lambda: (('ok',),))
  monkeypatch.setattr(ci, 'run_command', lambda command: 0)
  path = tmp_path / 'report.json'
  assert ci.main(('--report', str(path))) == 0
  assert json.loads(path.read_text())['candidate_unchanged'] is False
####


def test_ci_junit_option_is_recorded_in_executed_command(tmp_path, monkeypatch) -> None:
  import json

  monkeypatch.setattr(ci, 'ci_commands', lambda: (('python', '-m', 'pytest', '-q'),))
  monkeypatch.setattr(ci, 'run_command', lambda command: 1)
  monkeypatch.setattr(ci, '_candidate_state', lambda: {'content_sha256': 'same'})
  report = tmp_path / 'report.json'
  junit = tmp_path / 'junit.xml'
  assert ci.main(('--report', str(report), '--junit', str(junit))) == 1
  result = json.loads(report.read_text())
  assert result['junit_path'] == str(junit)
  assert result['results'][0]['command'][-1] == f'--junitxml={junit}'
####


def test_ci_rejects_existing_or_colliding_outputs(tmp_path, monkeypatch) -> None:
  import pytest

  monkeypatch.setattr(ci, 'run_command', lambda command: pytest.fail('must not start'))
  existing = tmp_path / 'existing.json'
  existing.write_text('preserve')
  with pytest.raises(SystemExit) as error:
    ci.main(('--report', str(existing)))
  ####
  assert error.value.code == 2
  assert existing.read_text() == 'preserve'
  same = tmp_path / 'new'
  with pytest.raises(SystemExit):
    ci.main(('--report', str(same), '--junit', str(same)))
  ####
  assert not same.exists()
####


def test_ci_report_binds_junit_bytes(tmp_path, monkeypatch) -> None:
  import hashlib
  import json

  junit = tmp_path / 'junit.xml'
  report = tmp_path / 'report.json'
  monkeypatch.setattr(ci, 'ci_commands', lambda: (('python', '-m', 'pytest', '-q'),))
  monkeypatch.setattr(ci, '_candidate_state', lambda: {'content_sha256': 'same'})

  def run(command):
    junit.write_text('<testsuites/>')
    return 0
  ####

  monkeypatch.setattr(ci, 'run_command', run)
  assert ci.main(('--report', str(report), '--junit', str(junit))) == 0
  assert json.loads(report.read_text())['junit_sha256'] == hashlib.sha256(junit.read_bytes()).hexdigest()
####


def test_ci_rejects_dangling_output_symlinks(tmp_path, monkeypatch) -> None:
  import pytest

  monkeypatch.setattr(ci, 'run_command', lambda command: pytest.fail('must not start'))
  link = tmp_path / 'link'
  link.symlink_to(tmp_path / 'missing')
  for option in ('--report', '--junit'):
    with pytest.raises(SystemExit) as error:
      ci.main((option, str(link)))
    ####
    assert error.value.code == 2
  ####
  assert link.is_symlink()
  assert not (tmp_path / 'missing').exists()
####


def test_ci_preserves_report_created_during_run(tmp_path, monkeypatch) -> None:
  report = tmp_path / 'report.json'
  monkeypatch.setattr(ci, 'ci_commands', lambda: (('ok',),))
  monkeypatch.setattr(ci, '_candidate_state', lambda: {'content_sha256': 'same'})

  def run(command):
    report.write_text('preserve')
    return 0
  ####

  monkeypatch.setattr(ci, 'run_command', run)
  assert ci.main(('--report', str(report))) == 1
  assert report.read_text() == 'preserve'
####
