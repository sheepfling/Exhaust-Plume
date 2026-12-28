"""Applicability checks for overexpanded size estimates, based on NASA TP-1207.

These are conditional pressure and wall-location diagnostics. No operation
here changes a nozzle discharge, supplies a separated plume or certifies
attachment. See docs/validation/supplements/nozzle_attachment_v1.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import degrees, isclose, isfinite

from scipy.optimize import brentq

from exhaust_plume.models.nozzle import calc_area_mach_ratio, solve_mach_from_area_ratio
from exhaust_plume.models.plume.full_source import Discharge, FullPlumeCase, discharge


GAMMA = 1.4
MATCH = 1.e-4
PRESSURE_RANGE = (4., 300.)
MACH_RANGE = (2.4, 4.5)


@dataclass(frozen=True, slots=True)
class WallPoint:
  """Ideal gas immediately upstream of a candidate location, measured from the throat."""

  from_throat_m: float
  length_fraction: float
  diameter_m: float
  area_ratio: float
  angle_deg: float
  mach: float
  pressure_Pa: float
  temperature_K: float
  density_kgpm3: float
  speed_mps: float
####


@dataclass(frozen=True, slots=True)
class Assessment:
  """The exit and wall criteria have independent limits of applicability."""

  exit_check: str
  wall_check: str
  design_ratio: float | None = None
  axial_ratio: float | None = None
  operating_ratio: float | None = None
  margin: float | None = None
  axial_margin: float | None = None
  point: WallPoint | None = None

  @property
  def conflict(self) -> bool:
    return self.exit_check == 'above' and self.point is not None
  ####

  def columns(self):
    fields = asdict(self)
    point = fields.pop('point') or {}
    return dict(**fields, conflict=self.conflict, **{'wall_'+key: point.get(key) for key in WallPoint.__annotations__})
  ####
####


def exit_limit(design_ratio: float) -> float:
  """Equation 9, minimum total-to-ambient ratio for the exit shock limit."""
  if not PRESSURE_RANGE[0] <= design_ratio <= PRESSURE_RANGE[1]:
    raise ValueError('Design pressure ratio outside the selected Figure 7 data window')
  ####
  return 1.+.39*design_ratio
####


def exit_check(operating: float, design: float, axial: float):
  """Use both the actual design and the ideal parallel exit in the pressure test."""
  if not all(isfinite(v) and v > 1. for v in (operating, design, axial)):
    raise ValueError('Expected finite total-to-static ratios above one')
  ####
  if not all(PRESSURE_RANGE[0] <= v <= PRESSURE_RANGE[1] for v in (design, axial)):
    return 'outside-design-range', None, None
  ####
  first, second = (operating/exit_limit(v) for v in (design, axial))
  if min(first, second) > 1.:
    return 'above', first, second
  ####
  return ('possible' if max(first, second) <= 1. else 'disagree'), first, second
####


def bell_ratio(mach: float) -> float:
  """Equation 10 fits local static-to-ambient pressure for a contoured nozzle."""
  if not MACH_RANGE[0] <= mach <= MACH_RANGE[1]:
    raise ValueError('Wall Mach outside the fitted interval')
  ####
  return 1.082-.363*mach+.0386*mach**2
####


def operating_ratio(mach: float) -> float:
  """Pt/Pa = (Ps/Pa) / (Ps/Pt), using the isentropic static pressure."""
  return bell_ratio(mach)*(1.+.5*(GAMMA-1.)*mach**2)**(GAMMA/(GAMMA-1.))
####


def _locate(case: FullPlumeCase, operating: float) -> tuple[str, WallPoint | None]:
  wall = case.contour
  if wall is None:
    return 'no-wall', None
  ####
  if case.family not in ('bell', 'wide'):
    return 'not-contoured', None
  ####
  left, right = MACH_RANGE
  if not operating_ratio(left) <= operating <= operating_ratio(right):
    return 'outside-fit', None
  ####
  # Equation 10 times the isentropic pressure ratio increases over this interval.
  mach = brentq(lambda v: operating_ratio(v)-operating, left, right)
  area = calc_area_mach_ratio(mach, GAMMA)
  if area >= wall.exit_area_ratio:
    return 'past-exit', None
  ####
  # Exclude the exit interval using equation 8. No fairing or extrapolation.
  if area >= 1.+.8*(wall.exit_area_ratio-1.):
    return 'exit-deviation', None
  ####
  start, end = wall.throat_station_m, wall.exit_station_m
  x = brentq(lambda v: wall.sample(v).area_ratio_to_throat-area, start, end, xtol=1.e-13*(end-start))
  loc = wall.sample(x)
  gas = case.gas
  pressure = gas.static_pressure_from_total(mach, case.total_pressure_Pa)
  temperature = gas.static_temperature_from_total(mach, case.total_temperature_K)
  rho = gas.density_from_pressure_temperature(pressure, temperature)
  speed = gas.velocity_mps(mach, temperature)
  if not (start < x < end and min(pressure, temperature, rho, speed) > 0.
          and isclose(pressure/case.ambient_pressure_Pa, bell_ratio(mach), rel_tol=1.e-10)
          and isclose(solve_mach_from_area_ratio(loc.area_ratio_to_throat, GAMMA), mach, rel_tol=1.e-9)
          and isclose(gas.specific_heat_pressure_JpkgK*(case.total_temperature_K-temperature), .5*speed**2,
                      rel_tol=1.e-10)):
    raise ValueError('Inconsistent ideal wall state at '+case.case_id)
  ####
  return 'candidate', WallPoint(x-start, (x-start)/(end-start), 2.*loc.wall_radius_m, area,
                                degrees(loc.wall_tangent_angle_rad), mach, pressure, temperature, rho, speed)
####


def assess(case: FullPlumeCase, outlet: Discharge | None = None) -> Assessment:
  """Guard the empirical correlations before solving for a candidate wall point."""
  pa = case.ambient_pressure_Pa
  if not pa:
    return Assessment('vacuum', 'ineligible')
  ####
  if case.geometry.area_ratio <= 1.:
    return Assessment('no-divergence', 'ineligible')
  ####
  source = outlet if outlet is not None else discharge(case)
  if source.branch == 'unchoked':
    return Assessment('unchoked', 'ineligible')
  ####
  if source.design.static_pressure_Pa >= (1.-MATCH)*pa:
    return Assessment('not-overexpanded', 'ineligible')
  ####
  if any(case.wind_mps):
    return Assessment('external-flow', 'ineligible')
  ####
  if case.gas.gamma != GAMMA:
    return Assessment('other-gamma', 'ineligible')
  ####
  pt = case.total_pressure_Pa
  operating = pt/pa
  design = pt/source.design.static_pressure_Pa
  mach = solve_mach_from_area_ratio(case.geometry.area_ratio, GAMMA)
  axial = pt/case.gas.static_pressure_from_total(mach, pt)
  verdict, margin, other = exit_check(operating, design, axial)
  label, point = _locate(case, operating)
  return Assessment(verdict, label, design, axial, operating, margin, other, point)
####


def notice(case: FullPlumeCase, source: Discharge | None = None) -> str:
  """A scale-independent caution for a sizing page or a still-air comparison."""
  result = assess(case, source)
  if result.exit_check in ('vacuum', 'no-divergence', 'unchoked', 'not-overexpanded'):
    return ''
  ####
  if result.exit_check == 'external-flow':
    return 'The NASA TP-1207 still-air check does not cover this wind.'
  ####
  if result.exit_check == 'other-gamma':
    return 'This gas is outside the γ = 1.4 attachment study.'
  ####
  parts = ['NASA TP-1207 assumes turbulent flow.']
  if result.exit_check == 'above':
    parts.append('Both designs are above the empirical exit limit. This does not verify attachment.')
  elif result.exit_check == 'possible':
    parts.append('Both designs are at or below the empirical exit limit. Early separation is possible.')
  elif result.exit_check == 'disagree':
    parts.append('The two designs disagree on the exit pressure limit.')
  else:
    parts.append('The design is outside the selected range for the exit pressure check.')
  ####
  if result.point:
    location = 100.*result.point.length_fraction
    parts.append(f'The wall fit suggests possible separation {location:.1f}% of the way from throat to exit.')
    if result.conflict:
      parts.append('The two checks conflict.')
    ####
  elif result.wall_check == 'no-wall':
    parts.append('The equivalent round nozzle has no specified wall.')
  elif result.wall_check in ('outside-fit', 'exit-deviation', 'past-exit'):
    parts.append('There is no wall point within the fitted range.')
  ####
  return ' '.join(parts)
####
