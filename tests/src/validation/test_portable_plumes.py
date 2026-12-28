"""The one-file guide must preserve each full study, including its failure evidence."""

from __future__ import annotations

from base64 import b64decode
import gzip

import pytest

from scripts import pack_plume_guide as guide


def test_pack_roundtrips_every_view_and_detects_a_changed_input(tmp_path):
  pages = {}
  for i, name in enumerate(guide.PAGES):
    tag = 'local' if name == 'local' else 'paired' if name in ('pairs', 'coflow', 'sonic_face') else 'sizes' if name == 'sizes' else 'gas'
    body = (f'<html><head><title>{name} · study</title></head><body><script id="{tag}-data">{i}</script>'
            '<script>if(window.plumeBundle) document.title="Offline"</script></body></html>')
    pages[name] = body.encode()
    (tmp_path/f'{name}.html').write_bytes(pages[name])
  ####
  output = tmp_path/'subdir'/'plumes.html'
  guide.package(tmp_path, output)
  guide.package(tmp_path, output, check=True)
  original = output.read_bytes()
  for name, data in pages.items():
    token = f'id="payload-{name}">'.encode()
    assert original.count(token) == 1
    payload = original.split(token, 1)[1].split(b'</script>', 1)[0]
    unpacked = gzip.decompress(b64decode(payload, validate=True))
    assert unpacked == data.replace(b'</head>', guide.BRIDGE.read_bytes()+b'</head>', 1)
  ####
  quick = tmp_path/'comparisons.html'
  guide.package(tmp_path, quick, comparisons_only=True)
  guide.package(tmp_path, quick, comparisons_only=True, check=True)
  packed = quick.read_bytes()
  for name in pages:
    assert (f'id="payload-{name}"'.encode() in packed) == (name in guide.COMPARISONS)
    assert (f'href="#{name}"'.encode() in packed) == (name in guide.COMPARISONS)
  ####
  with pytest.raises(ValueError, match='Out-of-date'):
    guide.package(tmp_path, quick, check=True)
  ####
  with pytest.raises(ValueError, match='original study folder'):
    guide.package(tmp_path, quick, all_gases=True)
  ####
  assert quick.read_bytes() == packed
  output.write_bytes(original+b'changed')
  with pytest.raises(ValueError, match='trailing'):
    guide.package(tmp_path, output, check=True)
  ####
  guide.package(tmp_path, output)
  assert output.read_bytes() == original
  (tmp_path/'gas.html').write_bytes(pages['gas']+b'\n')
  with pytest.raises(ValueError, match='Out-of-date'):
    guide.package(tmp_path, output, check=True)
  ####
  (tmp_path/'gas.html').write_bytes(b'<html></html>')
  with pytest.raises(ValueError, match='regenerated'):
    guide.package(tmp_path, output)
  ####
  assert output.read_bytes() == original and list(output.parent.iterdir()) == [output]
  with pytest.raises(ValueError, match='separate'):
    guide.package(tmp_path, tmp_path/'sizes.html')
  ####
  assert (tmp_path/'sizes.html').read_bytes() == pages['sizes']
####


def test_every_study_has_embedded_navigation_and_the_same_profile_on_disk():
  for name in guide.PAGES:
    with (guide.COVERAGE/(name+'.html')).open(encoding='utf-8') as stream:
      assert any('window.plumeBundle' in line for line in stream)
    ####
  ####
  sizing = (guide.ROOT/'scripts/coverage_sizes.html').read_text(encoding='utf-8')
  assert 'window.plumeBundle.profile(url)' in sizing
  assert 'frame.src=url' in sizing and 'id="insideRows"' in sizing
  template = (guide.ROOT/'scripts/coverage_gas.html').read_text(encoding='utf-8')
  assert 'function drawInset()' in template and 'id="nearExit"' in template
  assert 'turn_shapes.html#' in sizing and 'sonic_shapes.html#' in sizing
####
