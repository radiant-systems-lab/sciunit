"""Regression checks for excluded cwd, legacy replay and overlapping writers."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from sciunit2 import core
from sciunit2.exceptions import CommandError
from sciunit2.records import ExecutionManager
from sciunit2.validation import check_source, validate_package


@contextmanager
def directory(path):
    previous = Path.cwd()
    try:
        os.chdir(path)
        yield
    finally:
        os.chdir(previous)


class Packages(unittest.TestCase):
    def test_excluded_before_launch(self):
        for base in ('/tmp', '/var/tmp'):
            with self.subTest(base=base), tempfile.TemporaryDirectory(dir=base) as d:
                with directory(d):
                    for exe in ('/bin/echo', 'pwd'):
                        with self.assertRaises(CommandError) as err:
                            check_source(exe)
                        self.assertIn(d, str(err.exception))

    def test_custom_rules(self):
        with tempfile.TemporaryDirectory() as d, directory(d):
            options = Path('cde.options')
            options.write_text('ignore_prefix=' + d + '/\n')
            with self.assertRaises(CommandError):
                check_source('echo')
            options.write_text(f'ignore_prefix={d}/\nredirect_prefix={d}/\n')
            check_source('echo')

    def test_legacy_missing_directory_does_not_execute(self):
        with tempfile.TemporaryDirectory() as d:
            pkg = Path(d)
            (pkg / 'cde-root').mkdir()
            (pkg / 'cde.log').write_text("cd 'cde-root/absent'\n./pwd.cde\n")
            fallback = pkg / 'pwd.cde'
            fallback.write_text('#!/bin/sh\ntouch SHOULD_NOT_RUN\n')
            fallback.chmod(0o700)
            with self.assertRaisesRegex(CommandError, 'absent'):
                core.repeat(d, ['pwd'], [])
            self.assertFalse((pkg / 'SHOULD_NOT_RUN').exists())

    def test_launcher_and_runtime_required_before_commit(self):
        with tempfile.TemporaryDirectory() as d:
            pkg = Path(d)
            cwd = pkg / 'cde-root' / 'my experiment'
            cwd.mkdir(parents=True)
            (pkg / 'cde.log').write_text("cd 'cde-root/my experiment'\n./pwd.cde\n")
            with self.assertRaisesRegex(CommandError, 'pwd.cde'):
                validate_package(pkg, capture=True)
            exe = cwd / 'pwd.cde'
            exe.touch(mode=0o700)
            with self.assertRaisesRegex(CommandError, 'cde-exec'):
                validate_package(pkg, capture=True)

    def test_cd_fails_even_after_validation(self):
        with tempfile.TemporaryDirectory() as d:
            pkg = Path(d)
            (pkg / 'cde.log').write_text("cd 'cde-root/gone'\ntouch SHOULD_NOT_RUN\n")
            with patch.object(core, 'validate_package'):
                self.assertNotEqual(core.repeat(d, ['pwd'], []), 0)
            self.assertFalse((pkg / 'SHOULD_NOT_RUN').exists())


class Writers(unittest.TestCase):
    def test_busy_then_retry(self):
        with tempfile.TemporaryDirectory() as project:
            with ExecutionManager(project).exclusive() as first:
                self.assertEqual(first.add(['one']), 'e1')
                with self.assertRaisesRegex(CommandError, 'busy'):
                    with ExecutionManager(project).exclusive():
                        self.fail('Both writers acquired the project')
                first.commit(1)
            with ExecutionManager(project).exclusive() as second:
                self.assertEqual(second.add(['two']), 'e2')
                second.commit(2)

    def test_independent_processes_distinct_scratch(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as project:
            env = dict(HOME=project, PATH=os.defpath, LANG='C.UTF-8',
                       PYTHONPATH=str(Path(__file__).resolve().parents[1]))
            cli = [sys.executable, '-c', 'from sciunit2.cli import main;main()']
            def call(*args):
                return subprocess.run(cli + list(args), cwd=project, text=True,
                                      capture_output=True, env=env, timeout=30)
            self.assertEqual(call('create', 'shared').returncode, 0)
            with tempfile.TemporaryDirectory() as tmp:
                env['SCIUNIT_SCRATCH'] = str(Path(tmp) / 'second')
                first_env = dict(env, SCIUNIT_SCRATCH=str(Path(tmp) / 'first'))
                with subprocess.Popen(cli + ['exec', '/bin/sh', '-c',
                                       'touch ready; while [ ! -f resume ]; do sleep 0.05; done'],
                                      cwd=project, env=first_env, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True) as first:
                    try:
                        for _ in range(200):
                            if (Path(project) / 'ready').exists() or first.poll() is not None:
                                break
                            time.sleep(0.05)
                        self.assertTrue((Path(project) / 'ready').exists())
                        second = call('exec', '/bin/echo', 'second')
                        self.assertNotEqual(second.returncode, 0)
                        self.assertIn('project busy', second.stderr)
                    finally:
                        (Path(project) / 'resume').touch()
                        out, err = first.communicate(timeout=30)
                    self.assertEqual(first.returncode, 0, err)
                retry = call('exec', '/bin/echo', 'second')
                self.assertEqual(retry.returncode, 0, retry.stderr)
                self.assertEqual(retry.stdout.strip(), 'second')
                self.assertNotIn('Local capture:', retry.stderr)
                self.assertNotIn(env['SCIUNIT_SCRATCH'], retry.stderr)
                self.assertEqual(call('repeat', 'e2').stdout.strip(), 'second')
                self.assertEqual([line.split()[0] for line in call('list').stdout.splitlines()],
                                 ['e1', 'e2'])
