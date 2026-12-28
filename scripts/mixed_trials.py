"""Shared launch definitions and conservation checks for the experimental mixed-flow trials."""

from __future__ import annotations

from hashlib import sha256
import json
from math import isclose, isfinite

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.full_core import solve_core
from exhaust_plume.models.plume.full_plume import coupled_decay_distance
from exhaust_plume.models.plume.full_source import FullPlumeCase, discharge
from exhaust_plume.models.shock_train.annular import AnnularStop, audit_annular_fluxes
from exhaust_plume.models.shock_train.mixed import MixedStart
from scripts.coverage_matrix import COVERAGE
from scripts.coverage_resolution import TRIALS, trial_case

DIR = COVERAGE.parent/'validation/supplements/mixed_start_v1'
PROTOCOL = DIR/'protocol.json'
DECAY = AnnularStop.DECAY.value
REFUSALS = {
  'Mixed-flow iteration limit before stationarity': 'iteration-limit',
  'Need forward flow and a supersonic handoff': 'outlet-check',
  'Nonphysical mixed-flow volume': 'invalid-volume',
  'Nonphysical transverse wave': 'invalid-wave',
  'Could not resolve the mixed-flow axial Riemann problem': 'axial-wave',
  'Mixed start cannot supply a forward Riemann contact': 'contact',
  'Mass-weighted total pressure gain across a mixed train cycle': 'cycle-gain',
}


def protocol():
  data = PROTOCOL.read_bytes()
  plan = json.loads(data)
  plan['digest'] = sha256(data).hexdigest()
  return plan
####


def cases(source: FullPlumeCase, section, length: float = 1.):
  """Keep the physical handoff and buffer fixed across the radial sweep."""
  if not isfinite(length) or length <= 0.:
    raise ValueError('Invalid handoff scale')
  ####
  config = trial_case(source, *TRIALS[-1])
  items = [('radial-'+str(n), n, {}) for n in section['rings']]
  items.extend(section['changes'])
  for label, n, updates in items:
    data = config.model_dump()
    data.update(case_id=source.case_id+'-mixed-'+label, verification_rings=())
    m = data['march']
    m.update(rings=n, mixed_handoff_diameters=section.get('handoff_D', 1.),
             buffer_diameters=section.get('buffer_D', .5), axial_refinement=1.)
    m.update(updates)
    m['mixed_handoff_diameters'] *= length
    m['buffer_diameters'] *= length
    m['axial_refinement'] /= length
    yield label, FullPlumeCase.model_validate(data)
  ####
####


def wind_case(config, speed):
  return config.with_conditions(crosswind_mps=(float(speed), 0.))
####


def _refusal(error):
  # Input errors and independent audit failures must abort the study.
  for message, key in REFUSALS.items():
    if str(error).startswith(message):
      return key
    ####
  ####
  raise error
####


def audit_reference(config, core, limits):
  """Repeat the all-ring weak count and check that adjacent cells share their physical section."""
  grid, = core.grids
  s, start = core.sections, grid.mixed
  if (s is None or start is None or core.source != discharge(config)
      or grid.rings != config.march.rings or grid.stop != core.stop
      or grid.cells != len(core.cells) or (core.route == 'train') != (core.stop == DECAY)
      or grid.maximum_flux_error > limits['flux_limit'] or start.maximum_flux_error > limits['flux_limit']
      or start.maximum_local_enthalpy_deviation > limits['local_enthalpy_limit']
      or start.minimum_outgoing_axial_mach <= limits['minimum_buffer_Mx']
      or start.stationary_residual > limits['stationarity_limit'] or start.iterations > limits['iteration_limit']
      or not np.all(np.diff(s.x_m) > 0.) or not np.all(np.diff(s.outer_radius_m, axis=1) > 0.)):
    raise ValueError('Unverified pressure field at '+config.case_id)
  ####
  # Reconstruct the fluxes from the actual sections handed to the mixing model.
  flux = audit_annular_fluxes(s, core.source.design, config.ambient_pressure_Pa,
                              exit_lip_slope=core.source.lip_slope)
  errors = (grid.maximum_flux_error, start.maximum_flux_error, start.maximum_local_enthalpy_deviation,
            start.stationary_residual, start.minimum_outgoing_axial_mach, start.maximum_local_stagnation_excess)
  if (not all(map(isfinite, errors)) or max(flux.max_relative_errors) != grid.maximum_flux_error
      or s.outer_radius_m.shape != (len(s.x_m), grid.rings) or np.any(s.outer_radius_m[:, 0] <= 0.)):
    raise ValueError('Invalid disk flux or geometry at '+config.case_id)
  ####
  g = config.gas.gamma
  p0 = s.static_pressure_Pa*(1.+.5*(g-1.)*s.mach**2)**(g/(g-1.))
  peak = max(float(p0.max()/config.total_pressure_Pa-1.), start.maximum_local_stagnation_excess)
  area = np.diff(s.outer_radius_m**2, prepend=0., axis=1)
  weights = area*s.density_kgpm3*s.axial_velocity_mps
  totals = (weights*p0).sum(axis=1)/weights.sum(axis=1)
  weak = boundary = 0
  previous = None
  changes = []
  for index, cell in enumerate(core.cells, 1):
    a, b = cell.start_station, cell.end_station
    if (cell.index != index or not 0 <= a < b < len(s.x_m)
        or not isclose(cell.inlet_total_pressure_Pa, totals[a], rel_tol=1.e-12)
        or not isclose(cell.outlet_total_pressure_Pa, totals[b], rel_tol=1.e-12)
        or cell.outlet_mass_flow_kgps != flux.mass_flow_kgps[b]
        or cell.outlet_axial_thrust_N != flux.axial_thrust_N[b]
        or cell.outlet_energy_flow_W != flux.energy_flow_W[b]):
      raise ValueError('Invalid boundary state at '+config.case_id)
    ####
    departure = float(np.max(abs(s.static_pressure_Pa[a:b+1]/config.ambient_pressure_Pa-1.)))
    if (a != boundary or b <= a or cell.start_x_m != s.x_m[a] or cell.end_x_m != s.x_m[b]
        or (previous is not None and previous != cell.inlet_total_pressure_Pa)
        or not isclose(departure, cell.peak_departure_ratio, abs_tol=1.e-12)
        or weak >= limits['persistence']):
      raise ValueError('Invalid cell handoff at '+config.case_id)
    ####
    weak = weak+1 if departure <= limits['pressure_tolerance'] else 0
    change = cell.outlet_total_pressure_Pa/cell.inlet_total_pressure_Pa-1.
    if weak != cell.weak_count or not isfinite(change) or change > limits['cycle_gain_limit']:
      raise ValueError('Invalid loss or cycle count at '+config.case_id)
    ####
    changes.append(change)
    boundary, previous = b, cell.outlet_total_pressure_Pa
  ####
  if ((weak == limits['persistence']) != (core.stop == DECAY) or not isfinite(peak)
      or (core.stop == DECAY and (boundary != len(s.x_m)-1 or grid.reference_decay_m != s.x_m[-1]))):
    raise ValueError('Invalid pressure endpoint at '+config.case_id)
  ####
  return dict(grid=grid.report(), local_stagnation_excess=peak,
              maximum_cycle_change=max(changes, default=None), caution=peak > limits['local_stagnation_caution'])
####


def pressure(config: FullPlumeCase, plan):
  """One actual pressure calculation, followed by both mappings of distance."""
  m, profile, limits = config.march, config.profile, plan['controls']
  if (not isinstance(m, MixedStart) or config.verification_rings or config.wind_speed or profile is None
      or m.radial_relaxation != limits['radial_relaxation'] or m.max_iterations != limits['iteration_limit']
      or m.pressure_tolerance != limits['pressure_tolerance'] or m.persistence_cells != limits['persistence']
      or profile.nodes != limits['nodes'] or config.tail_stations != limits['stations']
      or plan['survey']['winds_mps'] != plan['atlas']['winds_mps']):
    raise ValueError('Invalid mixed pressure control at '+config.case_id)
  ####
  record = dict(input_sha256=canonical_digest(config), settings=m.model_dump(mode='json'))
  try:
    core = solve_core(config, discharge(config))
  except ValueError as exc:
    return dict(**record, stop=_refusal(exc), reason=str(exc)), None
  ####
  check = audit_reference(config, core, limits)
  result: dict = dict(**record, stop=core.stop, **check)
  if 'march_extension' in plan or 'restart' in plan:
    previous = (plan.get('march_extension') or plan['restart'])['original_steps']
    result['accepted_steps'] = len(core.x_m)-1
    result['earlier_completed_cycles'] = sum(int(c.end_station <= previous) for c in core.cells)
    if 'first_steps' in plan.get('march_extension', {}):
      first = plan['march_extension']['first_steps']
      result['initial_completed_cycles'] = sum(int(c.end_station <= first) for c in core.cells)
    ####
  ####
  if core.route == 'train':
    result['path_m'] = [coupled_decay_distance(wind_case(config, speed), m.rings, core.x_m[-1])
                        for speed in plan['survey']['winds_mps']]
  ####
  return result, core
####
