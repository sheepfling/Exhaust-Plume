"""Check every additional gas and temperature at its own nozzle, inlet state and winds."""

from base64 import b64decode

from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import zlib

import pytest

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from scripts import coverage_gas as gas, coverage_mixed as mixed, coverage_mixed_supplies as survey, coverage_pairs as pairs


def read(path):
  with path.open(encoding='utf-8') as stream:
    yield from csv.DictReader(stream)
  ####
####


@pytest.fixture(scope='module', params=[False, True], ids=['other-gases', 'other-temperatures'])
def supply(request):
  thermal = request.param
  settings, _ = survey.specifications(thermal=thermal)
  folder = survey.TEMPERATURES if thermal else survey.DIR
  return settings['supplies'], folder, dict(survey.supplemental(thermal=thermal))
####


def test_pressure_selection_is_reevaluated_for_each_gas():
  spec = survey.specifications()
  chosen = list(survey.launches(spec))
  assert Counter(c.gas.gamma for _, _, c, _, _ in chosen) == {1.2: 136, 1.67: 136}
  originals = gas._references()
  sources = set()
  cases = set()
  for _, _, cfg, scale, plan in chosen:
    outlet = discharge(cfg)
    assert cfg.total_temperature_K == 800. and cfg.total_pressure_Pa == 2026500.
    assert cfg.case_id not in sources and outlet.branch == 'supersonic'
    sources.add(cfg.case_id)
    assert .25 <= outlet.pressure_Pa/cfg.ambient_pressure_Pa <= 4.
    assert abs(outlet.pressure_Pa/cfg.ambient_pressure_Pa-1.) > 1.e-10 or cfg.lip_slope
    assert scale == max(1, round((outlet.mach**2-1.)**.5))
    ids = survey._guide_ids(cfg, originals)
    assert set(ids) == {'0', '50'} and len(set(ids.values())) == 2
    for label, control in mixed.trials.cases(cfg, plan['atlas'], scale):
      assert control.gas == cfg.gas and control.geometry == cfg.geometry
      ratio = 1.5 if label == 'late' else 1.
      assert control.march.mixed_handoff_diameters == ratio*scale
      assert not control.verification_rings and control.march.max_iterations == 30000
      cases.add(canonical_digest(control))
    ####
  ####
  assert len(cases) == 2720 and survey.supply_config(1.4, 800.) is None
  with pytest.raises(ValueError, match='Unsupported'):
    survey.read_study(1.2, 600.)
  ####
####


def test_supplies_do_not_substitute_for_a_failed_march(supply):
  settings, folder, launches = supply
  assert len(launches) == sum(s['launches'] for s in settings)
  attempts, transfers, inventories = [], defaultdict(list), defaultdict(list)
  for row in read(folder/survey.HANDOFFS.name):
    transfers[row['case_id']].append(row)
  ####
  for row in read(folder/survey.REGIONS.name):
    inventories[row['case_id']].append(row)
  ####
  for name, setting in launches.items():
    checks = setting['trials']
    attempts.extend(checks)
    assert len(checks) == 10
    assert all(t['source_id'] == name and t['production_allowed'] == 'no' for t in checks)
    assert bool(setting['fields']) == all(t['stop'] == mixed.trials.DECAY and not t['caution'] for t in checks)
    for wind, field in setting['fields'].items():
      cfg = FullPlumeCase.model_validate_json(json.dumps(field['input']), strict=True)
      assert cfg.wind_mps == (0., float(wind), 0.)
      assert canonical_digest(cfg) == field['input_digest_sha256']
      assert all(cfg.gas.gamma == q['gamma'] for q in checks)
      assert field['cell_error_bound'] <= 1.e-8
      assert field['guide_id'] == setting['guide_ids'][wind]
      assert field['shock_end_m'] == checks[3]['still_decay_m' if wind == '0' else 'wind_decay_m']
      faces = transfers.pop(cfg.case_id)
      gas_rows = inventories.pop(cfg.case_id)
      assert len(faces) == field['complete_cells'] == len(field['cycles'])
      assert all(row['source_digest_sha256'] == field['input_digest_sha256'] and row['reference_id'] == field['guide_id']
                 for row in gas_rows+faces)
      assert max(float(r[k]) for r in faces for k in gas.BALANCES) <= 1.e-8
      assert all(a['outlet_station'] == b['inlet_station'] and a['end_m'] == b['start_m']
                 for a, b in zip(faces, faces[1:]))
      assert [c[3] for c in field['cycles'][-2:]] == [1, 2]
      assert all(c[2] <= .01 for c in field['cycles'][-2:])
      for i in (2, 3, 4, 25, 26):
        whole = field['fields'][0][i]
        assert sum(c[1][i] for c in field['cycles'])+field['parts']['layer'][1][i] == pytest.approx(whole, rel=2.e-7)
      ####
    ####
  ####
  assert not transfers and not inventories
  assert len(attempts) == len({q['input_sha256'] for q in attempts}) == 10*len(launches)
  saved = list(read(folder/survey.TABLE.name))
  index = {t['input_sha256']: t for t in attempts}
  assert len(saved) == len(index) == len({q['input_sha256'] for q in saved})
  assert survey.csv_text([index[q['input_sha256']] for q in saved]) == (folder/survey.TABLE.name).read_text(encoding='utf-8')
####


def test_matrix_links_and_mesh_audit_match_selected_gas(supply):
  settings, folder, launches = supply
  section = 'mixed_temperatures' if folder == survey.TEMPERATURES else 'mixed_supplies'
  reports = json.loads((mixed.COVERAGE/(section+'_meshes_v1.json')).read_bytes())
  page = pairs.OUTPUT.read_bytes()
  controls = {(s['gamma'], s['temperature_K']) for s in settings}
  rows = [q for q in read(mixed.COMPARISON) if (float(q['gamma']), float(q['reservoir_K'])) in controls]
  assert len(rows) == len({q['guide_id'] for q in rows}) == 2*len(launches)
  expected = dict(train=432, bulk=1156) if folder == survey.TEMPERATURES else dict(train=126, bulk=418)
  assert Counter(q['standard'] for q in rows) == expected
  matched = {guide: (s, wind) for s in launches.values() for wind, guide in s['guide_ids'].items()}
  for gamma, temperature in sorted(controls):
    tag = f'{gamma:g}-{temperature:g}'
    encoded = page.split(f'data-supply="{tag}">'.encode())[1].split(b'</script>')[0]
    data = zlib.decompress(b64decode(encoded, validate=True))
    ledger = reports[tag]
    value = json.loads(data)
    assert value['gamma'] == gamma and value['temperature'] == temperature
    assert len(value['mixed']) == ledger['launches'] == (125 if gamma == 1.4 else 136)
    assert ledger['data_sha256'] == sha256(data).hexdigest()
    assert ledger['fields']+ledger['withheld'] == 2*ledger['launches']
    assert ledger['shared_faces'] == 2*(ledger['cells']-ledger['fields'])
    assert ledger['files'] == 4*ledger['fields']
    assert ledger['inventory_error'] <= 3.e-7 and max(v['peak'] for v in ledger['volumes'].values()) <= .005
    passed = []
    for r in rows:
      if (float(r['gamma']), float(r['reservoir_K'])) != (gamma, temperature):
        continue
      ####
      record, wind = matched.pop(r['guide_id'])
      address = r['comparison']
      assert address.endswith('gas='+tag)
      key = address.split('#')[1].split('/0.1/')[0]
      assert value['pairs'][key][wind]['guide_id'] == record['guide_ids'][wind]
      assert value['pairs'][key][wind]['route'] == r['standard']
      assert value['mixed'][key] == record
      if r['experimental'] != 'conditional':
        assert wind not in record['fields'] and not r['mixed_complete_cells']
        continue
      ####
      field = record['fields'][wind]
      assert field['input_digest_sha256'] == r['mixed_input_sha256']
      assert field['fields'][2][0] == float(r['mixed_ten_end_m'])
      passed.append(field['complete_cells'])
    ####
    assert len(passed) == ledger['fields'] and sum(passed) == ledger['cells']
  ####
  assert not matched
####


def test_temperature_comparison_joins_identical_settings_across_all_gases():
  rows = list(read(mixed.COMPARISON))
  assert len(rows) == 2382
  by_id = {q['guide_id']: q for q in rows}
  summary = list(read(mixed.THERMAL))
  assert len(summary) == 794
  assert Counter(q['shape'] for q in summary) == {'straight': 397, 'curved': 397}
  for r in summary:
    triplet = []
    for temp in (500, 800, 1500):
      tag = f't{temp}_'
      point = by_id.pop(r[tag+'guide_id'])
      assert (float(point['reservoir_K']), point['setting']) == (temp, r['setting'])
      assert all(r[k] == point[k] for k in ('group', 'shape', 'area_ratio', 'nozzle', 'lip_angle_deg', 'ambient_Pa',
                                            'ambient_K', 'gamma', 'crosswind_mps', 'reservoir_Pa', 'exit_diameter_m'))
      stops = {tag+k for k in ('temperature_limit_m', 'relative_speed_limit_m', 'exhaust_limit_m', 'last_limit')}
      assert all(value == point[k[len(tag):]] for k, value in r.items() if k.startswith(tag) and k not in stops)
      triplet.append(point)
    ####
    available = all(q['experimental'] == 'conditional' for q in triplet)
    assert available == (r['accepted_at_all_temperatures'] == 'True')
    assert r['production_allowed'] == 'no'
    for field in ('shock_end_m', 'whole_end_m', 'whole_maximum_diameter_m', 'ten_end_m', 'ten_maximum_diameter_m'):
      k = 'mixed_'+field
      value = r[k+'_1500_over_500']
      if available:
        assert float(value) == pytest.approx(float(triplet[2][k])/float(triplet[0][k]))
      else:
        assert not value
      ####
    ####
  ####
  assert not by_id
  with pytest.raises(ValueError, match='Unmatched temperature'):
    list(mixed.temperature_comparison([dict(rows[0], reservoir_K=500.)]))
  ####
####


def test_six_way_filter_and_last_limit_are_reproducible():
  page = mixed.SUPPLY.read_text(encoding='utf-8')
  payload = json.loads(page.split('<script id="supplyRows" type="application/json">')[1].split('</script>')[0])
  assert payload['production_allowed'] == 'no' and payload['linked']
  assert mixed.csv_text(payload['rows']) == mixed.THERMAL.read_text(encoding='utf-8')
  decisions = {r['guide_id']: r for r in read(mixed.COMPARISON)}
  assert len(decisions) == len({r['guide_input_sha256'] for r in decisions.values()}) == 2382
  stations = {}
  for src in [mixed.MIXING, survey.LIMITS, survey.TEMPERATURES/survey.LIMITS.name]:
    for record in read(src):
      key = record['input_sha256']
      assert key not in stations and record['production_allowed'] == 'no'
      stations[key] = record
    ####
  ####
  assert len(stations) == 2124
  families = defaultdict(list)
  for row in payload['rows']:
    families[row['setting'], row['gamma']].append(row)
  ####
  assert len(families) == 397
  statuses, accepted = Counter(), Counter()
  active = defaultdict(Counter)
  longer = Counter()
  for (_, gamma), family in families.items():
    assert len(family) == 2 and {r['shape'] for r in family} == {'straight', 'curved'}
    controls = [decisions.pop(r[f't{t}_guide_id']) for r in family for t in (500, 800, 1500)]
    assert len({r['exit_pressure_Pa'] for r in controls}) == 1
    n = sum(q['experimental'] == 'conditional' for q in controls)
    statuses[n] += 1
    warnings = {
      'overexpanded': any(float(r['exit_pressure_Pa']) < .9999*float(r['ambient_Pa']) for r in controls),
      'any_long': any(r['mixed_uniform_atmosphere_caution'] == 'True' for r in controls),
      'any_cold': any(r['mixed_low_temperature_caution'] == 'True' for r in controls),
    }
    unflagged = n == 6 and not any(warnings.values())
    if unflagged:
      accepted[gamma] += 1
    ####
    for r in family:
      wind = r['shape']
      assert r['accepted_all_six'] == (n == 6) and r['unflagged_all_six'] == unflagged
      assert all(r[k] == v for k, v in warnings.items())
      assert len({r[f't{t}_mixed_complete_cells'] for t in (500, 800, 1500)}) == 1
      for t in (500, 800, 1500):
        tag = f't{t}_'
        distances = {k: r[tag+k+'_limit_m'] for k in ('temperature', 'relative_speed', 'exhaust')}
        last = r[tag+'last_limit']
        if not n:
          assert last is None and all(v is None for v in distances.values())
          continue
        ####
        site = stations.pop(r[tag+'mixed_input_sha256'])
        source = next(c for c in controls if c['guide_id'] == r[tag+'guide_id'])
        assert site['case_id'] == source['mixed_id']
        assert (float(site['gamma']), float(site['crosswind_mps']), float(site['reservoir_K'])) == (
          gamma, r['crosswind_mps'], t)
        assert all(0. < v == float(site[k+'_m']) for k, v in distances.items())
        end = r[tag+'mixed_whole_end_m']
        assert max(distances.values()) == end == float(site['full_path_m'])
        assert last == '+'.join(k for k, v in distances.items() if v == end)
        if unflagged:
          active[wind, t][last] += 1
        ####
      ####
      if unflagged:
        assert r['t1500_mixed_ten_end_m'] < r['t500_mixed_ten_end_m']
        assert r['t1500_mixed_ten_maximum_diameter_m'] < r['t500_mixed_ten_maximum_diameter_m']
        longer[wind] += r['t1500_mixed_whole_end_m'] > r['t500_mixed_whole_end_m']
      ####
    ####
  ####
  assert not stations and not decisions
  assert statuses == {6: 354, 0: 43} and accepted == {1.2: 55, 1.4: 21, 1.67: 3}
  for wind in ['straight', 'curved']:
    assert active[wind, 500] == active[wind, 800] == {'exhaust': 79}
    assert active[wind, 1500] == {'temperature': 76, 'exhaust': 3}
    assert longer[wind] == 55
  ####
####


def test_temperature_guide_refuses_duplicate_inputs_and_incomplete_recovery():
  row = next(read(mixed.COMPARISON))
  with pytest.raises(ValueError, match='Repeated temperature'):
    list(mixed.temperature_comparison([row, row]))
  ####
  with pytest.raises(ValueError, match='repeated six-way'):
    mixed.render_supply([row, row])
  ####
  with pytest.raises(ValueError, match='Out of range'):
    mixed.render_supply([dict(row, pressure=float('nan'))])
  ####
  loc = [1., 1., 0., .1]
  wind = dict(status='conditional', parts=[dict(part='retained', end_m=2.)], row=row)
  for recovery in ([loc], [loc, loc, loc, None], [loc, [float('nan'), *loc[1:]], [2., *loc[1:]], None]):
    with pytest.raises(ValueError, match='recovery|endpoints'):
      list(mixed.limit_rows(dict(winds=[dict(wind, recovery=recovery)])))
    ####
  ####
####


def test_an_earlier_case_name_cannot_mask_a_different_wind_or_gas():
  _, _, cfg, _, _ = next(survey.launches(survey.specifications(thermal=True)))
  names = survey._guide_ids(cfg, gas._references())
  assert names['0'] == 'T2-A1-G1-P1-still' and names['0'] != cfg.case_id+'-still'
  evidence = dict(guide_ids=names, physical_inputs=survey._fingerprints(cfg))
  row = dict(case_id=names['0'], crosswind_mps=0., input=cfg.model_dump(mode='json'))
  assert mixed.matches_guide(cfg.case_id, evidence, 0., row)
  assert not mixed.matches_guide(cfg.case_id, evidence, 50., row)
  for k, value in [('total_temperature_K', 800.), ('ambient_pressure_Pa', 101324.), ('wind_mps', [0., 50., 0.])]:
    changed = dict(row, input=dict(row['input'], **{k: value}))
    assert not mixed.matches_guide(cfg.case_id, evidence, 0., changed)
  ####
####
