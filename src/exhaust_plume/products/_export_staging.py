"""Stage CLI exports before publishing completed files to the output directory."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from shutil import copy2, rmtree
from tempfile import TemporaryDirectory, mkdtemp


@contextmanager
def stage_exports(destination: Path) -> Iterator[Path]:
  """Publish staged files only after every exporter has succeeded.

  Replacements are atomic per file. Failed publication restores prior files
  when the filesystem permits rollback. Unrelated files are preserved.
  """
  destination.mkdir(parents=True, exist_ok=True)
  with TemporaryDirectory(prefix='.plume-export-', dir=destination) as temporary:
    staging = Path(temporary)
    yield staging
    outputs = sorted(staging.iterdir())
    for path in outputs:
      if not path.is_file() or path.is_symlink():
        raise ValueError(f'export must be a regular file: {path.name}')
      ####
      target = destination / path.name
      if target.is_symlink():
        raise ValueError(f'export destination must not be a symlink: {target}')
      ####
      if target.is_dir():
        raise IsADirectoryError(f'export destination is a directory: {target}')
      ####
      if target.exists() and not target.is_file():
        raise ValueError(f'export destination must be a regular file: {target}')
      ####
    ####
    backups = Path(mkdtemp(prefix='.plume-backup-', dir=destination))
    retain_backups = False
    published: list[Path] = []
    try:
      for path in outputs:
        target = destination / path.name
        if target.exists():
          copy2(target, backups / path.name)
        ####
      ####
      for path in outputs:
        target = destination / path.name
        path.replace(target)
        published.append(target)
      ####
    except BaseException as error:
      rollback_errors = []
      for target in reversed(published):
        try:
          backup = backups / target.name
          if backup.exists():
            backup.replace(target)
          else:
            target.unlink()
          ####
        except BaseException as rollback_error:
          rollback_errors.append(str(rollback_error))
        ####
      ####
      if rollback_errors:
        retain_backups = True
        raise OSError(f'export rollback incomplete; backups retained at {backups}: {rollback_errors}') from error
      ####
      raise
    finally:
      if not retain_backups:
        rmtree(backups)
      ####
    ####
  ####
####
