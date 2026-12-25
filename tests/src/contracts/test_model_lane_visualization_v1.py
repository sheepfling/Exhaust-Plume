from __future__ import annotations

import pytest
from pydantic import ValidationError

from exhaust_plume.contracts.common_v1 import GeometryClaim
from exhaust_plume.contracts.model_lane_visualization_v1 import (
  ModelLaneField,
  ModelLaneFieldChannel,
  ModelLanePath,
  ModelLaneSectionChannel,
  ModelLaneVisualizationClaims,
)


def test_production_claim_flag_requires_a_boolean() -> None:
  with pytest.raises(ValidationError):
    ModelLaneVisualizationClaims(
      model_fidelity='validated lane',
      validation_level='VALIDATED',
      geometry_claim=GeometryClaim.VALIDATED,
      production_claim_allowed=1,
    )
  ####
####


def test_numeric_visualization_channels_reject_booleans() -> None:
  with pytest.raises(ValidationError, match='section channel numeric values'):
    ModelLaneSectionChannel(
      channel_id='mach',
      semantic='Mach number',
      unit='1',
      values=(True, 2.0),
    )
  ####

  with pytest.raises(ValidationError, match='section channel numeric values'):
    ModelLaneSectionChannel(
      channel_id='mach',
      semantic='Mach number',
      unit='1',
      values=(1.0, 2.0),
      uncertainties=(True, None),
    )
  ####

  with pytest.raises(ValidationError, match='field channel numeric values'):
    ModelLaneFieldChannel(
      semantic='Mach number',
      unit='1',
      values=(True,),
    )
  ####
####


def test_visualization_paths_and_field_polygons_reject_boolean_coordinates() -> None:
  with pytest.raises(ValidationError, match='path coordinates'):
    ModelLanePath(
      path_id='axis',
      semantic='source axis',
      points_m=((True, 0.0, 0.0), (1.0, 0.0, 0.0)),
    )
  ####

  with pytest.raises(ValidationError, match='field polygon coordinates'):
    ModelLaneField(
      field_id='cells',
      semantic='retained cells',
      polygons_xr_m=(((True, 0.0), (1.0, 0.0), (0.0, 1.0)),),
    )
  ####
####
