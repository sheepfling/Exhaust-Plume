"""Independent balances between shared pressure-cell faces of a coupled plume."""

from __future__ import annotations

from math import fsum, hypot, isclose, isfinite, pi

from exhaust_plume.models.plume.full_plume import PlumeFlow


def _section(flow: PlumeFlow, k: int) -> dict:
  """Integrate the physical disk, including the layer outside the eroded core.

  Use annular widths and diameters and compensated scalar sums here. The
  main solver audits all stations with vectorized differences of squared
  radii. Never infer the flux carried out from what went into the cell.
  """
  s, p, c, near = flow.sections, flow.profile, flow.case, flow.core.sections
  cp = c.gas.specific_heat_pressure_JpkgK
  cpa = c.ambient_gas.specific_heat_pressure_JpkgK
  inner = 0.
  terms = []

  def ring(outer, rho, u, v, pressure, temp, exhaust):
    nonlocal inner
    if outer < inner:
      raise ValueError('Overlapping rings at a pressure-cell boundary')
    ####
    area = pi*(outer-inner)*(outer+inner)
    mass = area*rho*u
    impulse = mass*u+area*(pressure-c.ambient_pressure_Pa)
    enthalpy = (exhaust*cp+(1.-exhaust)*cpa)*temp+.5*(u*u+v*v)
    terms.append((mass, mass*exhaust, impulse, mass*enthalpy))
    inner = outer
  ####

  if s.core_radius_m[k] > 0.:
    if near is None:
      raise ValueError('Missing core fields at a pressure-cell boundary')
    ####
    for r, rho, u, v, pressure, temp in zip(
      near.outer_radius_m[k]*s.core_scale[k], near.density_kgpm3[k], near.axial_velocity_mps[k],
      near.radial_velocity_mps[k], near.static_pressure_Pa[k], near.static_temperature_K[k], strict=True,
    ):
      ring(r, rho, u, v, pressure, temp, 1.)
    ####
  ####
  if not isclose(inner, s.core_radius_m[k], rel_tol=1.e-10):
    raise ValueError('Rings do not meet the core boundary')
  ####
  core_mass = fsum(t[0] for t in terms)
  if s.layer_mass_flow_kgps[k] > 0.:
    if p is None:
      if c.profile is not None:
        raise ValueError('Missing mixed rings at a pressure-cell boundary')
      ####
      ring(s.radius_m[k], s.layer_density_kgpm3[k], s.layer_velocity_mps[k], 0., c.ambient_pressure_Pa,
           s.layer_temperature_K[k], s.layer_exhaust_fraction[k])
    else:
      for r, rho, u, temp, f in zip(p.outer_radius_m[k], p.density_kgpm3[k], p.velocity_mps[k],
                                    p.temperature_K[k], p.exhaust_fraction[k], strict=True):
        ring(r, rho, u, 0., c.ambient_pressure_Pa, temp, f)
      ####
    ####
  ####
  if not terms or not isclose(inner, s.radius_m[k], rel_tol=1.e-10):
    raise ValueError('Rings do not fill the pressure-cell face')
  ####
  mass, tracer, impulse, power = (fsum(col) for col in zip(*terms, strict=True))
  return {
    'station': k, 'arc_m': float(s.arc_m[k]), 'center_m': s.center_m[k].tolist(), 'tangent': s.tangent[k].tolist(),
    'core_diameter_m': float(2*s.core_radius_m[k]), 'outer_diameter_m': float(2*s.radius_m[k]),
    'core_mass_flow_kgps': core_mass, 'layer_mass_flow_kgps': mass-core_mass,
    'entrained_kgps': float(s.entrained_kgps[k]), 'mass_flow_kgps': mass, 'exhaust_flow_kgps': tracer,
    'net_momentum_N': (impulse*s.tangent[k]).tolist(), 'energy_flow_W': power,
  }
####


def cell_balances(flow: PlumeFlow) -> list[dict]:
  """Test each complete cell, accounting for incoming ambient gas and wind.

  The inventory of a pressure cycle counts only the unmixed gas. A
  control volume for a balance must also contain the surrounding mixed
  annulus. Its two sections have different normals in a turning flow.
  """
  source, case = flow.core.source, flow.case
  wind = case.wind_mps
  ha = case.ambient_gas.specific_heat_pressure_JpkgK*case.ambient_temperature_K+.5*case.wind_speed**2
  m, j, h = source.mass_flow_kgps, source.thrust_N, source.energy_W
  inlet = None
  rows = []
  for cell in flow.core.cells[:flow.completed_cells]:
    if inlet is None:
      inlet = _section(flow, cell.start_station)
    ####
    if (cell.index != len(rows)+1 or cell.start_station != inlet['station']
        or cell.end_station <= cell.start_station):
      raise ValueError('Incomplete pressure-cell handoff')
    ####
    outlet = _section(flow, cell.end_station)
    imported = outlet['entrained_kgps']-inlet['entrained_kgps']
    errors = {
      'relative_mass_error': abs(fsum((outlet['mass_flow_kgps'], -inlet['mass_flow_kgps'], -imported)))/m,
      'relative_exhaust_error': abs(outlet['exhaust_flow_kgps']-inlet['exhaust_flow_kgps'])/m,
      'relative_momentum_error': hypot(*(fsum((b, -a, -imported*w)) for a, b, w in zip(
        inlet['net_momentum_N'], outlet['net_momentum_N'], wind, strict=True)))/j,
      'relative_energy_error': abs(fsum((outlet['energy_flow_W'], -inlet['energy_flow_W'], -imported*ha)))/h,
    }
    if imported < 0. or any(not isfinite(v) or v > 1.e-7 for v in errors.values()):
      raise ValueError(f'Pressure-cell balance failed at {case.case_id} cell {cell.index}')
    ####
    rows.append({
      'cell': cell.index, 'inlet': inlet, 'outlet': outlet, 'added_air_kgps': imported,
      'reference_inlet_total_pressure_Pa': cell.inlet_total_pressure_Pa,
      'reference_outlet_total_pressure_Pa': cell.outlet_total_pressure_Pa,
      'peak_departure': cell.peak_departure_ratio, 'weak_count': cell.weak_count, **errors,
    })
    inlet = outlet
  ####
  return rows
####
