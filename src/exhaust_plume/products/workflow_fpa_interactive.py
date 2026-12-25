"""Standalone no-network interactive view for deterministic and seeded FPA outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from exhaust_plume.validation.fpa_visualization import (
  FpaDisplayLayer,
  FpaVisualizationInput,
  FpaVisualizationSpec,
  project_fpa_view,
)


FPA_INTERACTIVE_GALLERY_SCHEMA = 'plume.visualization.fpa-interactive@2'


def _json_script(payload: Any) -> str:
  return json.dumps(payload, allow_nan=False, ensure_ascii=True, separators=(',', ':')).replace('</', '<\\/')
####


def _layer_payload(
  inputs: FpaVisualizationInput,
  base_spec: FpaVisualizationSpec,
  layer: FpaDisplayLayer,
) -> dict[str, Any]:
  projection = project_fpa_view(
    inputs,
    base_spec.model_copy(update={
      'view_kind': f'fpa.interactive.{layer.value.replace("_", "-")}',
      'display_layer': layer,
    }),
  )
  return {
    'quantity': projection.layer_quantity,
    'unit': projection.layer_unit,
    'axes': list(projection.layer_axes),
    'values': [list(row) for row in projection.layer_values],
    'validity_mask': [list(row) for row in projection.validity_mask],
  }
####


def write_interactive_fpa_gallery(
  inputs: FpaVisualizationInput,
  path: str | Path,
  *,
  spec: FpaVisualizationSpec | None = None,
) -> Path:
  """Write a self-contained FPA explorer with layer and pixel controls."""

  if not isinstance(inputs, FpaVisualizationInput):
    raise TypeError('inputs must be FpaVisualizationInput')
  ####
  output = Path(path)
  output.parent.mkdir(parents=True, exist_ok=True)
  base_spec = spec or FpaVisualizationSpec.for_input(inputs, view_kind='fpa.interactive')
  base_spec.validate_for_input(inputs)
  base_spec = base_spec.model_copy(update={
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
  layers = [
    FpaDisplayLayer.EXPECTED_ELECTRONS,
    FpaDisplayLayer.DARK_ELECTRONS,
    FpaDisplayLayer.NOISE_VARIANCE,
    FpaDisplayLayer.VALIDITY_MASK,
  ]
  if inputs.digitized is not None:
    layers.extend((FpaDisplayLayer.DIGITIZED_COUNTS, FpaDisplayLayer.SATURATED_MASK))
  ####
  if inputs.noise_realization is not None:
    layers.extend((
      FpaDisplayLayer.SAMPLED_PHOTO_DARK_CHARGE,
      FpaDisplayLayer.STORED_ELECTRONS,
      FpaDisplayLayer.SAMPLED_MEASURED_ELECTRONS,
      FpaDisplayLayer.DETECTOR_SATURATED_MASK,
    ))
  ####
  if inputs.sampled_digitized is not None:
    layers.extend((
      FpaDisplayLayer.SAMPLED_DIGITIZED_COUNTS,
      FpaDisplayLayer.SAMPLED_ADC_SATURATED_MASK,
    ))
  ####
  noise = inputs.noise_realization
  sampled_digitized = inputs.sampled_digitized
  payload: dict[str, Any] = {
    'schema': FPA_INTERACTIVE_GALLERY_SCHEMA,
    'product': 'focal-plane-array-downstream',
    'view_spec': base_spec.model_dump(mode='json'),
    'view_spec_digest_sha256': base_spec.digest_sha256(),
    'source': inputs.source.model_dump(mode='json'),
    'image_content_sha256': inputs.image.content_sha256,
    'claim_ceiling': inputs.claim_ceiling,
    'validation_status': inputs.validation_status,
    'operator_ids': list(inputs.operator_ids),
    'width_px': inputs.image.width_px,
    'height_px': inputs.image.height_px,
    'wavelengths_m': list(inputs.image.wavelengths_m),
    'exposure_s': inputs.image.exposure_s,
    'source_semantics': inputs.image.source_semantics,
    'detector_response_id': inputs.image.detector_response_id,
    'full_well_capacity_e': inputs.image.full_well_capacity_e,
    'point_spread_operator_id': inputs.image.point_spread_operator_id,
    'camera_optics': None if inputs.camera_optics is None else {
      'camera_id': inputs.camera_optics.camera_id,
      'focal_length_m': inputs.camera_optics.focal_length_m,
      'pixel_pitch_m': list(inputs.camera_optics.pixel_pitch_m),
      'principal_point_px': list(inputs.camera_optics.principal_point_px),
      'aperture_area_m2': inputs.camera_optics.aperture_area_m2,
      'mapping_model_id': inputs.camera_optics.mapping_model_id,
      'angular_projection_model_id': inputs.camera_optics.angular_projection_model_id,
      'on_axis_pixel_ifov_rad': (
        None
        if inputs.camera_optics.on_axis_pixel_ifov_rad is None
        else list(inputs.camera_optics.on_axis_pixel_ifov_rad)
      ),
      'field_of_view_rad': inputs.camera_optics.field_of_view_rad(
        width_px=inputs.image.width_px,
        height_px=inputs.image.height_px,
      ),
      'point_spread_function': (
        None
        if inputs.camera_optics.point_spread_function is None
        else {
          'operator_id': inputs.image.point_spread_operator_id,
          'model_id': inputs.camera_optics.point_spread_function.model_id,
          'digest_sha256': inputs.camera_optics.point_spread_function.digest_sha256,
          'kernel_weights': [
            list(row)
            for row in inputs.camera_optics.point_spread_function.kernel_weights
          ],
          'spectral_scope': inputs.camera_optics.point_spread_function.spectral_scope,
          'edge_policy': inputs.camera_optics.point_spread_function.edge_policy,
        }
      ),
    },
    'atmospheric_path_operator_id': inputs.image.atmospheric_path_operator_id,
    'atmospheric_path_layer_digest': inputs.image.atmospheric_path_layer_digest,
    'atmospheric_path_layer_ids': list(inputs.image.atmospheric_path_layer_ids),
    'layers': {layer.value: _layer_payload(inputs, base_spec, layer) for layer in layers},
    'noise_realization': None if noise is None else {
      'operator_id': noise.operator_id,
      'content_sha256': noise.content_sha256,
      'source_image_sha256': noise.source_image_sha256,
      'seed': noise.seed,
      'rng_id': noise.rng_id,
      'numpy_version': noise.numpy_version,
      'full_well_capacity_e': noise.full_well_capacity_e,
      'photo_and_dark_electrons': [list(row) for row in noise.photo_and_dark_electrons],
      'stored_electrons': [list(row) for row in (noise.stored_electrons or ())],
      'measured_electrons': [list(row) for row in noise.measured_electrons],
      'detector_saturated_mask': [list(row) for row in (noise.saturated_mask or ())],
    },
    'sampled_digitization': None if sampled_digitized is None else {
      'operator_id': sampled_digitized.operator_id,
      'content_sha256': sampled_digitized.content_sha256,
      'source_realization_sha256': sampled_digitized.source_realization_sha256,
      'digitization_policy_id': sampled_digitized.digitization_policy_id,
      'digitization_policy_sha256': sampled_digitized.digitization_policy_sha256,
      'counts': [list(row) for row in sampled_digitized.counts],
      'adc_saturated_mask': [list(row) for row in sampled_digitized.saturated_mask],
      'detector_saturated_mask': [
        list(row) for row in (sampled_digitized.detector_saturated_mask or ())
      ],
    },
    'digitized_counts': None if inputs.digitized is None else [list(row) for row in inputs.digitized.counts],
    'saturated_mask': None if inputs.digitized is None else [list(row) for row in inputs.digitized.saturated_mask],
    'detector_response': None if inputs.detector_response is None else {
      'wavelengths_m': list(inputs.detector_response.wavelengths_m),
      'quantum_efficiency': list(inputs.detector_response.quantum_efficiency),
      'optical_throughput': list(inputs.detector_response.optical_throughput),
      'electron_response_per_joule': list(inputs.detector_response.electron_response_per_joule),
    },
  }
  layer_options = ''.join(
    f'<option value="{layer.value}">{layer.value}</option>' for layer in layers
  )
  html = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>FPA downstream visualization</title>
<style>
:root {{ color-scheme: dark; --bg:#0e1116; --panel:#171c24; --text:#edf2f7; --muted:#aab7c4; --accent:#56c8ff; }}
body {{ margin:0; background:var(--bg); color:var(--text); font:14px system-ui,sans-serif; }}
main {{ max-width:1180px; margin:0 auto; padding:22px; }}
.banner {{ border:1px solid #5b4830; background:#201a11; padding:12px 15px; border-radius:8px; color:#ffdca3; }}
.controls {{ display:flex; flex-wrap:wrap; gap:10px; align-items:end; padding:14px 0; }}
label {{ display:flex; flex-direction:column; gap:4px; color:var(--muted); }}
input,select,button {{ background:var(--panel); color:var(--text); border:1px solid #354252; border-radius:5px; padding:7px; }}
button {{ cursor:pointer; }}
.grid {{ display:grid; grid-template-columns:minmax(0,1fr) 310px; gap:16px; }}
.panel {{ background:var(--panel); border-radius:8px; padding:12px; }}
svg {{ width:100%; height:auto; min-height:430px; background:#10151c; border-radius:5px; }}
pre {{ white-space:pre-wrap; color:var(--muted); line-height:1.4; }}
.small {{ color:var(--muted); font-size:12px; }}
</style></head><body><main>
<h1>Focal-plane-array downstream view</h1>
<div class="banner">{'Expected detector outputs plus an explicitly seeded synthetic sample; not a calibrated measured image or detection result.' if noise is not None else 'Deterministic expected detector output only; not a measured image, noise realization, detection result, or external validation claim.'}</div>
<p class="small">The source signal is integrated over the declared wavelength grid. Pixel layers show whole-band detector outputs; this input contains no wavelength-resolved pixel cube.</p>
<div class="controls">
<label>Layer<select id="layer">{layer_options}</select></label>
<label>Row<input id="row" type="number" min="0" max="{inputs.image.height_px - 1}" value="0"></label>
<label>Column<input id="column" type="number" min="0" max="{inputs.image.width_px - 1}" value="0"></label>
<button id="export">Export current view spec</button>
</div>
<div class="grid"><section class="panel"><svg id="plot" viewBox="0 0 760 560" role="img" aria-label="FPA pixel grid"></svg><div class="small" id="caption"></div></section>
<aside class="panel"><h2>Selected pixel</h2><pre id="pixel"></pre><h2>Source</h2><pre id="source"></pre></aside></div>
<script>
const DATA = {_json_script(payload)};
const state = {{layer:Object.keys(DATA.layers)[0],row:0,column:0}};
const svg = document.getElementById('plot');
const layerControl = document.getElementById('layer');
const rowControl = document.getElementById('row');
const columnControl = document.getElementById('column');
function esc(value) {{ return String(value).replace(/[&<>"']/g, char => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[char])); }}
function current() {{ return DATA.layers[state.layer]; }}
function color(value, min, max, valid) {{ if (!valid) return '#29313b'; const fraction = max===min ? 0.5 : (value-min)/(max-min); const hue = 215-215*Math.max(0,Math.min(1,fraction)); return 'hsl('+hue+' 85% 58%)'; }}
function draw() {{
  const layerData=current(), matrix=layerData.values, mask=layerData.validity_mask, rows=DATA.height_px, cols=DATA.width_px;
  const values=matrix.flat().filter((value,index)=>mask.flat()[index]).map(Number), min=Math.min(...values), max=Math.max(...values);
  const left=70, top=46, width=620, height=420, cellW=width/cols, cellH=height/rows, parts=[];
  parts.push('<text x="'+left+'" y="24" fill="#edf2f7" font-size="16">'+esc(layerData.quantity)+' ['+esc(layerData.unit)+'] | valid pixels masked</text>');
  for (let row=0; row<rows; row++) for (let column=0; column<cols; column++) {{
    const valid=Boolean(mask[row][column]), value=matrix[row][column];
    const selected=row===state.row && column===state.column;
    parts.push('<rect x="'+(left+column*cellW)+'" y="'+(top+row*cellH)+'" width="'+cellW+'" height="'+cellH+'" fill="'+color(value,min,max,valid)+'" stroke="'+(selected?'#56c8ff':'#0e1116')+'" stroke-width="'+(selected?'3':'1')+'"/>');
    parts.push('<text x="'+(left+column*cellW+cellW/2)+'" y="'+(top+row*cellH+cellH/2+4)+'" text-anchor="middle" fill="#fff" font-size="12">'+esc(valid?Number(value).toPrecision(5):'invalid')+'</text>');
  }}
  parts.push('<text x="'+(left+width/2)+'" y="'+(top+height+32)+'" text-anchor="middle" fill="#aab7c4">pixel column [index]</text>');
  parts.push('<text x="18" y="'+(top+height/2)+'" text-anchor="middle" transform="rotate(-90 18 '+(top+height/2)+')" fill="#aab7c4">pixel row [index]</text>');
  svg.innerHTML=parts.join('');
  const digitized=DATA.digitized_counts===null?null:DATA.digitized_counts[state.row][state.column];
  const saturated=DATA.saturated_mask===null?null:DATA.saturated_mask[state.row][state.column];
  const sample=DATA.noise_realization===null?null:DATA.noise_realization;
  const sampledAdc=DATA.sampled_digitization===null?null:DATA.sampled_digitization;
  document.getElementById('pixel').textContent=JSON.stringify({{row_index:state.row,column_index:state.column,valid:mask[state.row][state.column],value:matrix[state.row][state.column],expected_digitized_count:digitized,expected_adc_saturated:saturated,sampled_photo_dark_charge_e:sample===null?null:sample.photo_and_dark_electrons[state.row][state.column],stored_electrons:sample===null?null:sample.stored_electrons[state.row][state.column],sampled_measured_electrons:sample===null?null:sample.measured_electrons[state.row][state.column],detector_saturated:sample===null?null:sample.detector_saturated_mask[state.row][state.column],sampled_digitized_count:sampledAdc===null?null:sampledAdc.counts[state.row][state.column],sampled_adc_saturated:sampledAdc===null?null:sampledAdc.adc_saturated_mask[state.row][state.column]}},null,2);
  document.getElementById('source').textContent=JSON.stringify({{content_sha256:DATA.source.content_sha256,image_content_sha256:DATA.image_content_sha256,noise_realization:DATA.noise_realization===null?null:{{content_sha256:DATA.noise_realization.content_sha256,seed:DATA.noise_realization.seed,rng_id:DATA.noise_realization.rng_id,numpy_version:DATA.noise_realization.numpy_version}},sampled_digitization:DATA.sampled_digitization===null?null:{{content_sha256:DATA.sampled_digitization.content_sha256,source_realization_sha256:DATA.sampled_digitization.source_realization_sha256,digitization_policy_sha256:DATA.sampled_digitization.digitization_policy_sha256}},provider_id:DATA.source.provider_id,snapshot_id:DATA.source.snapshot_id,frame_id:DATA.source.frame_id,operator_ids:DATA.operator_ids,source_semantics:DATA.source_semantics,claim_ceiling:DATA.claim_ceiling}},null,2);
  const lowerUm=Number(DATA.wavelengths_m[0])*1e6, upperUm=Number(DATA.wavelengths_m[DATA.wavelengths_m.length-1])*1e6;
  document.getElementById('caption').textContent='Source integration band '+lowerUm.toPrecision(4)+'–'+upperUm.toPrecision(4)+' μm | pixel signal is spectrally integrated | exposure '+DATA.exposure_s+' s | detector '+DATA.detector_response_id+' | validation status '+DATA.validation_status;
}}
function update() {{ state.layer=layerControl.value; state.row=Math.max(0,Math.min(DATA.height_px-1,Number(rowControl.value)||0)); state.column=Math.max(0,Math.min(DATA.width_px-1,Number(columnControl.value)||0)); rowControl.value=state.row; columnControl.value=state.column; draw(); }}
[layerControl,rowControl,columnControl].forEach(control=>control.addEventListener('input',update));
document.getElementById('export').addEventListener('click',()=>{{ const exported={{...DATA.view_spec,selection:{{row_index:state.row,column_index:state.column}},display_layer:state.layer,view_kind:'fpa.interactive.export'}}; const blob=new Blob([JSON.stringify(exported,null,2)+'\\n'],{{type:'application/json'}}); const link=document.createElement('a'); link.href=URL.createObjectURL(blob); link.download='fpa-visualization-spec.json'; link.click(); URL.revokeObjectURL(link.href); }});
update();
</script></main></body></html>'''
  output.write_text(html, encoding='utf-8')
  return output
####


__all__ = (
  'FPA_INTERACTIVE_GALLERY_SCHEMA',
  'write_interactive_fpa_gallery',
)
