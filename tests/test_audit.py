"""Capture-time checks using disposable projects outside PTU exclusions."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class Audit(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(work.cleanup)
        self.home = Path(work.name)
        self.env = dict(HOME=work.name, PATH=os.defpath, LANG='C.UTF-8',
                        PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        self.project = self.home / 'sciunit' / 'test'
        self.package = self.project / 'cde-package'
        self.call('create', 'test')

    def call(self, *args, status=0, timeout=30):
        cli = [sys.executable, '-c', 'from sciunit2.cli import main; main()']
        result = subprocess.run(cli + list(args), env=self.env, cwd=self.home,
                                capture_output=True, text=True, timeout=timeout)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stdout.strip()

    def test_mtime_and_cache_isolation(self):
        source = self.home / 'input'
        source.write_text('data')
        ns = 1700000000123456789
        os.utime(source, ns=(ns, ns))
        self.env['NUMBA_CACHE_DIR'] = str(self.home / 'warm')
        (self.home / 'warm').mkdir()
        (self.home / 'warm' / 'stale').touch()
        self.call('exec', '/bin/sh', '-c',
                  'test -d "$NUMBA_CACHE_DIR" && test ! -e "$NUMBA_CACHE_DIR/stale" && cat input')
        source.unlink()
        self.call('checkout', 'e1')
        mirrored = self.package / 'cde-root' / source.relative_to('/')
        self.assertEqual(mirrored.stat().st_mtime_ns, ns)
        recorded = (self.package / 'cde.full-environment.cde-root').read_bytes().split(b'\0')
        self.assertEqual([arg for arg in recorded if arg.startswith(b'NUMBA_CACHE_DIR=')],
                         [os.fsencode('NUMBA_CACHE_DIR=' + self.env['NUMBA_CACHE_DIR'])])
        self.assertTrue((self.home / 'warm' / 'stale').is_file())

    def test_verify_failure_never_commits(self):
        # This input is deliberately excluded and removed after its first use.
        with tempfile.TemporaryDirectory(dir='/tmp') as temp:
            ticket = Path(temp) / 'ticket'
            ticket.touch()
            self.call('exec', '--verify', '/bin/rm', str(ticket), status=1)
        self.assertFalse((self.project / 'e1.json').exists())
        self.assertEqual(self.call('exec', '--verify', '/bin/echo', 'once'), 'once')
        self.assertEqual(self.call('repeat', 'e1'), 'once')
        env = (self.package / 'cde.full-environment.cde-root').read_bytes()
        self.assertNotIn(b'NUMBA_CACHE_DIR=', env)

    def test_failed_tar_does_not_leave_a_revision(self):
        tar = self.home / 'tar'
        tar.write_text('#!/bin/sh\nprintf incomplete\nexit 2\n')
        tar.chmod(0o700)
        self.env['PATH'] = str(self.home) + ':' + os.defpath
        self.call('exec', '/bin/true', status=1)
        self.assertFalse((self.project / 'e1.json').exists())
        self.env['PATH'] = os.defpath
        self.call('exec', '/bin/echo', 'retry')
        self.assertEqual(self.call('repeat', 'e1'), 'retry')

    def test_threaded_failure_never_commits(self):
        self.call('exec', sys.executable, '-B', '-c',
                  'import threading,time,sys; '
                  'threading.Thread(target=time.sleep,args=(30,),daemon=True).start(); '
                  'sys.exit(23)', status=23)
        self.assertFalse((self.project / 'e1.json').exists())

    @unittest.skipUnless(os.environ.get('SCIUNIT_NUMBA_PYTHON'),
                         'Set SCIUNIT_NUMBA_PYTHON to an interpreter with Numba')
    def test_warm_numba_cache(self):
        python = os.environ['SCIUNIT_NUMBA_PYTHON']
        script = self.home / 'job.py'
        script.write_text('import numba as nb\n'
                          '@nb.njit((nb.optional(nb.int64), nb.int64), cache=True)\n'
                          'def f(a,b): return b+1\n'
                          'print(f(None,41))\n')
        subprocess.run([python, script], cwd=self.home, env=self.env, check=True)
        self.assertTrue(list(self.home.rglob('*.nbc')))
        self.assertEqual(self.call('exec', python, 'job.py', timeout=300), '42')
        shutil.rmtree(self.home / '__pycache__')
        script.unlink()
        self.assertEqual(self.call('repeat', 'e1', timeout=300), '42')
        for relative in ('core/boxing.py', 'core/runtime/context.py'):
            self.assertTrue(list(self.package.glob('cde-root/**/numba/' + relative)))
