"""Shared resources for running the gallery tests independently or as one suite."""

from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture
def plot_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  """Use an explicit font cache on hosts where system font enumeration is unavailable."""
  if not os.environ.get('MPLCONFIGDIR'):
    monkeypatch.setenv('MPLCONFIGDIR', str(tmp_path / 'mplconfig'))
  ####
####
