import builtins
import shutil

from sciunit2.exceptions import CommandError
import sciunit2.version_control
import sciunit2.records

import os
import shutil
import re
import shlex
import errno
from urllib.parse import urlparse
import urllib.error


# acts like mkdir -p. Creates the complete
# directory tree if it does not exist.
# removes existing dir if overwrite=True
def _mkdir_p(path, overwrite=False):
    try:
        if overwrite:
            if os.path.exists(path):
                shutil.rmtree(path)
        os.makedirs(path)
        return True
    except OSError as exc:
        if exc.errno == errno.EEXIST and os.path.isdir(path):
            return False
        else:
            raise


def _checkdir_p(path):
    return os.path.isdir(path)


def _try_rename(from_):
    def _inner(to):
        try:
            os.rename(from_, to)
            return True
        except OSError as exc:
            if exc.errno == errno.ENOTEMPTY:
                return False
            else:
                raise

    return _inner


# checks if 's' is a valid dir name
def _is_path_component(s):
    return re.match(r'^[\w -]+$', s)


def location_for(name):
    base = os.path.expanduser(os.environ.get('SCIUNIT_HOME') or '~/sciunit')
    if not os.path.isabs(base):
        raise CommandError('SCIUNIT_HOME must be an absolute path')
    return os.path.join(base, name)


def create(name, overwrite=False):
    _create(name, _mkdir_p, overwrite)


def delete(name):
    _delete(name, _checkdir_p)


def rename(name):
    _create(name, _try_rename(at()))


# creates the given folder if does not exist
def _create(name, by, overwrite=False):
    if not _is_path_component(name):
        raise CommandError('%r contains disallowed characters' % name)
    _dir = location_for(name)
    if overwrite:
        ret = by(_dir, overwrite)
    else:
        ret = by(_dir)
    if not ret:
        raise CommandError('directory %s already exists' %
                           shlex.quote(location_for(name)))


# checks if the given folder exists
def _delete(name, by):
    if not by(location_for(name)):
        raise CommandError(
            'directory %s does not exists for delete operation' %
            shlex.quote(
                location_for(name)))


# opens a sciunit container already created
def open(s):
    from sciunit2 import archiver
    _mkdir_p(location_for(''))  # makes sure that sciunit/ is present
    try:
        if urlparse(s).scheme:
            from sciunit2 import wget
            p = _extract(wget.fetch(s, location_for('wget-tmp')))
        elif s.endswith('.zip'):
            p = _extract(s)
        elif _is_path_component(s):
            p = location_for(s)
            if not os.path.isdir(p):
                raise CommandError('sciunit %r not found' % s)
        else:
            raise CommandError('unrecognized source')

    except archiver.BadZipfile as exc:
        raise CommandError(exc)

    except urllib.error.HTTPError as exc:
        raise CommandError('%d %s' % (exc.code, exc.msg))

    else:
        _save_opened(p)
        return p


def close(s):
    from sciunit2 import archiver
    try:
        p = location_for(s)
        shutil.rmtree(location_for(s))
    except archiver.BadZipfile as exc:
        raise CommandError(exc)

    except urllib.error.HTTPError as exc:
        raise CommandError('%d %s' % (exc.code, exc.msg))

    else:
        _remove_opened(p)
        return p


def _save_opened(path):
    with builtins.open(location_for('.activated'), 'w') as f:
        print(path, file=f)


def _remove_opened(path):
    with builtins.open(location_for('.activated')) as active:
        lines = active.readlines()
    index = lines.index(path + '\n')
    del lines[index]
    with builtins.open(location_for('.activated'), 'w+') as f:
        for line in lines:
            print(line, file=f)


# extracts contents of zip file 'fn' and
# returns in a dir
def _extract(fn):
    from sciunit2 import archiver
    return archiver.extract(fn, _is_path_component, location_for)


# returns the location of .activated file in ~/sciunit
# .activated file contains the name of the currently
# active sciunit project
def at():
    try:
        with builtins.open(location_for('.activated')) as f:
            ln = f.readline()
            assert ln.endswith('\n')
            p = ln[:-1]
            os.stat(p)
            return p

    except (OSError, IOError):
        raise CommandError('no opened sciunit')


def current():
    p = at()  # returns directory of the active sciunit project
    return (sciunit2.records.ExecutionManager(p),
            sciunit2.version_control.Vvpkg(p))


def creat_Diff_repo():
    p = at()
    p = os.path.join(p, 'Diff')
    _mkdir_p(p)
    return p


def project(p):
    return _remove_prefix_if_present(p, location_for(''))


def _remove_prefix_if_present(s, prefix):
    return s[len(prefix):] if s.startswith(prefix) else s
