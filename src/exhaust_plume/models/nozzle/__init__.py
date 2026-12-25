"""Explicit nozzle and ambient state contracts."""

from __future__ import annotations

from exhaust_plume.models.nozzle.area_mach import (
    MachBranch,
    calc_area_mach_ratio,
    calc_choked_throat_area,
    calc_mass_flow_parameter,
    calc_mass_flow_rate,
    solve_mach_from_area_ratio,
)
from exhaust_plume.models.nozzle.contracts import (
    AmbientInput,
    AmbientState,
    NozzleExitInput,
    NozzleExitProfile,
    NozzleExitProfileStation,
    PlanarNozzleExitProfile,
    PlanarNozzleExitProfileStation,
    NozzleExitState,
    NozzleStateSourceKind,
)
from exhaust_plume.models.nozzle.exit_state import derive_ambient_state, derive_uniform_nozzle_exit
from exhaust_plume.models.nozzle.geometry import (
    NozzleGeometry,
    NozzleGeometryFamily,
    ThroatConfiguration,
    ThroatShape,
    derive_nozzle_exit_from_geometry,
)
from exhaust_plume.models.nozzle.contour import (
  AxisymmetricNozzleContour,
  AxisymmetricNozzleContourSample,
)
from exhaust_plume.models.nozzle.quasi1d_profile import (
  AxisymmetricNozzleQuasi1DProfile,
  AxisymmetricNozzleQuasi1DStation,
  solve_axisymmetric_nozzle_quasi_1d,
)
from exhaust_plume.models.nozzle.axisymmetric_wall import (
  AxisymmetricNozzleWallPanel,
  AxisymmetricNozzleWallPanelResult,
  build_axisymmetric_nozzle_wall_panels,
  evaluate_axisymmetric_nozzle_wall_panel,
)

__all__ = (
    'AmbientInput',
    'AmbientState',
  'AxisymmetricNozzleContour',
  'AxisymmetricNozzleContourSample',
  'AxisymmetricNozzleQuasi1DProfile',
  'AxisymmetricNozzleQuasi1DStation',
  'AxisymmetricNozzleWallPanel',
  'AxisymmetricNozzleWallPanelResult',
    'MachBranch',
    'NozzleExitInput',
    'NozzleExitProfile',
    'NozzleExitProfileStation',
    'PlanarNozzleExitProfile',
    'PlanarNozzleExitProfileStation',
    'NozzleExitState',
    'NozzleGeometry',
    'NozzleGeometryFamily',
    'NozzleStateSourceKind',
    'ThroatConfiguration',
    'ThroatShape',
    'derive_ambient_state',
    'derive_nozzle_exit_from_geometry',
    'derive_uniform_nozzle_exit',
  'evaluate_axisymmetric_nozzle_wall_panel',
  'build_axisymmetric_nozzle_wall_panels',
    'calc_area_mach_ratio',
    'calc_choked_throat_area',
    'calc_mass_flow_parameter',
    'calc_mass_flow_rate',
    'solve_mach_from_area_ratio',
  'solve_axisymmetric_nozzle_quasi_1d',
)
