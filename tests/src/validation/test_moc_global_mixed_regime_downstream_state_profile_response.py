from __future__ import annotations

from exhaust_plume.validation.moc_global_mixed_regime_downstream_state_profile_response import (
  _non_worsening,
  _solve_regularized_normal_system,
)


def test_profile_response_fit_preserves_componentwise_admission():
  baseline = (
    0.1152163670032754,
    0.23081515479086515,
    0.11688488374380505,
    0.1609819947477353,
    0.23081515479086515,
  )
  columns = (
    (
      0.6428236721862691,
      -5.526721248769357,
      -0.8453357460329359,
      -0.8051776446999434,
      -5.526721248769357,
    ),
    (
      -0.03907299672946396,
      -2.2261770184062444,
      -0.5028192938455797,
      -0.4414290960564025,
      -2.2261770184062444,
    ),
    (
      -0.025442041086769923,
      -0.08989642550155663,
      -0.024404520160699675,
      -0.02282922230871856,
      -0.08989642550155663,
    ),
    (
      -0.5987129384438378,
      6.279969133737982,
      1.1319073966120485,
      1.0378409174362866,
      6.279969133737982,
    ),
  )

  coefficients, predicted = _solve_regularized_normal_system(
    columns,
    baseline,
    regularization=1.0e-8,
    coefficient_limit=1.0e-3,
  )

  assert all(-1.0e-3 <= value <= 1.0e-3 for value in coefficients)
  assert predicted[0] == baseline[0]
  assert predicted[1] < baseline[1]
  assert predicted[2] < baseline[2]
  assert predicted[3] < baseline[3]
  assert predicted[4] == predicted[1]
  assert all(value >= 0.0 for value in predicted)
  assert _non_worsening(baseline, predicted) == (True, True)
####


def test_profile_response_fit_does_not_predict_negative_residual_norms():
  baseline = (0.01, 0.1, 0.2, 0.3, 0.1)
  columns = (
    (-10.0, -1.0, 0.0, 0.0, -1.0),
    (0.0, 0.0, 0.0, 0.0, 0.0),
    (0.0, 0.0, 0.0, 0.0, 0.0),
    (0.0, 0.0, 0.0, 0.0, 0.0),
  )

  _coefficients, predicted = _solve_regularized_normal_system(
    columns,
    baseline,
    regularization=1.0e-8,
    coefficient_limit=0.1,
  )

  assert 0.0 <= predicted[0] <= 1.0e-12
  assert all(0.0 <= value <= before for value, before in zip(predicted, baseline, strict=True))
  assert _non_worsening(baseline, predicted) == (True, True)
####


def test_profile_response_fit_keeps_zero_update_when_no_descent_is_measured():
  baseline = (0.2, 0.3, 0.4, 0.5, 0.3)
  columns = ((0.0, 0.0, 0.0, 0.0, 0.0),) * 4

  coefficients, predicted = _solve_regularized_normal_system(
    columns,
    baseline,
    regularization=1.0e-8,
    coefficient_limit=1.0e-3,
  )

  assert coefficients == (0.0, 0.0, 0.0, 0.0)
  assert predicted == baseline
  assert _non_worsening(baseline, predicted) == (True, False)
####
