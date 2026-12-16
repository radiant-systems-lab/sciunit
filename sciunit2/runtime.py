"""Run compatible legacy PTU checkouts with the installed replay fixes."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import tempfile

from sciunit2.libexec import ptu


def _legacy_ptu(package, runtime):
    options = package / 'cde.options'
    if (runtime.is_symlink() or not runtime.is_file() or not options.is_file()
            or not (package / 'cde.full-environment.cde-root').is_file()):
        return False
    with options.open('rb') as stream:
        if not stream.readline(128).startswith(b'# cde.options v1 '):
            return False
    # Identify the old x86-64 PTU trace filter, independent of compiler,
    # stripping and build paths. Leave other launchers and new filters alone.
    with runtime.open('rb') as stream:
        header = stream.read(20)
        if header[:6] != b'\x7fELF\x02\x01' or header[18:20] != b'\x3e\x00':
            return False
        data = stream.read()
    return (b'%s/provenance.%s.1.log' in data
            and b'%s/../cde.full-environment.%s' in data
            and b',connect,accept,listen,close,exit_group\x00' in data
            and b',newfstatat' not in data)


@contextmanager
def replay_runtime(pkgdir):
    """Temporarily replace only the checkout's cde-exec under the project lock."""
    package = Path(pkgdir)
    runtime = package / 'cde-exec'
    if not _legacy_ptu(package, runtime):
        yield
        return
    # PTU locates the package relative to its executable, so a symlink to
    # the installed program would resolve the wrong root.
    with tempfile.TemporaryDirectory(dir=package) as work:
        original = Path(work) / 'original'
        replacement = Path(work) / 'ptu'
        shutil.copy2(ptu.which, replacement)
        os.link(runtime, original)
        try:
            os.replace(replacement, runtime)
            yield
        finally:
            os.replace(original, runtime)
