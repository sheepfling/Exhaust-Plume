"""Standalone linked galleries for strict standard product results.

This module writes a self-contained HTML evaluation page.  The page uses only
embedded contract data and inline SVG, so it can be opened from a file without
network access.  It is intentionally an evaluation utility: it does not
create a provider, infer missing geometry/ray paths, or manufacture an FPA.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any, Mapping

from exhaust_plume.api import (
  AxisScale,
  InvalidSamplePolicy,
  PlumeFluxSectionResult,
  ProductResult,
  SectionedTubeResult,
  SpectralRadiantIntensityResult,
  SpectralRayTransferResult,
  VisualizationSpec,
  ViewSelection,
  WavelengthDisplayUnit,
  project_plume_flux_view,
  project_sectioned_tube_view,
  project_spectral_radiant_intensity_view,
  project_spectral_ray_transfer_view,
)
from exhaust_plume.products.workflow_gallery import _source_metadata

__all__ = (
  'INTERACTIVE_GALLERY_SCHEMA',
  'INTERACTIVE_SPEC_EXPORT_SCHEMA',
  'resolve_interactive_spec_export',
  'write_interactive_product_gallery',
)

INTERACTIVE_GALLERY_SCHEMA = 'plume.visualization.interactive-gallery@1'
INTERACTIVE_SPEC_EXPORT_SCHEMA = 'plume.visualization.interactive-spec-export@1'


def _resolve_spec(
  result: ProductResult,
  spec: VisualizationSpec | None,
  *,
  default_view_kind: str,
  product_prefix: str,
) -> VisualizationSpec:
  resolved = spec or VisualizationSpec.for_result(result, view_kind=default_view_kind)
  resolved.validate_for_result(result)
  if (product_prefix not in {'signature', 'ray-transfer'}
      and (resolved.x_scale is not AxisScale.LINEAR or resolved.y_scale is not AxisScale.LINEAR)):
    raise ValueError('interactive log axes are supported only for spectral line views')
  ####
  if not resolved.view_kind.startswith(f'{product_prefix}.'):
    raise ValueError(
      f'view spec {resolved.view_kind!r} is not valid for the {product_prefix} product'
    )
  ####
  if resolved.wavelength_display_unit is None and product_prefix in {'signature', 'ray-transfer'}:
    resolved = resolved.model_copy(update={'wavelength_display_unit': WavelengthDisplayUnit.UM})
  ####
  return resolved
####


def _common_payload(result: ProductResult, spec: VisualizationSpec, product: str) -> dict[str, Any]:
  return {
    'schema': INTERACTIVE_GALLERY_SCHEMA,
    'product': product,
    'interactive_spec_export_schema': INTERACTIVE_SPEC_EXPORT_SCHEMA,
    'source': _source_metadata(result),
    'view_spec': spec.model_dump(mode='json'),
    'view_spec_digest_sha256': spec.digest_sha256(),
  }
####


def resolve_interactive_spec_export(
  payload: Mapping[str, Any],
  result: ProductResult,
) -> VisualizationSpec:
  """Restore an interactive selection onto its exact source-bound base spec."""

  if not isinstance(payload, Mapping):
    raise TypeError('interactive spec export must be a mapping')
  ####
  expected_keys = {
    'schema',
    'view_spec',
    'view_spec_digest_sha256',
    'current_selection',
    'source',
  }
  if set(payload) != expected_keys:
    raise ValueError('interactive spec export has an invalid field set')
  ####
  if payload['schema'] != INTERACTIVE_SPEC_EXPORT_SCHEMA:
    raise ValueError('interactive spec export schema is unsupported')
  ####
  if payload['source'] != _source_metadata(result):
    raise ValueError('interactive spec export is bound to a different source result')
  ####
  base_spec = VisualizationSpec.model_validate(payload['view_spec'], strict=False)
  base_spec.validate_for_result(result)
  if payload['view_spec_digest_sha256'] != base_spec.digest_sha256():
    raise ValueError('interactive spec export base view-spec digest does not match')
  ####
  selection = ViewSelection.model_validate(payload['current_selection'])
  resolved_payload = base_spec.model_dump(mode='json')
  resolved_payload['selection'] = selection.model_dump(mode='json')
  resolved_spec = VisualizationSpec.model_validate(resolved_payload, strict=False)
  resolved_spec.validate_for_result(result)
  if isinstance(result, SectionedTubeResult):
    _resolve_spec(result, resolved_spec, default_view_kind='visual.interactive', product_prefix='visual')
    project_sectioned_tube_view(result, resolved_spec)
  elif isinstance(result, SpectralRadiantIntensityResult):
    _resolve_spec(result, resolved_spec, default_view_kind='signature.interactive', product_prefix='signature')
    project_spectral_radiant_intensity_view(result, resolved_spec)
  elif isinstance(result, SpectralRayTransferResult):
    _resolve_spec(result, resolved_spec, default_view_kind='ray-transfer.interactive', product_prefix='ray-transfer')
    project_spectral_ray_transfer_view(result, resolved_spec)
  elif isinstance(result, PlumeFluxSectionResult):
    _resolve_spec(result, resolved_spec, default_view_kind='flux.interactive', product_prefix='flux')
    project_plume_flux_view(result, resolved_spec)
  else:
    raise TypeError('result must be one of the standard exhaust_plume.api product results')
  ####
  return resolved_spec
####


def _visual_payload(result: SectionedTubeResult, spec: VisualizationSpec) -> dict[str, Any]:
  projection = project_sectioned_tube_view(result, spec)
  geometry = projection.data.geometry
  return {
    **_common_payload(result, spec, 'visual'),
    'geometry': {
      'arc_length_m': list(geometry.arc_length_m),
      'centerline_m': [list(point) for point in geometry.centerline_m],
      'tangent': [list(point) for point in geometry.tangent],
      'normal_1': [list(point) for point in geometry.normal_1],
      'normal_2': [list(point) for point in geometry.normal_2],
      'semi_axis_1_m': list(geometry.semi_axis_1_m),
      'semi_axis_2_m': list(geometry.semi_axis_2_m),
    },
    'channels': [
      {
        'channel_id': channel.channel_id,
        'semantic': channel.semantic,
        'unit': channel.unit,
        'component_index': channel.component_index,
        'values': list(channel.values),
      }
      for channel in projection.data.channels
    ],
    'initial_selection': {
      'station_index': projection.station_index,
      'channel_key': (
        None
        if projection.selected_channel is None
        else f'{projection.selected_channel.channel_id}:{projection.selected_channel.component_index}'
      ),
    },
  }
####


def _display_series(values: tuple[float | None, ...], spec: VisualizationSpec) -> list[float | None]:
  """Mask nonpositive log values using the same policy as the static gallery."""
  displayed = []
  for value in values:
    if value is None or (spec.y_scale is AxisScale.LOG10 and value <= 0.):
      if spec.invalid_sample_policy is InvalidSamplePolicy.REJECT:
        raise ValueError('interactive gallery contains an invalid sample')
      ####
      displayed.append(None)
    else:
      displayed.append(value)
    ####
  ####
  return displayed
####


def _require_log_samples(series: list[list[float | None]], spec: VisualizationSpec) -> None:
  if spec.y_scale is AxisScale.LOG10 and not any(
    value is not None and value > 0 for values in series for value in values
  ):
    raise ValueError('log10 y-axis requires at least one positive sample')
  ####
####


def _signature_payload(result: SpectralRadiantIntensityResult, spec: VisualizationSpec) -> dict[str, Any]:
  projection = project_spectral_radiant_intensity_view(result, spec)
  grid = projection.grid
  values = [_display_series(row, spec) for row in grid.radiant_intensity_W_sr_m]
  _require_log_samples(values, spec)
  return {
    **_common_payload(result, spec, 'signature'),
    'directions': [list(direction) for direction in grid.directions],
    'wavelengths_m': list(grid.wavelengths_m),
    'values': values,
    'validity_mask': [list(row) for row in grid.validity_mask],
    'initial_selection': {
      'direction_index': projection.direction_index,
      'wavelength_index': projection.wavelength_index,
    },
  }
####


def _ray_payload(result: SpectralRayTransferResult, spec: VisualizationSpec) -> dict[str, Any]:
  projection = project_spectral_ray_transfer_view(result, spec)
  data = projection.data
  rays = [
    {
      'ray_id': line.ray_id,
      'origin_m': list(line.origin_m),
      'direction': list(line.direction),
      'source_radiance': _display_series(line.source_radiance_W_m2_sr_m, spec),
      'background_transmittance': _display_series(line.background_transmittance, spec),
      'validity_mask': list(line.validity_mask),
      'item_status': line.item_status.value,
    }
    for line in data.lines
  ]
  _require_log_samples([ray['source_radiance'] for ray in rays], spec)
  _require_log_samples([ray['background_transmittance'] for ray in rays], spec)
  return {
    **_common_payload(result, spec, 'ray-transfer'),
    'wavelengths_m': list(data.wavelengths_m),
    'rays': rays,
    'initial_selection': {
      'ray_id': projection.selected_line.ray_id,
      'wavelength_index': projection.wavelength_index,
    },
  }
####


def _flux_payload(result: PlumeFluxSectionResult, spec: VisualizationSpec) -> dict[str, Any]:
  projection = project_plume_flux_view(result, spec)
  glyph = projection.glyph
  return {
    **_common_payload(result, spec, 'flux'),
    'translation_m': list(glyph.section_translation_m),
    'normal': list(glyph.normal),
    'momentum_flux_N': list(glyph.momentum_flux_N),
    'area_m2': glyph.area_m2,
    'mass_flow_kgps': glyph.mass_flow_kgps,
    'total_energy_flow_W': glyph.total_energy_flow_W,
    'pressure_Pa': glyph.pressure_Pa,
    'ambient_pressure_Pa': glyph.ambient_pressure_Pa,
    'pressure_match_relative_residual': glyph.pressure_match_relative_residual,
    'species': [
      {'species_id': species_id, 'mass_flow_kgps': value}
      for species_id, value in glyph.species_mass_flows_kgps
    ],
    'second_moment_m2': [list(row) for row in glyph.cross_section_second_moment_m2],
    'initial_selection': {'species_index': projection.species_index},
  }
####


def _page_shell(payload: Mapping[str, Any]) -> str:
  data_literal = json.dumps(payload, allow_nan=False, ensure_ascii=True, separators=(',', ':'))
  # Escape HTML-significant characters before embedding JSON in a script element.
  data_literal = data_literal.replace('<', r'\u003c').replace('>', r'\u003e').replace('&', r'\u0026')
  title = escape(f"Exhaust-plume linked gallery — {payload['product']}")
  return (
    '<!doctype html>\n'
    '<html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1">'
    f'<title>{title}</title>'
    '<style>'
    ':root{color-scheme:light dark;--fg:#17202a;--muted:#59636e;--bg:#f7f8fa;--line:#b8c0c8;--accent:#c9273f;--blue:#3f73a8;}'
    '@media(prefers-color-scheme:dark){:root{--fg:#edf2f7;--muted:#aeb9c4;--bg:#171a1f;--line:#53606d;--accent:#ff7585;--blue:#82b7e8;}}'
    'body{margin:0;padding:22px;background:var(--bg);color:var(--fg);font:14px system-ui,sans-serif;}'
    'main{max-width:1240px;margin:auto;}h1{font-size:22px;margin:0 0 4px;}h2{font-size:16px;margin:16px 0 6px;}'
    'code,pre,select,button{font:12px ui-monospace,SFMono-Regular,Menlo,monospace;}code{color:var(--muted);}'
    '.toolbar{display:flex;gap:14px;flex-wrap:wrap;align-items:end;margin:16px 0 8px;padding:10px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line);}'
    'label{display:flex;flex-direction:column;gap:4px;color:var(--muted);}select,button{padding:5px 7px;border:1px solid var(--line);background:transparent;color:var(--fg);}'
    'button{cursor:pointer;}button:hover{border-color:var(--accent);}.selection{white-space:pre-wrap;color:var(--muted);min-height:34px;}'
    'svg{display:block;width:100%;height:auto;border:1px solid var(--line);background:transparent;}'
    '.meta{margin-top:14px;border-top:1px solid var(--line);padding-top:8px;}summary{cursor:pointer;color:var(--muted);}pre{white-space:pre-wrap;overflow:auto;max-height:340px;}'
    '</style></head><body><main>'
    f'<h1>{title}</h1><code id="identity"></code>'
    '<div id="controls" class="toolbar"></div><div id="selection" class="selection"></div>'
    '<svg id="plot" viewBox="0 0 1200 720" role="img" aria-label="linked exhaust-plume product views"></svg>'
    '<details class="meta"><summary>source, validity, fidelity, and provenance</summary><pre id="metadata"></pre></details>'
    '<script>const DATA='
    + data_literal
    + r''';
const SVG_NS='http://www.w3.org/2000/svg';
const svg=document.getElementById('plot');
const controls=document.getElementById('controls');
const selectionBox=document.getElementById('selection');
document.getElementById('identity').textContent=DATA.source.capability_id+' | '+DATA.source.fidelity.model_fidelity+' | '+DATA.source.fidelity.validation_level+' | frame='+DATA.source.frame.frame_id+' | content='+DATA.source.content_sha256;
document.getElementById('metadata').textContent=JSON.stringify({source:DATA.source,view_spec:DATA.view_spec,view_spec_digest_sha256:DATA.view_spec_digest_sha256},null,2);
const state=JSON.parse(JSON.stringify(DATA.initial_selection));
const esc=value=>String(value).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const finite=value=>value!==null&&Number.isFinite(value);
const colors=['#c9273f','#3f73a8','#54a24b','#f58518','#9467bd','#17becf'];
const wavelengthUnit=DATA.view_spec.wavelength_display_unit??'um';
const wavelengthScale=({m:1,um:1e6,nm:1e9})[wavelengthUnit];
const wavelengthLabel=wavelengthUnit==='um'?'μm':wavelengthUnit;
const displayWavelength=value=>value*wavelengthScale;
function addControl(label,id,options,selected,onChange){
  const wrap=document.createElement('label'); wrap.textContent=label;
  const select=document.createElement('select'); select.id=id;
  for(const option of options){const node=document.createElement('option');node.value=option.value;node.textContent=option.label;select.appendChild(node);}
  select.value=String(selected); select.addEventListener('change',()=>{onChange(select.value);draw();}); wrap.appendChild(select); controls.appendChild(wrap);
}
function addButton(label,onClick){const button=document.createElement('button');button.type='button';button.textContent=label;button.addEventListener('click',onClick);controls.appendChild(button);}
function currentSelection(){
  if(DATA.product==='visual'){
    let channel_id=null,component_index=null;
    if(state.channel_key!==null){
      const selected=DATA.channels.find(channel=>channel.channel_id+':'+channel.component_index===state.channel_key);
      if(selected){channel_id=selected.channel_id;component_index=selected.component_index;}
    }
    return {station_index:state.station_index,channel_id,component_index};
  }
  if(DATA.product==='signature')return {direction_index:state.direction_index,wavelength_index:state.wavelength_index};
  if(DATA.product==='ray-transfer')return {ray_id:state.ray_id,wavelength_index:state.wavelength_index};
  if(DATA.product==='flux')return {component_index:state.species_index};
  return {};
}
function installControls(){
  if(DATA.product==='visual'){
    addControl('station','station',DATA.geometry.arc_length_m.map((value,index)=>({value:index,label:index+' — s='+value+' m'})),state.station_index,value=>{state.station_index=Number(value);});
    const channelOptions=[{value:'none',label:'all declared channels'}].concat(DATA.channels.map(channel=>({value:channel.channel_id+':'+channel.component_index,label:channel.channel_id+'['+channel.component_index+'] — '+channel.semantic})));
    addControl('channel','channel',channelOptions,state.channel_key??'none',value=>{state.channel_key=value==='none'?null:value;});
  }
  if(DATA.product==='signature'){
    addControl('direction','direction',DATA.directions.map((value,index)=>({value:index,label:index+' — ('+value.map(item=>item.toFixed(3)).join(', ')+')'})),state.direction_index,value=>{state.direction_index=Number(value);});
    addControl('wavelength','wavelength',DATA.wavelengths_m.map((value,index)=>({value:index,label:index+' — '+displayWavelength(value).toPrecision(5)+' '+wavelengthLabel})),state.wavelength_index,value=>{state.wavelength_index=Number(value);});
  }
  if(DATA.product==='ray-transfer'){
    addControl('ray','ray',DATA.rays.map((value,index)=>({value:index,label:value.ray_id+' — '+value.item_status})),DATA.rays.findIndex(value=>value.ray_id===state.ray_id),value=>{state.ray_id=DATA.rays[Number(value)].ray_id;});
    addControl('wavelength','wavelength',DATA.wavelengths_m.map((value,index)=>({value:index,label:index+' — '+displayWavelength(value).toPrecision(5)+' '+wavelengthLabel})),state.wavelength_index,value=>{state.wavelength_index=Number(value);});
  }
  if(DATA.product==='flux'){
    const options=[{value:'none',label:'no species selection'}].concat(DATA.species.map((value,index)=>({value:index,label:index+' — '+value.species_id})));
    addControl('species','species',options,state.species_index??'none',value=>{state.species_index=value==='none'?null:Number(value);});
  }
  addButton('Export current view state',()=>{
    const exportPayload={schema:DATA.interactive_spec_export_schema,view_spec:DATA.view_spec,view_spec_digest_sha256:DATA.view_spec_digest_sha256,current_selection:currentSelection(),source:DATA.source};
    const blob=new Blob([JSON.stringify(exportPayload,null,2)+'\n'],{type:'application/json'});const link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download='visualization_spec.json';link.click();URL.revokeObjectURL(link.href);
  });
}
function range(values){return axisRange(values,false);}
function sx(value,lo,hi,x,w){return x+(value-lo)/(hi-lo)*w;}
function sy(value,lo,hi,y,h){return y+h-(value-lo)/(hi-lo)*h;}
function text(parts,x,y,value,size=12,anchor='start',fill='var(--fg)'){parts.push('<text x="'+x+'" y="'+y+'" font-size="'+size+'" text-anchor="'+anchor+'" fill="'+fill+'">'+esc(value)+'</text>');}
function frame(parts,x,y,w,h,title,xlabel,ylabel){parts.push('<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" fill="none" stroke="var(--line)"/>');text(parts,x+5,y+16,title,13);text(parts,x+w/2,y+h+22,xlabel,11,'middle','var(--muted)');text(parts,x-8,y+h/2,ylabel,11,'middle','var(--muted)');}
function pathFor(points,xf,yf){let d='',open=false;for(const point of points){if(point[1]===null||!finite(point[1])){open=false;continue;}const command=open?'L':'M';d+=command+xf(point[0])+','+yf(point[1])+' ';open=true;}return d;}
function axisRange(values,log){
  const valid=values.filter(value=>finite(value)&&(!log||value>0));
  if(!valid.length)return log?[1,10]:[0,1];
  let lo=Math.min(...valid),hi=Math.max(...valid);
  if(lo===hi){
    if(log){lo=Math.max(Number.MIN_VALUE,lo/10);hi=Math.min(Number.MAX_VALUE,hi*10);}
    else{const pad=lo===0?1:Math.max(Math.abs(lo)*.1,Number.MIN_VALUE);lo=Math.max(-Number.MAX_VALUE,lo-pad);hi=Math.min(Number.MAX_VALUE,hi+pad);}
  }
  return [lo,hi];
}
function axisFraction(value,limits,log){
  return log?(Math.log10(value)-Math.log10(limits[0]))/(Math.log10(limits[1])-Math.log10(limits[0])):(value-limits[0])/(limits[1]-limits[0]);
}
function axisTick(limits,fraction,log){
  return log?10**(Math.log10(limits[0])+(Math.log10(limits[1])-Math.log10(limits[0]))*fraction):limits[0]+(limits[1]-limits[0])*fraction;
}
function lineChart(parts,x,y,w,h,title,xs,series,xlabel,ylabel,selectedIndex=-1){
  const pad={l:48,r:12,t:28,b:30},px=x+pad.l,py=y+pad.t,pw=w-pad.l-pad.r,ph=h-pad.t-pad.b;
  const xlog=DATA.view_spec.x_scale==='LOG10',ylog=DATA.view_spec.y_scale==='LOG10';
  const all=series.flatMap(item=>item.values),xr=axisRange(xs,xlog),yr=axisRange(all,ylog);
  const xcoord=value=>px+axisFraction(value,xr,xlog)*pw,ycoord=value=>py+ph-axisFraction(value,yr,ylog)*ph;
  frame(parts,x,y,w,h,title,xlabel,ylabel);
  for(let i=0;i<=4;i++){
    const gx=px+pw*i/4,gy=py+ph*i/4;
    parts.push('<path d="M'+gx+' '+py+'V'+(py+ph)+' M'+px+' '+gy+'H'+(px+pw)+'" stroke="var(--line)" opacity=".35"/>');
    text(parts,gx,py+ph+15,axisTick(xr,i/4,xlog).toPrecision(4),9,'middle','var(--muted)');
    text(parts,px-6,gy+3,axisTick(yr,1-i/4,ylog).toPrecision(4),9,'end','var(--muted)');
  }
  series.forEach((item,index)=>{
    const points=xs.map((value,column)=>[value,item.values[column]]);
    const d=pathFor(points,xcoord,ycoord);
    if(d)parts.push('<path d="'+d+'" fill="none" stroke="'+colors[index%colors.length]+'" stroke-width="'+(index===selectedIndex?2.8:1.4)+'"/>');
    for(const point of points.filter(point=>finite(point[1])))parts.push('<circle cx="'+xcoord(point[0])+'" cy="'+ycoord(point[1])+'" r="'+(index===selectedIndex?4:2.5)+'" fill="'+colors[index%colors.length]+'"/>');
    text(parts,px+8+index*105,py+12,item.label,9,'start',colors[index%colors.length]);
  });
}
function scatterChart(parts,x,y,w,h,title,points,xlabel,ylabel,selectedIndex=-1){const pad={l:45,r:12,t:28,b:30},px=x+pad.l,py=y+pad.t,pw=w-pad.l-pad.r,ph=h-pad.t-pad.b;const xr=range(points.map(item=>item[0])),yr=range(points.map(item=>item[1]));frame(parts,x,y,w,h,title,xlabel,ylabel);for(let index=0;index<points.length;index++){const point=points[index];parts.push('<circle cx="'+sx(point[0],xr[0],xr[1],px,pw)+'" cy="'+sy(point[1],yr[0],yr[1],py,ph)+'" r="'+(index===selectedIndex?7:4)+'" fill="'+(index===selectedIndex?'var(--accent)':'var(--blue)')+'"/>');text(parts,sx(point[0],xr[0],xr[1],px,pw)+6,sy(point[1],yr[0],yr[1],py,ph)-5,String(index),9);}}
function rayRouteChart(parts,x,y,w,h,rays,selectedIndex,displayLength){const pad={l:48,r:16,t:34,b:36},px=x+pad.l,py=y+pad.t,pw=w-pad.l-pad.r,ph=h-pad.t-pad.b;const segments=rays.map(ray=>({origin:ray.origin_m,end:ray.origin_m.map((value,index)=>value+displayLength*ray.direction[index])}));const xr=range(segments.flatMap(segment=>[segment.origin[0],segment.end[0]])),yr=range(segments.flatMap(segment=>[segment.origin[1],segment.end[1]]));frame(parts,x,y,w,h,'ray origins and straight display directions — '+displayLength+' m (no hit or path inferred)','x [m]','y [m]');for(let index=0;index<segments.length;index++){const segment=segments[index],x1=sx(segment.origin[0],xr[0],xr[1],px,pw),y1=sy(segment.origin[1],yr[0],yr[1],py,ph),x2=sx(segment.end[0],xr[0],xr[1],px,pw),y2=sy(segment.end[1],yr[0],yr[1],py,ph),color=index===selectedIndex?'var(--accent)':'var(--blue)';parts.push('<path d="M'+x1+' '+y1+'L'+x2+' '+y2+'" fill="none" stroke="'+color+'" stroke-width="'+(index===selectedIndex?3:1.5)+'"/>');parts.push('<circle cx="'+x1+'" cy="'+y1+'" r="'+(index===selectedIndex?6:4)+'" fill="'+color+'"/>');text(parts,x1+7,y1-6,rays[index].ray_id,9,'start',color);}}
function wavelengthMarker(parts,x,y,w,h,xs,index){if(index<0||index>=xs.length)return;const pad={l:48,r:12,t:28,b:30},px=x+pad.l,py=y+pad.t,pw=w-pad.l-pad.r,ph=h-pad.t-pad.b,xlog=DATA.view_spec.x_scale==='LOG10',xr=axisRange(xs,xlog),gx=px+axisFraction(xs[index],xr,xlog)*pw;parts.push('<path d="M'+gx+' '+py+'V'+(py+ph)+'" stroke="var(--accent)" stroke-dasharray="5 4" stroke-width="1.5"/>');text(parts,gx+4,py+11,'selected λ='+Number(xs[index]).toPrecision(5)+' '+wavelengthLabel,9,'start','var(--accent)');}
function barChart(parts,x,y,w,h,title,labels,values,ylabel,selectedIndex=null){const pad={l:48,r:12,t:30,b:45},px=x+pad.l,py=y+pad.t,pw=w-pad.l-pad.r,ph=h-pad.t-pad.b;const yr=range(values);frame(parts,x,y,w,h,title,'',''+ylabel);const step=pw/Math.max(values.length,1);values.forEach((value,index)=>{const top=sy(value,yr[0],yr[1],py,ph);const bottom=sy(0,yr[0],yr[1],py,ph);const height=Math.max(1,bottom-top);parts.push('<rect x="'+(px+step*index+step*.14)+'" y="'+top+'" width="'+step*.72+'" height="'+height+'" fill="'+(index===selectedIndex?'var(--accent)':'var(--blue)')+'"/>');text(parts,px+step*(index+.5),py+ph+16,labels[index],10,'middle');text(parts,px+step*(index+.5),top-5,Number(value).toPrecision(4),9,'middle');});}
function drawVisual(){const g=DATA.geometry,parts=[];svg.setAttribute('viewBox','0 0 1200 720');const projections=[[0,1,'XY'],[0,2,'XZ'],[1,2,'YZ']];projections.forEach((item,index)=>{const points=g.centerline_m.map(point=>[point[item[0]],point[item[1]]]);const station=[points[state.station_index]];scatterChart(parts,20+index*395,20,370,260,item[2]+' projection',points,item[0]===0?'x [m]':'y [m]',item[1]===1?'y [m]':'z [m]',state.station_index);});const channelKey=state.channel_key;const selectedChannels=channelKey?DATA.channels.filter(channel=>channel.channel_id+':'+channel.component_index===channelKey):DATA.channels;lineChart(parts,20,315,760,370,'axial declared feature channels',g.arc_length_m,selectedChannels.map(channel=>({label:channel.channel_id+'['+channel.component_index+']',values:channel.values})), 'arc length [m]','value',channelKey?0:-1);const station=state.station_index,semi1=g.semi_axis_1_m[station],semi2=g.semi_axis_2_m[station],cross=[];for(let i=0;i<=96;i++){const t=2*Math.PI*i/96;cross.push([semi1*Math.cos(t),semi2*Math.sin(t)]);}scatterChart(parts,810,315,370,370,'station '+station+' cross-section',cross,'local normal_1 [m]','local normal_2 [m]',-1);text(parts,825,695,'center='+g.centerline_m[station].map(value=>value.toFixed(3)).join(', ')+' m | tangent='+g.tangent[station].map(value=>value.toFixed(3)).join(', '),9,'start','var(--muted)');svg.innerHTML=parts.join('');}
function drawSignature(){const parts=[],xs=DATA.wavelengths_m.map(displayWavelength),series=DATA.values.map((values,index)=>({label:'dir '+index,values:values}));svg.setAttribute('viewBox','0 0 1200 720');lineChart(parts,20,20,740,670,'spectral radiant intensity by direction',xs,series,'wavelength ['+wavelengthLabel+']','Jλ [W sr⁻¹ m⁻¹]',state.direction_index);const points=DATA.directions.map((direction,index)=>[direction[0],direction[1]]);scatterChart(parts,785,20,395,670,'direction x/y projection at λ '+xs[state.wavelength_index].toPrecision(5)+' '+wavelengthLabel,points,'direction x [1]','direction y [1]',state.direction_index);points.forEach((point,index)=>text(parts,sx(point[0],...range(points.map(item=>item[0])),830,330)+6,sy(point[1],...range(points.map(item=>item[1])),48,580)-5,'z='+DATA.directions[index][2].toFixed(3),9));svg.innerHTML=parts.join('');}
function drawRay(){const parts=[],rayIndex=DATA.rays.findIndex(ray=>ray.ray_id===state.ray_id),xs=DATA.wavelengths_m.map(displayWavelength),rays=DATA.rays;svg.setAttribute('viewBox','0 0 1200 720');rayRouteChart(parts,20,20,440,670,rays,rayIndex,DATA.view_spec.ray_display_length_m);lineChart(parts,485,20,695,320,'source radiance',xs,rays.map(ray=>({label:ray.ray_id,values:ray.source_radiance})), 'wavelength ['+wavelengthLabel+']','source radiance',rayIndex);wavelengthMarker(parts,485,20,695,320,xs,state.wavelength_index);lineChart(parts,485,370,695,320,'background transmittance',xs,rays.map(ray=>({label:ray.ray_id,values:ray.background_transmittance})), 'wavelength ['+wavelengthLabel+']','transmittance',rayIndex);wavelengthMarker(parts,485,370,695,320,xs,state.wavelength_index);svg.innerHTML=parts.join('');}
function drawFlux(){const parts=[];svg.setAttribute('viewBox','0 0 1200 720');barChart(parts,20,20,370,300,'section normal components',['x','y','z'],DATA.normal,'component [1]',null);barChart(parts,410,20,370,300,'momentum-flux components',['x','y','z'],DATA.momentum_flux_N,'N',null);barChart(parts,800,20,380,300,'species mass flow',DATA.species.map(value=>value.species_id),DATA.species.map(value=>value.mass_flow_kgps), 'kg/s',state.species_index);const labels=['area [m²]','mass [kg/s]','energy [W]','pressure [Pa]','ambient [Pa]','residual [1]'];const values=[DATA.area_m2,DATA.mass_flow_kgps,DATA.total_energy_flow_W,DATA.pressure_Pa,DATA.ambient_pressure_Pa,DATA.pressure_match_relative_residual];barChart(parts,20,350,760,330,'declared engineering scalars',labels,values,'value',null);text(parts,820,410,'section translation [m]: '+DATA.translation_m.map(value=>value.toFixed(4)).join(', '),12);text(parts,820,440,'selected species: '+(state.species_index===null?'none':DATA.species[state.species_index].species_id),12);text(parts,820,480,'second moment [m²]:',12);text(parts,820,505,JSON.stringify(DATA.second_moment_m2),11,'start','var(--muted)');svg.innerHTML=parts.join('');}
function draw(){if(DATA.product==='visual')drawVisual();if(DATA.product==='signature')drawSignature();if(DATA.product==='ray-transfer')drawRay();if(DATA.product==='flux')drawFlux();selectionBox.textContent='Current linked selection:\n'+JSON.stringify(currentSelection(),null,2);}
installControls();draw();
</script></main></body></html>'''
  )
####


def write_interactive_product_gallery(
  result: ProductResult,
  path: str | Path,
  *,
  spec: VisualizationSpec | None = None,
) -> Path:
  """Write one standalone linked HTML gallery for a strict product result."""

  if isinstance(result, SectionedTubeResult):
    resolved = _resolve_spec(result, spec, default_view_kind='visual.interactive', product_prefix='visual')
    payload = _visual_payload(result, resolved)
  elif isinstance(result, SpectralRadiantIntensityResult):
    resolved = _resolve_spec(result, spec, default_view_kind='signature.interactive', product_prefix='signature')
    payload = _signature_payload(result, resolved)
  elif isinstance(result, SpectralRayTransferResult):
    resolved = _resolve_spec(result, spec, default_view_kind='ray-transfer.interactive', product_prefix='ray-transfer')
    payload = _ray_payload(result, resolved)
  elif isinstance(result, PlumeFluxSectionResult):
    resolved = _resolve_spec(result, spec, default_view_kind='flux.interactive', product_prefix='flux')
    payload = _flux_payload(result, resolved)
  else:
    raise TypeError('result must be one of the standard exhaust_plume.api product results')
  ####
  if resolved.invalid_sample_policy is InvalidSamplePolicy.REJECT:
    if payload['product'] == 'visual':
      series = [channel['values'] for channel in payload['channels']]
    elif payload['product'] == 'signature':
      series = payload['values']
    elif payload['product'] == 'ray-transfer':
      series = [values for ray in payload['rays'] for values in (
        ray['source_radiance'], ray['background_transmittance'],
      )]
    else:
      series = []
    ####
    if any(value is None for values in series for value in values):
      raise ValueError('interactive gallery contains an invalid sample')
    ####
  ####
  output = Path(path)
  output.parent.mkdir(parents=True, exist_ok=True)
  output.write_text(_page_shell(payload), encoding='utf-8')
  return output
####
