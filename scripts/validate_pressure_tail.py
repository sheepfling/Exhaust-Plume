"""Verify dissipation in a long, undamped control without retaining every disk in memory."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import isclose, isfinite

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import _DiskAudit
from exhaust_plume.models.plume.full_plume import _equations, _integrate
from exhaust_plume.models.plume.full_source import discharge
from exhaust_plume.models.shock_train import annular, mixed
from scripts import validate_cell_limit as control
from scripts.coverage_full import _round
from scripts.coverage_matrix import csv_text
from scripts.digitize_nasa_tm_84521_series import _save

PROTOCOL = control.BASE/'tail_protocol.json'
SUMMARY = control.BASE/'tail.json'
CYCLES = control.BASE/'tail_cycles.csv'
VIEW = control.parent.VIEW.with_name('pressure_tail.html')
TEMPLATE = control.parent.TEMPLATE.with_name('coverage_pressure_tail.html')


def specification():
  raw = PROTOCOL.read_bytes()
  p = json.loads(raw)
  parent = control.specification()
  if (p['schema'] != 'zero-damping-tail-v1' or p['production_claim_allowed'] is not False
      or p['parent_sha256'] != parent[0]['digest'] or p['rings'] != parent[0]['rings']
      or (p['max_cells'], p['max_steps']) != (16384, 10000000)):
    raise ValueError('Changed pressure tail control')
  ####
  return dict(p, digest=sha256(raw).hexdigest()), parent
####


def jobs(spec):
  p, parent = spec
  for source, label, plan, _, cfg in control.jobs(parent):
    data = cfg.model_dump()
    data['march'].update(max_cells=p['max_cells'], max_steps=p['max_steps'])
    longer = type(cfg).model_validate(data)
    if data != longer.model_dump():
      raise ValueError('Only the two numerical limits may change')
    ####
    yield source, label, plan, longer
  ####
####


class _History(_DiskAudit):
  """Keep one summary row per oscillation and the maximum errors over every disk."""

  def __init__(self, e, pa, settings, slope, rows, entrance, boundaries, observer):
    super().__init__(e, pa, settings, slope, rows, entrance)
    self.boundaries = boundaries
    self.observer = observer
    self.cells = []
    self.stations = 0
    self.excess = 0.
    self.low, self.high = float('inf'), 0.
  ####

  def _accept(self, s, fluxes, complete):
    # The first reconstructed block includes the entire inlet, which
    # may itself contain complete cells. Count shared stations only once.
    start = 0
    for boundary in self.boundaries:
      block = slice(start, boundary+1)
      self._consume(annular.AnnularSections(**{k: a[block] for k, a in vars(s).items()}),
                    annular.AnnularFluxes(fluxes.mass_flow_kgps[block], fluxes.axial_thrust_N[block],
                                          fluxes.energy_flow_W[block], fluxes.max_relative_errors), True)
      start = boundary+1
    ####
    self.boundaries = ()
    if start == 0:
      self._consume(s, fluxes, complete)
    elif start < len(s.x_m):
      self._consume(annular.AnnularSections(**{k: a[start:] for k, a in vars(s).items()}),
                    annular.AnnularFluxes(fluxes.mass_flow_kgps[start:], fluxes.axial_thrust_N[start:],
                                          fluxes.energy_flow_W[start:], fluxes.max_relative_errors), complete)
    ####
  ####

  def _consume(self, s, fluxes, complete):
    gamma = self.exit_state.gas.gamma
    pressure = s.static_pressure_Pa
    local = pressure*(1.+.5*(gamma-1.)*s.mach**2)**(gamma/(gamma-1.))
    self.excess = max(self.excess, float(local.max())/self.exit_state.total_pressure_Pa-1.)
    self.low = min(self.low, float(pressure.min())/self.pa)
    self.high = max(self.high, float(pressure.max())/self.pa)
    self.stations += len(s.x_m)
    super()._accept(s, fluxes, complete)
    if complete:
      peak = max(abs(self.low-1.), abs(self.high-1.))
      cell = dict(index=self.count, end_station=self.stations-1,
                  reference_end_D=self.last/(2.*self.exit_state.radius_m),
                  minimum_p_over_pa=self.low, maximum_p_over_pa=self.high,
                  peak=peak, weak_count=self.weak, outlet_total_Pa=self.inlet,
                  outlet_mass_kgps=float(fluxes.mass_flow_kgps[-1]),
                  outlet_thrust_N=float(fluxes.axial_thrust_N[-1]),
                  outlet_energy_W=float(fluxes.energy_flow_W[-1]))
      self.cells.append(cell)
      if self.observer is not None:
        self.observer(cell.copy())
      ####
      self.low, self.high = float(pressure[-1].min())/self.pa, float(pressure[-1].max())/self.pa
    ####
  ####
####


def stream(cfg, *, rows=256, observer=None):
  """Use the same initial state, phase, RK2 integrator, stopping order and flux checks as a retained train."""
  source = discharge(cfg)
  e, pa, m, slope = source.design, cfg.ambient_pressure_Pa, cfg.march, source.lip_slope
  if (not isinstance(m, mixed.MixedStart) or rows < 1 or cfg.wind_speed or cfg.verification_rings
      or m.max_axial_distance_m is not None):
    raise ValueError('Expected a single unmatched pressure launch')
  ####
  if isinstance(e, annular.SonicExit):
    if not isinstance(m, mixed.SonicFaceStart) or slope:
      raise ValueError('Expected a straight sonic exit with sonic inlet settings')
    ####
    annular._check_sonic_exit(e, pa)
  elif isinstance(m, mixed.SonicFaceStart) or annular._matched_exit(e, pa, m, 1.e-10, slope):
    raise ValueError('Expected a single unmatched supersonic pressure launch')
  ####
  entrance = mixed._inlet(e, pa, m, slope)
  s, check = entrance.sections, entrance.check
  launch = mixed._prepare_handoff(e, pa, m, s, slope)
  if isinstance(launch, annular.AnnularTrain):
    raise ValueError('The requested history ends inside the inlet')
  ####
  audit = _History(e, pa, m, slope, rows, s, launch.boundaries, observer)
  with np.errstate(divide='raise', over='raise', invalid='raise'):
    indices, stop, rejected = annular._integrate(
      *launch.initial, audit.record, initial_moment=launch.moment, initial_weak=launch.weak,
    )
  ####
  audit.flush(False)
  ends = [*launch.boundaries, *(k+len(s.x_m)-1 for k in indices[1:])]
  if ([r['end_station'] for r in audit.cells] != ends
      or (stop == annular.AnnularStop.DECAY) != (audit.weak == m.persistence_cells)):
    raise ValueError('Streaming pressure history lost a cycle or a shared station')
  ####
  if ends:
    rhs, _ = _equations(cfg, source)
    x = np.array([0., *(r['reference_end_D'] for r in audit.cells)])
    path = _integrate(rhs, x, np.zeros(4))[0]
    for cycle, arc in zip(audit.cells, path[1:], strict=True):
      cycle['path_D'] = float(arc)
    ####
  ####
  return dict(input_sha256=canonical_digest(cfg), rings=m.rings, stop=stop.value,
              completed_cycles=len(audit.cells), stations=audit.stations, rejected_steps=rejected,
              maximum_flux_error=max(check.maximum_flux_error, audit.error),
              minimum_axial_mach=audit.mach, local_enthalpy_error=check.maximum_local_enthalpy_deviation,
              local_stagnation_excess=max(audit.excess, check.maximum_local_stagnation_excess),
              minimum_outgoing_axial_mach=check.minimum_outgoing_axial_mach,
              stationary_residual=check.stationary_residual, iterations=check.iterations,
              production_allowed='no', cycles=audit.cells)
####


def _check_prefix(result, ref, *, same_end):
  """The inlet is identical. Extrema can only widen after a continuation."""
  if ref['iterations'] != result['iterations']:
    raise ValueError('Changed the inlet iteration count')
  ####
  for key in ('minimum_outgoing_axial_mach', 'stationary_residual', 'local_enthalpy_error',
              'minimum_axial_mach', 'maximum_flux_error', 'local_stagnation_excess'):
    old, new = ref[key], result[key]
    if not isfinite(new) or not isfinite(old):
      raise ValueError('Nonfinite pressure diagnostic '+key)
    ####
    if isclose(old, new, rel_tol=1.e-7, abs_tol=1.e-15):
      continue
    ####
    if not same_end:
      if key == 'minimum_axial_mach' and new < old:
        continue
      ####
      if key in ('maximum_flux_error', 'local_stagnation_excess') and new > old:
        continue
      ####
    ####
    raise ValueError('Changed a stored pressure diagnostic '+key)
  ####
####


def _cycle_changes(cells):
  """Absolute change between successive outlet fluxes, relative to the first outlet."""
  if not cells:
    raise ValueError('No complete cycle')
  ####
  fields = dict(mass_change='outlet_mass_kgps', thrust_change='outlet_thrust_N', energy_change='outlet_energy_W')
  for i, entry in enumerate(cells):
    if any(not 0. < entry[v] < float('inf') for v in fields.values()):
      raise ValueError('Invalid cycle outlet')
    ####
    yield {key: abs(entry[v]-cells[i-1][v])/cells[0][v] if i else None for key, v in fields.items()}
  ####
####


def _checked(job, result, prior):
  source, label, plan, cfg = job
  limits, m = plan['controls'], cfg.march
  cells = result['cycles']
  stop = annular.AnnularStop(result['stop'])
  if (result['input_sha256'] != canonical_digest(cfg) or result['rings'] != m.rings
      or result['production_allowed'] != 'no' or not 0 < len(cells) == result['completed_cycles'] <= m.max_cells
      or not 0 < result['stations']-1 <= m.max_steps
      or not 0. < result['minimum_axial_mach'] < float('inf') or result['rejected_steps'] < 0
      or not 0. <= result['maximum_flux_error'] <= limits['flux_limit']
      or not 0. <= result['stationary_residual'] <= limits['stationarity_limit']
      or not 0. <= result['local_enthalpy_error'] <= limits['local_enthalpy_limit']
      or not 0. <= result['local_stagnation_excess'] < float('inf')
      or not result['minimum_outgoing_axial_mach'] > limits['minimum_buffer_Mx']
      or not 0 < result['iterations'] <= limits['iteration_limit']):
    raise ValueError('Invalid pressure tail calculation')
  ####
  e = discharge(cfg)
  mass, momentum, energy = e.mass_flow_kgps, e.impulse_mps*e.mass_flow_kgps, e.energy_W
  last, weak = 0, 0
  total, x, s = cfg.total_pressure_Pa, 0., 0.
  for i, c in enumerate(cells, 1):
    low, high = c['minimum_p_over_pa'], c['maximum_p_over_pa']
    peak = max(abs(low-1.), abs(high-1.))
    weak = weak+1 if peak <= m.pressure_tolerance else 0
    if (not all(map(isfinite, c.values())) or i != c['index'] or not 0. < low <= high
        or not x < c['reference_end_D'] or not s < c['path_D'] <= c['reference_end_D']
        or not last < c['end_station'] < result['stations']
        or not isclose(peak, c['peak'], abs_tol=1.e-14) or c['weak_count'] != weak
        or (weak >= m.persistence_cells and i != len(cells))
        or not 0. < c['outlet_total_Pa'] <= total*(1.+limits['cycle_gain_limit'])
        or max(abs(c[k]/v-1.) for k, v in [('outlet_mass_kgps', mass), ('outlet_thrust_N', momentum),
                                             ('outlet_energy_W', energy)]) > limits['flux_limit']):
      raise ValueError('Invalid pressure, loss or transfer in cell '+str(i))
    ####
    last, total = c['end_station'], c['outlet_total_Pa']
    x, s = c['reference_end_D'], c['path_D']
  ####
  if ((stop == annular.AnnularStop.DECAY) != (weak == m.persistence_cells)
      or (stop in (annular.AnnularStop.DECAY, annular.AnnularStop.CELLS) and last+1 != result['stations'])
      or (stop == annular.AnnularStop.STEPS and result['stations'] != m.max_steps+1)
      or (stop == annular.AnnularStop.CELLS and len(cells) != m.max_cells)):
    raise ValueError('Inconsistent end of pressure history')
  ####
  old = prior['cycles']
  ref = prior['row']
  if (ref['source_id'] != source.case_id or ref['trial'] != label or ref['rings'] != m.rings
      or prior['stations'] > result['stations'] or len(old) > len(cells)
      or (ref['stop'] not in ('max-cell-limit', 'step-limit')
          and (prior['stations'] != result['stations'] or ref['stop'] != stop.value))):
    raise ValueError('Missing the stored pressure control')
  ####
  _check_prefix(result, ref, same_end=prior['stations'] == result['stations'])
  for r, c in zip(old, cells[:len(old)], strict=True):
    if any(not isclose(v, r[k], rel_tol=1.e-7, abs_tol=1.e-13) for k, v in c.items()):
      raise ValueError('Changed a stored pressure cycle')
    ####
  ####
  caution = result['local_stagnation_excess'] > limits['local_stagnation_caution']
  supported = stop == annular.AnnularStop.DECAY and not caution
  row = {k: v for k, v in result.items() if k != 'cycles'}
  jumps = list(_cycle_changes(cells))
  row.update({'max_'+key: max((v for r in jumps if (v := r[key]) is not None), default=None) for key in jumps[0]})
  row.update(source_id=source.case_id, trial=label, earlier_cycles=len(old),
             caution=caution, decay_D=s if supported else None, last_peak=cells[-1]['peak'])
  return row
####


def render(runs, histories, stops, rates, data):
  """Keep the chart, stops, original alternate rates and downloadable CSV together."""
  chart = dict(runs=runs, stops=stops, rates=rates, csv=data,
               cycles=[{k: c[k] for k in ('rings', 'index', 'peak', 'minimum_p_over_pa', 'maximum_p_over_pa',
                                          'weak_count', 'path_D')} for c in histories])
  payload = json.dumps(_round(chart), allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
  page = TEMPLATE.read_text(encoding='utf-8').replace('/* PRESSURE_CONTROLS */', control.parent.STYLES.read_text(encoding='utf-8'))
  return page.replace('/* PRESSURE_TAIL */', payload)
####


def _viewer(spec, runs, histories, prior, data):
  p, (selection, _) = spec
  sample = json.loads(control.parent.STUDY.read_bytes())
  if (sample['protocol_sha256'] != selection['parent_sha256']
      or sample['sha256'][control.parent.TABLE.name] != prior['reference_sha256']):
    raise ValueError('Changed the comparison group')
  ####
  launch, = [u for u in sample['launches']
             if (u['design_mach'], u['beta']) == (selection['design_mach'], selection['beta'])]
  rates = [{k: trial[k] for k in ('rings', 'rate', 'cycles', 'stop', 'caution', 'sizes')} for trial in launch['runs']]
  stops = []
  for item, pair in zip(runs, prior['pairs'], strict=True):
    base, extended = pair['original'], pair['extended']
    for old in (base, extended):
      stops.append(dict(old['row'], cell_limit=old['cell_limit'], step_limit=old['step_limit'],
                        stations=old['stations'], last_peak=old['cycles'][-1]['peak'], decay_D=old['decay_D']))
    ####
    stops.append(dict(item, cell_limit=p['max_cells'], step_limit=p['max_steps']))
  ####
  return render(runs, histories, stops, rates, data)
####


def assemble(spec, cases, results):
  prior = json.loads(control.COMPARISON.read_bytes())
  if (cases != list(jobs(spec)) or prior['protocol_sha256'] != spec[1][0]['digest']
      or prior['production_claim_allowed'] is not False):
    raise ValueError('Missing controls for the long pressure history')
  ####
  table, histories = [], []
  for job, run, old in zip(cases, results, prior['pairs'], strict=True):
    row = _checked(job, run, old['extended'])
    table.append(row)
    for c, ratios in zip(run['cycles'], _cycle_changes(run['cycles']), strict=True):
      histories.append(dict(rings=row['rings'], **c, **ratios, production_allowed='no'))
    ####
  ####
  data = csv_text(_round(histories))
  summary = dict(protocol_sha256=spec[0]['digest'], histories_sha256=sha256(data.encode()).hexdigest(),
                 comparison_sha256=sha256(control.COMPARISON.read_bytes()).hexdigest(),
                 production_claim_allowed=False, runs=table)
  return {CYCLES: data, SUMMARY: json.dumps(_round(summary), indent=2, allow_nan=False)+'\n',
          VIEW: _viewer(spec, table, histories, prior, data)}
####


def build():
  spec = specification()
  cases = list(jobs(spec))
  return assemble(spec, cases, (stream(c[-1]) for c in cases))
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  for path, data in build().items():
    _save(path, data, args.check)
    print('Checked', path.name)
  ####
####


if __name__ == '__main__':
  main()
####
