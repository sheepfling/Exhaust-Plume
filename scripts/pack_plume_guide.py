"""Carry paired views, wind comparisons and the sizing guide in a single offline file.

Use the complete atlas when the original fixed-grid views, experimental
comparisons and full CSV ledgers are needed. The compact pack keeps the
same physical inputs, measurements, per-case downloads and 3D inspectors.
"""

from __future__ import annotations

import argparse
from base64 import b64encode
import gzip
import io
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Iterator

COMPARISONS = ('pairs', 'local', 'coflow', 'sonic_face')
PAGES = (*COMPARISONS, 'sizes', 'gas', 'shapes', 'sonic_shapes', 'turn_shapes')
SHELL = Path(__file__).with_suffix('.html')
BRIDGE = SHELL.with_name('portable_navigation.html')
ROOT = SHELL.resolve().parents[1]
COVERAGE = ROOT/'docs/coverage'


def _payload(folder: Path, name: str, *, all_gases: bool = False) -> bytes:
  if name not in PAGES:
    raise ValueError('Unknown study')
  ####
  source = (folder/(name+'.html')).read_bytes()
  if name == 'pairs':
    # The published page stores each extra supply independently. The small
    # pack keeps all three gases at 800 K and drops only the other temperatures.
    tag = b'<script type="application/octet-stream" data-supply="'
    parts = source.split(tag)
    if all_gases and len(parts) != 9:
      raise ValueError('Use the original study folder for the combined gas comparison')
    ####
    if not all_gases and len(parts) > 1:
      body = [parts[0]]
      for part in parts[1:]:
        key, rest = part.split(b'">', 1)
        if key.endswith(b'-800'):
          body.extend([tag, part])
        else:
          body.append(rest.split(b'</script>', 1)[1])
        ####
      ####
      source = b''.join(body)
    ####
  ####
  marker = 'local' if name == 'local' else 'paired' if name in COMPARISONS else 'sizes' if name == 'sizes' else 'gas'
  tag = f'id="{marker}-data">'.encode()
  if tag not in source or b'window.plumeBundle' not in source or b'</head>' not in source:
    raise ValueError(f'{name}.html needs to be regenerated before packaging')
  ####
  prefix, suffix = source.split(b'</head>', 1)
  data = io.BytesIO()
  with gzip.GzipFile(fileobj=data, mode='wb', compresslevel=5, filename='', mtime=0) as compressed:
    compressed.write(prefix)
    compressed.write(BRIDGE.read_bytes())
    compressed.write(b'</head>')
    compressed.write(suffix)
  ####
  return b64encode(data.getvalue())
####


def pieces(folder: Path, *, comparisons_only: bool = False, all_gases: bool = False) -> Iterator[bytes]:
  """Each document opens independently. Retain only one page at a time while packing."""
  wrapper = SHELL.read_bytes()
  marker = b'<!-- PAYLOADS -->'
  if wrapper.count(marker) != 1 or any(f'href="#{page}"'.encode() not in wrapper for page in PAGES):
    raise ValueError('Missing study in the portable guide')
  ####
  if comparisons_only:
    before, rest = wrapper.split(b'<!-- EXTENDED -->')
    _, after = rest.split(b'<!-- END EXTENDED -->')
    wrapper = before+after
  ####
  start, end = wrapper.split(marker)
  yield start
  for page in COMPARISONS if comparisons_only else PAGES:
    yield f'<script type="application/octet-stream" id="payload-{page}">'.encode()
    yield _payload(folder, page, all_gases=all_gases)
    yield b'</script>\n'
  ####
  yield end
####


def package(folder: Path, destination: Path, *, check: bool = False,
            comparisons_only: bool = False, all_gases: bool = False):
  if (destination.suffix != '.html' or destination.resolve() in
      {p.resolve() for p in (SHELL, BRIDGE, *(folder/(n+'.html') for n in PAGES))}):
    raise ValueError('Choose a separate HTML output')
  ####
  chunks = pieces(folder, comparisons_only=comparisons_only, all_gases=all_gases)
  if check:
    with destination.open('rb') as stream:
      for chunk in chunks:
        if stream.read(len(chunk)) != chunk:
          raise ValueError('Out-of-date portable guide')
        ####
      ####
      if stream.read(1):
        raise ValueError('Unexpected trailing data in portable guide')
      ####
    ####
    return
  ####
  destination.parent.mkdir(parents=True, exist_ok=True)
  scratch = None
  try:
    with NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
      scratch = Path(stream.name)
      stream.writelines(chunks)
    ####
    scratch.replace(destination)
  finally:
    if scratch is not None:
      scratch.unlink(missing_ok=True)
    ####
  ####
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--output', type=Path, required=True, help='Output HTML file')
  parser.add_argument('--check', action='store_true', help='Compare the file against a fresh pack')
  parser.add_argument('--comparisons-only', action='store_true', help='Only the paired, local gas, air motion and sonic inlet views')
  parser.add_argument('--all-gases', action='store_true', help='Include all nine supplies in the paired comparison')
  args = parser.parse_args()
  package(COVERAGE, args.output, check=args.check, comparisons_only=args.comparisons_only, all_gases=args.all_gases)
  print(('Checked' if args.check else 'Packed')+f' {args.output} ({args.output.stat().st_size:,} bytes)')
####


if __name__ == '__main__':
  main()
####
