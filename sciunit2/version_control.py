
from sciunit2.exceptions import CommandError
import sciunit2.libexec

import subprocess
from subprocess import PIPE
import os
import shutil
import errno
from tempfile import TemporaryDirectory, TemporaryFile


# this class maintains the de-duplication engine
# and supports the necessary operations to
# store and retrieve execution instances
class Vvpkg(object):
    __slots__ = 'location'

    def __init__(self, location):
        self.location = location

    @property
    def workdir(self):
        from sciunit2.staging import workdir
        return workdir(self.location)

    # adds a new execution to the de-duplication engine
    def checkin(self, rev, pkgdir, spinner):
        parent, name = os.path.split(os.path.abspath(pkgdir))
        # PAX retains fractional mtime. Omit volatile times and process IDs
        # so identical inputs still deduplicate across successive captures.
        tar = ['tar', '--format=posix',
               '--pax-option=delete=atime,delete=ctime,exthdr.name=%d/PaxHeaders/%f',
               '-cf', '-', '-C', parent, name]
        if self.__found(rev):
            raise CommandError('execution %r already exists' % rev)
        # Check both halves of the pipeline before committing metadata.
        # A temporary file avoids blocking on a full stderr pipe during a spin.
        with TemporaryFile() as errors, subprocess.Popen(tar, stdout=PIPE) as producer:
            try:
                writer = sciunit2.libexec.vv(['commit', rev, '-'], cwd=self.location,
                                            stdin=producer.stdout, stderr=errors)
            finally:
                producer.stdout.close()
            with writer:
                while writer.poll() is None:
                    spinner.step()
                    spinner.sleep()
            tar_status = producer.wait()
            errors.seek(0)
            message = errors.read().strip()
        if writer.returncode or tar_status:
            self.unlink(rev)
            if writer.returncode:
                raise CommandError(message.decode(errors='replace') or 'Archive write failed')
            raise CommandError(f'tar exited with status {tar_status}, no execution saved')
        try:
            size = int(message.split(b'\n')[-1])
        except ValueError as exc:
            self.unlink(rev)
            raise CommandError('Invalid archive size, no execution saved') from exc
        self.cleanup(pkgdir)
        return size

    # brings out the execution identified by 'rev'
    # from the de-duplication engine
    def checkout(self, rev):
        # Only the unpacked tree moves when SCIUNIT_SCRATCH is configured.
        from sciunit2.staging import extract
        extract(self.location, rev, self.workdir)

    def checkout_Diff(self, rev, directory):
        from sciunit2.staging import extract
        diff = os.path.join(directory, rev)
        os.makedirs(diff, exist_ok=True)
        self.cleanup(os.path.join(diff, 'cde-package'))
        extract(self.location, rev, diff)

    def unlink(self, rev):
        try:
            os.unlink(self.__physical(rev))
        except OSError as exc:
            if exc.errno != errno.ENOENT:
                raise  # pragma: no cover

    def chain_rename(self, revls):
        with TemporaryDirectory(dir=self.location) as dname:
            for orig, _ in revls:
                os.link(self.__physical(orig), os.path.join(dname, orig))
            for from_, to in revls:
                os.rename(os.path.join(dname, from_), self.__physical(to))

    def cleanup(self, pkgdir):
        shutil.rmtree(pkgdir, ignore_errors=True)

    def __found(self, rev):
        return os.path.isfile(self.__physical(rev))

    def __physical(self, rev):
        return os.path.join(self.location, '%s.json' % rev)

    def _mkdir_p(self, path):
        try:
            os.makedirs(path)
            return True
        except OSError as exc:
            if exc.errno == errno.EEXIST and os.path.isdir(path):
                return False
            else:
                raise
