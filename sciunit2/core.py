
from sciunit2.exceptions import CommandError
from sciunit2.util import Chdir
from sciunit2.cdelog import open
import sciunit2.libexec
from sciunit2.validation import validate_package

import os
import shutil
import subprocess


# capture the execution of commands from cde.log
def capture(args, package="cde-package"):
    sciunit2.libexec.ptu(['-o', package, *args]).wait()
    validate_package(package, capture=True)
    with open(os.path.join(package, 'cde.log'), 'r+') as f:
        f.prepend_cmd(args)


# capture the execution of commands from interactive shell
def shell(env=None, package="cde-package"):
    print('Interactive capturing started; press Ctrl-D to end')
    sciunit2.libexec.ptu(['-o', package, sciunit2.libexec.scripter.which,
                          '-qi', 'cde.stdin'], env=env).wait()
    validate_package(package, capture=True)
    print('Interactive capturing ended')
    shutil.move('cde.stdin', package)
    with open(os.path.join(package, 'cde.log')) as f:
        cd, ls = f
    with open(os.path.join(package, 'cde.log'), 'w') as f:
        f.insert(cd)
        f.printf('{0} -qi /dev/null < {1}\n',
                 ls[0], os.path.relpath('cde.stdin', cd[1]))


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
        output = subprocess.check_output(['/bin/sh', '-e', 'cde.log'], cwd=pkgdir)
    except subprocess.CalledProcessError as exc:
        print(exc.output)
        return exc.returncode
    else:
        print(output.decode('utf-8'))
        return 0
