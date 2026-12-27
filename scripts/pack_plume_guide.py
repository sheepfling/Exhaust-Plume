"""Package the generated plume guide and its four interactive studies in one offline file.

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

PAGES = ('sizes', 'gas', 'shapes', 'sonic_shapes', 'turn_shapes')
SHELL = Path(__file__).with_suffix('.html')
BRIDGE = SHELL.with_name('portable_navigation.html')
ROOT = SHELL.resolve().parents[1]
COVERAGE = ROOT/'docs/coverage'


def _payload(folder: Path, name: str) -> bytes:
  if name not in PAGES:
    raise ValueError('Unknown study')
  ####
  source = (folder/(name+'.html')).read_bytes()
  tag = b'id="sizes-data">' if name == 'sizes' else b'id="gas-data">'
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


def pieces(folder: Path) -> Iterator[bytes]:
  """Each document opens independently. Retain only one page at a time while packing."""
  wrapper = SHELL.read_bytes()
  marker = b'<!-- PAYLOADS -->'
  if wrapper.count(marker) != 1 or any(f'href="#{page}"'.encode() not in wrapper for page in PAGES):
    raise ValueError('Missing study in the portable guide')
  ####
  start, end = wrapper.split(marker)
  yield start
  for page in PAGES:
    yield f'<script type="application/octet-stream" id="payload-{page}">'.encode()
    yield _payload(folder, page)
    yield b'</script>\n'
  ####
  yield end
####


def package(folder: Path, destination: Path, *, check: bool = False):
  if (destination.suffix != '.html' or destination.resolve() in
      {p.resolve() for p in (SHELL, BRIDGE, *(folder/(n+'.html') for n in PAGES))}):
    raise ValueError('Choose a separate HTML output')
  ####
  if check:
    with destination.open('rb') as stream:
      for chunk in pieces(folder):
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
      stream.writelines(pieces(folder))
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
  args = parser.parse_args()
  package(COVERAGE, args.output, check=args.check)
  print(('Checked' if args.check else 'Packed')+f' {args.output} ({args.output.stat().st_size:,} bytes)')
####


if __name__ == '__main__':
  main()
####
