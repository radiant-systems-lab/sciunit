"""Temporary capture storage and optional local checkouts and output copies."""
import hashlib
from functools import lru_cache
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from sciunit2 import libexec
from sciunit2.exceptions import CommandError


@lru_cache(maxsize=1)
def scratch_root():
    """Pick an executable staging volume on the current host, never from an archive."""
    custom = os.environ.get('SCIUNIT_SCRATCH')
    candidates = [Path(custom).expanduser()] if custom else [
        Path(tempfile.gettempdir()), Path.home() / '.cache' / 'sciunit']
    for path in candidates:
        if not path.is_absolute():
            raise CommandError('SCIUNIT_SCRATCH must be an absolute directory')
        try:
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            if (os.statvfs(path).f_flag & os.ST_NOEXEC or
                    not os.access(path, os.W_OK | os.X_OK)):
                continue
            return path.resolve()
        except OSError:
            continue
    raise CommandError('Set SCIUNIT_SCRATCH to a writable directory on an executable filesystem')


def workdir(location):
    # By default the original CLI and this CLI must see the same checkout.
    if not os.environ.get('SCIUNIT_SCRATCH'):
        return location
    # A stable directory lets a later 'commit' find the current local checkout.
    project = Path(location).resolve()
    db = (project / 'sciunit.db').stat()
    key = hashlib.sha256(f'{project}:{db.st_ino}'.encode()).hexdigest()[:24]
    path = scratch_root() / f'sciunit-{os.getuid()}-{key}'
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise CommandError(f'Unsafe local directory: {path}')
    return str(path)


def extract(location, rev, dest):
    started = time.monotonic()
    with subprocess.Popen([libexec.vv.which, 'checkout', rev, '-'],
                          cwd=location, stdout=subprocess.PIPE) as producer:
        try:
            result = subprocess.run(['tar', 'xf', '-'], cwd=dest, stdin=producer.stdout)
        finally:
            producer.stdout.close()
        if producer.wait() or result.returncode:
            raise CommandError(f'Could not extract {rev} into {dest}')
    print(f'Extracted {rev} in {time.monotonic()-started:.2f}s at {dest}/cde-package',
          file=sys.stderr)


def regular_files(root):
    for directory, _, names in os.walk(root):
        for name in names:
            p = Path(directory, name)
            info = p.lstat()
            if stat.S_ISREG(info.st_mode):
                yield p, info.st_ctime_ns


def repeat_and_save(pkgdir, rev, orig, args):
    from sciunit2 import core, workspace
    results = os.environ.get('SCIUNIT_RESULTS')
    if not results:
        return core.repeat(pkgdir, orig, args)

    root = Path(pkgdir) / 'cde-root'
    from sciunit2.validation import validate_package
    cwd = validate_package(pkgdir)
    project = Path(workspace.at())
    base = Path(results).expanduser()
    if not base.is_absolute() or base.resolve().is_relative_to(Path(pkgdir).resolve()):
        raise CommandError('SCIUNIT_RESULTS must be an absolute path outside the checkout')
    include = []
    # Also retain unmodified files in user-selected multi-file output trees.
    names = os.environ.get('SCIUNIT_RESULT_DIRS', 'outputs:logs')
    for name in filter(None, names.split(os.pathsep)):
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts:
            raise CommandError('SCIUNIT_RESULT_DIRS must be relative to the captured directory')
        include.append(cwd / relative)
    before = dict(regular_files(root))
    status = core.repeat(pkgdir, orig, args)
    # Save new/changed files from any application. Keep complete output stores
    # even when the application reuses some of the captured metadata.
    if root.is_symlink() or not root.is_dir():
        raise CommandError('Replay root changed unexpectedly')
    parent = base / project.name
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    dest = Path(tempfile.mkdtemp(prefix=rev+'-', dir=parent))
    for p, stamp in regular_files(root):
        if stamp != before.get(p) or any(p.is_relative_to(d) for d in include):
            out = dest / p.relative_to(root)
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, out)
    print(f'Replay files: {dest}', file=sys.stderr)
    return status
