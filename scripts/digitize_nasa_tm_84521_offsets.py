"""Read the unmodified off-axis pressure charts in Appendix A of NASA TM-84521."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from scripts import digitize_nasa_tm_84521_series as pressure

BASE = pressure.BASE.parent/'radial_tm84521_v1'
PROTOCOL = BASE/'protocol.json'
SOURCE = BASE/'observations.json'
# At 180 dpi, page, pressure axis x, top and bottom tick search anchors,
# zero and 30 D ticks, first and last inclusive pressure trace columns.
# The slanted baseline on page 23 needs its tick window raised three pixels.
ANCHORS = (
  (13, 225, 1174, 1604, 328, 1252, 309, 518),
  (14, 230, 1135, 1635, 333, 1257, 316, 599),
  (15, 216, 1170, 1673, 319, 1242, 300, 586),
  (16, 231, 418, 921, 328, 1252, 320, 776),
  (16, 225, 1134, 1635, 328, 1250, 323, 831),
  (17, 216, 373, 951, 315, 1237, 312, 874),
  (17, 215, 1094, 1670, 319, 1242, 315, 912),
  (18, 233, 1200, 1556, 334, 1257, 318, 465),
  (19, 188, 911, 1271, 287, 1210, 271, 487),
  (19, 185, 1439, 1653, 289, 1212, 271, 345),
  (20, 243, 1284, 1570, 346, 1271, 328, 594),
  (21, 186, 1020, 1237, 285, 1208, 268, 547),
  (21, 183, 1429, 1642, 286, 1209, 269, 426),
  (22, 270, 1345, 1559, 372, 1297, 371, 869),
  (23, 181, 1264, 1618, 286, 1209, 283, 902),
  (24, 251, 1125, 1624, 352, 1276, 353, 1043),
  (25, 189, 336, 913, 289, 1212, 287, 1021),
  (25, 188, 1057, 1630, 292, 1216, 290, 1045),
  (26, 251, 352, 713, 348, 1272, 327, 393),
  (26, 249, 857, 1143, 348, 1272, 330, 468),
  (26, 245, 1287, 1643, 348, 1272, 344, 544),
  (27, 208, 1176, 1607, 310, 1234, 312, 621),
  (28, 242, 1218, 1646, 346, 1268, 343, 654),
  (29, 198, 1374, 1586, 302, 1224, 300, 761),
  (30, 235, 1000, 1212, 334, 1258, 332, 643),
  (31, 222, 940, 1228, 320, 1243, 318, 936),
  (31, 218, 1372, 1659, 320, 1244, 311, 476),
  (33, 198, 460, 965, 297, 1219, 294, 1313),
  (33, 196, 1290, 1576, 299, 1222, 296, 1069),
)


def extract(pdf: Path):
  spec = json.loads(PROTOCOL.read_bytes())
  settings = pressure.protocol()
  if sha256(pdf.read_bytes()).hexdigest() != spec['source_pdf_sha256'] or settings['source_pdf_sha256'] != spec['source_pdf_sha256']:
    raise ValueError('Expected the archived NASA TM-84521')
  ####
  data, scans = [], {}
  for panel, anchors in zip(spec['panels'], ANCHORS, strict=True):
    page, mach, beta, y, high, low = panel
    expected, x, top, bottom, zero, thirty, left, right = anchors
    if page != expected or y <= 0.:
      raise ValueError('Unexpected off-axis scan')
    ####
    if page not in scans:
      scans[page] = subprocess.run(['pdftoppm', '-f', str(page), '-l', str(page), '-singlefile',
                                   '-r', '180', '-png', str(pdf)], check=True, capture_output=True).stdout
    ####
    labels = beta, page, x, top, bottom, high, low, zero, thirty
    curve = pressure._trace(scans[page], labels, settings, spans=((left, right),))
    data.append(dict(design_mach=float(mach), y_over_d=y, **curve))
  ####
  return data
####


def main():
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument('--pdf', type=Path, required=True, help='Path to NASA TM-84521')
  parser.add_argument('--check', action='store_true')
  args = parser.parse_args()
  pressure._save(SOURCE, pressure._content(extract(args.pdf)), args.check)
  print(f'Checked all {len(ANCHORS)} off-axis surveys.')
####


if __name__ == '__main__':
  main()
####
