"""Validate the launch path PTU records, including packages from older releases."""
import os
from pathlib import Path
import shlex

from sciunit2.exceptions import CommandError


def _excluded(path, options):
    # In PTU a redirect wins over a global ignore regardless of rule order.
    # Process-specific ignores don't apply when PTU creates the launcher.
    denied = False
    for line in options:
        key, _, value = line.strip().partition('=')
        if not value:
            continue
        action, _, kind = key.partition('_')
        if ((kind == 'prefix' and path.startswith(value)) or
                (kind == 'exact' and path == value) or
                (kind == 'substr' and value in path)):
            if action == 'redirect':
                return False
            if action == 'ignore':
                denied = True
    return denied


def check_source(executable):
    cwd = Path.cwd()
    launcher = str(cwd / (Path(executable).name + '.cde'))
    options = cwd / 'cde.options'
    # Fail before executing a job in PTU's default temporary exclusions.
    # Verify the generated package separately for custom rules and PTU versions.
    if options.exists():
        rules = options.read_text().splitlines()
    else:
        rules = ['ignore_prefix=/tmp/', 'ignore_prefix=/var/tmp/']
    if _excluded(launcher, rules):
        raise CommandError(f'PTU excludes the launcher in {cwd}. '
                           'Run capture from a non-excluded directory.')


def validate_package(package, *, capture=False):
    package = Path(package)
    root = package / 'cde-root'
    try:
        with (package / 'cde.log').open() as stream:
            commands = (ln.strip() for ln in stream if ln.strip() and not ln.lstrip().startswith('#'))
            cd = shlex.split(next(commands))
            # Only the first word is needed. Arguments can span lines.
            lexer = shlex.shlex(next(commands), posix=True)
            lexer.whitespace_split = True
            launcher = next(lexer)
    except (OSError, StopIteration, ValueError) as exc:
        raise CommandError(f'Cannot read the recorded command in {package}/cde.log') from exc
    if len(cd) < 2 or cd[0] != 'cd' or not cd[1].startswith('cde-root/'):
        raise CommandError(f'Invalid recorded working directory in {package}/cde.log')
    cwd = package / cd[1]
    if root.is_symlink() or not cwd.resolve().is_relative_to(root.resolve()):
        raise CommandError(f'Working directory outside the package: {cwd}')
    if not cwd.is_dir():
        raise CommandError(f'Missing captured working directory: {cwd}. '
                           'Capture again from a non-excluded directory.')
    if not launcher.startswith('./') or '/' in launcher[2:] or not launcher.endswith('.cde'):
        raise CommandError(f'Invalid recorded launcher: {launcher}')
    script = cwd / launcher
    if capture:
        options = package / 'cde.options'
        path = '/' + str(script.relative_to(root))
        if options.exists() and _excluded(path, options.read_text().splitlines()):
            raise CommandError(f'PTU excluded {path}. Capture from a non-excluded directory.')
    for item in (script, package / 'cde-exec'):
        if not item.is_file() or not os.access(item, os.X_OK):
            raise CommandError(f'Missing or non-executable replay file: {item}')
    return cwd
