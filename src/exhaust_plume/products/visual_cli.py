"""Command-line entry point for the visual-product MVP."""

from __future__ import annotations

from argparse import ArgumentParser, Namespace
from pathlib import Path
import sys

from exhaust_plume.contracts.errors import ProviderError
from exhaust_plume.products._export_staging import stage_exports
from exhaust_plume.products._visual_regions import export_partition, export_regions
from exhaust_plume.products._visual_train import export_train
from exhaust_plume.products._visual_washed import export_washed
from exhaust_plume.products.workflow_visual import (
  build_sectioned_tube_mesh,
  evaluate_visual_definition,
  load_straight_visual_definition,
  render_visual_preview,
  write_visual_mesh_json,
  write_visual_obj,
  write_visual_result_json,
)
from exhaust_plume.util.arg_util import getRangeLimitedType
from exhaust_plume.validation.envelope import NozzleValidityCase


def _export_zones(args: Namespace, time_s: float) -> tuple[Path, ...]:
  preview = not args.no_preview
  sample_xyz = None if args.sample_xyz is None else tuple(args.sample_xyz)
  if args.mode == 'train':
    return export_train(
      args.config, args.output_dir, preview=preview, sample_xyz=sample_xyz,
      sample_xr=None if args.sample_xr is None else tuple(args.sample_xr),
    )
  ####
  if args.mode == 'washed':
    return export_washed(args.config, args.output_dir, preview=preview, sample_xyz=sample_xyz)
  ####
  case = NozzleValidityCase.model_validate_json(args.config.read_bytes(), strict=True)
  if args.mode == 'partition':
    return export_partition(
      case, args.output_dir, time_s=time_s, preview=preview,
      sample_xr=None if args.sample_xr is None else tuple(args.sample_xr), sample_xyz=sample_xyz,
    )
  ####
  paths, overlap_count = export_regions(case, args.output_dir, time_s=time_s, preview=preview)
  if overlap_count:
    print(
      f'Warning for {case.case_id} — regions overlap and do not form a partition. '
      'See visual_regions_case.json for affected zones.',
      file=sys.stderr,
    )
  ####
  return paths
####


def main(argv: list[str] | None = None) -> int:
  parser = ArgumentParser(description='Export a straight sectioned tube, raw plume regions, a straight partition, a shock train or a washed plume.')
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument('--regions', dest='mode', action='store_const', const='regions',
                    help='Solve one nozzle case and export axial/radial regions as JSON, CSV and offline HTML.')
  mode.add_argument('--partition', dest='mode', action='store_const', const='partition',
                    help='Export a supported one-cell partition as JSON, CSV and offline HTML.')
  mode.add_argument('--train', dest='mode', action='store_const', const='train',
                    help='March a steady annular shock train and export profiles, cell metrics and offline HTML.')
  mode.add_argument('--washed', dest='mode', action='store_const', const='washed',
                    help='Export a steady washed plume as JSON, CSV and offline HTML.')
  sample = parser.add_mutually_exclusive_group()
  sample.add_argument('--sample-xr', nargs=2, type=getRangeLimitedType(float), metavar=('X', 'R'),
                      help='With --partition or --train, record the zone state or outside status at axial X and radius R in metres in the case JSON.')
  sample.add_argument('--sample-xyz', nargs=3, type=getRangeLimitedType(float), metavar=('X', 'Y', 'Z'),
                      help='With --partition, --train or --washed, record the zone state or outside status at the given Cartesian point in metres in the case JSON.')
  parser.add_argument('--config', required=True, type=Path,
                      help='JSON straight visual definition, NozzleValidityCase (--regions or --partition), train case (--train) or washed plume case (--washed).')
  parser.add_argument('--output-dir', default=Path('visual-output'), type=Path)
  parser.add_argument('--maximum-section-count', type=getRangeLimitedType(int, min_val=2), default=None)
  parser.add_argument('--ring-segments', type=getRangeLimitedType(int, min_val=3), help='Tube mesh segments per ring (default 24).')
  parser.add_argument('--channel', default=None, help='Optional section channel used for preview coloring.')
  parser.add_argument('--time-s', type=getRangeLimitedType(float), help='Snapshot time in seconds (default 0, unavailable with --washed or --train).')
  parser.add_argument('--no-preview', action='store_true', help='Skip the tube PNG or offline HTML preview.')
  args = parser.parse_args(argv)

  if args.sample_xr is not None and args.mode not in ('partition', 'train'):
    parser.error('--sample-xr requires --partition or --train')
  ####
  if args.sample_xyz is not None and args.mode not in ('partition', 'washed', 'train'):
    parser.error('--sample-xyz requires --partition or --washed or --train')
  ####
  if args.mode in ('washed', 'train') and args.time_s is not None:
    parser.error(f'--{args.mode} uses a steady case and does not support --time-s')
  ####
  time_s = 0.0 if args.time_s is None else args.time_s
  if args.mode is not None:
    if any(value is not None for value in (args.maximum_section_count, args.ring_segments, args.channel)):
      parser.error(f'--maximum-section-count, --ring-segments and --channel are tube options and cannot be used with --{args.mode}')
    ####
    try:
      paths = _export_zones(args, time_s)
    except (ArithmeticError, OSError, ProviderError, ValueError) as error:
      parser.error(str(error))
    ####
    for path in paths:
      print(path)
    ####
    return 0
  ####

  ring_segments = args.ring_segments or 24
  definition = load_straight_visual_definition(args.config)
  result = evaluate_visual_definition(
    definition,
    maximum_section_count=args.maximum_section_count,
    requested_channels=(args.channel,) if args.channel else (),
    time_s=time_s,
  )
  mesh = build_sectioned_tube_mesh(result, radial_segments=ring_segments)
  output_dir: Path = args.output_dir
  with stage_exports(output_dir) as staging:
    outputs = (
      write_visual_result_json(result, staging / 'visual_result.json'),
      write_visual_mesh_json(mesh, staging / 'visual_mesh.json'),
      write_visual_obj(mesh, staging / 'visual_mesh.obj'),
    )
    if not args.no_preview:
      outputs += (render_visual_preview(result, staging / 'visual_preview.png', channel=args.channel, radial_segments=ring_segments),)
    ####
  ####
  for output in outputs:
    print(output_dir / output.name)
  ####
  return 0
####


if __name__ == '__main__':
  raise SystemExit(main())
####
