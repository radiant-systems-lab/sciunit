
import sciunit2.workspace

from contextlib import contextmanager
import os
import shutil
from sciunit2.exceptions import CommandError


# returns the pkgdir and original command used
# to execute execution 'rev'
@contextmanager
def CheckoutContext(rev, *, with_manager=False):
    emgr, repo = sciunit2.workspace.current()
    with emgr.exclusive():
        meta = emgr.get(rev)
        orig = meta.cmd
        pkgdir = os.path.join(repo.workdir, 'cde-package')
        if shutil.disk_usage(repo.workdir).free < meta.size:
            raise CommandError('insufficient local disk space for checkout')
        repo.cleanup(pkgdir)
        repo.checkout(rev)
        yield (pkgdir, orig, emgr, repo) if with_manager else (pkgdir, orig)


@contextmanager
def CheckoutContext_Diff(rev):
    emgr, repo = sciunit2.workspace.current()
    with emgr.exclusive():
        orig = emgr.get(rev).cmd
        pkgdir = os.path.join(repo.workdir, 'cde-package' + rev)
        repo.cleanup(pkgdir)
        repo.checkout(rev)
        yield pkgdir, orig
