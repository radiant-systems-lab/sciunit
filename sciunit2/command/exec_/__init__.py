
from sciunit2.command import AbstractCommand
from sciunit2.command.mixin import CommitMixin
from sciunit2.exceptions import CommandLineError
from sciunit2.util import path_injection_for
from sciunit2.staging import scratch_root
import sciunit2.core
import sciunit2.libexec
from sciunit2.validation import check_source
import sciunit2.workspace

from getopt import getopt
import os
import sys
import tempfile
from importlib.resources import files


class ExecCommand(CommitMixin, AbstractCommand):
    name = 'exec'

    @property
    def usage(self):
        return [('exec <executable> [<args...>]',
                 'Capture an execution of the given command line'),
                ('exec -i',
                 "Capture user's interactions inside a shell")]

    def run(self, args):
        optlist, args = getopt(args, 'i')
        if bool(optlist) == bool(args):
            raise CommandLineError
        check_source(sciunit2.libexec.scripter.which if optlist else args[0])
        emgr, repo = sciunit2.workspace.current()
        with emgr.exclusive():
            rev = emgr.add(args)
            work = tempfile.mkdtemp(dir=scratch_root(), prefix='sciunit-capture-')
            package = os.path.join(work, 'cde-package')
            print('Local capture:', package, file=sys.stderr, flush=True)
            if optlist:
                standin_fn = str(files(__name__).joinpath('sciunit'))
                sciunit2.core.shell(package=package, env=path_injection_for(standin_fn))
            else:
                sciunit2.core.capture(args, package)
            result = self.do_commit(package, rev, emgr, repo)
            os.rmdir(work)
            return result
