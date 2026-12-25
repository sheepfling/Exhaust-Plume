import numpy as np
import pytest
from argparse import ArgumentTypeError
from dataclasses import dataclass

from exhaust_plume.util.arg_util import getRangeLimitedType
from exhaust_plume.util.comparison import dataclassIsClose, dataclassIsEqual
from exhaust_plume.util.numeric import unitize, valuesClose, valuesEqual


def test_unitize_handles_large_small_and_zero_vectors() -> None:
  values = np.array([[3e300, 4e300], [3e-300, 4e-300], [0.0, 0.0]])
  with np.errstate(over='raise', invalid='raise', divide='raise'):
    result = unitize(values)
  ####
  np.testing.assert_allclose(result, [[0.6, 0.8], [0.6, 0.8], [1.0, 0.0]])
  np.testing.assert_allclose(unitize([0.0, 0.0]), [1.0, 0.0])
####


@pytest.mark.parametrize('value', [1.0, [], np.empty((2, 0))])
def test_unitize_rejects_missing_vector_axis(value) -> None:
  with pytest.raises(ValueError, match='nonempty final axis'):
    unitize(value)
  ####
####


@pytest.mark.parametrize('value', ['nan', 'inf', '-inf', '1e999'])
def test_range_limited_float_rejects_nonfinite_values(value) -> None:
  with pytest.raises(ArgumentTypeError, match='finite'):
    getRangeLimitedType(float, min_val=0, max_val=float('inf'))(value)
  ####
  assert getRangeLimitedType(float, min_val=0, max_val=float('inf'))('1.5') == 1.5
####


def test_nested_comparisons_preserve_array_and_mapping_semantics() -> None:
  left = {'samples': np.array([1., 2.]), 'labels': ('a', 'b')}
  right = {'samples': np.array([1., 2.000001]), 'labels': ('a', 'b')}
  assert not valuesEqual(left, right)
  assert valuesClose(left, right, rtol=1e-5, atol=0., equal_nan=False)
  assert not valuesEqual(left, {'samples': np.array([1.]), 'labels': ('a', 'b')})
  assert valuesEqual(np.array(['a', 'b']), np.array(['a', 'b']))
  assert valuesClose(np.array(['a', 'b']), np.array(['a', 'b']), rtol=0., atol=0., equal_nan=False)
####


def test_comparisons_handle_values_without_scalar_truth() -> None:
  class Ambiguous:
    def __eq__(self, other):
      return np.array([True, False])
    ####
  ####

  class Invalid:
    def __eq__(self, other):
      raise ValueError('not comparable')
    ####
  ####

  assert not valuesEqual(Ambiguous(), Ambiguous())
  assert not valuesEqual(Invalid(), Invalid())
  left = np.array([Invalid()], dtype=object)
  right = np.array([Invalid()], dtype=object)
  assert not valuesEqual(left, right)
  assert not valuesClose(left, right, rtol=0., atol=0., equal_nan=False)
####


def test_dataclass_comparisons_handle_array_fields_and_type_boundaries() -> None:
  @dataclass
  class Sample:
    values: np.ndarray
    labels: tuple[str, ...]
  ####

  @dataclass
  class OtherSample:
    values: np.ndarray
    labels: tuple[str, ...]
  ####

  left = Sample(np.array([1., 2.]), ('a', 'b'))
  right = Sample(np.array([1., 2.000001]), ('a', 'b'))
  assert not dataclassIsEqual(left, right)
  assert dataclassIsClose(left, right, rtol=1e-5, atol=0.)
  assert not dataclassIsClose(left, OtherSample(right.values, right.labels))
  assert dataclassIsEqual(left, left)
####
