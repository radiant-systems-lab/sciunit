
from sciunit2.exceptions import CommandError
from sciunit2.util import Chdir
from sciunit2.cdelog import open
import sciunit2.libexec
from sciunit2.runtime import replay_runtime
from sciunit2.validation import validate_package

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def _run_capture(package, args, env=None):
    # A previously compiled Numba function bypasses imports needed to compile
    # it on a different CPU. Trace compilation once in a private, empty cache.
    env = dict(os.environ if env is None else env)
    original = env.pop('NUMBA_CACHE_DIR', None)
    with tempfile.TemporaryDirectory(dir=Path(package).absolute().parent,
                                     prefix='numba-') as cache:
        env['NUMBA_CACHE_DIR'] = cache
        status = sciunit2.libexec.ptu(['-o', package, *args], env=env).wait()

    if status:
        code = status if status > 0 else 128 - status
        print(f'sciunit: capture exited with status {code}, no execution saved',
              file=sys.stderr)
        raise SystemExit(code)

    # PTU stores the launch environment as NUL-delimited entries. Never
    # send the receiver back to a temporary directory on the audit host.
    recorded = Path(package) / 'cde.full-environment.cde-root'
    entries = recorded.read_bytes().split(b'\0')
    override = os.fsencode('NUMBA_CACHE_DIR=' + cache)
    if override not in entries:
        raise CommandError('Incomplete capture environment, no execution saved')
    if original is None:
        entries.remove(override)
    else:
        entries[entries.index(override)] = os.fsencode('NUMBA_CACHE_DIR=' + original)
    recorded.write_bytes(b'\0'.join(entries))


# capture the execution of commands from cde.log
def capture(args, package="cde-package"):
    _run_capture(package, args)
    validate_package(package, capture=True)
    with open(os.path.join(package, 'cde.log'), 'r+') as f:
        f.prepend_cmd(args)


# capture the execution of commands from interactive shell
def shell(env=None, package="cde-package"):
    print('Interactive capturing started; press Ctrl-D to end')
    _run_capture(package, [sciunit2.libexec.scripter.which, '-qi', 'cde.stdin'], env)
    validate_package(package, capture=True)
    print('Interactive capturing ended')
    shutil.move('cde.stdin', package)
    with open(os.path.join(package, 'cde.log')) as f:
        cd, ls = f
    with open(os.path.join(package, 'cde.log'), 'w') as f:
        f.insert(cd)
        f.printf('{0} -qi /dev/null < {1}\n',
                 ls[0], os.path.relpath('cde.stdin', cd[1]))


def verify_capture(package):
    """Opt-in because replay can repeat external side effects."""
    with tempfile.TemporaryDirectory(dir=Path(package).parent) as temp:
        copy = shutil.copytree(package, Path(temp) / 'cde-package', symlinks=True)
        validate_package(copy)
        result = subprocess.run(['/bin/sh', '-e', 'cde.log'], cwd=copy,
                                stdout=subprocess.DEVNULL)
        if result.returncode:
            raise CommandError(f'Verification replay exited with status '
                               f'{result.returncode}, no execution saved')


def repeat(pkgdir, orig, newargs):
    validate_package(pkgdir)
    if newargs:
        if not orig:
            raise CommandError(
                "interactive sciunit doesn't react to arguments")
        with Chdir(pkgdir):
            with open('cde.log') as f:
                cd, ls = f
            os.rename('cde.log', 'cde.log.1')
            with open('cde.log', 'w') as f:
                # adds the command in a comment
                f.write_cmd(orig[:1] + newargs)
                # dir to cd into for executing the commands
                f.insert(cd)
                # commands to execute with new arguments
                f.insert(ls[:1] + newargs)
    try:
        with replay_runtime(pkgdir):
            output = subprocess.check_output(['/bin/sh', '-e', 'cde.log'], cwd=pkgdir)
    except subprocess.CalledProcessError as exc:
        print(exc.output)
        return exc.returncode
    else:
        print(output.decode('utf-8'))
        return 0
