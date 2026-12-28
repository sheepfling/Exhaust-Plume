"""An alternative pressure limit never changes a guide field or certifies a truncated train."""

from __future__ import annotations

from copy import deepcopy
import csv
from io import StringIO
import json

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase
from scripts import coverage_decay as d, validate_decay_coupling as paired
from scripts.coverage_full import FIXTURE
from scripts.coverage_matrix import csv_text
from scripts.coverage_refined import published
from scripts.coverage_shapes import guide


def test_whole_cycles_count_and_an_intermediate_peak_restarts_the_test():
  peaks = [.009, .012, .01, .008, .005]
  assert d.first_decay(peaks, .01, 1) == 1
  assert d.first_decay(peaks, .01, 2) == 4
  assert d.first_decay(peaks, .01, 3) == 5
  assert d.first_decay(peaks, .005, 2) is None
  with pytest.raises(ValueError, match='Invalid pressure'):
    d.first_decay([.009, float('nan')], .01, 2)
  ####
####


@pytest.fixture(scope='module')
def extension():
  base = FullPlumeCase.model_validate_json(FIXTURE.read_bytes(), strict=True).with_pressure_checks(extended=True)
  rows = []
  for speed, name, end in zip((0., 50.), paired.PAIR, (9.3080401, 8.4644055), strict=True):
    cfg = base.model_copy(update=dict(wind_mps=(0., speed, 0.), case_id=name))
    rows.append(dict(case_id=name, route='train', complete_cells=14, shock_end_m=end, train_status=d.fine.DECAY,
                     input_digest_sha256=canonical_digest(cfg), input=cfg.model_dump(mode='json')))
  ####
  group, = d.jobs(rows)
  return rows, d.evaluate(group)
####


def test_extended_history_reproduces_the_reference_then_reaches_a_tighter_cutoff(extension):
  rows, cycles = extension
  text, series = d.project(rows, csv_text(cycles))
  assert len(list(csv.DictReader(StringIO(text)))) == 14
  assert series['rules'] == d.RULES
  still, bent = (series['cases'][name] for name in paired.PAIR)
  for a, b, (limit, _) in zip(still, bent, d.RULES, strict=True):
    assert a[0] == b[0] and 0 < b[1] < a[1] and b[2] == a[2] <= limit
    assert a[4] is b[4] is None
  ####
  assert [q[0] for q in still] == [9, 12, 13, 14, 15, 17, 22]
  assert still[3][3] == bent[3][3] == 0.
  assert len(cycles) == 23
  assert any('64-ring' in row for row in d.summary(series))
####


def test_a_step_limit_leaves_only_the_earlier_confirmed_pressure_distances(extension):
  rows, cycles = extension
  short = [dict(r, extended_stop='step-limit') for r in cycles[:14]]
  _, study = d.project(rows, csv_text(short))
  for trials in study['cases'].values():
    assert trials[3][0] == 14
    assert trials[-1] == [None, None, None, None, 'step-limit']
  ####
  for key, value in [('cell', 4), ('flux_error_bound', 1.e-4), ('end_over_radius', 0.),
                     ('peak_departure', -1.), ('minimum_axial_mach', 1.), ('extended_stop', 'bad')]:
    changed = deepcopy(short)
    changed[1][key] = value
    with pytest.raises(ValueError, match='Invalid extended cycle'):
      d.project(rows, csv_text(changed))
    ####
  ####
  with pytest.raises(ValueError, match='Incorrect final'):
    d.project(rows, csv_text(cycles[:14]))
  ####
  with pytest.raises(ValueError, match='Bad coupled'):
    d.project([dict(r, shock_end_m=1.) for r in rows], csv_text(short))
  ####
####


def test_all_pressure_rules_use_the_published_inputs_and_verify_the_coupled_example():
  rows = published(guide())
  size = json.loads((d.COVERAGE/'sizes.html').read_text(encoding='utf-8').split('id="sizes-data">')[1].split('</script>')[0])
  expected = {r['case_id'] for r in rows if r['route'] == 'train'}
  assert expected == size['decayStudy']['cases'].keys()
  assert size['decayStudy']['rules'] == [list(r) for r in d.RULES]
  with d.OUTPUT.open(encoding='utf-8') as stream:
    rules = list(csv.DictReader(stream))
  ####
  with paired.OUTPUT.open(encoding='utf-8') as stream:
    controls = list(csv.DictReader(stream))
  ####
  assert len(rules) == len(d.RULES)*len(expected)
  assert paired.confirm(rows, rules, controls) == 70
  comparison = paired.guide_data(rows, rules, reversed(controls))
  assert comparison == size['decayStudy']['coupled']
  for name in paired.PAIR:
    trials = comparison[name]
    # Only the 1,024-ring repeat adds a fourteenth cell at the two-cycle, 2% threshold.
    assert [t['cells'] for t in trials] == [[9, 11], [12, 14], [13, 15], [14, 16], [15, 17], [16, 18], [21, 24]]
    assert len({t['regions'][0]['end_m'] for t in trials}) == len({t['regions'][2]['end_m'] for t in trials}) == 1
    assert trials[0]['regions'][1]['end_m'] < trials[3]['regions'][1]['end_m'] < trials[-1]['regions'][1]['end_m']
  ####
  two_percent = [q for q in controls if float(q['pressure_tolerance']) == .02]
  assert len(two_percent) == 10
  assert {(q['cells_512'], q['cells_1024']) for q in two_percent} == {('13', '14')}
  for k, bad, message in [('path_1024_m', 'NaN', 'Inconsistent pressure'), ('path_512_m', 'NaN', 'Inconsistent pressure'), ('cells_384', '42', 'Inconsistent pressure'),
                          ('gas_mass_kg', '-1', 'Invalid gas'), ('crosswind_mps', '15', 'Inconsistent pressure')]:
    altered = [*controls[:-1], dict(controls[-1], **{k: bad})]
    with pytest.raises(ValueError, match=message):
      paired.guide_data(rows, rules, altered)
    ####
  ####
  controls[-1]['pressure_path_m'] = '1'
  with pytest.raises(ValueError, match='Failed pressure prediction'):
    paired.confirm(rows, rules, controls)
  ####
####
