"""Conservative, radially ordered transfer experiments for a resolved train.

These are alternative section reconstructions of an existing reference
solution. They cannot recover a failed march or confer a decay distance.
The original entrainment path, retained exhaust mass and cell boundaries
remain fixed. Gas leaving the core is taken from outside inward.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cached_property
from math import pi
from typing import Literal

import numpy as np

from exhaust_plume.models.plume.full_plume import FluxCheck, PlumeFlow, _sweep_check
from exhaust_plume.models.plume.full_profile import LayerRings, concentration
from exhaust_plume.models.shock_train.annular import AnnularSections


@dataclass(frozen=True, eq=False)
class PressureLayer(LayerRings):
  """Mixed annuli carry either ambient or reconstructed static pressure."""

  pressure_Pa: np.ndarray
####


@dataclass(frozen=True, eq=False)
class TransferField:
  """One core and one mixing layer with common walls on the original path.

  Read the core state from the parent reference, using these clipped
  radii. Ignore intervals of zero width. The core wall belongs to the
  innermost ring ending there. Neither the parent nor its audit changes.
  """

  parent: PlumeFlow
  method: Literal['ordered', 'carried']
  core_edges_m: np.ndarray
  layer: PressureLayer
  audit: FluxCheck

  def __post_init__(self):
    self.core_edges_m.flags.writeable = False
  ####

  @cached_property
  def core_radius_m(self) -> np.ndarray:
    radii = np.zeros_like(self.parent.sections.arc_m)
    radii[:len(self.core_edges_m)] = self.core_edges_m[:, -1]
    radii.flags.writeable = False
    return radii
  ####

  @property
  def radius_m(self) -> np.ndarray:
    return self.layer.outer_radius_m[:, -1]
  ####
####


def _gas(case, fraction):
  gas, air = case.gas, case.ambient_gas
  cp = gas.specific_heat_pressure_JpkgK*fraction+air.specific_heat_pressure_JpkgK*(1-fraction)
  r = gas.specific_gas_constant_JpkgK*fraction+air.specific_gas_constant_JpkgK*(1-fraction)
  return cp, r
####


def _incoming(case):
  return case.ambient_gas.specific_heat_pressure_JpkgK*case.ambient_temperature_K+.5*case.wind_speed**2
####


def _areas(outer: np.ndarray, inside: float | np.ndarray = 0.):
  return pi*np.diff(outer**2, axis=1, prepend=np.square(inside))
####


def audit_transfer(flow: PlumeFlow, edges: np.ndarray, layer: PressureLayer) -> FluxCheck:
  """Reintegrate both zones in SI units, including the pressure force in both."""
  near, source, s, case = flow.core.sections, flow.core.source, flow.sections, flow.case
  if near is None or edges.shape != near.outer_radius_m.shape or layer.outer_radius_m.shape[0] != len(s.arc_m):
    raise ValueError('Transfer and reference sections do not match')
  ####
  n = len(edges)
  core = np.zeros((len(s.arc_m), 1))
  core[:n, 0] = edges[:, -1]
  area, annuli = _areas(edges), _areas(layer.outer_radius_m, core)
  if (not np.isfinite(area).all() or np.any(area < 0) or np.any(annuli < 0)
      or np.any(edges < 0) or np.any(layer.outer_radius_m < 0)):
    raise ValueError('Overlapping or invalid annulus in pressure transfer')
  ####
  u, v = near.axial_velocity_mps, near.radial_velocity_mps
  gas = area*near.density_kgpm3*u
  cp, r = _gas(case, layer.exhaust_fraction)
  wet = annuli > 0
  pa = case.ambient_pressure_Pa
  p = layer.pressure_Pa
  if (np.any(layer.velocity_mps[wet] <= 0.) or np.any(layer.temperature_K[wet] <= 0.) or np.any(p[wet] <= 0.)
      or np.any((layer.exhaust_fraction < 0.) | (layer.exhaust_fraction > 1.))
      or not np.allclose((layer.density_kgpm3*r*layer.temperature_K)[wet], p[wet], rtol=1.e-10, atol=0.)
      or not np.allclose(layer.mach[wet], layer.velocity_mps[wet]/np.sqrt(
          (cp/(cp-r)*r*layer.temperature_K)[wet]), rtol=1.e-10, atol=0.)):
    raise ValueError('Invalid pressure transfer state')
  ####
  mixed = annuli*layer.density_kgpm3*layer.velocity_mps
  mass = mixed.sum(axis=1)
  exhaust = (mixed*layer.exhaust_fraction).sum(axis=1)
  impulse = (mixed*layer.velocity_mps+(p-pa)*annuli).sum(axis=1)
  power = (mixed*(cp*layer.temperature_K+.5*layer.velocity_mps**2)).sum(axis=1)
  mass[:n] += gas.sum(axis=1)
  exhaust[:n] += gas.sum(axis=1)
  impulse[:n] += (gas*u+(near.static_pressure_Pa-pa)*area).sum(axis=1)
  power[:n] += (gas*(case.gas.specific_heat_pressure_JpkgK*near.static_temperature_K+.5*(u*u+v*v))).sum(axis=1)
  momentum = impulse[:, None]*s.tangent-s.entrained_kgps[:, None]*np.asarray(case.wind_mps)
  momentum[:, 0] -= source.thrust_N
  geometry = replace(s, core_radius_m=core[:, 0], radius_m=layer.outer_radius_m[:, -1])
  m = source.mass_flow_kgps
  audit = FluxCheck(
    float(np.max(np.abs(mass-s.entrained_kgps-m))/m),
    float(np.max(np.linalg.norm(momentum, axis=1))/source.thrust_N),
    float(np.max(np.abs(power-s.entrained_kgps*_incoming(case)-source.energy_W))/source.energy_W),
    float(np.max(np.abs(exhaust-m))/m), _sweep_check(geometry),
  )
  if not np.all(np.isfinite(tuple(vars(audit).values()))) or audit.maximum_error > 1.e-7:
    raise ValueError(f'Unclosed pressure transfer disk ({audit})')
  ####
  return audit
####


def _remap(mass, removed, fractions, amounts, states):
  """Average each material quantity over the released mass in each new ring.

  Integrate overlaps in mass coordinates from the rim to avoid subtracting
  two values near unity for thin, nearly pure-air rings. Normalize by actual
  overlaps. A zero-exhaust layer gets no material contribution.
  """
  exhaust = fractions*amounts
  shares = exhaust/exhaust.sum(axis=1, keepdims=True)
  source = np.cumsum(mass[:, ::-1], axis=1)[:, ::-1]
  target = removed*np.cumsum(shares[:, ::-1], axis=1)[:, ::-1]
  source[:, 0] = 1.
  target[:, 0] = removed[:, 0]
  left = np.minimum(target[:, :, None], source[:, None, :])
  right = np.maximum(np.pad(target[:, 1:], ((0, 0), (0, 1)))[:, :, None],
                     np.pad(source[:, 1:], ((0, 0), (0, 1)))[:, None, :])
  overlap = np.maximum(0., left-right)
  sizes = overlap.sum(axis=2, keepdims=True)
  if (np.any((sizes[:, :, 0] <= 0.) & (exhaust > 0.))
      or not np.allclose(sizes[:, :, 0], removed*shares, rtol=1.e-8, atol=2.e-14)):
    raise ValueError('Unresolved mass interval in ordered transfer')
  ####
  averaged = (overlap @ states)/np.where(sizes > 0., sizes, 1.)
  total = (overlap.sum(axis=1)[:, None, :] @ states)[:, 0, :]/removed
  return averaged, total
####


def _block(flow: PlumeFlow, native: AnnularSections, idx: np.ndarray, carried: bool, fields, edges):
  """Split the boundary tube and transfer outer material in radial order."""
  case, source, s = flow.case, flow.core.source, flow.sections
  if flow.profile is None or case.profile is None or flow.core.fade_start_m is None:
    raise ValueError('Need a radial profile and a confirmed weak interval')
  ####
  pa, jet = case.ambient_pressure_Pa, source.impulse_mps
  radius = native.outer_radius_m[idx]
  u, v, rho = native.axial_velocity_mps[idx], native.radial_velocity_mps[idx], native.density_kgpm3[idx]
  area = _areas(radius)
  mass = rho*u*area
  if np.any(mass <= 0.):
    raise ValueError('Reference annuli must carry forward mass')
  ####
  mass /= mass.sum(axis=1, keepdims=True)
  scale = s.core_scale[idx, None]
  removed = (1.-scale)*(1.+scale)
  before = np.pad(np.cumsum(mass[:, :-1], axis=1), ((0, 0), (1, 0)))
  retained = np.clip((scale**2-before)/mass, 0., 1.)
  inner = np.sqrt(np.cumsum(area*retained/pi, axis=1))
  edges[idx] = inner

  f, shares = concentration(case.profile, s.layer_exhaust_fraction[idx])
  amounts = shares*s.layer_mass_flow_kgps[idx, None]
  g = (native.static_pressure_Pa[idx]-pa)/(rho*u)
  h = case.gas.specific_heat_pressure_JpkgK*native.static_temperature_K[idx]+.5*(u*u+v*v)
  local, mean = _remap(mass, removed, f, amounts, np.stack((u+g, g, h), axis=-1))

  # The total impulse vector is parallel to the original tangent. Write
  # its magnitude as jet + air_mass_ratio * air so that pure exhaust
  # at the inner wall retains its original streamwise impulse.
  ratio = s.entrained_kgps[idx, None]/source.mass_flow_kgps
  x, w = case.wind_mps[0], case.wind_speed
  air = (2.*jet*x+ratio*w*w)/(np.hypot(jet+ratio*x, ratio*case.crosswind_speed)+jet)
  start = flow.core.fade_start_m
  z = np.clip((native.x_m[idx, None]-start)/(native.x_m[-1]-start), 0., 1.)
  weight = (1.-z)**2*(1.+2.*z)
  # The second term has the original mixed profile plus exactly the
  # change in total impulse of the material released at this disk.
  impulse = (weight*(f*local[:, :, 0]+(1.-f)*air)
             +(1.-weight)*(flow.profile.velocity_mps[idx]+f*(mean[:, :1]-jet)))
  pressure_term = weight*f*local[:, :, 1] if carried else np.zeros_like(f)
  velocity = impulse-pressure_term
  enthalpy = f*(weight*local[:, :, 2]+(1.-weight)*mean[:, 2:3])+(1.-f)*_incoming(case)
  cp, r = _gas(case, f)
  # Aligned quadrature reserves slots for bands absent at this station.
  # They carry no material and inherit the parent's finite placeholder
  # states. The zero-width walls remain coincident and cannot own gas.
  inactive = amounts == 0.
  velocity[inactive] = flow.profile.velocity_mps[idx][inactive]
  temperature = (enthalpy-.5*velocity**2)/cp
  temperature[inactive] = flow.profile.temperature_K[idx][inactive]
  # g = (p-pa)/(rho*u) and rho = p/(R*T). There is no pressure fit.
  if np.any(velocity <= 0.) or np.any(temperature <= 0.):
    raise ValueError('Ordered transfer is outside the forward caloric branch')
  ####
  divisor = 1.-pressure_term*velocity/(r*temperature)
  if np.any(divisor <= 0.):
    raise ValueError('No positive pressure satisfies the transferred impulse')
  ####
  pressure = pa/divisor
  density = pressure/(r*temperature)
  increments = amounts/(pi*density*velocity)
  outer = np.sqrt(inner[:, -1:]**2+np.cumsum(increments, axis=1))
  widths = np.diff(outer, axis=1, prepend=inner[:, -1:])
  if np.any((widths <= 0.) & (amounts > 0.)):
    raise ValueError('Unresolved annular width in pressure transfer')
  ####
  fields['outer_radius_m'][idx] = outer
  fields['pressure_Pa'][idx] = pressure
  fields['temperature_K'][idx] = temperature
  fields['density_kgpm3'][idx] = density
  fields['velocity_mps'][idx] = velocity
  fields['mach'][idx] = velocity/np.sqrt(cp/(cp-r)*r*temperature)
####


def transport(flow: PlumeFlow, method: Literal['ordered', 'carried']) -> TransferField:
  """Apply a conservative alternative only where a complete core and layer coexist."""
  core, profile, s = flow.core, flow.profile, flow.sections
  if method not in ('ordered', 'carried'):
    raise ValueError('Choose ordered or carried pressure transfer')
  ####
  native = core.sections
  if (core.route != 'train' or profile is None or native is None or core.fade_start_m is None
      or not flow.shock_end_m or len(native.x_m) > len(s.arc_m)):
    raise ValueError('Pressure transfer needs a complete resolved train and radial layer')
  ####
  edges = native.outer_radius_m.copy()
  edges[s.core_scale[:len(edges)] == 0.] = 0.
  fields = {key: v.copy() for key, v in vars(profile).items()}
  fields['pressure_Pa'] = np.full_like(profile.outer_radius_m, flow.case.ambient_pressure_Pa)
  wet = np.flatnonzero((s.layer_mass_flow_kgps > 0.) & (s.core_scale > 0.))
  if not wet.size:
    raise ValueError('No shared core and mixing layer in this field')
  ####
  # Bound the temporary matrix of overlaps even for a fine radial grid.
  chunk = max(1, 262144//(edges.shape[1]*profile.outer_radius_m.shape[1]))
  for start in range(0, len(wet), chunk):
    _block(flow, native, wet[start:start+chunk], method == 'carried', fields, edges)
  ####
  layer = PressureLayer(**fields)
  check = audit_transfer(flow, edges, layer)
  return TransferField(flow, method, edges, layer, check)
####
