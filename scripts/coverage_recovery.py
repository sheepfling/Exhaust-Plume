"""Locate and verify the separate recovery distances in a coupled plume.

Temperature includes both cooling of hot gas and warming of cold gas.
Relative speed uses the full velocity vector with the incoming wind
subtracted. A criterion must remain satisfied across the whole disk for
the rest of the retained field, after the core has transferred.
"""

from __future__ import annotations

from math import isclose

import numpy as np

from exhaust_plume.products.full_regions import disturbance_limits
from scripts.coverage_full import _round

RECOVERY = ('temperature', 'relative_speed', 'exhaust')
LOCATIONS = ('path_m', 'axial_m', 'drift_m', 'diameter_m')


def recoveries(flow):
  """Check the event solver against the actual gas rings and keep native coordinates."""
  if flow.end_m is None:
    return None
  ####
  case = flow.case
  s, gas = flow.sections, flow.profile
  if gas is None or not case.profile.local_limits:
    raise ValueError('Expected a radial flow with local mixing limits')
  ####
  limits = disturbance_limits(flow)
  constraints = (case.extent.temperature_difference_K, case.extent.relative_speed_mps, case.extent.exhaust_fraction)
  sites = []
  for key, threshold in zip(RECOVERY, constraints, strict=True):
    distance = limits[key+'_m']
    k = int(np.argmin(abs(s.arc_m-distance)))
    if not isclose(float(s.arc_m[k]), distance, rel_tol=1.e-8, abs_tol=1.e-10) or s.core_radius_m[k] > 0.:
      raise ValueError('Missing recovery station for '+case.case_id+' '+key)
    ####
    if key == 'temperature':
      delta = abs(gas.temperature_K[k:]-case.ambient_temperature_K)
    elif key == 'relative_speed':
      v = gas.velocity_mps[k:]
      wx, wy, wz = case.wind_mps
      delta = np.hypot(v*s.tangent[k:, :1]-wx, v*s.tangent[k:, 1:2]-wy)
      if wz:
        delta = np.hypot(delta, v*s.tangent[k:, 2:]-wz)
      ####
    else:
      delta = gas.exhaust_fraction[k:]
    ####
    if np.max(delta) > threshold*(1.+1.e-8):
      raise ValueError(f'{case.case_id} exceeds {key} limit after {distance:g} m')
    ####
    sites.append([distance, float(s.center_m[k, 0]), float(np.hypot(*s.center_m[k, 1:])), float(2*s.radius_m[k])])
  ####
  if not isclose(max(p[0] for p in sites), flow.end_m, rel_tol=1.e-8):
    raise ValueError('Mixing endpoint does not match the latest crossing')
  ####
  return _round([*sites, limits['last_supersonic_bracket_m']])
####
