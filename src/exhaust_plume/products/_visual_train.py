"""Steady annular train exports and compact, sampled offline color sections."""

from __future__ import annotations

from base64 import b64encode
import csv
from dataclasses import asdict
import json
from math import hypot
from pathlib import Path
from typing import Any

import numpy as np

from exhaust_plume.contracts import ApiModel
from exhaust_plume.models.shock_train import AnnularSettings, AnnularTrain, solve_annular_train
from exhaust_plume.products._export_staging import stage_exports
from exhaust_plume.products._visual_regions import _region_source, _reject_collisions
from exhaust_plume.products.region_partition import build_region_partition
from exhaust_plume.validation.envelope import NozzleValidityCase


class TrainCase(ApiModel):
  """Keep the first-cell study settings distinct from the continuation policy."""

  first_cell: NozzleValidityCase
  march: AnnularSettings

  def solve(self) -> AnnularTrain:
    # Admit only the same supported sources as the clean first-cell view.
    # The new solver uses the nozzle directly, never the display's end disk.
    c = self.first_cell
    _, state, field = _region_source(c, time_s=0.)
    build_region_partition(c, state, field)
    return solve_annular_train(state, c.ambient_pressure_Pa, self.march, pressure_match_rtol=c.pressure_match_rtol)
  ####
####


def train_record(case: TrainCase, train: AnnularTrain) -> dict[str, Any]:
  return {
    'model_id': 'annular-supersonic-train-v1',
    'applicability': 'exploratory',
    'production_claim_allowed': False,
    'output_frame_id': 'straight-axisymmetric-xr',
    'case_id': case.first_cell.case_id,
    'config': case.model_dump(mode='json'),
    'exit_state': train.exit_state.model_dump(mode='json'),
    'stop': train.stop.value,
    'shock_train_end_x_m': train.shock_train_end_x_m,
    'supersonic_core_end_x_m': None,
    'thermal_plume_end_x_m': None,
    'last_station_x_m': float(train.sections.x_m[-1]),
    'station_count': len(train.sections.x_m),
    'max_relative_errors': dict(zip(('mass', 'axial_thrust', 'energy'), train.fluxes.max_relative_errors, strict=True)),
    'cells': [asdict(cell) for cell in train.cells],
  }
####


def train_preview(train: AnnularTrain) -> dict[str, Any]:
  """Resample for display only. Decay and extrema always use every native ring and step."""
  s = train.sections
  width = min(len(s.x_m), max(144, 48*len(train.cells)))
  height = min(train.settings.rings, 24)
  x = np.linspace(0., s.x_m[-1], width)
  idx = np.searchsorted(.5*(s.x_m[1:]+s.x_m[:-1]), x, side='right')
  wall = s.outer_radius_m[idx, -1]
  target = np.linspace(0., 1., height)
  rings = np.array([np.searchsorted(s.outer_radius_m[i], target*r) for i, r in zip(idx, wall, strict=True)])
  pixels = (idx[:, None], rings)
  preview: dict[str, Any] = {
    'height': height, 'wall': (wall/train.exit_state.radius_m).round(6).tolist(),
  }
  for key, field in (
    ('pressure', np.arcsinh((s.static_pressure_Pa[pixels]/train.ambient_pressure_Pa-1)/.01)),
    ('temperature', s.static_temperature_K[pixels]), ('density', s.density_kgpm3[pixels]), ('mach', s.mach[pixels]),
  ):
    lo, hi = float(field.min()), float(field.max())
    if key == 'pressure':
      # Pin ambient to the neutral color. Scale the two signs separately
      # so a large compression never creates a negative pressure legend.
      lo, hi = min(-.01, lo), max(.01, hi)
      unit = .5*(1 + field/np.where(field < 0, -lo, hi))
    else:
      unit = (field-lo)/(hi-lo) if hi > lo else np.full(field.shape, .5)
    ####
    pixels8 = np.rint(255*unit).astype('u1')
    preview[key] = [float(f'{lo:.7g}'), float(f'{hi:.7g}'), b64encode(pixels8.tobytes()).decode('ascii')]
  ####
  return preview
####


def render_train_html(records: list[dict], plots: list[dict]) -> str:
  marker = '/* TRAIN_DATA */'
  template = Path(__file__).with_name('coverage_train.html').read_text(encoding='utf-8')
  if template.count(marker) != 1:
    raise ValueError('Expected one train viewer data marker')
  ####
  def encode(items):
    return ',\n'.join(json.dumps(item, separators=(',', ':'), allow_nan=False) for item in items)
  ####

  payload = '{"cases":[\n' + encode(records) + '\n],"plots":[\n' + encode(plots) + '\n]}'
  return template.replace(marker, payload.replace('<', r'\u003c'))
####


def export_train(
    config: Path, output_dir: Path, *, preview: bool, sample_xr: tuple[float, float] | None = None,
    sample_xyz: tuple[float, float, float] | None = None,
) -> tuple[Path, ...]:
  """Write complete profiles, cell metrics, a reproducible case record and an optional preview."""
  if sample_xr is not None and sample_xyz is not None:
    raise ValueError('Provide only one point to sample')
  ####
  case = TrainCase.model_validate_json(config.read_bytes(), strict=True)
  train = case.solve()
  record = train_record(case, train)
  if sample_xyz is not None:
    x, y, z = sample_xyz
    sample_xr = (x, hypot(y, z))
  ####
  if sample_xr is not None:
    point = train.sample(*sample_xr)
    sample = {
      'x_m': sample_xr[0], 'r_m': sample_xr[1], 'status': 'inside' if point else 'outside',
      'zone': asdict(point) if point else None,
    }
    if sample_xyz is not None:
      sample.update(y_m=sample_xyz[1], z_m=sample_xyz[2])
    ####
    record['sample'] = sample
  ####
  with stage_exports(output_dir) as staging:
    data = staging / 'visual_train.json'
    table = staging / 'visual_train.csv'
    profiles = staging / 'visual_train.npz'
    html = staging / 'visual_train.html'
    outputs = (data, table, profiles)
    _reject_collisions(output_dir, *outputs, html)
    data.write_text(json.dumps(record, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    np.savez_compressed(profiles, **vars(train.sections), **vars(train.fluxes))
    with table.open('w', encoding='utf-8', newline='') as stream:
      from exhaust_plume.models.shock_train import AnnularCell

      writer = csv.DictWriter(stream, fieldnames=list(AnnularCell.__dataclass_fields__), lineterminator='\n')
      writer.writeheader()
      writer.writerows(record['cells'])
    ####
    if preview:
      html.write_text(render_train_html([dict(record, plot=0)], [train_preview(train)]), encoding='utf-8')
      outputs += (html,)
    ####
  ####
  return tuple(output_dir / p.name for p in outputs)
####
