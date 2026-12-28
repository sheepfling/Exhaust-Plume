"""Wind speeds that move a forward reporting cut onto a pressure or gas boundary.

For directly opposing air only. A coincidence with this cut is a property
of the chosen reporting rule, not a measured penetration or a wake model.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from scipy.integrate import quad
from scipy.optimize import brentq

from exhaust_plume.models.plume.counterflow import CounterflowCase, Penetration, penetration
from exhaust_plume.models.plume.full_core import CoreFlow
from exhaust_plume.models.plume.full_source import AlignedMixing, FullPlumeCase, discharge


def reference_capacity_m(balance: Penetration, exponent: float) -> float:
  """Maximum uncontracted pressure coordinate through the chosen speed cut.

  The forward pressure calculation transports each disk via ds/dx =
  (1+b)^(-exponent), where b is air flow per unit exhaust flow. Invert
  this mapping at the cut to decide which reference disks still fit.
  """
  if not 0. < exponent <= 2.:
    raise ValueError('Expected a positive contraction exponent up to two')
  ####
  end = balance.forward_limit_m
  capacity, error = quad(lambda w: (1.+balance.imported_at(w*end))**exponent,
                         0., 1., epsabs=1.e-11, epsrel=1.e-11)
  if not isfinite(capacity) or not 0. <= error <= 1.e-9*capacity or not 0. < end*capacity < float('inf'):
    raise ValueError('Unresolved forward pressure capacity')
  ####
  return end*capacity
####


@dataclass(frozen=True)
class ForwardLimits:
  """Boundaries on opposing speed. They apply before any independent drawing limit."""

  impulse_mps: float
  minimum_speed_ratio: float
  transfer_mps: float
  rim_fraction: float
  minimum_fraction: float

  def concentration_mps(self, fraction: float) -> float:
    """Require both transfer of the pure core and dilution below the peak level.

    With the entire exhaust in the mixing layer the peak of a linear
    profile in mass coordinates is 2/((1+rim)*(1+b)), capped at one.
    Solve for the import b, then solve (j-U*b)/(1+b) = c*U for U.
    """
    if not self.minimum_fraction <= fraction < 1.:
      raise ValueError('Choose a level from the mixing limit up to but excluding pure exhaust')
    ####
    imported = 2./((1.+self.rim_fraction)*fraction)-1.
    c = self.minimum_speed_ratio
    return min(self.transfer_mps, self.impulse_mps/(c+(1.+c)*imported))
  ####
####


def forward_limits(case: FullPlumeCase, reference_end_m: float, *, minimum_speed_ratio: float = 1.) -> ForwardLimits:
  """Find where the reference boundary first meets the axial cut.

  Supply the still-air input and the *uncontracted* final core coordinate
  on its own pressure grid. Use zero only for a source without a pure
  core interval. The cut precedes the boundary for larger opposing speeds.
  At equality use the actual sections to resolve the last retained disk.
  """
  if (case.wind_speed or case.extent.max_arc_length_m is not None or not isinstance(case.profile, AlignedMixing)
      or not case.profile.local_limits or not 0. <= reference_end_m < float('inf')):
    raise ValueError('Expected still air, aligned local limits, no drawing cut and a nonnegative core length')
  ####
  if not 1. <= minimum_speed_ratio < float('inf'):
    raise ValueError('The speed ratio must be finite and at least one')
  ####
  source = discharge(case)
  j = source.impulse_mps
  highest = j/minimum_speed_ratio
  if not 0. < highest < float('inf'):
    raise ValueError('No available opposing speed')
  ####
  trial = CounterflowCase.from_still(case, highest*.5, minimum_speed_ratio=minimum_speed_ratio)
  limit = highest
  if reference_end_m:
    def margin(u):
      if u*minimum_speed_ratio >= j or u >= highest:
        return -reference_end_m
      ####
      # The trial and discharge stay fixed. Only the wind magnitude
      # changes in this scalar balance. No changed input is published.
      current = trial.model_copy(update={'wind_mps': (-u, 0., 0.)})
      return reference_capacity_m(penetration(current, source), case.mixing.core_radius_exponent)-reference_end_m
    ####

    low = .5*highest
    for _ in range(64):
      if margin(low) > 0.:
        break
      ####
      low *= .5
    else:
      raise ValueError('Cannot bracket the forward limit')
    ####
    limit = float(brentq(margin, low, highest, xtol=1.e-12, rtol=1.e-11))
  ####
  return ForwardLimits(j, minimum_speed_ratio, limit, case.profile.rim_fraction, case.extent.exhaust_fraction)
####


def speed_boundaries(case: CounterflowCase, core: CoreFlow) -> dict | None:
  """Report only the supported direct-opposition comparison for the supplied core."""
  profile = case.profile
  if (case.crosswind_speed or case.extent.max_arc_length_m is not None or not isinstance(profile, AlignedMixing)
      or not profile.local_limits or core.route not in ('train', 'bulk', 'matched', 'subsonic')):
    return None
  ####
  source = case.still_case()
  if core.source != discharge(source):
    raise ValueError('Different pressure input in the speed comparison')
  ####
  factor = case.minimum_speed_ratio
  resolved = core.route in ('train', 'bulk')
  primary = forward_limits(source, float(core.x_m[-1]) if resolved else 0., minimum_speed_ratio=factor)
  checks = []
  if core.route == 'train':
    for grid in core.grids:
      if not grid.reference_decay_m:
        raise ValueError('Missing pressure coordinate on a resolved train')
      ####
      adjusted = source.model_copy(update={'march': source.march.model_copy(update={'rings': grid.rings}),
                                            'verification_rings': ()})
      checks.append(forward_limits(adjusted, grid.reference_decay_m, minimum_speed_ratio=factor).transfer_mps)
    ####
  ####
  levels = [dict(exhaust_fraction=f, opposing_limit_mps=primary.concentration_mps(f))
            for f in profile.concentration_edges if primary.minimum_fraction <= f < 1.]
  return dict(minimum_speed_ratio=factor, transfer_limit_mps=primary.transfer_mps if resolved else None,
              all_grids_limit_mps=min(checks, default=None), last_grid_limit_mps=max(checks, default=None),
              pressure_grid_limits_mps=checks, concentrations=levels, production_claim_allowed=False)
####
