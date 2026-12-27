"""Geometry of the unmixed launch, with separate stops at selected densities.

In rarefied air both wind inputs have the same straight launch. Use only
the still-air calculation. A pressure or continuum stop supplies a last
supported station and no distance to an unobserved density crossing.
"""

from __future__ import annotations

from math import isclose

import numpy as np

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.products._visual_full import _core_knudsen, inventory_rows
from exhaust_plume.products.full_regions import dimensions, solve_full_plume
from exhaust_plume.products.plume_concentration import concentration_regions
from exhaust_plume.products.plume_inventory import spatial_inventory
from scripts.coverage_expansion import RATIOS, refinement
from scripts.coverage_full import _round
from scripts.coverage_resolution import METRICS
from scripts.coverage_sections import sample_sections

BOUNDS = tuple(side+'_'+axis+'_m' for axis in 'xyz' for side in ('min', 'max'))
WINDOW_GAS = (*(k for k in METRICS if k not in ('end_m', 'maximum_diameter_m', 'volume_m3')),
              'total_enthalpy_J', 'internal_plus_kinetic_energy_J', *BOUNDS)

DENSITY = (
  'requested_density_ratio', 'stop', 'actual_density_ratio', 'retained_length_m', 'max_diameter_m',
  'volume_m3', 'terminal_density_kgpm3', 'terminal_pressure_Pa', 'terminal_temperature_K', 'terminal_mach',
  'terminal_speed_mps', 'maximum_core_knudsen', 'relative_length_change', 'relative_diameter_change',
  'preview_rim_error_over_width', *WINDOW_GAS,
)


def _at_density(case, fraction):
  """Run a fresh window and check its end state against the isentropic relations."""
  cfg = case.with_density_window(fraction)
  flow = solve_full_plume(cfg)
  source = flow.core.source
  core = flow.core.sections
  if (flow.core.route != 'free' or core is None or flow.end_m is not None or flow.shock_end_m is not None
      or flow.audit.maximum_error > 1.e-7 or flow.case.wind_speed):
    raise ValueError('Expected a conservative straight launch for '+cfg.case_id)
  ####
  gamma = case.gas.gamma
  pressure_limit = (case.ambient_pressure_Pa/source.pressure_Pa)**(1/gamma)
  ratio = max(fraction, pressure_limit)
  stop = 'density-window' if fraction > pressure_limit else 'ambient-pressure'
  limit = _core_knudsen(flow)
  if limit is None or limit > case.knudsen_limit:
    raise ValueError('Invalid continuum limit at '+cfg.case_id)
  ####
  if flow.stop == 'jet-knudsen-limit':
    actual = float(core.density_kgpm3[-1, 0]/source.density_kgpm3)
    if actual < ratio or not isclose(limit, case.knudsen_limit, rel_tol=1.e-7):
      raise ValueError('Inconsistent continuum limit')
    ####
    ratio, stop = actual, flow.stop
  ####
  if (flow.stop != stop or np.any(np.diff(core.density_kgpm3[:, 0]) >= 0.)
      or not np.allclose(core.density_kgpm3[-1], ratio*source.density_kgpm3, rtol=1.e-8, atol=0.)
      or not np.allclose(core.static_pressure_Pa[-1], ratio**gamma*source.pressure_Pa, rtol=1.e-8, atol=0.)
      or not np.allclose(core.static_temperature_K[-1], ratio**(gamma-1)*source.temperature_K, rtol=1.e-8, atol=0.)):
    raise ValueError('Unexpected density history at '+cfg.case_id)
  ####
  dims = dimensions(flow.sections)
  length, width = float(core.x_m[-1]), float(2*core.outer_radius_m[-1, -1])
  if not isclose(width, dims.maximum_diameter_m):
    raise ValueError('Invalid expansion width at '+cfg.case_id)
  ####
  check = refinement(cfg, source, ratio, length, width)
  cuts = concentration_regions(flow)
  sections, _, _, worst = sample_sections(flow, cuts)
  retained = spatial_inventory(flow, cuts, include_gas=True).regions[0]
  digest = canonical_digest(cfg)
  record = dict(case_id=cfg.case_id, source_digest_sha256=digest, route=flow.core.route,
                stop=flow.stop, inventory=(retained,))
  gas = next(inventory_rows(record))
  if (gas['part'] != 'retained' or gas['exhaust_mass_kg'] != gas['gas_mass_kg'] or gas['end_m'] != length
      or not isclose(gas['volume_m3'], dims.volume_m3, rel_tol=1.e-8)):
    raise ValueError('Inconsistent unmixed window inventory')
  ####
  observed = flow.stop == 'density-window'
  row = dict(
    anchor_case_id=case.case_id, case_id=cfg.case_id, source_digest_sha256=digest,
    requested_density_ratio=fraction, stop=flow.stop, actual_density_ratio=ratio,
    distance_to_density_m=length if observed else None, retained_length_m=length,
    max_diameter_m=width, volume_m3=dims.volume_m3, terminal_density_kgpm3=float(core.density_kgpm3[-1, 0]),
    terminal_pressure_Pa=float(core.static_pressure_Pa[-1, 0]), terminal_temperature_K=float(core.static_temperature_K[-1, 0]),
    terminal_mach=float(core.mach[-1, 0]), terminal_speed_mps=float(core.mach[-1, 0])*(
      gamma*float(core.static_pressure_Pa[-1, 0])/float(core.density_kgpm3[-1, 0]))**.5,
    low_temperature_caution=bool(np.min(core.static_temperature_K) < 100.), maximum_core_knudsen=limit,
    maximum_flux_error_bound=max(1.e-11, flow.audit.maximum_error),
    preview_rim_error_over_width=max(1.e-7, worst), wind_coupled=False, plume_end_m=None, shock_end_m=None,
    production_allowed='no', **check, **{k: gas[k] for k in WINDOW_GAS},
  )
  return _round(row), sections
####


def density_windows(case):
  """Return each requested window once, including bounded requests."""
  if case.wind_speed or case.extent.free_density_ratio != RATIOS[-1]:
    raise ValueError('Expected the still-air gas study window')
  ####
  windows = [_at_density(case, ratio) for ratio in RATIOS]
  previous = 0.
  for row, _ in windows:
    if row['retained_length_m'] < previous:
      raise ValueError('Expansion windows must be ordered by decreasing density')
    ####
    previous = row['retained_length_m']
  ####
  return windows
####
