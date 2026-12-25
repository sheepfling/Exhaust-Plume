"""Command-line entry point for the visual-product MVP."""

from __future__ import annotations

from argparse import ArgumentParser
from pathlib import Path
import sys

from exhaust_plume.contracts.errors import ProviderError
from exhaust_plume.products._export_staging import stage_exports
from exhaust_plume.products._visual_regions import export_partition, export_regions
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


def main(argv: list[str] | None = None) -> int:
  parser = ArgumentParser(description='Export a straight sectioned tube, raw plume regions or a non-overlapping partition.')
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument('--regions', action='store_true', help='Solve one nozzle case and export axial/radial regions as JSON, CSV and offline HTML.')
  mode.add_argument('--partition', action='store_true', help='Export a supported one-cell partition as JSON, CSV and offline HTML.')
  parser.add_argument('--sample-xr', nargs=2, type=getRangeLimitedType(float), metavar=('X', 'R'),
                      help='With --partition, record the zone state or outside status at axial X and radius R in metres in visual_partition_case.json.')
  parser.add_argument('--config', required=True, type=Path, help='JSON straight visual definition, or a NozzleValidityCase with --regions or --partition.')
  parser.add_argument('--output-dir', default=Path('visual-output'), type=Path)
  parser.add_argument('--maximum-section-count', type=getRangeLimitedType(int, min_val=2), default=None)
  parser.add_argument('--ring-segments', type=getRangeLimitedType(int, min_val=3), help='Tube mesh segments per ring (default 24).')
  parser.add_argument('--channel', default=None, help='Optional section channel used for preview coloring.')
  parser.add_argument('--time-s', type=getRangeLimitedType(float), default=0.0)
  parser.add_argument('--no-preview', action='store_true', help='Skip the tube PNG or offline HTML preview.')
  args = parser.parse_args(argv)

  if args.sample_xr is not None and not args.partition:
    parser.error('--sample-xr requires --partition')
  ####
  if args.regions or args.partition:
    if any(value is not None for value in (args.maximum_section_count, args.ring_segments, args.channel)):
      option = '--partition' if args.partition else '--regions'
      parser.error(f'--maximum-section-count, --ring-segments and --channel are tube options and cannot be used with {option}')
    ####
    overlap_count = 0
    try:
      case = NozzleValidityCase.model_validate_json(args.config.read_bytes(), strict=True)
      if args.partition:
        paths = export_partition(
          case, args.output_dir, time_s=args.time_s, preview=not args.no_preview,
          sample_xr=None if args.sample_xr is None else (args.sample_xr[0], args.sample_xr[1]),
        )
      else:
        paths, overlap_count = export_regions(case, args.output_dir, time_s=args.time_s, preview=not args.no_preview)
      ####
    except (ArithmeticError, OSError, ProviderError, ValueError) as error:
      parser.error(str(error))
    ####
    if overlap_count:
      print(
        f'Warning for {case.case_id} — regions overlap and do not form a partition. '
        'See visual_regions_case.json for affected zones.',
        file=sys.stderr,
      )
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
    time_s=args.time_s,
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
