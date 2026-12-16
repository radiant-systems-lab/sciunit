
from sciunit2.exceptions import CommandLineError, CommandError

import sys
from getopt import getopt, GetoptError
from io import StringIO
import textwrap
import os
import platform

from importlib import import_module

_COMMANDS = {
    'create': ('create', 'CreateCommand'),
    'open': ('open', 'OpenCommand'),
    'exec': ('exec_', 'ExecCommand'),
    'repeat': ('repeat', 'RepeatCommand'),
    'list': ('list', 'ListCommand'),
    'show': ('show', 'ShowCommand'),
    'given': ('given', 'GivenCommand'),
    'commit': ('commit', 'CommitCommand'),
    'rm': ('rm', 'RmCommand'),
    'sort': ('sort', 'SortCommand'),
    'push': ('push', 'PushCommand'),
    'copy': ('copy', 'CopyCommand'),
    'post-install': ('post_install', 'PostInstallCommand'),
    'diff': ('diff', 'DiffCommand'),
    'remove': ('remove', 'RemoveCommand'),
    'export': ('export', 'ExportCommand'),
    'checkout': ('checkout', 'CheckoutCommand'),
}


def command_class(name):
    module, cls = _COMMANDS[name]
    return getattr(import_module('sciunit2.command.' + module), cls)


def short_usage(out):
    out.write("usage: sciunit [--version] [--help]\n"
              "       sciunit <command> [<args...>]\n")


def subcommand_usage(out, cmds):
    buf = StringIO()
    for cmd in cmds:
        for ln in cmd.usage:
            msgs = textwrap.wrap(ln[1], 49)
            if len(ln[0]) > 18:
                buf.write("  sciunit %s\n" % ln[0])
            else:
                buf.write("  sciunit %-18s  %s\n" % (ln[0], msgs[0]))
                msgs.pop(0)
            for t in msgs:
                buf.write("                              %s\n" % t)
    out.write(buf.getvalue())


def err1(msg):
    sys.stderr.write("sciunit: %s\n" % (msg,))


def err2(msg1, msg2):
    sys.stderr.write("sciunit: %s: %s\n" % (msg1, msg2))


def main():
    try:
        _main(sys.argv[1:])
    except CommandLineError:
        short_usage(sys.stderr)
        sys.exit(2)
    except GetoptError as exc:
        err1(exc.msg)
        short_usage(sys.stderr)
        sys.exit(2)
    except EnvironmentError as exc:
        if hasattr(exc, 'filename') and exc.filename is not None:
            err2(exc.filename, exc.strerror)
        else:  # pragma: no cover
            err1(exc.strerror)
        sys.exit(1)


def _main(args):
    if not platform.system().startswith('Linux'):
        err1('Platform is not supported')
        sys.exit(1)

    optlist, args = getopt(args, '', ['help', 'version', 'root='])
    if optlist:
        op, v = optlist[0]
        if op == '--help':
            short_usage(sys.stdout)
            print()
            subcommand_usage(sys.stdout, [command_class(k)() for k in _COMMANDS])
            return
        elif op == '--version':
            from sciunit2 import __version__
            print(__version__)
            return
        elif op == '--root':  # pragma: no cover
            import sciunit2.workspace
            sciunit2.workspace.location_for = lambda p: os.path.join(v, p)

    if args:
        if args[0] not in _COMMANDS:
            raise GetoptError('subcommand %r unrecognized' % args[0])
        cmd = command_class(args[0])()
        try:
            r = cmd.run(args[1:])
            if r is not None:
                sys.stderr.write(cmd.note(r))
        except CommandLineError:
            subcommand_usage(sys.stderr, [cmd])
            sys.exit(2)
        except GetoptError as exc:
            err2(cmd.name, exc.msg)
            sys.exit(2)
        except CommandError as exc:
            err2(cmd.name, exc)
            sys.exit(1)
        except EOFError:
            err1("End of file error!")
    else:
        raise CommandLineError
