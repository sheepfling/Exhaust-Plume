"""Local WP3 checks. These synthetic flow fixtures admit no operating groups."""

from __future__ import annotations

from collections import defaultdict
from math import ceil, floor, fsum, hypot, isfinite, log10, tan

from exhaust_plume.models.moc import (
  CharacteristicState,
  MocBoundedUpstreamFieldSource,
  MocChainContinuationPolicy,
  MocTerminalReflectionPatchAmbientClosureChainReference,
  assemble_euler_ambient_attachment_patch,
  assemble_euler_ambient_physical_field,
  continue_euler_ambient_attachment_reflection,
  fit_euler_consistent_shock_boundary,
  march_euler_ambient_boundary,
  plan_first_cell_geometry_owned_research_chain,
  solve_attached_compression_to_turn,
  solve_euler_ambient_first_wedge_characteristic_remesh,
  solve_euler_ambient_first_wedge_entropy_carry,
  solve_euler_ambient_first_wedge_entropy_characteristic_field,
  solve_first_cell_geometry_owned_candidate,
  solve_reflected_domain_global_physical_closure,
)
from exhaust_plume.validation import (
  measure_first_cell_geometry_owned_candidate,
  measure_moc_euler_ambient_first_wedge_entropy_characteristic_field,
  measure_moc_physical_field_euler_audit,
)
from scripts.validate_moc_primitives import _euler_ambient_physical_field_fixture


def _row(gate, case, n, audit, limit, verified, result, *, status=None):
  if result.production_claim_allowed or not result.chain_promotion_blocked:
    raise ValueError(f'Review changed claim boundary for {case} at {n} samples')
  ####
  error = audit.maximum_cell_euler_residual if audit is not None else None
  if error is not None and (not isfinite(error) or error < 0):
    raise ValueError(f'Invalid residual for {case} at {n} samples')
  ####
  # Classify from the unrounded independent audit. Round only for publication.
  passed = verified and error is not None and error < limit
  return dict(
    gate=gate, case=case, samples=n,
    max_cell_euler_residual='' if error is None else format(error, '.2g' if error < 1e-10 else '.4g'),
    limit=f'{limit:g}', local_check='pass' if passed else 'open',
    solver_status=status or result.status.value, production_allowed='no',
  )
####


def _incident(point):
  return CharacteristicState(x_m=point[0], y_m=point[1], theta_rad=0.2, mach=2.0, gamma=1.4)
####


def _uniform(n, depth):
  compression = solve_attached_compression_to_turn(
    upstream_mach=2.0, gamma=1.4, upstream_pressure_Pa=100000.0, target_turn_rad=0.2,
  )
  if compression.beta_rad is None or compression.downstream_pressure_Pa is None:
    raise ValueError('Missing uniform shock reference')
  ####
  slope = tan(0.2 - compression.beta_rad)
  step = depth / (n - 1)
  return tuple((0.5 + i * (-step / slope), 0.5 - i * step) for i in range(n)), compression.downstream_pressure_Pa
####


def _first_cell(n):
  source = MocBoundedUpstreamFieldSource(
    state_at=_incident, static_pressure_at=lambda _point: 100000.0,
    model='uniform-axial-reference', domain_x_extent_m=(0.0, 10.0),
    domain_y_extent_m=(0.0, 0.5), upstream_coupling_verified=True,
  )
  points, pressure = _uniform(n, 0.5)
  result = solve_first_cell_geometry_owned_candidate(source, points, pressure)
  audit = None if result.field is None else measure_moc_physical_field_euler_audit(
    result.field, cell_residual_tolerance=1e-7,
  )
  verified = (
    result.local_physical_closure_verified and measure_first_cell_geometry_owned_candidate(result).converged
    and audit is not None and audit.local_euler_consistency_verified
  )
  return result, _row('WP3-A', 'Uniform axial first cell', n, audit, 1e-7, verified, result)
####


def _face_budget(cells):
  """Cancel paired faces and independently integrate the remaining physical perimeter.

  Use the same shared R*T0 and endpoint scale as the per-element Euler audit.
  A field with unmatched internal faces must fail before it can report a balance.
  """
  from exhaust_plume.validation.moc_euler import _flux_dot_normal, _primitive

  edges = defaultdict(list)
  for vertices, states, pressures in cells:
    gas = [_primitive(s, p) for s, p in zip(states, pressures, strict=True)]
    if len(gas) != len(vertices) or len(gas) < 3:
      raise ValueError('Incomplete control polygon')
    ####
    area2 = fsum(x*v-y*u for (x, y), (u, v) in zip(vertices, (*vertices[1:], vertices[0]), strict=True))
    if not area2 or not isfinite(area2):
      raise ValueError('Degenerate control polygon')
    ####
    for i, a in enumerate(vertices):
      j = (i+1) % len(vertices)
      b = vertices[j]
      left, right = (a, b) if area2 > 0 else (b, a)
      normal = (right[1]-left[1], left[0]-right[0])
      if not hypot(*normal):
        raise ValueError('Zero-length face')
      ####
      pair = tuple(zip(_flux_dot_normal(gas[i], *normal), _flux_dot_normal(gas[j], *normal), strict=True))
      integral = tuple(.5*(f+g) for f, g in pair)
      scales = tuple(max(abs(f), abs(g)) for f, g in pair)
      edges[tuple(sorted((a, b)))].append((left, right, integral, scales))
    ####
  ####
  outer = []
  path = {}
  pairs = 0
  for faces in edges.values():
    a, b, flux_a, scale_a = faces[0]
    if len(faces) == 2:
      c, d, flux_b, scale_b = faces[1]
      if (a, b) != (d, c) or any(
        abs(f+g) > 1.e-12*max(u, v)
        for f, g, u, v in zip(flux_a, flux_b, scale_a, scale_b, strict=True)
      ):
        raise ValueError('Non-cancelling shared face')
      ####
      pairs += 1
    elif len(faces) == 1 and a not in path:
      path[a] = b
      outer.append((a, b, flux_a, scale_a))
    else:
      raise ValueError('Non-manifold control mesh')
    ####
  ####
  if not path:
    raise ValueError('Missing perimeter')
  ####
  start = node = next(iter(path))
  while node in path:
    node = path.pop(node)
  ####
  if path or node != start:
    raise ValueError('Disconnected or open perimeter')
  ####
  return edges, outer, pairs
####


def _outer_balance(cells):
  _, outer, pairs = _face_budget(cells)
  errors = []
  for k in range(4):
    net = fsum(values[k] for _, _, values, _ in outer)
    denominator = fsum(scales[k] for _, _, _, scales in outer)
    if not isfinite(net) or not isfinite(denominator) or denominator <= 0.:
      raise ValueError('Invalid perimeter flux scale')
    ####
    errors.append(abs(net)/denominator)
  ####
  return errors, pairs, len(outer)
####


def _strip_limits(cells, points, states, pressures):
  """Lower bounds on peak imbalance with the strip perimeter and reference scales fixed.

  For component j the internal fluxes cancel, so |sum R_ij| / sum S_ij
  is at most max_i |R_ij| / S_ij. Repeat with the upstream flux only on
  the incident shock. Keep both sets of denominators at their original
  values to isolate the change of boundary load.
  """
  from exhaust_plume.validation.moc_euler import _flux_dot_normal, _primitive

  up = {pt: _primitive(state, p) for pt, state, p in zip(points, states, pressures, strict=True)}
  if len(up) != len(points) or len(points) < 2 or len(cells) != len(points)-1:
    raise ValueError('Expected one polygon per shock interval')
  ####
  incident = {tuple(sorted((a, b))) for a, b in zip(points[:-1], points[1:], strict=True)}
  edges, outer, _ = _face_budget(cells)
  original = []
  replaced = []
  for a, b, flux, _ in outer:
    original.append(flux)
    key = tuple(sorted((a, b)))
    if key in incident:
      incident.remove(key)
      normal = (b[1]-a[1], a[0]-b[0])
      flux = tuple(.5*(f+g) for f, g in zip(
        _flux_dot_normal(up[a], *normal), _flux_dot_normal(up[b], *normal), strict=True,
      ))
    ####
    replaced.append(flux)
  ####
  if incident:
    raise ValueError('Missing shock face on the strip perimeter')
  ####
  scales = [
    fsum(value[k] for faces in edges.values() for _, _, _, value in faces)
    for k in range(4)
  ]
  if not all(isfinite(s) and s > 0. for s in scales):
    raise ValueError('Invalid reference flux scale for the shock strip')
  ####
  return tuple(
    tuple(abs(fsum(face[k] for face in boundary))/scale for k, scale in enumerate(scales))
    for boundary in (original, replaced)
  )
####


def _five_point_tangent(points, i):
  """Differentiate x(y) on the uniform shock ordinates using only the sampled geometry."""
  first = min(len(points)-5, max(0, i-2))
  if first < 0 or i < 0 or i >= len(points):
    raise ValueError('Five distinct shock ordinates required')
  ####
  line = points[first:first+5]
  step = (line[4][1]-line[0][1])/4.
  if step >= 0. or any(abs(y-line[0][1]-j*step) > 1.e-9*abs(step) for j, (_, y) in enumerate(line)):
    raise ValueError('Expected uniformly descending shock ordinates')
  ####
  weights = ((-25, 48, -36, 16, -3), (-3, -10, 18, -6, 1), (1, -8, 0, 8, -1),
             (-1, 6, -18, 10, 3), (3, -16, 36, -48, 25))
  # Use the sample itself as origin to avoid cancellation far downstream.
  dx = fsum(w*(x-points[i][0]) for w, (x, _) in zip(weights[i-first], line, strict=True))/12.
  length = hypot(dx, step)
  return dx/length, step/length
####


def _reflected_balance(field, audit, n, number):
  from exhaust_plume.validation.moc_euler import _shock_jump_residuals

  def bound(value):
    if not isfinite(value) or value < 0.:
      raise ValueError('Non-finite reflected-cell balance')
    ####
    scale = 10.**(4-floor(log10(max(value, 1.e-11))))
    return max(1.e-11, ceil(value*scale)/scale)
  ####

  def lower(value):
    if not isfinite(value) or value < 0.:
      raise ValueError('Invalid lower bound for the shock strip')
    ####
    scale = 10.**(4-floor(log10(max(value, 1.e-11))))
    return floor(value*scale)/scale
  ####

  if not audit.field_topology_verified or not audit.cell_euler_residuals_finite or len(field.shock_boundary_points_m) != n:
    raise ValueError('Incomplete reflected field for conservation study')
  ####
  points = field.shock_boundary_points_m
  jumps = []
  for i, (s, p, t, q) in enumerate(zip(
    field.upstream_shock_boundary_states, field.upstream_shock_boundary_total_pressure_Pa,
    field.post_shock_boundary_states, field.post_shock_boundary_total_pressure_Pa, strict=True,
  )):
    jumps.append(max(_shock_jump_residuals(s, p, t, q, _five_point_tangent(points, i))))
  ####
  if len(jumps) != n or len(audit.cell_euler_equation_residuals) != len(field.cells):
    raise ValueError('Unmatched shock or control-volume samples')
  ####
  original = max(*audit.shock_jump_mass_residuals, *audit.shock_jump_momentum_residuals, *audit.shock_jump_energy_residuals)
  peaks = [max(values) for values in zip(*audit.cell_euler_equation_residuals, strict=True)]
  sample = field.cell_state_samples()
  net, pairs, exterior = _outer_balance(sample)
  limits: dict[str, tuple[float, ...] | None] = {'strip': None, 'upstream': None}
  if number > 1:
    band = [
      s for cell, s in zip(field.cells, sample, strict=True)
      if cell.cell_kind == 'post-shock-shock-strip'
    ]
    limits['strip'], limits['upstream'] = _strip_limits(
      band, points, field.upstream_shock_boundary_states, field.upstream_shock_boundary_total_pressure_Pa,
    )
  ####
  worst = max(range(len(field.cells)), key=audit.cell_euler_residuals.__getitem__)
  labels = ('mass', 'axial_momentum', 'transverse_momentum', 'energy')
  return dict(
    samples=n, cell=number, polygons=len(field.cells), shared_faces=pairs, perimeter_faces=exterior,
    peak_jump_bound=bound(original), five_point_jump_bound=bound(max(jumps)),
    **{'peak_'+name+'_bound': bound(value) for name, value in zip(labels, peaks, strict=True)},
    **{'net_'+name+'_bound': bound(value) for name, value in zip(labels, net, strict=True)},
    **{
      f'{mode}_{name}_bound': None if values is None else lower(values[k])
      for mode, values in limits.items() for k, name in enumerate(labels)
    },
    # Do not assign a significant location to floating-point noise.
    worst_polygon=worst if max(peaks) > 1.e-11 else None,
    worst_kind=field.cells[worst].cell_kind if max(peaks) > 1.e-11 else None,
    jump_verified=audit.shock_jump_verified, local_check=audit.local_euler_consistency_verified,
    production_allowed='no',
  )
####


def _chain(n, seed, balances=None):
  planner = plan_first_cell_geometry_owned_research_chain(
    seed, start_x_m=0.5, end_x_m=8.0,
    reference=MocTerminalReflectionPatchAmbientClosureChainReference(
      total_cell_count=3, sample_count=n, compression_turn_sign=-1,
    ),
    policy=MocChainContinuationPolicy(max_cells=4, require_state_carry=True),
  )
  audits = [
    measure_moc_physical_field_euler_audit(field, cell_residual_tolerance=1e-7)
    for field in planner.physical_fields
  ]
  connected = (
    len(audits) == 3 and planner.research_audit_accepted
    and planner.handoff_links_verified and planner.cell_count == 3
  )
  if balances is not None:
    if not connected:
      raise ValueError(f'Cannot publish a detached reflected field at {n} samples')
    ####
    for number, (field, audit) in enumerate(zip(planner.physical_fields, audits, strict=True), 1):
      balances.append(_reflected_balance(field, audit, n, number))
    ####
  ####
  verified = connected and all(a.local_euler_consistency_verified for a in audits)
  worst = max(audits, key=lambda a: a.maximum_cell_euler_residual or 0.0) if connected else None
  status = 'incomplete_chain' if worst is None else worst.status.value
  return _row('WP3-R', 'Three-cell reflected chain', n, worst, 1e-7, verified, planner, status=status)
####


def _reflected(n):
  # The reflected solve starts from a short incident segment, above the axis.
  points, _ = _uniform(n, 0.1)
  shock = fit_euler_consistent_shock_boundary(
    tuple(map(_incident, points)), (100000.0,) * n, points, (0.0,) * n,
  )
  patch = assemble_euler_ambient_attachment_patch(
    shock, march_euler_ambient_boundary(shock, shock.downstream_static_pressure_Pa[0]),
  )
  band = continue_euler_ambient_attachment_reflection(patch).alternating_source_band
  if band is None:
    raise ValueError(f'Missing reflected source band at {n} samples')
  ####
  result = solve_reflected_domain_global_physical_closure(
    band, outer_source_indices=(0,), target_centerline_indices=(1,),
    compression_amplitude_lower_rad=0.0002, compression_amplitude_upper_rad=0.001,
    compression_envelope_skews=(0.0,), compression_turn_sign=-1,
    sample_count=n, shock_angle_tolerance_rad=0.02,
  )
  audit = result.field_audit
  verified = (
    result.physical_closure_verified and result.streamline_total_pressure_transport_verified
    and audit is not None and audit.local_consistency_verified
  )
  return _row('WP3-A', 'Weak reflected terminal', n, audit, 1e-7, verified, result)
####


def _wedge_checks(n, source):
  """Compare the local and whole-domain flux tests on the identical mesh."""
  from exhaust_plume.models.moc.euler_entropy_characteristic_field_refinement import (
    refine_euler_ambient_first_wedge_entropy_characteristic_field as refine,
  )
  from exhaust_plume.validation.moc_euler_entropy_characteristic_field_refinement import (
    measure_moc_euler_ambient_first_wedge_entropy_characteristic_field_refinement as measure,
  )

  limit = source.cell_residual_tolerance
  for level in (1, 2, 3, 4):
    default = refine(source, refinement_level=level)
    for balanced in (False, True):
      field = (
        refine(source, refinement_level=level, balance_centerline_pressure=True)
        if balanced else default
      )
      audit = measure(field)
      if (
        field.production_claim_allowed or not field.chain_promotion_blocked
        or field.physical_closure_verified or audit.production_claim_allowed
        or not audit.chain_promotion_blocked or audit.physical_closure_verified
      ):
        raise ValueError('Unexpected physical claim for an internal test')
      ####
      if (
        not audit.solver_status_consistent or not audit.model_cell_residuals_match
        or not audit.characteristic_geometry_verified or not audit.characteristic_compatibility_verified
        or not audit.pressure_lineage_verified or not audit.cell_sample_lineage_verified
        or not audit.topology_verified or not audit.cell_overlaps_verified or audit.cell_overlap_pair_count
        or len(field.cells) != 4 * 4**level or len(field.edge_vertex_indices) != 6 * 2**level
        or field.nodes[:len(source.nodes)] != source.nodes
        or field.cells != default.cells or field.edge_vertex_indices != default.edge_vertex_indices
        or (field.centerline_pressure_offset_Pa is not None) != balanced
      ):
        raise ValueError(f'Invalid refinement at {n} samples and level {level}')
      ####
      if balanced:
        for i, j, _ in field.edge_vertex_indices:
          if field.nodes[i] != default.nodes[i] or field.nodes[j] != default.nodes[j]:
            raise ValueError('Centerline solve changed characteristic data')
          ####
        ####
      ####
      net, shared, exterior = _outer_balance(
        (sample.vertices_xr_m, sample.states, sample.total_pressure_Pa)
        for sample in field.cell_samples
      )
      worst = audit.maximum_cell_euler_residual
      if (worst is None or not isfinite(worst) or shared*2+exterior != 3*len(field.cells)
          or (balanced and net[2] > 1.e-11)):
        raise ValueError('Unverified refined wedge fluxes')
      ####
      # Apply the same magnitude comparison to the whole boundary as an
      # additional diagnostic. The nominal gate applies to each polygon.
      yield dict(
        samples=n, level=level, treatment='centerline' if balanced else 'interpolated',
        triangles=len(field.cells), nodes=len(field.nodes), characteristic_edges=len(field.edge_vertex_indices),
        shared_faces=shared, perimeter_faces=exterior, overlaps=audit.cell_overlap_pair_count,
        centerline_offset_Pa='' if not balanced else float(f'{field.centerline_pressure_offset_Pa:.6g}'),
        local_peak=float(f'{worst:.6g}'),
        **{f'net_{key}': float(f'{max(value, 1.e-11):.6g}') for key, value in zip(
          ('mass', 'axial_momentum', 'transverse_momentum', 'energy'), net, strict=True,
        )},
        limit=limit, local_check='pass' if audit.local_consistency_verified and worst < limit else 'open',
        perimeter_check='pass' if max(net) < limit else 'open',
        chain_promotion='blocked', production_allowed='no',
      )
    ####
  ####
####


def wedge_handoffs():
  """Test both original boundaries, independently of the interior pressure solve."""
  from exhaust_plume.models.moc import (
    solve_euler_ambient_attachment_wedge,
    solve_euler_ambient_first_wedge_entropy_characteristic_continuation as advance,
  )
  from exhaust_plume.validation import (
    measure_moc_euler_ambient_first_wedge_entropy_characteristic_continuation as measure,
  )

  for n in (9, 17, 33, 65):
    shock = _euler_ambient_physical_field_fixture(n)
    pressure = shock.downstream_static_pressure_Pa[0]
    march = march_euler_ambient_boundary(shock, pressure)
    row = dict(
      samples=n, ambient_Pa=float(f'{pressure:.8g}'), ambient_status=march.status.name,
      pair_status='', plus_index='', minus_index='', forward_margin_m='', plus_total_pressure_Pa='',
      minus_total_pressure_Pa='', relative_mismatch='', pressure_limit='', pair_accepted='',
      original_source='', trial_status='', trial_polygons='', trial_peak='', trial_limit='',
      trial_conserved='', chain_promotion='blocked', production_allowed='no',
    )
    if not march.converged:
      yield row
      continue
    ####
    probe = solve_euler_ambient_attachment_wedge(shock, march)
    row['pair_status'] = probe.status.name
    crossing = next((p for p in probe.trials if p.forward_intersection), None)
    if crossing is not None:
      if crossing != probe.trials[-1] or crossing.forward_margin_m is None:
        raise ValueError('The first forward characteristic crossing must be retained')
      ####
      i, j = crossing.plus_source_index, crossing.minus_source_index
      p = shock.downstream_total_pressure_Pa[i]
      q = march.boundary_samples[j].total_pressure_Pa
      mismatch = abs(p-q)/max(p, q)
      if (abs(crossing.relative_total_pressure_residual-mismatch) > 1.e-12
          or crossing.entropy_compatible != (mismatch <= probe.pressure_tolerance)):
        raise ValueError('Inconsistent total pressure at the first forward crossing')
      ####
      row.update(
        plus_index=i, minus_index=j, forward_margin_m=float(f'{crossing.forward_margin_m:.6g}'),
        plus_total_pressure_Pa=float(f'{p:.9g}'), minus_total_pressure_Pa=float(f'{q:.9g}'),
        relative_mismatch=float(f'{mismatch:.6g}'), pressure_limit=probe.pressure_tolerance,
        pair_accepted=crossing.accepted,
      )
    ####
    # This is the original outgoing front. The solved transverse load
    # is internal and grants no right to substitute a coarser trace.
    original = _wedge_source(shock)
    trial = advance(original, original.continuation_boundary, pressure, cycle_count=4)
    if trial.physical_closure_verified or trial.production_claim_allowed or not trial.chain_promotion_blocked:
      raise ValueError('Unpermitted continuation claim')
    ####
    row.update(original_source=original.status.name, trial_status=trial.status.name, trial_polygons=len(trial.cells))
    if trial.cells:
      audit = measure(trial)
      if (not audit.status_consistent or not audit.cell_samples_verified
          or not audit.cell_euler_residuals_finite or audit.maximum_cell_euler_residual is None
          or not audit.fidelity_flags_verified or not audit.chain_promotion_blocked):
        raise ValueError('Continuation trial cannot be independently reproduced')
      ####
      row.update(
        trial_peak=float(f'{audit.maximum_cell_euler_residual:.6g}'),
        trial_limit=trial.cell_residual_tolerance,
        trial_conserved=audit.cell_euler_residuals_verified,
      )
    ####
    yield row
  ####
####


def _wedge_source(shock):
  source = assemble_euler_ambient_physical_field(shock, shock.downstream_static_pressure_Pa[0])
  remesh = solve_euler_ambient_first_wedge_characteristic_remesh(source)
  trial = solve_euler_ambient_first_wedge_entropy_carry(remesh)
  return solve_euler_ambient_first_wedge_entropy_characteristic_field(trial)
####


def _entropy(n, wedges=None):
  result = _wedge_source(_euler_ambient_physical_field_fixture(n))
  audit = measure_moc_euler_ambient_first_wedge_entropy_characteristic_field(result)
  verified = (
    result.converged and audit.converged and audit.solver_status_consistent
    and audit.characteristic_geometry_verified and audit.variable_entropy_compatibility_verified
    and audit.pressure_lineage_verified
  )
  if wedges is not None:
    wedges.extend(_wedge_checks(n, result))
  ####
  return _row('WP3-B', 'Variable-entropy first wedge', n, audit, 0.01, verified, result)
####


def run_first_cell_checks(*, balances=None, wedges=None):
  seeds = {n: _first_cell(n) for n in (9, 17, 33)}
  chains = [_chain(n, seed, balances) for n, (seed, _) in seeds.items()]
  if balances is not None:
    # Separate refinement control. The original twelve gates retain
    # their sample counts and the same Euler and shock tolerances.
    _chain(65, _first_cell(65)[0], balances)
  ####
  return [
    *(row for _, row in seeds.values()),
    *(_reflected(n) for n in seeds),
    *(_entropy(n, wedges) for n in seeds),
    *chains,
  ]
####
