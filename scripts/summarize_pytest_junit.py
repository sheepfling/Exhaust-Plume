"""Summarize pytest JUnit XML without interpreting test failures as passes."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import BinaryIO
import xml.etree.ElementTree as ET


def summarize(path: Path | BinaryIO) -> dict[str, object]:
  """Return individual failures and counts from a pytest JUnit report."""
  root = ET.parse(path).getroot()
  if root.tag not in ('testsuite', 'testsuites'):
    raise ValueError('expected a JUnit testsuite or testsuites document')
  ####
  suites = [root] if root.tag == 'testsuite' else list(root.findall('testsuite'))
  if not suites or (root.tag == 'testsuites' and any(
    child.tag in ('testcase', 'failure', 'error') for child in root
  )):
    raise ValueError('JUnit cases must belong to a testsuite')
  ####
  for suite in suites:
    if any(child.tag in ('testsuite', 'testsuites', 'failure', 'error') for child in suite):
      raise ValueError('unexpected JUnit suite structure')
    ####
    cases = suite.findall('testcase')
    if 'tests' in suite.attrib:
      try:
        declared = int(suite.attrib['tests'])
      except ValueError as error:
        raise ValueError('invalid JUnit test count') from error
      ####
      if declared != len(cases):
        raise ValueError('JUnit test count does not match recorded cases')
      ####
    ####
  ####
  if sum(len(suite.findall('testcase')) for suite in suites) != len(list(root.iter('testcase'))):
    raise ValueError('JUnit cases must belong to a testsuite')
  ####
  outcomes = ('failure', 'error', 'skipped')
  all_outcomes = sum(element.tag in outcomes for element in root.iter())
  case_outcomes = sum(child.tag in outcomes for case in root.iter('testcase') for child in case)
  if all_outcomes != case_outcomes:
    raise ValueError('JUnit outcomes must be direct children of a testcase')
  ####
  containers = suites + ([root] if root.tag == 'testsuites' else [])
  for container in containers:
    for attribute, tag in (('tests', 'testcase'), ('failures', 'failure'), ('errors', 'error'), ('skipped', 'skipped')):
      if attribute not in container.attrib:
        continue
      ####
      try:
        declared = int(container.attrib[attribute])
      except ValueError as error:
        raise ValueError('invalid JUnit outcome count') from error
      ####
      actual = (
        len(list(container.iter('testcase'))) if tag == 'testcase'
        else sum(case.find(tag) is not None for case in container.iter('testcase'))
      )
      if declared != actual:
        raise ValueError('JUnit outcome count does not match recorded cases')
      ####
    ####
  ####
  counts: Counter[str] = Counter()
  issues: list[dict[str, str]] = []
  for case in root.iter('testcase'):
    outcomes = [child for child in case if child.tag in ('failure', 'error', 'skipped')]
    if not outcomes:
      counts['passed'] += 1
      continue
    ####
    # Pytest may report both a call failure and a teardown error.
    outcome = 'error' if any(item.tag == 'error' for item in outcomes) else outcomes[0].tag
    counts[outcome] += 1
    if outcome in ('failure', 'error'):
      for item in outcomes:
        if item.tag in ('failure', 'error'):
          issues.append({
            'classname': case.get('classname', ''), 'name': case.get('name', ''),
            'outcome': item.tag, 'message': item.get('message', ''),
          })
        ####
      ####
    ####
  ####
  if not counts:
    raise ValueError('JUnit report contains no test cases')
  ####
  return {'counts': dict(counts), 'issues': issues}
####


def main() -> int:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('junit', type=Path)
  parser.add_argument('--output', type=Path)
  parser.add_argument('--by-module', action='store_true', help='group failures and errors by test module')
  args = parser.parse_args()
  report = summarize(args.junit)
  if args.by_module:
    groups: dict[str, dict[str, int]] = {}
    issues = report['issues']
    assert isinstance(issues, list)
    for issue in issues:
      group = groups.setdefault(issue['classname'], {})
      outcome = issue['outcome']
      group[outcome] = group.get(outcome, 0) + 1
    ####
    report = {'counts': report['counts'], 'modules': dict(sorted(groups.items()))}
  ####
  text = json.dumps(report, indent=2) + '\n'
  if args.output:
    args.output.write_text(text, encoding='utf-8')
  else:
    print(text, end='')
  ####
  return 0
####


if __name__ == '__main__':
  raise SystemExit(main())
####
