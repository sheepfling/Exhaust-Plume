"""Extract the remaining centerline surveys in NASA TM-84521, appendix A.

Each panel lists the pressure and distance tick anchors and the inclusive
column spans of the observed trace in the 180 dpi page image. Reuse the
Mach 2 operator with an explicit check of these shorter trace spans.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from scripts import digitize_nasa_tm_84521_series as pressure

BASE = pressure.BASE.parent/'core_shrinkage_v1'
PROTOCOL = BASE/'protocol.json'
SOURCE = BASE/'observations.json'
PANELS = (
  # M, beta, page, x of axis, top, bottom, high p, low p, x(0), x(30), trace columns.
  (1., .40, 12, 243, 373, 586, 1.4, .8, 342, 1265, ((323, 481),)),
  (1., .60, 12, 246, 732, 1089, 1.6, .6, 346, 1268, ((326, 577),)),
  (1., .70, 12, 247, 1232, 1659, 1.6, .4, 352, 1274, ((330, 585),)),
  (1., .80, 13, 228, 418, 921, 1.8, .4, 326, 1249, ((308, 589),)),
  (1., .94, 14, 236, 383, 958, 2., .4, 333, 1257, ((317, 480), (478, 635))),
  (1., 1., 15, 219, 378, 1025, 2., .2, 317, 1239, ((301, 587),)),
  (1.5, .40, 18, 243, 483, 843, 1.4, .4, 340, 1263, ((323, 415),)),
  (1.5, .70, 19, 187, 382, 743, 1.6, .6, 286, 1208, ((283, 440),)),
  (1.5, .80, 20, 252, 458, 962, 1.8, .4, 349, 1274, ((333, 480),)),
  (1.5, .94, 21, 185, 395, 827, 1.6, .4, 284, 1206, ((266, 424),)),
  (1.5, 1.34, 22, 282, 483, 987, 1.6, .2, 377, 1301, ((364, 509),)),
  (1.5, 1.50, 23, 177, 363, 1081, 2., 0., 280, 1203, ((258, 404),)),
  (1.5, 1.72, 24, 261, 332, 982, 2., .2, 358, 1281, ((371, 508),)),
)


def extract(pdf: Path):
  spec = json.loads(PROTOCOL.read_bytes())['pressure']
  chosen = [(item['design_mach'], b, p) for item in spec['new_surveys']
            for b, p in zip(item['beta'], item['pdf_pages'], strict=True)]
  if [(m, b, p) for m, b, p, *_ in PANELS] != chosen:
    raise ValueError('Panel selection differs from the protocol')
  ####
  if sha256(pdf.read_bytes()).hexdigest() != spec['source_pdf_sha256']:
    raise ValueError('Expected the archived NASA TM-84521')
  ####
  scans, data = {}, []
  for design, *panel, spans in PANELS:
    page = str(panel[1])
    if page not in scans:
      scans[page] = subprocess.run(['pdftoppm', '-f', page, '-l', page, '-singlefile', '-r', '180', '-png', str(pdf)],
                                   check=True, capture_output=True).stdout
    ####
    measured = pressure._trace(scans[page], panel, pressure.protocol(), spans=spans)
    data.append(dict(design_mach=design, **measured))
  ####
  return data
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--pdf', type=Path, required=True, help='Path to NASA TM-84521')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  pressure._save(SOURCE, pressure._content(extract(args.pdf)), args.check)
  print('Checked all 13 new centerline surveys.')
####


if __name__ == '__main__':
  main()
####
