"""Static evaluation gallery for the downstream focal-plane-array lane.

This module is intentionally separate from ``render_product_gallery`` because
an FPA image is a deterministic downstream operator result, not a fifth public
plume provider product.  Every artifact keeps the upstream ray identity,
operator chain, validity masks, and claim ceiling visible.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from exhaust_plume.products.workflow_gallery import GalleryArtifact
from exhaust_plume.contracts.common_v1 import canonical_digest
from exhaust_plume.validation.fpa_visualization import (
  FPA_CLAIM_CEILING,
  FpaDisplayLayer,
  FpaVisualizationInput,
  FpaVisualizationSpec,
  project_fpa_view,
)


FPA_GALLERY_MANIFEST_SCHEMA = 'plume.visualization.fpa-gallery@2'


@dataclass(frozen=True, slots=True)
class FpaVisualizationGalleryManifest:
  """Source-bound manifest for a downstream FPA evaluation gallery."""

  schema: str
  product: str
  view_spec: FpaVisualizationSpec
  view_specs: tuple[FpaVisualizationSpec, ...]
  source: Mapping[str, Any]
  fpa_metadata: Mapping[str, Any]
  artifacts: tuple[GalleryArtifact, ...]
  artifact_sha256: Mapping[str, str]
  guardrails: tuple[str, ...]
  manifest_path: Path

  def model_dump(self) -> dict[str, Any]:
    return {
      'schema': self.schema,
      'product': self.product,
      'view_spec': self.view_spec.model_dump(mode='json'),
      'view_spec_digest_sha256': self.view_spec.digest_sha256(),
      'view_specs': [
        {
          'view_kind': spec.view_kind,
          'display_layer': spec.display_layer.value,
          'digest_sha256': spec.digest_sha256(),
        }
        for spec in self.view_specs
      ],
      'source': dict(self.source),
      'fpa_metadata': dict(self.fpa_metadata),
      'artifacts': [artifact.model_dump() for artifact in self.artifacts],
      'artifact_sha256': dict(self.artifact_sha256),
      'guardrails': list(self.guardrails),
    }
  ####

  def canonical_json(self) -> str:
    return json.dumps(
      self.model_dump(),
      allow_nan=False,
      ensure_ascii=True,
      indent=2,
      sort_keys=True,
    ) + '\n'
  ####
####


def _matplotlib() -> tuple[Any, Any]:
  try:
    from matplotlib import pyplot as plt
    import numpy as np
  except ImportError as error:
    raise RuntimeError('FPA galleries require the optional plot dependency: pip install .[plot]') from error
  ####
  return plt, np
####


def _write_json(path: Path, payload: Mapping[str, Any]) -> Path:
  path.parent.mkdir(parents=True, exist_ok=True)
  path.write_text(
    json.dumps(payload, allow_nan=False, ensure_ascii=True, indent=2, sort_keys=True) + '\n',
    encoding='utf-8',
  )
  return path
####


def _source_metadata(inputs: FpaVisualizationInput) -> dict[str, Any]:
  noise = inputs.noise_realization
  sampled_digitized = inputs.sampled_digitized
  camera_optics = inputs.camera_optics
  camera_fov = (
    None
    if camera_optics is None
    else camera_optics.field_of_view_rad(
      width_px=inputs.image.width_px,
      height_px=inputs.image.height_px,
    )
  )
  return {
    'source': inputs.source.model_dump(mode='json'),
    'operator_ids': list(inputs.operator_ids),
    'image': {
      'width_px': inputs.image.width_px,
      'height_px': inputs.image.height_px,
      'wavelengths_m': list(inputs.image.wavelengths_m),
      'exposure_s': inputs.image.exposure_s,
      'source_semantics': inputs.image.source_semantics,
      'detector_response_id': inputs.image.detector_response_id,
      'full_well_capacity_e': inputs.image.full_well_capacity_e,
      'camera_optics_id': inputs.image.camera_optics_id,
      'camera_mapping_model_id': inputs.image.camera_mapping_model_id,
      'operator_id': inputs.image.operator_id,
      'content_sha256': inputs.image.content_sha256,
      'point_spread_operator_id': inputs.image.point_spread_operator_id,
      'point_spread_function_id': inputs.image.point_spread_function_id,
      'point_spread_function_sha256': inputs.image.point_spread_function_sha256,
      'atmospheric_path_operator_id': inputs.image.atmospheric_path_operator_id,
      'atmospheric_path_layer_digest': inputs.image.atmospheric_path_layer_digest,
      'atmospheric_path_layer_ids': list(inputs.image.atmospheric_path_layer_ids),
      'valid_pixel_count': sum(
        1 for row in inputs.image.validity_mask for valid in row if valid
      ),
      'invalid_pixel_count': sum(
        1 for row in inputs.image.validity_mask for valid in row if not valid
      ),
    },
    'detector_response': None if inputs.detector_response is None else {
      'response_id': inputs.detector_response.response_id,
      'wavelengths_m': list(inputs.detector_response.wavelengths_m),
      'dark_current_e_per_s': inputs.detector_response.dark_current_e_per_s,
      'read_noise_std_e': inputs.detector_response.read_noise_std_e,
      'full_well_capacity_e': inputs.detector_response.full_well_capacity_e,
    },
    'camera_optics': None if camera_optics is None else {
      'camera_id': camera_optics.camera_id,
      'focal_length_m': camera_optics.focal_length_m,
      'pixel_pitch_m': list(camera_optics.pixel_pitch_m),
      'principal_point_px': list(camera_optics.principal_point_px),
      'aperture_area_m2': camera_optics.aperture_area_m2,
      'mapping_model_id': camera_optics.mapping_model_id,
      'angular_projection_model_id': (
        camera_optics.angular_projection_model_id
      ),
      'on_axis_pixel_ifov_rad': (
        None
        if camera_optics.on_axis_pixel_ifov_rad is None
        else list(camera_optics.on_axis_pixel_ifov_rad)
      ),
      'field_of_view_rad': (
        None if camera_fov is None else list(camera_fov)
      ),
      'point_spread_function': (
        None
        if camera_optics.point_spread_function is None
        else {
          'operator_id': inputs.image.point_spread_operator_id,
          'model_id': camera_optics.point_spread_function.model_id,
          'digest_sha256': camera_optics.point_spread_function.digest_sha256,
          'kernel_weights': [
            list(row) for row in camera_optics.point_spread_function.kernel_weights
          ],
          'spectral_scope': camera_optics.point_spread_function.spectral_scope,
          'edge_policy': camera_optics.point_spread_function.edge_policy,
        }
      ),
    },
    'digitization': None if inputs.digitization_policy is None else {
      'policy_id': inputs.digitization_policy.policy_id,
      'policy_sha256': canonical_digest(inputs.digitization_policy),
      'electrons_per_count': inputs.digitization_policy.electrons_per_count,
      'offset_counts': inputs.digitization_policy.offset_counts,
      'bit_depth': inputs.digitization_policy.bit_depth,
      'rounding_mode': inputs.digitization_policy.rounding_mode,
      'saturation_mode': inputs.digitization_policy.saturation_mode,
      'invalid_count': inputs.digitization_policy.invalid_count,
    },
    'noise_realization': None if noise is None else {
      'operator_id': noise.operator_id,
      'content_sha256': noise.content_sha256,
      'source_image_sha256': noise.source_image_sha256,
      'detector_response_id': noise.detector_response_id,
      'seed': noise.seed,
      'rng_id': noise.rng_id,
      'numpy_version': noise.numpy_version,
      'full_well_capacity_e': noise.full_well_capacity_e,
      'detector_saturated_pixel_count': sum(
        1 for row in (noise.saturated_mask or ()) for saturated in row if saturated
      ),
    },
    'sampled_digitization': None if sampled_digitized is None else {
      'operator_id': sampled_digitized.operator_id,
      'content_sha256': sampled_digitized.content_sha256,
      'source_realization_sha256': sampled_digitized.source_realization_sha256,
      'digitization_policy_id': sampled_digitized.digitization_policy_id,
      'digitization_policy_sha256': sampled_digitized.digitization_policy_sha256,
      'bit_depth': sampled_digitized.bit_depth,
      'adc_saturated_pixel_count': sum(
        1 for row in sampled_digitized.saturated_mask for saturated in row if saturated
      ),
      'detector_saturated_pixel_count': sum(
        1 for row in (sampled_digitized.detector_saturated_mask or ())
        for saturated in row if saturated
      ),
    },
    'claim_ceiling': inputs.claim_ceiling,
    'validation_status': inputs.validation_status,
  }
####


def _masked_array(values: Any, mask: Any, np: Any) -> Any:
  return np.ma.masked_where(np.logical_not(np.asarray(mask, dtype=bool)), np.asarray(values, dtype=float))
####


def _bind_spec_to_input(
  inputs: FpaVisualizationInput,
  spec: FpaVisualizationSpec,
) -> FpaVisualizationSpec:
  if spec.input_content_sha256 is None:
    spec = spec.model_copy(update={'input_content_sha256': canonical_digest(inputs)})
  ####
  spec.validate_for_input(inputs)
  return spec.model_copy(update={
    'image_content_sha256': inputs.image.content_sha256,
    'noise_realization_sha256': (
      None if inputs.noise_realization is None
      else inputs.noise_realization.content_sha256
    ),
    'sampled_digitized_sha256': (
      None if inputs.sampled_digitized is None
      else inputs.sampled_digitized.content_sha256
    ),
  })
####


def _save_figure(
  figure: Any,
  path: Path,
  *,
  source_content_sha256: str,
  spec: FpaVisualizationSpec,
) -> None:
  figure.tight_layout()
  figure.savefig(path, dpi=140, metadata={
    'SourceContentSHA256': source_content_sha256,
    'VisualizationSpecSHA256': spec.digest_sha256(),
    'ClaimCeiling': FPA_CLAIM_CEILING,
  })
  from matplotlib import pyplot as plt
  plt.close(figure)
####


def _render_pixel_grid(
  inputs: FpaVisualizationInput,
  spec: FpaVisualizationSpec,
  output: Path,
  *,
  title: str,
  file_name: str,
) -> Path:
  plt, np = _matplotlib()
  projection = project_fpa_view(inputs, spec)
  values = _masked_array(projection.layer_values, projection.validity_mask, np)
  figure, axis = plt.subplots(figsize=(7.4, 5.8))
  image = axis.imshow(values, origin='upper', cmap=spec.color_map, interpolation='nearest')
  if projection.angular_projection_model_id is None:
    angular_summary = 'IFOV/FOV not declared; supplied ray mapping retained'
  else:
    assert projection.on_axis_pixel_ifov_rad is not None
    assert projection.field_of_view_rad is not None
    ifov_urad = tuple(value * 1.0e6 for value in projection.on_axis_pixel_ifov_rad)
    fov_urad = tuple(value * 1.0e6 for value in projection.field_of_view_rad)
    angular_summary = (
      f'pinhole IFOV H/V={ifov_urad[0]:.3g}/{ifov_urad[1]:.3g} μrad | '
      f'FOV H/V={fov_urad[0]:.3g}/{fov_urad[1]:.3g} μrad'
    )
  ####
  psf_summary = (
    'PSF: none'
    if projection.point_spread_function_id is None
    else (
      f'PSF {projection.point_spread_function_id} '
      f'({projection.point_spread_spectral_scope}; '
      f'{projection.point_spread_edge_policy})'
    )
  )
  axis.set_title(
    f'{title}\n{projection.width_px}×{projection.height_px} px | '
    f'exposure={projection.exposure_s:g} s | {projection.validation_status}\n'
    f'{angular_summary}\n{psf_summary}',
    fontsize=10,
  )
  axis.set_xlabel('pixel column [index]')
  axis.set_ylabel('pixel row [index]')
  figure.colorbar(
    image,
    ax=axis,
    label=f'{projection.layer_quantity} [{projection.layer_unit}]',
  )
  selected = projection.selected_pixel
  axis.scatter([selected.column_index], [selected.row_index], marker='+', color='cyan', s=100, linewidths=1.5)
  _save_figure(
    figure,
    output / file_name,
    source_content_sha256=projection.source.content_sha256,
    spec=spec,
  )
  return output / file_name
####


def _render_validity(
  inputs: FpaVisualizationInput,
  spec: FpaVisualizationSpec,
  output: Path,
) -> Path:
  plt, np = _matplotlib()
  projection = project_fpa_view(
    inputs,
    spec.model_copy(update={
      'view_kind': 'fpa.validity',
      'display_layer': FpaDisplayLayer.VALIDITY_MASK,
    }),
  )
  panels: list[tuple[str, Any, str]] = [
    ('valid pixel mask', projection.validity_mask, 'Greens'),
  ]
  if projection.saturated_mask is not None:
    panels.append((
      'deterministic expected ADC rail clipping',
      projection.saturated_mask,
      'Oranges',
    ))
  ####
  if projection.detector_saturated_mask is not None:
    panels.append((
      'seeded sample full-well detector saturation',
      projection.detector_saturated_mask,
      'Reds',
    ))
  ####
  if projection.sampled_adc_saturated_mask is not None:
    panels.append((
      'seeded sample ADC rail clipping',
      projection.sampled_adc_saturated_mask,
      'Purples',
    ))
  ####
  column_count = 1 if len(panels) == 1 else 2
  row_count = (len(panels) + column_count - 1) // column_count
  figure, axes = plt.subplots(
    row_count,
    column_count,
    figsize=(11.2, 4.8 * row_count),
    squeeze=False,
  )
  flat_axes = tuple(axes.flat)
  for axis, (title, mask, color_map) in zip(flat_axes, panels, strict=False):
    image = axis.imshow(
      np.asarray(mask, dtype=int),
      origin='upper',
      cmap=color_map,
      vmin=0,
      vmax=1,
    )
    axis.set_title(title)
    axis.set_xlabel('pixel column [index]')
    axis.set_ylabel('pixel row [index]')
    figure.colorbar(image, ax=axis, ticks=[0, 1], label='active')
  ####
  for axis in flat_axes[len(panels):]:
    axis.set_visible(False)
  ####
  _save_figure(
    figure,
    output / 'fpa_validity_and_saturation.png',
    source_content_sha256=projection.source.content_sha256,
    spec=spec,
  )
  return output / 'fpa_validity_and_saturation.png'
####


def _render_detector_response(
  inputs: FpaVisualizationInput,
  spec: FpaVisualizationSpec,
  output: Path,
) -> Path | None:
  if inputs.detector_response is None:
    return None
  ####
  plt, _ = _matplotlib()
  projection = project_fpa_view(
    inputs,
    spec.model_copy(update={
      'view_kind': 'fpa.detector-response',
      'display_layer': FpaDisplayLayer.DETECTOR_RESPONSE,
    }),
  )
  wavelengths_um = tuple(value * 1.0e6 for value in projection.detector_wavelengths_m or ())
  figure, axes = plt.subplots(3, 1, figsize=(8.0, 8.0), sharex=True)
  axes[0].plot(wavelengths_um, projection.quantum_efficiency, marker='o', label='quantum efficiency')
  axes[0].set_ylabel('QE [1]')
  axes[0].legend(loc='best')
  axes[1].plot(wavelengths_um, projection.optical_throughput, marker='o', color='tab:orange', label='optical throughput')
  axes[1].set_ylabel('throughput [1]')
  axes[1].legend(loc='best')
  axes[2].plot(wavelengths_um, projection.electron_response_per_joule, marker='o', color='tab:green', label='electrons / joule')
  axes[2].set_ylabel('e⁻ / J')
  axes[2].set_xlabel('wavelength [μm]')
  axes[2].legend(loc='best')
  figure.suptitle(
    f'declared detector response: {projection.detector_response_id}\n'
    'response metadata only; no calibrated measured-image claim'
  )
  _save_figure(
    figure,
    output / 'fpa_detector_response.png',
    source_content_sha256=projection.source.content_sha256,
    spec=spec,
  )
  return output / 'fpa_detector_response.png'
####


def _write_pixel_table(inputs: FpaVisualizationInput, output: Path) -> Path:
  path = output / 'fpa_pixel_values.csv'
  with path.open('w', newline='', encoding='utf-8') as stream:
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow((
      'row_index',
      'column_index',
      'valid',
      'expected_electrons',
      'dark_electrons',
      'noise_variance_e2',
      'sampled_photo_dark_charge_e',
      'stored_electrons',
      'sampled_measured_electrons',
      'detector_saturated',
      'digitized_count',
      'saturated',
      'sampled_digitized_count',
      'sampled_adc_saturated',
      'image_plane_x_m',
      'image_plane_y_m',
    ))
    for row in range(inputs.image.height_px):
      for column in range(inputs.image.width_px):
        plane = None
        if inputs.camera_optics is not None:
          plane = (
            (column - inputs.camera_optics.principal_point_px[0]) * inputs.camera_optics.pixel_pitch_m[0],
            (row - inputs.camera_optics.principal_point_px[1]) * inputs.camera_optics.pixel_pitch_m[1],
          )
        ####
        digitized = None if inputs.digitized is None else inputs.digitized.counts[row][column]
        saturated = None if inputs.digitized is None else inputs.digitized.saturated_mask[row][column]
        noise = inputs.noise_realization
        sampled_digitized = inputs.sampled_digitized
        stored_electrons = None
        measured_electrons = None
        detector_saturated = None
        if noise is not None:
          stored_matrix = noise.stored_electrons
          detector_saturation = noise.saturated_mask
          if stored_matrix is None or detector_saturation is None:
            raise ValueError('noise realization lacks full-well output arrays')
          ####
          stored_electrons = stored_matrix[row][column]
          measured_electrons = noise.measured_electrons[row][column]
          detector_saturated = detector_saturation[row][column]
        ####
        writer.writerow((
          row,
          column,
          inputs.image.validity_mask[row][column],
          inputs.image.expected_electrons[row][column],
          inputs.image.dark_electrons[row][column],
          inputs.image.noise_variance_e2[row][column],
          None if noise is None else noise.photo_and_dark_electrons[row][column],
          stored_electrons,
          measured_electrons,
          detector_saturated,
          digitized,
          saturated,
          None if sampled_digitized is None else sampled_digitized.counts[row][column],
          None if sampled_digitized is None else sampled_digitized.saturated_mask[row][column],
          None if plane is None else plane[0],
          None if plane is None else plane[1],
        ))
      ####
    ####
  ####
  return path
####


def write_fpa_gallery_manifest(
  manifest: FpaVisualizationGalleryManifest,
  path: str | Path | None = None,
) -> Path:
  """Write a deterministic downstream FPA gallery manifest."""

  target = Path(path) if path is not None else manifest.manifest_path
  target.parent.mkdir(parents=True, exist_ok=True)
  target.write_text(manifest.canonical_json(), encoding='utf-8')
  return target
####


def verify_fpa_gallery_artifacts(manifest: FpaVisualizationGalleryManifest) -> tuple[str, ...]:
  """Check the gallery inventory and file digests without asserting model validity."""
  root = manifest.manifest_path.parent.resolve()
  errors: list[str] = []
  paths = [artifact.path for artifact in manifest.artifacts]
  views = [artifact.view_id for artifact in manifest.artifacts]
  if (not paths or len(paths) != len(set(paths)) or len(views) != len(set(views))
      or set(paths) != set(manifest.artifact_sha256)):
    errors.append('artifact inventory does not match digest inventory')
  ####
  for name in paths:
    relative = Path(name)
    if (not name or relative == Path('.') or relative.is_absolute()
        or '..' in relative.parts or relative.as_posix() != name):
      errors.append(f'unsafe artifact path: {name}')
      continue
    ####
    try:
      path = (root / relative).resolve()
      if not path.is_relative_to(root) or not path.is_file():
        errors.append(f'unreadable or unsafe artifact: {name}')
        continue
      ####
      digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except (OSError, RuntimeError, ValueError):
      errors.append(f'unreadable or unsafe artifact: {name}')
      continue
    ####
    if digest != manifest.artifact_sha256.get(name):
      errors.append(f'artifact digest mismatch: {name}')
    ####
  ####
  return tuple(errors)
####


def verify_fpa_gallery_source(
  manifest: FpaVisualizationGalleryManifest, inputs: FpaVisualizationInput,
) -> tuple[str, ...]:
  """Check recorded gallery lineage against the supplied downstream input."""
  try:
    manifest.view_spec.validate_for_input(inputs)
    for spec in manifest.view_specs:
      spec.validate_for_input(inputs)
    ####
  except ValueError as error:
    return (str(error),)
  ####
  if (manifest.view_spec.image_content_sha256 != inputs.image.content_sha256
      or manifest.source != _source_metadata(inputs)
      or manifest.fpa_metadata != {
        'claim_ceiling': inputs.claim_ceiling,
        'validation_status': inputs.validation_status,
        'source_semantics': inputs.image.source_semantics,
        'operator_ids': list(inputs.operator_ids),
      }):
    return ('FPA gallery source metadata or image identity mismatch',)
  ####
  return ()
####


def load_fpa_gallery_manifest(path: str | Path) -> FpaVisualizationGalleryManifest:
  """Load a saved FPA manifest and validate its recorded view identities."""
  location = Path(path)
  payload = json.loads(location.read_text(encoding='utf-8'))
  if not isinstance(payload, dict) or payload.get('schema') != FPA_GALLERY_MANIFEST_SCHEMA:
    raise ValueError('unsupported FPA gallery manifest schema')
  ####
  base = FpaVisualizationSpec.model_validate_json(json.dumps(payload.get('view_spec')))
  if payload.get('view_spec_digest_sha256') != base.digest_sha256():
    raise ValueError('FPA gallery base view digest mismatch')
  ####
  views = payload.get('view_specs')
  artifacts = payload.get('artifacts')
  digests = payload.get('artifact_sha256')
  guards = payload.get('guardrails')
  if (not isinstance(views, list) or not views or not isinstance(artifacts, list) or not artifacts
      or not isinstance(digests, dict) or not isinstance(guards, list)
      or not all(isinstance(item, str) for item in guards)
      or not isinstance(payload.get('source'), dict)
      or not isinstance(payload.get('fpa_metadata'), dict)
      or payload.get('product') != 'focal-plane-array-downstream'):
    raise ValueError('invalid FPA gallery manifest fields')
  ####
  def text(record: Any, key: str) -> str:
    value = record.get(key) if isinstance(record, dict) else None
    if not isinstance(value, str) or not value.strip():
      raise ValueError(f'FPA gallery requires nonempty {key}')
    ####
    return value
  ####
  def digest(value: Any) -> str:
    if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
      raise ValueError('FPA gallery requires SHA-256 digests')
    ####
    return value
  ####
  specs = []
  for view in views:
    spec = FpaVisualizationSpec.model_validate_json(json.dumps({
      **base.model_dump(mode='json'), 'view_kind': text(view, 'view_kind'),
      'display_layer': text(view, 'display_layer'),
    }))
    if spec.digest_sha256() != digest(view.get('digest_sha256')):
      raise ValueError('FPA gallery view digest mismatch')
    ####
    specs.append(spec)
  ####
  return FpaVisualizationGalleryManifest(
    schema=FPA_GALLERY_MANIFEST_SCHEMA, product=payload['product'],
    view_spec=base, view_specs=tuple(specs), source=payload['source'],
    fpa_metadata=payload['fpa_metadata'],
    artifacts=tuple(GalleryArtifact(text(item, 'view_id'), text(item, 'path'),
                                    text(item, 'mime_type')) for item in artifacts),
    artifact_sha256={name: digest(value) for name, value in digests.items()},
    guardrails=tuple(guards), manifest_path=location,
  )
####


def render_fpa_gallery(
  inputs: FpaVisualizationInput,
  output_dir: str | Path,
  *,
  spec: FpaVisualizationSpec | None = None,
) -> FpaVisualizationGalleryManifest:
  """Render deterministic detector views and write their source manifest."""

  if not isinstance(inputs, FpaVisualizationInput):
    raise TypeError('inputs must be FpaVisualizationInput')
  ####
  output = Path(output_dir)
  output.mkdir(parents=True, exist_ok=True)
  base_spec = _bind_spec_to_input(
    inputs,
    spec or FpaVisualizationSpec.for_input(inputs, view_kind='fpa.overview'),
  )
  view_specs: list[FpaVisualizationSpec] = []
  artifacts: list[GalleryArtifact] = []
  expected_spec = base_spec.model_copy(update={
    'view_kind': 'fpa.expected-electrons',
    'display_layer': FpaDisplayLayer.EXPECTED_ELECTRONS,
  })
  _render_pixel_grid(
    inputs,
    expected_spec,
    output,
    title='expected detector electrons (deterministic, not measured)',
    file_name='fpa_expected_electrons.png',
  )
  view_specs.append(expected_spec)
  artifacts.append(GalleryArtifact('fpa.expected-electrons', 'fpa_expected_electrons.png', 'image/png'))
  dark_spec = base_spec.model_copy(update={
    'view_kind': 'fpa.dark-electrons',
    'display_layer': FpaDisplayLayer.DARK_ELECTRONS,
  })
  _render_pixel_grid(
    inputs,
    dark_spec,
    output,
    title='expected dark electrons (deterministic detector model)',
    file_name='fpa_dark_electrons.png',
  )
  view_specs.append(dark_spec)
  artifacts.append(GalleryArtifact('fpa.dark-electrons', 'fpa_dark_electrons.png', 'image/png'))
  noise_spec = base_spec.model_copy(update={
    'view_kind': 'fpa.noise-variance',
    'display_layer': FpaDisplayLayer.NOISE_VARIANCE,
  })
  _render_pixel_grid(
    inputs,
    noise_spec,
    output,
      title='expected detector noise variance (separate from any seeded sample)',
    file_name='fpa_noise_variance.png',
  )
  view_specs.append(noise_spec)
  artifacts.append(GalleryArtifact('fpa.noise-variance', 'fpa_noise_variance.png', 'image/png'))
  if inputs.digitized is not None:
    counts_spec = base_spec.model_copy(update={
      'view_kind': 'fpa.digitized-counts',
      'display_layer': FpaDisplayLayer.DIGITIZED_COUNTS,
    })
    _render_pixel_grid(
      inputs,
      counts_spec,
      output,
      title='expected ADC counts (deterministic policy, not measured)',
      file_name='fpa_digitized_counts.png',
    )
    view_specs.append(counts_spec)
    artifacts.append(GalleryArtifact('fpa.digitized-counts', 'fpa_digitized_counts.png', 'image/png'))
  ####
  sampled_layers = (
    (
      FpaDisplayLayer.SAMPLED_PHOTO_DARK_CHARGE,
      'fpa.sampled-photo-dark-charge',
      'seeded sampled photo-plus-dark charge before full-well clipping',
      'fpa_sampled_photo_dark_charge.png',
    ),
    (
      FpaDisplayLayer.STORED_ELECTRONS,
      'fpa.stored-electrons',
      'seeded stored electrons after full-well clipping',
      'fpa_stored_electrons.png',
    ),
    (
      FpaDisplayLayer.SAMPLED_MEASURED_ELECTRONS,
      'fpa.sampled-measured-electrons',
      'seeded synthetic measured-electron sample',
      'fpa_sampled_measured_electrons.png',
    ),
    (
      FpaDisplayLayer.DETECTOR_SATURATED_MASK,
      'fpa.detector-saturated-mask',
      'seeded full-well detector saturation mask',
      'fpa_detector_saturated_mask.png',
    ),
  )
  if inputs.noise_realization is not None:
    for layer, view_kind, title, file_name in sampled_layers:
      layer_spec = base_spec.model_copy(update={
        'view_kind': view_kind,
        'display_layer': layer,
      })
      _render_pixel_grid(
        inputs,
        layer_spec,
        output,
        title=title,
        file_name=file_name,
      )
      view_specs.append(layer_spec)
      artifacts.append(GalleryArtifact(view_kind, file_name, 'image/png'))
    ####
  ####
  sampled_adc_layers = (
    (
      FpaDisplayLayer.SAMPLED_DIGITIZED_COUNTS,
      'fpa.sampled-digitized-counts',
      'seeded synthetic sampled ADC counts',
      'fpa_sampled_digitized_counts.png',
    ),
    (
      FpaDisplayLayer.SAMPLED_ADC_SATURATED_MASK,
      'fpa.sampled-adc-saturated-mask',
      'seeded sample ADC rail clipping mask',
      'fpa_sampled_adc_saturated_mask.png',
    ),
  )
  if inputs.sampled_digitized is not None:
    for layer, view_kind, title, file_name in sampled_adc_layers:
      layer_spec = base_spec.model_copy(update={
        'view_kind': view_kind,
        'display_layer': layer,
      })
      _render_pixel_grid(
        inputs,
        layer_spec,
        output,
        title=title,
        file_name=file_name,
      )
      view_specs.append(layer_spec)
      artifacts.append(GalleryArtifact(view_kind, file_name, 'image/png'))
    ####
  ####
  _render_validity(inputs, base_spec, output)
  validity_spec = base_spec.model_copy(update={
    'view_kind': 'fpa.validity',
    'display_layer': FpaDisplayLayer.VALIDITY_MASK,
  })
  view_specs.append(validity_spec)
  artifacts.append(GalleryArtifact('fpa.validity-and-saturation', 'fpa_validity_and_saturation.png', 'image/png'))
  response_path = _render_detector_response(inputs, base_spec, output)
  if response_path is not None:
    response_spec = base_spec.model_copy(update={
      'view_kind': 'fpa.detector-response',
      'display_layer': FpaDisplayLayer.DETECTOR_RESPONSE,
    })
    view_specs.append(response_spec)
    artifacts.append(GalleryArtifact('fpa.detector-response', response_path.name, 'image/png'))
  ####
  pixel_table = _write_pixel_table(inputs, output)
  artifacts.append(GalleryArtifact('fpa.pixel-values', pixel_table.name, 'text/csv'))
  spec_path = _write_json(output / 'visualization_spec.json', {
    'schema': FPA_GALLERY_MANIFEST_SCHEMA,
    'view_spec': base_spec.model_dump(mode='json'),
    'view_spec_digest_sha256': base_spec.digest_sha256(),
    'view_specs': [
      {
        'view_kind': view.view_kind,
        'display_layer': view.display_layer.value,
        'digest_sha256': view.digest_sha256(),
      }
      for view in view_specs
    ],
  })
  artifacts.append(GalleryArtifact('fpa.visualization-spec', spec_path.name, 'application/json'))
  guards = (
    'fpa_is_a_downstream_adapter_not_a_public_provider',
    'expected_electrons_are_not_measured_detector_counts',
    'digitized_counts_are_deterministic_expectations_under_the_declared_adc_policy',
    'expected_noise_variance_is_distinct_from_any_seeded_sample',
    'seeded_detector_samples_are_synthetic_and_not_calibrated_measurements',
    'full_well_detector_saturation_is_distinct_from_adc_rail_clipping',
    'camera_coordinates_are_declared_image_plane_metadata_only_no_ray_inference',
    'source_and_operator_lineage_are_preserved_in_the_manifest',
    'diagnostic_visualization_is_not_external_validation_evidence',
  )
  artifact_sha256 = {
    artifact.path: hashlib.sha256((output / artifact.path).read_bytes()).hexdigest()
    for artifact in artifacts
  }
  manifest = FpaVisualizationGalleryManifest(
    schema=FPA_GALLERY_MANIFEST_SCHEMA,
    product='focal-plane-array-downstream',
    view_spec=base_spec,
    view_specs=tuple(view_specs),
    source=_source_metadata(inputs),
    fpa_metadata={
      'claim_ceiling': inputs.claim_ceiling,
      'validation_status': inputs.validation_status,
      'source_semantics': inputs.image.source_semantics,
      'operator_ids': list(inputs.operator_ids),
    },
    artifacts=tuple(artifacts),
    artifact_sha256=artifact_sha256,
    guardrails=guards,
    manifest_path=output / 'gallery_manifest.json',
  )
  write_fpa_gallery_manifest(manifest)
  return manifest
####


__all__ = (
  'FPA_GALLERY_MANIFEST_SCHEMA',
  'FpaVisualizationGalleryManifest',
  'load_fpa_gallery_manifest',
  'render_fpa_gallery',
  'verify_fpa_gallery_artifacts',
  'verify_fpa_gallery_source',
  'write_fpa_gallery_manifest',
)
