from exhaust_plume.validation.moc_global_boundary_state_joint_refinement import (
  MocReflectedDomainGlobalBoundaryStateJointRefinementCase,
  MocReflectedDomainGlobalBoundaryStateJointRefinementStatus,
  measure_moc_global_boundary_state_joint_refinement,
)
from exhaust_plume.validation.moc_global_boundary_state_joint_solve import (
  MocReflectedDomainGlobalBoundaryStateJointSolveResult,
  MocReflectedDomainGlobalBoundaryStateJointSolveStatus,
)


def test_joint_refinement_reports_failed_cases_without_unavailable_summaries():
  failed_result = MocReflectedDomainGlobalBoundaryStateJointSolveResult(
    status=(
      MocReflectedDomainGlobalBoundaryStateJointSolveStatus.GLOBAL_CONSUMER_FAILURE
    ),
    handoff=None,
    message='the independent global consumer rejected the candidate',
  )
  cases = (
    MocReflectedDomainGlobalBoundaryStateJointRefinementCase(
      case_id='failed-case',
      resolution_sample_count=9,
      result=failed_result,
    ),
    MocReflectedDomainGlobalBoundaryStateJointRefinementCase(
      case_id='failed-case',
      resolution_sample_count=11,
      result=failed_result,
    ),
  )

  measurement = measure_moc_global_boundary_state_joint_refinement(cases)

  assert measurement.status is (
    MocReflectedDomainGlobalBoundaryStateJointRefinementStatus.CASE_FAILURE
  )
  assert measurement.converged is False
  assert measurement.case_ids == ('failed-case', 'failed-case')
  assert measurement.resolution_sample_counts == (9, 11)
  assert measurement.baseline_residual_norms == ()
  assert measurement.refreshed_residual_norms == ()
  assert measurement.baseline_dimensioned_channel_maxima == ()
  assert measurement.refreshed_dimensioned_channel_maxima == ()
####
