from exhaust_plume.log.log import configureLogging


def test_packaged_default_logging_configuration_loads() -> None:
  assert configureLogging()
####


def test_logging_config_expands_home_directory(tmp_path, monkeypatch) -> None:
  monkeypatch.setenv('HOME', str(tmp_path))
  monkeypatch.setenv('USERPROFILE', str(tmp_path))
  (tmp_path / 'logging.yaml').write_text('version: 1\n', encoding='utf-8')
  configurations = []
  monkeypatch.setattr('exhaust_plume.log.log.dictConfig', configurations.append)
  assert configureLogging('~/logging.yaml')
  assert configurations == [{'version': 1}]
####


def test_extra_level_lookup_drops_stale_numeric_names(monkeypatch) -> None:
  from exhaust_plume.log import extra_log_levels as levels

  monkeypatch.setattr(levels, '_name2level', {'TEST_LEVEL': 8})
  monkeypatch.setattr(levels, '_level2name', {7: 'OLD_LEVEL'})
  monkeypatch.setattr(levels.logging, 'getLevelName', lambda name: 8)
  levels._createExtraLevels()
  assert levels.getNameFromLevel(8) == 'TEST_LEVEL'
  assert levels.getNameFromLevel(7) is None
####
