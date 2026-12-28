"""Full-plume reports, sampled offline views and reproducible single-case exports."""

from __future__ import annotations

from base64 import b64encode
import csv
from dataclasses import asdict
import json
from math import degrees
from pathlib import Path

import numpy as np
from scipy.constants import g

from exhaust_plume.contracts import canonical_digest
from exhaust_plume.models.plume.counterflow import CounterflowCase, counterflow_decay_distance, forward_limit, solve_counterflow
from exhaust_plume.models.plume.forward_limits import speed_boundaries
from exhaust_plume.models.plume.full_plume import coupled_decay_distance, oblique_decay_distance, still_air_control
from exhaust_plume.models.plume.full_source import AlignedMixing, AngularExtent, ObliqueTurnCase, SonicStart, WindFrame
from exhaust_plume.models.shock_train.mixed import MixedStart, SonicFaceStart
from exhaust_plume.products._export_staging import stage_exports
from exhaust_plume.products._full_mesh import CHANNELS, display_indices, plume_glb
from exhaust_plume.products._gas_mesh import selection_glb, selection_preview
from exhaust_plume.products._plume_parts import parts_glb, parts_preview
from exhaust_plume.products._visual_pair import PAIR_FILES, pair_member, write_pair
from exhaust_plume.products._visual_regions import _reject_collisions
from exhaust_plume.products.full_regions import (
  FullPlumeCase, PlumeFlow, axis_and_rim, dilution_points, dimensions, disturbance_limits, exhaust_radii, radial_edges, sample_sr, sample_xyz as sample_xyz_fn, solve_full_plume, state_ranges,
)
from exhaust_plume.products.plume_cells import cell_balances
from exhaust_plume.products.plume_concentration import CONCENTRATIONS, concentration_regions
from exhaust_plume.products.plume_gas import audit_gas, point_gas, stream_basis
from exhaust_plume.products.plume_inventory import PlumeInventory, spatial_inventory, turn_extents, upwind_extents
from exhaust_plume.products.plume_thresholds import GasLimit, select_gas, selection_svg


def _core_knudsen(flow: PlumeFlow) -> float | None:
  """Largest local hard-sphere estimate before the imposed final transfer.

  Use the actual unmixed diameter and each ring's gas state. Exclude
  the prescribed taper, where the diameter tends to zero by design.
  """
  core, s = flow.core, flow.sections
  if core.sections is None:
    return None
  ####
  count = min(len(s.arc_m), len(core.x_m))
  if core.fade_start_m is not None:
    count = min(count, int(np.searchsorted(core.x_m, core.fade_start_m, side='right')))
  ####
  kn = flow.case.knudsen(core.sections.static_pressure_Pa[:count], core.sections.static_temperature_K[:count],
                         2*s.core_radius_m[:count, None])
  if core.angular_edge is not None:
    return max(float(np.max(kn)), float(np.max(core.angular_edge.knudsen[:count])))
  ####
  return float(np.max(kn))
####


def _last_extrema(flow):
  """Worst local values at the final fully mixed station."""
  s, p = flow.sections, flow.profile
  if s.layer_mass_flow_kgps[-1] == 0 or s.core_radius_m[-1] > 0:
    return None
  ####
  v = p.velocity_mps[-1] if p else s.layer_velocity_mps[-1:]
  t = p.temperature_K[-1] if p else s.layer_temperature_K[-1:]
  f = p.exhaust_fraction[-1] if p else s.layer_exhaust_fraction[-1:]
  speed = np.linalg.norm(s.tangent[-1]*v[:, None]-flow.case.wind_mps, axis=1)
  return {'max_temperature_difference_K': float(np.max(abs(t-flow.case.ambient_temperature_K))),
          'max_relative_speed_mps': float(np.max(speed)), 'max_exhaust_fraction': float(np.max(f))}
####


DEFICIT_WARNING = ('Conditional velocity deficit. The surrounding air moves faster than the exhaust. '
                   'Shear alone drives mixing. Near equal speeds the estimated length can become arbitrarily large. '
                   'The model omits background turbulence and the vehicle wake.')


def _wind_note(page: str, record: dict, *, inspector: bool = False) -> str:
  if 'velocity_deficit_mps' in record:
    if page.count('<main>') != 1:
      raise ValueError('Missing main content for the velocity deficit notice')
    ####
    if inspector:
      if page.count('</body>') != 1:
        raise ValueError('Missing inspector body for the width control')
      ####
      control = Path(__file__).with_name('plume_width.html').read_text(encoding='utf-8')
      page = page.replace('</body>', control+'</body>')
    ####
    return page.replace('<main>', '<main><p role="note" style="margin:0 0 1em">'+DEFICIT_WARNING+'</p>')
  ####
  return page
####


def source_record(case: FullPlumeCase, src) -> dict:
  """Record a reproducible discharge even when the sweep is inadmissible."""
  scale = case.ambient_gas.specific_gas_constant_JpkgK*case.ambient_temperature_K/g if case.ambient_pressure_Pa else None
  return {
    'model_id': 'full-plume-v1', 'applicability': 'exploratory', 'production_claim_allowed': False,
    'case_id': case.case_id, 'frame_id': case.frame_id, 'config': case.model_dump(mode='json'),
    'source_digest_sha256': canonical_digest(case), 'family': case.family, 'area_ratio': case.geometry.area_ratio,
    'lip_angle_deg': degrees(case.contour.exit_lip_tangent_angle_rad) if case.contour else 0.,
    'exit': {k: v for k, v in vars(src).items() if k != 'design'},
    'exit_diameter_m': src.diameter_m, 'design_pressure_Pa': src.design.static_pressure_Pa,
    'ambient_knudsen': case.ambient_knudsen, 'ambient_scale_height_m': scale,
  }
####


def _angular_record(flow: PlumeFlow) -> dict:
  """Keep axis and rim properties separate from global extrema."""
  if not isinstance(flow.case.extent, AngularExtent):
    return {}
  ####
  s, edge = flow.core.sections, flow.core.angular_edge
  if s is None or edge is None:
    raise ValueError('Angular launch missing annuli or edge screen')
  ####
  tip = len(flow.sections.arc_m)-1
  density = s.density_kgpm3[tip]
  included = density >= .5*density[0]
  if np.any(np.diff(included.astype(int)) > 0):
    raise ValueError('Disconnected half-density region')
  ####
  return {'angular': {
    'edge_pressure_Pa': float(edge.pressure_Pa[tip]), 'edge_temperature_K': float(edge.temperature_K[tip]),
    'edge_knudsen': float(edge.knudsen[tip]), 'axis_density_ratio': float(density[0]/flow.core.source.density_kgpm3),
    'half_density_width_m': 2*float(s.outer_radius_m[tip, included.sum()-1]),
    **{place+'_'+key: float(getattr(s, key)[tip, k])
       for place, k in (('axis', 0), ('rim', -1))
       for key in ('density_kgpm3', 'static_pressure_Pa', 'static_temperature_K', 'mach')},
  }}
####


def full_record(flow: PlumeFlow, *, regions=None, inventory: PlumeInventory | None = None) -> dict:
  """Keep physical extent, display extent and wave end independent."""
  case, core, s = flow.case, flow.core, flow.sections
  src = core.source
  inputs = source_record(case, src)
  scale = inputs['ambient_scale_height_m']
  size = dimensions(s)
  transport = 2*exhaust_radii(flow)
  if regions is None:
    regions = concentration_regions(flow)
  ####
  if inventory is None:
    inventory = spatial_inventory(flow, regions)
  ####
  layer_count = int((s.layer_mass_flow_kgps > 0).sum())
  if flow.profile is not None:
    layer_count = int(np.count_nonzero(np.diff(flow.profile.outer_radius_m, axis=1, prepend=s.core_radius_m[:, None])))
  ####
  mixed = s.layer_mass_flow_kgps[-1] > 0
  cell_claim = core.route in ('train', 'partial', 'matched', 'subsonic')
  grids = []
  for grid in core.grids:
    candidate = grid.reference_decay_m
    evidence = grid.report()
    if isinstance(case, CounterflowCase) and candidate is not None:
      mapped = counterflow_decay_distance(case, grid.rings, candidate)
      if flow.stop == 'counterflow-section-limit' and mapped is not None and mapped > s.arc_m[-1]*(1.+1.e-9):
        mapped = None
        evidence['beyond_retained_sections'] = True
      ####
      evidence['beyond_forward_limit'] = mapped is None
    elif isinstance(case, ObliqueTurnCase) and candidate is not None:
      mapped = oblique_decay_distance(case, grid.rings, candidate)
      evidence['beyond_forward_limit'] = mapped is None
    else:
      mapped = coupled_decay_distance(case, grid.rings, candidate) if candidate is not None else None
    ####
    grids.append(dict(evidence, coupled_candidate_m=mapped))
  ####
  opposed = {}
  if isinstance(case, CounterflowCase):
    z = forward_limit(case, src)
    opposed['counterflow'] = {
      **upwind_extents(flow, regions),
      'section_limited': flow.stop == 'counterflow-section-limit',
      'oblique': bool(case.crosswind_speed), 'axial_opposition_mps': z.opposing_mps,
      'transverse_mps': case.crosswind_speed, 'mean_speed_component': 'nozzle +x',
      'forward_only': True, 'return_flow_resolved': False, 'zero_impulse_m': z.zero_impulse_m,
      'forward_limit_m': z.forward_limit_m, 'speed_limit_mps': z.speed_limit_mps,
      'last_mean_mps': (src.thrust_N-z.opposing_mps*s.entrained_kgps[-1])/(src.mass_flow_kgps+s.entrained_kgps[-1]),
      'censored_pressure_trials': sum(g.get('beyond_forward_limit', False) for g in grids),
    }
    limits = speed_boundaries(case, core)
    if limits:
      opposed['counterflow']['speed_boundaries'] = limits
    ####
  elif isinstance(case, ObliqueTurnCase):
    opposed['oblique_turn'] = {
      **upwind_extents(flow, regions), **turn_extents(flow),
      'censored_pressure_trials': sum(g.get('beyond_forward_limit', False) for g in grids),
    }
  ####
  span = None
  if flow.shock_end_m and len(grids) > 1 and not any(g.get('beyond_forward_limit') for g in grids):
    endpoints = [g['coupled_candidate_m'] for g in grids]
    counts = [g['cells'] for g in grids]
    if any(v is None or v <= 0 for v in endpoints):
      raise ValueError('Incomplete grid comparison at the reported pressure endpoint')
    ####
    span = {
      'minimum_cells': min(counts), 'maximum_cells': max(counts),
      'earliest_m': min(endpoints), 'latest_m': max(endpoints),
      'relative_span': (max(endpoints)-min(endpoints))/flow.shock_end_m,
    }
  ####
  cells = []
  for cell in core.cells[:flow.completed_cells]:
    i, j = cell.start_station, cell.end_station
    cells.append({
      'index': cell.index, 'start_station': i, 'end_station': j, 'start_m': float(s.arc_m[i]), 'end_m': float(s.arc_m[j]),
      'reference_length_m': cell.length_m, 'core_inlet_diameter_m': float(2*s.core_radius_m[i]),
      'outer_diameter_m': float(2*s.radius_m[j]), 'min_pressure_Pa': cell.minimum_pressure_Pa,
      'max_pressure_Pa': cell.maximum_pressure_Pa, 'peak_departure': cell.peak_departure_ratio,
      'weak_count': cell.weak_count,
    })
  ####
  return {
    **inputs, **_angular_record(flow), **opposed,
    **({'bend_control': asdict(flow.bend)} if flow.bend else {}),
    **({'velocity_deficit_mps': case.wind_mps[0]-src.impulse_mps, 'ambient_turbulence_modeled': False}
       if case.velocity_deficit else {}),
    'uniform_atmosphere_caution': bool(scale and max(size.maximum_diameter_m, size.path_length_m) > .1*scale),
    'radial_checks': grids, 'decay_range': span, 'maximum_core_knudsen': _core_knudsen(flow),
    'route': core.route, 'train_status': core.stop, 'stop': flow.stop, 'extent_driver': list(flow.extent_driver),
    'wind_coupled': bool(case.wind_speed and core.route != 'free'),
    'wave_count': flow.completed_cells if cell_claim else None, 'cells': cells,
    'shock_end_m': flow.shock_end_m, 'plume_end_m': flow.end_m,
    'section_count': len(s.arc_m), 'core_section_count': int((s.core_radius_m > 0).sum()),
    'region_count': int((s.core_radius_m > 0).sum())*case.march.rings+layer_count,
    'mixing_profile': 'radial' if flow.profile else 'uniform' if mixed else 'none',
    'limits_apply_to': 'all-rings' if case.profile and case.profile.local_limits else 'section-mean',
    'last_ring_extrema': _last_extrema(flow),
    'exhaust_diameters': {f'{fraction}pct': {'maximum_m': float(col.max()), 'tip_m': float(col[-1])}
                          for fraction, col in zip((90, 99), transport.T, strict=True)},
    'concentration_regions': [region.summary() for region in regions],
    'inventory': list(inventory.regions),
    'retained': asdict(size), 'ranges': state_ranges(flow), 'dilution': dilution_points(flow),
    'disturbance_limits': disturbance_limits(flow),
    'audit': asdict(flow.audit),
    'last_mixed_section': {
      'temperature_K': float(s.layer_temperature_K[-1]), 'pressure_Pa': case.ambient_pressure_Pa,
      'density_kgpm3': float(s.layer_density_kgpm3[-1]), 'mach': float(s.layer_mach[-1]),
      'relative_speed_mps': float(np.linalg.norm(s.tangent[-1]*s.layer_velocity_mps[-1]-case.wind_mps)),
      'exhaust_fraction': float(s.layer_exhaust_fraction[-1]),
    } if mixed and not s.core_radius_m[-1] else None,
    'claim_limits': [
      *([DEFICIT_WARNING] if case.velocity_deficit else []),
      *(['Free advection in oblique wind. No body, wall, recirculation or pressure feedback is resolved.']
        if isinstance(case, ObliqueTurnCase) else
        ['Forward portion only. The speed limit applies along the nozzle axis. The return flow is unresolved.']
        if opposed and case.crosswind_speed else
        ['Forward portion only. Zero integrated impulse is a length scale. The turn and returning gas are unresolved.']
        if opposed else []),
      *(['Conditional Mach 1 inlet. The physical exit feeds the finite volume domain without an initial density drop.']
        if isinstance(case.march, SonicFaceStart) else []),
      *(['Conditional subsonic pocket calculation. Test the outlet, grid and pressure peaks before interpreting the cells.']
        if isinstance(case.march, MixedStart) else []),
      *(['Conditional sonic start. A short isentropic expansion approximates the transonic region.']
        if isinstance(case.march, SonicStart) else []),
      *(['Conditional bend radius. The air uptake per metre is limited by geometry and has no weak-jet calibration.']
        if flow.bend else []),
      'Steady uniform atmosphere. Uncalibrated entrainment, core erosion and radial relaxation.',
      'Turning follows entrained momentum. Circular sections retain no azimuthal shock asymmetry.',
      'Bulk adjustments estimate dimensions only. A free expansion window does not determine the plume endpoint.',
    ],
  }
####


def inventory_rows(record: dict):
  """One line per occupied spatial subset. Cell values refer to the unmixed core."""
  for part in record.get('inventory', ()):
    x, y, z = part['end_center_m']
    row = {
      'case_id': record['case_id'], 'source_digest_sha256': record['source_digest_sha256'],
      'route': record['route'], 'stop': record['stop'], 'minimum_bend_radii': record.get('bend_control', {}).get('minimum_bend_radii'),
      'part': part['part'], 'cell': part.get('cell'), 'at_least': part.get('minimum'), 'below': part.get('below'),
      'start_m': part['start_m'], 'end_m': part['end_m'], 'end_x_m': x, 'end_y_m': y, 'end_z_m': z,
      'end_drift_m': part['end_drift_m'], 'maximum_diameter_m': part['maximum_diameter_m'],
      'volume_m3': part['volume_m3'], 'gas_mass_kg': part['gas_mass_kg'], 'exhaust_mass_kg': part['exhaust_mass_kg'],
    }
    for i, axis in enumerate('xyz'):
      row['min_'+axis+'_m'], row['max_'+axis+'_m'] = part['bounds_min_m'][i], part['bounds_max_m'][i]
    ####
    for key, (low, mean, high) in part['fields'].items():
      row['min_'+key], row['volume_mean_'+key], row['max_'+key] = low, mean, high
    ####
    if 'gas' in part:
      for key, value in part['gas'].items():
        row[key] = json.dumps(value, ensure_ascii=True, allow_nan=False) if isinstance(value, dict) else value
      ####
    ####
    yield row
  ####
####


def sizing_summary(record: dict) -> str:
  """Render the already audited inventory, keeping partial results distinct from endpoints."""
  cfg, size, src = record['config'], record['retained'], record['exit']
  route, end = record['route'], record['plume_end_m']
  window = route == 'free'
  title = 'Mixing endpoint' if end is not None else 'Expansion window' if window else 'Retained segment'
  lines = [
    f"{title}   {size['path_length_m']:.5g} m path   {size['maximum_diameter_m']:.5g} m maximum width",
    f"Tip center   {size['axial_reach_m']:.5g} m axial   {size['crosswind_drift_m']:.5g} m drift",
    f"Exit   {record['exit_diameter_m']:.5g} m diameter   {src['branch']}   Mach {src['mach']:.5g}"
    f"   {src['pressure_Pa']:.5g} Pa   {src['temperature_K']:.5g} K   {src['mass_flow_kgps']:.5g} kg/s",
  ]
  if 'wind_frame' in record:
    x, y, z = cfg['wind_mps']
    direction = 'following' if x > 0. else 'opposing' if x < 0. else 'zero axial'
    lines.append(f'Air relative to nozzle   ({x:.6g}, {y:.6g}, {z:.6g}) m/s   {direction}')
  ####
  if end is None:
    lines.append(f"No mixing endpoint. Stop at {record['stop']}.")
    if 'counterflow' in record:
      z = record['counterflow']
      lines.append(f"Forward gas only. Axial limit {z['speed_limit_mps']:.5g} m/s at arc {z['forward_limit_m']:.5g} m.")
      if z.get('oblique'):
        lines.append(f"Into oncoming air   {z['upwind_center_m']:.5g} m to farthest center"
                     f"   {z['upwind_edge_m']:.5g} m to farthest retained edge")
        lines.append('Contour reach into the air   '+'   '.join(
          f">={100*p['mass_fraction']:g}% {p['upwind_edge_m']:.5g} m" for p in z['upwind_contours']))
      ####
      boundaries = z.get('speed_boundaries')
      if boundaries:
        labels = [f"{100*v['exhaust_fraction']:g}% at {v['opposing_limit_mps']:.5g} m/s"
                  for v in boundaries['concentrations']]
        if labels:
          lines.append('Opposing speed at forward cut   '+'   '.join(labels))
        ####
        if boundaries['all_grids_limit_mps']:
          lines.append(f"Pressure cut   first grid at {boundaries['all_grids_limit_mps']:.5g} m/s"
                       f"   last at {boundaries['last_grid_limit_mps']:.5g} m/s")
        ####
      ####
      if z.get('section_limited'):
        lines.append('Stopped earlier to keep a unique normal section. No overlapping tail is included.')
      ####
      if z['zero_impulse_m'] is None:
        lines.append('The crosswind carries lateral momentum. The returning gas is unresolved.')
      else:
        lines.append(f"Zero-impulse scale {z['zero_impulse_m']:.5g} m. The turn and returning gas are unresolved.")
      ####
    ####
  else:
    crit = cfg['extent']
    who = 'Every ring' if record['limits_apply_to'] == 'all-rings' else 'Section average'
    lines.append(f"{who} after core transfer   exhaust <= {100*crit['exhaust_fraction']:g}%"
                 f"   within {crit['temperature_difference_K']:g} K and {crit['relative_speed_mps']:g} m/s of ambient")
    events = record['disturbance_limits']
    lines.append(f"Recovery   temperature {events['temperature_m']:.5g} m   speed {events['relative_speed_m']:.5g} m"
                 f"   exhaust {events['exhaust_m']:.5g} m")
  ####
  if 'oblique_turn' in record:
    turn = record['oblique_turn']
    lines.append(f"Furthest axial reach   {turn['maximum_center_x_m']:.5g} m to center"
                 f"   {turn['maximum_edge_x_m']:.5g} m to gas edge")
    if turn['turn_reached']:
      lines.append(f"Axial turn at {turn['turn_m']:.5g} m along the jet, with {turn['turn_drift_m']:.5g} m drift.")
    else:
      lines.append('No axial turn within this field.')
    ####
    lines.append('Free advection only. No vehicle, wake recirculation or pressure feedback is modeled.')
  ####
  span = record['decay_range']
  if record['radial_checks'] or route in ('train', 'partial'):
    settings = cfg['march']
    cycles = settings['persistence_cells']
    span_text = 'one complete cycle' if cycles == 1 else f'{cycles} consecutive complete cycles'
    lines.append(f"Pressure rule   every ring within {100*settings['pressure_tolerance']:g}% of ambient for {span_text}")
  ####
  capped = [g for g in record['radial_checks'] if g['stop'] in ('max-cell-limit', 'step-limit')]
  if capped:
    lines.append('Numerical stops   '+', '.join(f"{g['rings']} rings ({g['stop']}, {g['cells']} cycles)" for g in capped))
    lines.append('Use --pressure-budget CELLS STEPS to rerun with more work allowed. The decay criterion stays fixed.')
  ####
  if span:
    n = len(record['radial_checks'])
    count = str(span['minimum_cells'])
    if span['maximum_cells'] != span['minimum_cells']:
      count += f" to {span['maximum_cells']}"
    ####
    lines.append(f"Pressure decay   {count} cycles   {span['earliest_m']:.5g} to {span['latest_m']:.5g} m across {n} trials")
  elif route in ('subsonic', 'matched'):
    lines.append('No external shock train for this discharge.')
  elif record['shock_end_m'] is not None:
    lines.append(f"Pressure decay   {record['wave_count']} cycles   {record['shock_end_m']:.5g} m on one grid")
  elif window:
    lines.append('Unmixed launch only. No wind or shock decay prediction.')
  elif route == 'bulk':
    lines.append(f"Bulk adjustment ({record['train_status']}). Shock count and decay distance unresolved.")
  else:
    lines.append(f"{record['wave_count']} complete cycles retained. Pressure decay unconfirmed.")
  ####
  if record['inventory']:
    lines.extend(['', 'Region       Path m   Width m    Vol m3    Mean K   Mean Pa  Mean kg/m3   Peak Mach'])
    forward = 'counterflow' in record
    open_levels = {r['mass_fraction'] for r in record['concentration_regions'] if r['touches_last_section']} if forward else set()
    for row in inventory_rows(record):
      if row['part'] not in ('retained', 'minimum') or (end is None and not forward and row['part'] != 'retained'):
        continue
      ####
      if row['part'] == 'retained':
        label = 'All' if end is not None else 'Retained'
      else:
        label = f">={100*row['at_least']:g}%"+('+' if row['at_least'] in open_levels else '')
      ####
      lines.append(f"{label:<9} {row['end_m']:>9.4g} {row['maximum_diameter_m']:>9.4g} {row['volume_m3']:>9.4g}"
                   f" {row['volume_mean_temperature_K']:>9.4g} {row['volume_mean_pressure_Pa']:>9.4g}"
                   f" {row['volume_mean_density_kgpm3']:>11.4g} {row['max_mach']:>11.4g}")
    ####
    lines.append('Volume-weighted means.'+(' Each threshold includes all richer gas in the retained field.'
                                          if end is not None else ' Properties cover the retained segment only.'))
    if forward:
      lines.append('A + marks a contour still open at the last forward section. No return flow is included.')
    ####
  ####
  if cfg['march'].get('sonic_inlet'):
    lines.append('Mach 1 at the nozzle face. No initial density drop is imposed.')
  ####
  if cfg['march'].get('axial_relaxation') == 'two-sided':
    lines.append('Two-sided contact during iteration only. The stationary field must pass both forward checks.')
  ####
  if 'pressure_ramp_steps_per_ring' in cfg['march']:
    steps = cfg['march']['pressure_ramp_steps_per_ring']
    lines.append(f'Pressure ramp of {steps} initial steps per ring. Balances use the final ambient pressure.')
  ####
  if 'mixed_handoff_diameters' in cfg['march']:
    lines.append('Conditional subsonic pocket calculation. Cell geometry and pressure peaks are experimental.')
  ####
  if 'velocity_deficit_mps' in record:
    lines.append(DEFICIT_WARNING)
  ####
  if 'bend_control' in record or 'sonic_log_density_drop' in cfg['march']:
    lines.append('Conditional geometry. Check the assumed bend or sonic launch before using these results.')
  ####
  if record['uniform_atmosphere_caution']:
    lines.append('The modeled size exceeds 10% of the local atmospheric scale height.')
  ####
  if record['ranges']['temperature_K'][0] < 100:
    lines.append('Some gas falls below 100 K. Phase changes are omitted.')
  ####
  if 'gas_selection' in record:
    selection = record['gas_selection']
    gas = selection['summary']
    if gas['volume_m3']:
      lines.append(f"Matching gas occupies {gas['volume_m3']:.5g} m³ in {selection['component_count']} connected "
                   f"volume(s) over {len(gas['intervals_m'])} path "
                   f"interval(s), totaling {gas['occupied_path_m']:.5g} m. Last path coordinate {gas['end_m']:.5g} m.")
      if selection['reaches_retained_edge']:
        lines.append('The selection reaches the retained edge. Its continuation is unknown.')
      ####
    else:
      lines.append('No retained gas volume meets every condition.')
    ####
  ####
  lines.append('Exploratory steady-flow estimate in uniform surroundings.')
  return '\n'.join(lines)
####


def station_rows(flow: PlumeFlow, *, regions=None):
  if regions is None:
    regions = concentration_regions(flow)
  ####
  s = flow.sections
  points = axis_and_rim(flow)
  transport = exhaust_radii(flow)
  cells = np.zeros(len(s.arc_m), dtype=int)
  for cell in flow.core.cells[:flow.completed_cells]:
    cells[cell.start_station:cell.end_station+1] = cell.index
  ####
  m = flow.core.source.mass_flow_kgps
  for i, arc in enumerate(s.arc_m):
    yield {
      'case_id': flow.case.case_id, 'route': flow.core.route, 'stop': flow.stop, 'station': i, 'arc_m': arc,
      **({'edge_guard_'+key: column[i] for key, column in vars(flow.core.angular_edge).items()}
         if flow.core.angular_edge is not None else {}),
      'x_m': s.center_m[i, 0], 'y_m': s.center_m[i, 1], 'z_m': s.center_m[i, 2],
      'tangent_x': s.tangent[i, 0], 'tangent_y': s.tangent[i, 1], 'tangent_z': s.tangent[i, 2],
      'radius_m': s.radius_m[i], 'core_radius_m': s.core_radius_m[i], 'cell': cells[i] or None,
      'exhaust_90_radius_m': transport[i, 0], 'exhaust_99_radius_m': transport[i, 1],
      **{(f'radius_at_least_{100*r.mass_fraction:g}pct_m' if r.mass_fraction in CONCENTRATIONS else 'custom_concentration_radius_m'):
         r.radius_m[i] for r in regions},
      'entrained_kgps': s.entrained_kgps[i], 'total_kgps': m+s.entrained_kgps[i],
      'bulk_exhaust_fraction': m/(m+s.entrained_kgps[i]), **{key: column[i] for key, column in points.items()},
    }
  ####
####


def _archive(flow: PlumeFlow, path: Path, regions, inventory: PlumeInventory):
  """Store the complete geometry and native states. No object arrays or pickle."""
  s, core = flow.sections, flow.core.sections
  arrays = dict(vars(s))
  for key, values in stream_basis(flow.case).items():
    dtype = str if key in ('streams', 'species') else float
    arrays['gas_'+key] = np.asarray(values, dtype=dtype)
  ####
  arrays['layer_volume_m3'] = inventory.layer_volume_m3
  if inventory.core_volume_m3.size:
    arrays['core_volume_m3'] = inventory.core_volume_m3
  ####
  arrays['concentration_fractions'] = np.array([r.mass_fraction for r in regions])
  for key in ('radius_m', 'upstream_mid_radius_m', 'downstream_mid_radius_m'):
    arrays['concentration_'+key] = np.column_stack([getattr(r, key) for r in regions])
  ####
  arrays['exhaust_90_radius_m'], arrays['exhaust_99_radius_m'] = exhaust_radii(flow).T
  if flow.profile:
    arrays.update({'mixed_'+key: value for key, value in vars(flow.profile).items()})
  ####
  if flow.core.angular_edge is not None:
    arrays.update({'edge_guard_'+key: column[:len(s.arc_m)] for key, column in vars(flow.core.angular_edge).items()})
  ####
  arrays['layer_pressure_Pa'] = np.where(s.layer_mass_flow_kgps > 0, flow.case.ambient_pressure_Pa, 0.)
  if core is not None:
    edges = radial_edges(flow)
    arrays['core_outer_radius_m'] = edges
    arrays['reference_distance_m'] = core.x_m[:len(edges)]
    for field, values in vars(core).items():
      if field not in ('x_m', 'outer_radius_m'):
        arrays['core_'+field] = values[:len(edges)]
      ####
    ####
  ####
  np.savez_compressed(path, **arrays)
####


def _binary(a, dtype):
  return b64encode(np.ascontiguousarray(a, dtype=dtype).tobytes()).decode('ascii')
####


def _encode_positive(values):
  """Log spacing preserves the low end of an expansion spanning many decades."""
  f = np.log(values)
  lo, hi = float(f.min()), float(f.max())
  samples = np.rint(65535*(f-lo)/(hi-lo)) if hi-lo > 1.e-10 else np.zeros_like(f)
  return [float(f'{lo:.9g}'), float(f'{hi:.9g}'), _binary(samples, '<u2')]
####


def _concentration_samples(flow, regions):
  """Keep both stations at each changing concentration edge in the display."""
  ids = display_indices(flow, per_cell=28, tail=72)
  changed = np.unique(np.concatenate([
    np.flatnonzero(region.upstream_mid_radius_m != region.downstream_mid_radius_m) for region in regions
  ]))
  widest = [int(np.argmax(region.radius_m)) for region in regions]
  ends = np.searchsorted(flow.sections.arc_m, [region.last_arc_m for region in regions])
  ids = np.unique(np.r_[ids, changed, changed+1, widest, ends, np.maximum(0, ends-1)])
  # Recording the included ring counts avoids decisions at near-equality
  # from quantized preview fields. The full arrays retain all disk radii.
  s = flow.sections
  edges = flow.profile.outer_radius_m[ids] if flow.profile else s.radius_m[ids, None]
  counts = np.column_stack([np.sum(edges <= r.radius_m[ids, None], axis=1) for r in regions])
  counts[s.layer_mass_flow_kgps[ids] == 0] = 0
  return ids, counts
####


def full_preview(flow: PlumeFlow, *, regions=None) -> dict:
  """Sample the sweep and unmixed gas for display. All dimensions use the native grid."""
  s, c = flow.sections, flow.core
  diameter = c.source.diameter_m
  if regions is None:
    regions = concentration_regions(flow)
  ####
  ids, counts = _concentration_samples(flow, regions)
  # In local planar coordinates per exit diameter, so scaled nozzles can
  # share one display buffer. Fields of the mixed annulus remain in SI.
  a = s.center_m[ids]
  rows = np.column_stack((
    s.arc_m[ids]/diameter, a[:, 0]/diameter, np.linalg.norm(a[:, 1:], axis=1)/diameter,
    s.radius_m[ids]/diameter, s.core_radius_m[ids]/diameter,
    s.tangent[ids, 0], np.linalg.norm(s.tangent[ids, 1:], axis=1),
    s.layer_exhaust_fraction[ids], s.layer_temperature_K[ids], s.layer_velocity_mps[ids],
    c.source.mass_flow_kgps/(c.source.mass_flow_kgps+s.entrained_kgps[ids]),
    exhaust_radii(flow)[ids]/diameter,
  ))
  data = {'geometry': _binary(rows, '<f4'), 'depth': 0, 'concentration': _binary(counts, '<u2')}
  native = c.sections
  if isinstance(flow.case.profile, AlignedMixing) and flow.profile is not None:
    p = flow.profile
    data['layer'] = _binary(np.stack((p.outer_radius_m[ids]/diameter, p.temperature_K[ids],
                                      p.velocity_mps[ids], p.exhaust_fraction[ids]), axis=-1), '<f4')
  ####
  selected = ids[s.core_radius_m[ids] > 0]
  if native is not None and len(selected):
    if isinstance(flow.case.extent, AngularExtent) or isinstance(flow.case.march, MixedStart):
      # Preserve all the irregular radial boundaries, even at the lip.
      # Encoding radii as a fraction of each section avoids
      # assigning the outermost gas to most of the profile.
      edges = native.outer_radius_m[selected]
      data.update(depth=edges.shape[1], radial=_binary(edges/edges[:, -1:], '<f4'),
                  temperature=_encode_positive(native.static_temperature_K[selected]),
                  pressure=_encode_positive(native.static_pressure_Pa[selected]))
      return data
    ####
    n = min(16, flow.case.march.rings) if c.cells else 1
    coords = np.linspace(0., 1., n)
    indices = np.array([np.searchsorted(native.outer_radius_m[k], coords*native.outer_radius_m[k, -1]) for k in selected])
    mask = (selected[:, None], indices)
    data.update(depth=n, temperature=_encode_positive(native.static_temperature_K[mask]), pressure=_encode_positive(native.static_pressure_Pa[mask]))
  ####
  return data
####


def render_full_html(records, plots) -> str:
  marker = '/* FULL_PLUMES */'
  template = Path(__file__).with_name('coverage_full.html').read_text(encoding='utf-8')
  if template.count(marker) != 1:
    raise ValueError('Expected one full-plume data marker')
  ####
  def encode(items):
    return ',\n'.join(json.dumps(item, separators=(',', ':'), allow_nan=False) for item in items)
  ####

  data = '{"cases":[\n' + encode(records) + '\n],"plots":[\n' + encode(plots) + '\n]}'
  return template.replace(marker, data.replace('<', r'\u003c'))
####


def export_full(
  config: Path, output_dir: Path, *, preview: bool, compare_still: bool = False,
  sample_xyz: tuple[float, float, float] | None = None, sample_sr_point: tuple[float, float] | None = None,
  channel: str = 'temperature', segments: int = 40, minimum_exhaust: float | None = None,
  minimum_bend_radii: float | None = None, sonic_start: float | None = None, velocity_deficit: bool = False,
  mixed_start: tuple[float, float] | None = None, pressure_grids: tuple[int, ...] | None = None,
  split_regions: bool = False, align_exhaust: bool = False, pressure_checks: bool = False,
  fine_pressure_checks: bool = False, extended_pressure_checks: bool = False,
  pressure_tolerance: float | None = None, persistence_cells: int | None = None, pressure_budget: tuple[int, int] | None = None,
  mixing_resolution: tuple[int, int] | None = None, conditions: tuple[GasLimit, ...] = (), export_selection_glb: bool = False,
  nozzle_family: str | None = None, area_ratio: float | None = None, throat_area_m2: float | None = None,
  lip_angle_deg: float | None = None, exit_diameter_m: float | None = None, free_density_ratio: float | None = None, angular_expansion: bool = False,
  altitude_km: float | None = None, ambient_pressure_Pa: float | None = None,
  ambient_temperature_K: float | None = None, crosswind_mps: tuple[float, float] | None = None,
  total_pressure_Pa: float | None = None, total_temperature_K: float | None = None,
  coflow_mps: float | None = None, counterflow_mps: float | None = None, allow_turn: bool = False,
  wind_frame: WindFrame | None = None,
  gamma: float | None = None, mixing_limits: tuple[float, float, float] | None = None,
) -> tuple[Path, ...]:
  """Write native arrays, section table and visual geometry as one staged product."""
  names = ['visual_full.json', 'visual_full.csv', 'visual_full.npz', 'visual_full.glb', 'visual_full_cutaway.glb', 'visual_full.html',
           'visual_full_regions.csv', 'visual_full_parts.glb', 'visual_full_parts_cutaway.glb', 'visual_full_parts.html']
  selection = ['visual_full_selection.json', 'visual_full_selection.svg'] if conditions else []
  if export_selection_glb:
    if not conditions:
      raise ValueError('--selection-glb requires at least one --where condition')
    ####
    selection.extend(('visual_full_selection.glb', 'visual_full_selection.html'))
  ####
  reserved = names+selection
  if compare_still:
    reserved += [k.replace('visual_full', 'visual_still') for k in reserved]+list(PAIR_FILES)
  ####
  _reject_collisions(output_dir, *map(Path, reserved))
  if sample_xyz is not None and sample_sr_point is not None:
    raise ValueError('Choose a Cartesian or arc/radius point')
  ####
  if channel not in CHANNELS or not 8 <= segments <= 512:
    raise ValueError(f'Choose one of {tuple(CHANNELS)} and 8 to 512 ring segments')
  ####
  if wind_frame is not None and any(x is not None for x in (coflow_mps, counterflow_mps, crosswind_mps)):
    raise ValueError('Use air and vehicle velocities separately from --coflow, --counterflow and --crosswind')
  ####
  raw = config.read_bytes()
  speed_ratio = 1.
  original_wind = (0., 0.)
  if b'"oblique_turn"' in raw and 'oblique_turn' in json.loads(raw):
    turning = ObliqueTurnCase.model_validate_json(raw, strict=True)
    case = turning.still_case()
    original_wind = (turning.wind_mps[1], turning.wind_mps[2])
    if wind_frame is None:
      allow_turn = True
      if counterflow_mps is None:
        counterflow_mps = -turning.wind_mps[0]
      ####
    ####
  elif b'"counterflow"' in raw and 'counterflow' in json.loads(raw):
    original = CounterflowCase.model_validate_json(raw, strict=True)
    case = original.still_case()
    speed_ratio = original.minimum_speed_ratio
    original_wind = (original.wind_mps[1], original.wind_mps[2])
    if wind_frame is None and counterflow_mps is None:
      counterflow_mps = -original.wind_mps[0]
    ####
  else:
    case = FullPlumeCase.model_validate_json(raw, strict=True)
  ####
  if wind_frame is not None:
    # Override all three components, including a transverse wind in the file.
    # The base case needs a nonnegative axial velocity until the opposing
    # model is constructed below.
    axial, y, z = wind_frame.relative_mps
    if axial < 0.:
      counterflow_mps, crosswind_mps = -axial, (y, z)
      if case.wind_mps[0]:
        coflow_mps = 0.
      ####
    else:
      if case.wind_mps[0] != axial:
        coflow_mps = axial
      ####
      if case.wind_mps[1:] != (y, z):
        crosswind_mps = (y, z)
      ####
    ####
  ####
  case = case.with_nozzle(family=nozzle_family, throat_area_m2=throat_area_m2, area_ratio=area_ratio,
                          exit_diameter_m=exit_diameter_m, lip_angle_deg=lip_angle_deg)
  case = case.with_conditions(
    altitude_km=altitude_km, ambient_pressure_Pa=ambient_pressure_Pa, ambient_temperature_K=ambient_temperature_K,
    coflow_mps=coflow_mps, crosswind_mps=crosswind_mps if counterflow_mps is None else None,
    total_pressure_Pa=total_pressure_Pa, total_temperature_K=total_temperature_K, gamma=gamma,
  )
  if mixing_limits is not None:
    case = case.with_mixing_limits(*mixing_limits)
  ####
  if free_density_ratio is not None:
    case = case.with_density_window(free_density_ratio)
  ####
  if angular_expansion:
    case = case.with_angular_expansion()
  ####
  if sonic_start is not None:
    case = case.with_sonic_start(sonic_start)
  ####
  if mixed_start is not None:
    case = case.with_mixed_start(*mixed_start)
  ####
  if pressure_grids is not None:
    case = case.with_pressure_grids(*pressure_grids)
  ####
  if pressure_budget is not None:
    case = case.with_pressure_budget(*pressure_budget)
  ####
  case = case.with_pressure_decay(pressure_tolerance=pressure_tolerance, persistence_cells=persistence_cells)
  if pressure_checks or fine_pressure_checks or extended_pressure_checks:
    case = case.with_pressure_checks(fine=fine_pressure_checks, extended=extended_pressure_checks)
  ####
  if velocity_deficit:
    case = case.with_velocity_deficit()
  ####
  if minimum_bend_radii is not None:
    case = case.with_bend_limit(minimum_bend_radii)
  ####
  if mixing_resolution is not None:
    case = case.with_mixing_resolution(*mixing_resolution)
  ####
  requested = CONCENTRATIONS
  if isinstance(case.profile, AlignedMixing):
    requested = tuple(dict.fromkeys((*requested, *case.profile.concentration_edges)))
  ####
  if minimum_exhaust is not None and minimum_exhaust not in requested:
    requested = (*requested, minimum_exhaust)
  ####
  if align_exhaust:
    case = case.with_concentration_edges(requested)
  ####
  if allow_turn and counterflow_mps is None:
    raise ValueError('--allow-turn requires opposing air with a transverse wind')
  ####
  if counterflow_mps is not None:
    if case.wind_mps[0]:
      raise ValueError('Use either coflow or counterflow. Set coflow to zero to replace a following wind.')
    ####
    transverse = original_wind
    if case.crosswind_speed:
      transverse = (case.wind_mps[1], case.wind_mps[2])
      case = FullPlumeCase.model_validate(dict(case.model_dump(), wind_mps=(0., 0., 0.)))
    ####
    if crosswind_mps is not None:
      transverse = crosswind_mps
    ####
    if allow_turn:
      if speed_ratio != 1.:
        raise ValueError('A forward speed cutoff is incompatible with --allow-turn')
      ####
      flow = solve_full_plume(ObliqueTurnCase.from_still(case, counterflow_mps, crosswind_mps=transverse))
    else:
      case = CounterflowCase.from_still(case, counterflow_mps, minimum_speed_ratio=speed_ratio, crosswind_mps=transverse)
      flow = solve_counterflow(case).flow
    ####
  else:
    if compare_still and not case.wind_speed:
      raise ValueError('--compare-still requires a nonzero wind relative to the nozzle')
    ####
    flow = solve_full_plume(case)
  ####
  with stage_exports(output_dir) as staging:
    paths = []
    comparison = []
    members = [('wind', flow)]
    if compare_still:
      members.insert(0, ('still', still_air_control(flow)))
    ####
    for label, member in members:
      prefix = 'visual_still' if label == 'still' else 'visual_full'
      files, record, regions, annuli = _write_full(
        staging, member, requested, [k.replace('visual_full', prefix) for k in names],
        [k.replace('visual_full', prefix) for k in selection], preview=preview, paired=compare_still,
        sample_xyz=sample_xyz, sample_sr_point=sample_sr_point, channel=channel, segments=segments,
        minimum_exhaust=minimum_exhaust, split_regions=split_regions, conditions=conditions, export_selection_glb=export_selection_glb,
        wind_frame=wind_frame if label == 'wind' else None,
      )
      paths.extend(files)
      if compare_still:
        if conditions and record['gas_selection']['summary']['volume_m3']:
          match = dict(part='selection', **record['gas_selection']['summary'])
          record = dict(record, inventory=[*record['inventory'], match])
        ####
        comparison.append(pair_member(label, member, regions, record, files, list(inventory_rows(record)), annuli, preview=preview))
      ####
    ####
    if compare_still:
      paths.extend(write_pair(staging, comparison, preview=preview))
    ####
  ####
  return tuple(output_dir / p.name for p in paths)
####


def _write_full(
  staging: Path, flow: PlumeFlow, requested: tuple[float, ...], names: list[str], selection: list[str], *,
  preview: bool, paired: bool, sample_xyz: tuple[float, float, float] | None, sample_sr_point: tuple[float, float] | None,
  channel: str, segments: int, minimum_exhaust: float | None, split_regions: bool, conditions: tuple[GasLimit, ...], export_selection_glb: bool,
  wind_frame: WindFrame | None = None,
):
  """Use exactly the same outputs and checks for an individual case and either member of a pair."""
  case = flow.case
  regions = concentration_regions(flow, requested)
  inventory = spatial_inventory(flow, regions, include_gas=True)
  record = full_record(flow, regions=regions, inventory=inventory)
  if wind_frame is not None:
    if case.wind_mps != wind_frame.relative_mps:
      raise ValueError('Plume and supplied velocities disagree in the nozzle frame')
    ####
    record['wind_frame'] = wind_frame.model_dump(mode='json')
  ####
  record['gas_basis'] = stream_basis(case)
  record['gas_audit'] = audit_gas(flow)
  record['cell_balances'] = cell_balances(flow)
  record['mesh_minimum_exhaust'] = minimum_exhaust
  query: dict[str, float] = {}
  state = None
  if sample_xyz is not None:
    query = dict(x_m=sample_xyz[0], y_m=sample_xyz[1], z_m=sample_xyz[2])
    state = sample_xyz_fn(flow, *sample_xyz)
  elif sample_sr_point is not None:
    query = dict(arc_m=sample_sr_point[0], radius_m=sample_sr_point[1])
    state = sample_sr(flow, *sample_sr_point)
  ####
  if query:
    record['sample'] = {**query, 'status': 'inside' if state else 'outside', 'zone': asdict(state) if state else None,
                        'gas': point_gas(case, state) if state else None}
  ####
  mesh = len(flow.sections.arc_m) >= 2
  record['mesh_channel'] = CHANNELS[channel] if mesh else None
  if split_regions:
    if not mesh:
      raise ValueError('Need at least two retained sections for --split-regions')
    ####
    record['split_regions'] = {'files': names[-3:-1], 'preview': names[-1] if preview else None,
                               'scope': 'all-retained', 'inventory_scope': 'full-circumference'}
  ####
  data, table, profiles, glb, cut, html, spatial, parts, half, inspect = (staging / name for name in names)
  paths = [data, table, profiles]
  annuli = []
  if conditions:
    selected = select_gas(flow, conditions, inventory=inventory)
    if paired and preview:
      annuli = selected['geometry']['annuli']
    ####
    selected_data, drawing = (staging / name for name in selection[:2])
    selected_data.write_text(json.dumps(selected, separators=(',', ':'), allow_nan=False)+'\n', encoding='utf-8')
    paths.append(selected_data)
    if preview:
      drawing.write_text(selection_svg(flow, selected), encoding='utf-8')
      paths.append(drawing)
    ####
    if export_selection_glb and selected['components']:
      surface = staging/selection[2]
      surface.write_bytes(selection_glb(flow, selected, channel=channel, segments=segments))
      paths.append(surface)
      if preview:
        inspector = staging/selection[3]
        inspector.write_text(_wind_note(selection_preview(surface), record, inspector=True), encoding='utf-8')
        paths.append(inspector)
      ####
    ####
    record['gas_selection'] = {k: v for k, v in selected.items() if k not in ('geometry', 'components')}
    record['gas_selection']['component_count'] = len(selected['components'])
    record['gas_selection']['files'] = [p.name for p in paths[3:]]
  ####
  data.write_text(json.dumps(record, indent=2, allow_nan=False)+'\n', encoding='utf-8')
  rows = station_rows(flow, regions=regions)
  first = next(rows)
  with table.open('w', encoding='utf-8', newline='') as stream:
    writer = csv.DictWriter(stream, fieldnames=tuple(first), lineterminator='\n')
    writer.writeheader()
    writer.writerow(first)
    writer.writerows(rows)
  ####
  _archive(flow, profiles, regions, inventory)
  if inventory.regions:
    summaries = list(inventory_rows(record))
    with spatial.open('w', encoding='utf-8', newline='') as stream:
      writer = csv.DictWriter(stream, fieldnames=tuple(summaries[0]), lineterminator='\n')
      writer.writeheader()
      writer.writerows(summaries)
    ####
    paths.append(spatial)
  ####
  if mesh:
    glb.write_bytes(plume_glb(flow, channel=channel, minimum_exhaust=minimum_exhaust, segments=segments))
    cut.write_bytes(plume_glb(flow, channel=channel, minimum_exhaust=minimum_exhaust, segments=segments, cutaway=True))
    paths.extend((glb, cut))
    if split_regions:
      for target in (parts, half):
        target.write_bytes(parts_glb(flow, channel=channel, segments=segments, cutaway=target == half, inventory=inventory))
        paths.append(target)
      ####
    ####
  ####
  if preview:
    if split_regions:
      inspect.write_text(_wind_note(parts_preview(parts, half), record, inspector=True), encoding='utf-8')
      paths.append(inspect)
    ####
    page = _wind_note(render_full_html([dict(record, plot=0)], [full_preview(flow, regions=regions)]), record)
    anchor = '<a href="visual_full_parts.html" id="seeParts"'
    if page.count(anchor) != 1:
      raise ValueError('Missing 3D region link')
    ####
    links = ''
    if paired:
      links = '<a href="visual_pair.html">Compare still air and wind ↗</a>\n'
    ####
    if export_selection_glb and selection[3] in record['gas_selection']['files']:
      links += f'<a href="{selection[3]}">Matching gas in 3D ↗</a>\n'
    ####
    page = page.replace(anchor, links+f'<a href="{inspect.name}" id="seeParts"')
    html.write_text(page, encoding='utf-8')
    paths.append(html)
  ####
  return paths, record, regions, annuli
####
