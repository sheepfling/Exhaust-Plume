"""Checks for the CI JUnit diagnostic reader."""

import pytest

from scripts.summarize_pytest_junit import main, summarize


def test_junit_summary_preserves_failure_and_error_details(tmp_path) -> None:
  path = tmp_path / 'results.xml'
  path.write_text(
    '<testsuites><testsuite><testcase classname="a" name="ok"/>'
    '<testcase classname="a" name="bad"><failure message="assertion"/></testcase>'
    '<testcase classname="b" name="broken"><error message="setup"/></testcase>'
    '<testcase classname="b" name="skip"><skipped/></testcase></testsuite></testsuites>'
  )
  result = summarize(path)
  assert result['counts'] == {'passed': 1, 'failure': 1, 'error': 1, 'skipped': 1}
  assert result['issues'] == [
    {'classname': 'a', 'name': 'bad', 'outcome': 'failure', 'message': 'assertion'},
    {'classname': 'b', 'name': 'broken', 'outcome': 'error', 'message': 'setup'},
  ]
####


def test_junit_module_summary_cli(tmp_path, monkeypatch) -> None:
  import json
  import sys

  path = tmp_path / 'results.xml'
  path.write_text('<testsuite><testcase classname="tests.example" name="bad"><failure/></testcase>'
                  '<testcase classname="tests.example" name="broken"><error/></testcase></testsuite>')
  output = tmp_path / 'summary.json'
  monkeypatch.setattr(sys, 'argv', ['summary', str(path), '--by-module', '--output', str(output)])
  assert main() == 0
  assert json.loads(output.read_text())['modules'] == {'tests.example': {'failure': 1, 'error': 1}}
####


def test_junit_summary_rejects_empty_or_unrelated_xml(tmp_path) -> None:
  path = tmp_path / 'results.xml'
  for xml in ('<other/>', '<testsuites/>'):
    path.write_text(xml)
    with pytest.raises(ValueError):
      summarize(path)
    ####
  ####
####


@pytest.mark.parametrize('declared', ['2', '-1', 'invalid'])
def test_junit_summary_rejects_inconsistent_test_counts(tmp_path, declared) -> None:
  path = tmp_path / 'results.xml'
  path.write_text(
    f'<testsuites><testsuite tests="{declared}"><testcase name="ok"/></testsuite></testsuites>'
  )
  with pytest.raises(ValueError, match='JUnit test count'):
    summarize(path)
  ####
####


@pytest.mark.parametrize('xml', [
  '<testsuites tests="2"><testsuite tests="1"><testcase name="ok"/></testsuite></testsuites>',
  '<testsuite skipped="1"><testcase name="ok"/></testsuite>',
  '<testsuite skipped="invalid"><testcase name="ok"/></testsuite>',
  '<testsuites><testcase name="orphan"/></testsuites>',
  '<testsuites><testsuite><testcase name="ok"/></testsuite><testcase name="orphan"/></testsuites>',
  '<testsuite errors="1"><testcase name="ok"/></testsuite>',
  '<testsuites failures="1"><testsuite><testcase name="ok"/></testsuite></testsuites>',
  '<testsuite failures="2"><testcase name="bad"><failure/></testcase></testsuite>',
  '<testsuite failures="invalid"><testcase name="ok"/></testsuite>',
  '<testsuite><error message="broken"/><testcase name="ok"/></testsuite>',
  '<testsuite><testsuite><testcase name="nested"/></testsuite></testsuite>',
  '<testsuite><testcase name="hidden"><wrapper><failure/></wrapper></testcase></testsuite>',
  '<testsuite><testcase name="hidden"><wrapper><error/></wrapper></testcase></testsuite>',
  '<testsuite><testcase name="hidden"><wrapper><skipped/></wrapper></testcase></testsuite>',
  '<testsuite><properties><failure/></properties><testcase name="ok"/></testsuite>',
  '<testsuites><testsuite><testcase name="ok"/></testsuite><wrapper><error/></wrapper></testsuites>',
  '<testsuite><properties><skipped/></properties><testcase name="ok"/></testsuite>',
])
def test_junit_summary_rejects_hidden_or_misplaced_outcomes(tmp_path, xml) -> None:
  path = tmp_path / 'results.xml'
  path.write_text(xml)
  with pytest.raises(ValueError):
    summarize(path)
  ####
####
