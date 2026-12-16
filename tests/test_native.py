"""End-to-end PTU regressions with disposable programs and no model dependencies."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

from sciunit2.libexec import ptu
from sciunit2.runtime import replay_runtime


class Native(unittest.TestCase):
    def setUp(self):
        # Application inputs under /tmp are excluded by PTU.
        work = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.package = self.root / 'cde-package'
        self.mirror = self.package / 'cde-root' / self.root.relative_to('/')
        self.env = dict(HOME=str(self.root), PATH=os.defpath)

    def run_program(self, *args, replay=False):
        return subprocess.check_output(args, env=self.env, text=True, timeout=30,
                                       cwd=self.package if replay else self.root).strip()

    def capture(self, *args):
        return self.run_program(ptu.which, '-o', self.package, *args)

    def replay(self):
        return self.run_program('/bin/sh', '-e', 'cde.log', replay=True)

    def compile(self, source, output, *args):
        subprocess.run(['cc', '-x', 'c', '-', *args, '-o', output], cwd=self.root,
                       input=source, text=True, check=True)

    def test_loader_without_original_paths(self):
        app = self.root / 'app'
        (app / 'lib').mkdir(parents=True)
        self.compile('int first(void) {return 10;}', 'app/libfirst.so', '-fPIC', '-shared')
        self.compile('int second(void) {return 32;}', 'app/lib/libsecond.so', '-fPIC', '-shared')
        self.compile("""
            #include <stdio.h>
            #include <sys/stat.h>
            int first(void), second(void);
            int main(void) {
                struct stat st;
                if (fstat(1, &st)) return 1;
                printf("%d", first() + second());
            }
        """, 'app/test', '-Lapp', '-Lapp/lib', '-lfirst', '-lsecond',
                     '-Wl,-rpath,$ORIGIN/lib:$ORIGIN')
        self.assertEqual(self.capture(app / 'test'), '42')
        shutil.rmtree(app)
        self.assertEqual(self.replay(), '42')

    def test_rename_tree(self):
        self.compile("""
            #include <fcntl.h>
            #include <stdio.h>
            #include <sys/stat.h>
            #include <unistd.h>
            int main(void) {
                // A repeat starts with the previous result in the checkout.
                unlink("final/finished/value");
                rmdir("final/finished");
                rmdir("final");
                mkdir("left", 0700);
                mkdir("right", 0700);
                int a = open("left", O_DIRECTORY), b = open("right", O_DIRECTORY);
                if (a < 0 || b < 0 || mkdirat(a, "stage", 0700)) return 1;
                FILE *f = fopen("left/stage/tmp", "w");
                if (!f) return 2;
                fputs("data", f);
                fclose(f);
                if (rename("left/stage/tmp", "left/stage/value")) return 3;
                if (!renameat(a, "stage", b, "missing/dir")) return 4;
                if (mkdirat(b, "unused", 0700) || unlinkat(b, "unused", AT_REMOVEDIR))
                    return 5;
                if (renameat(a, "stage", b, "finished")) return 6;
                return rename("right", "final") != 0;
            }
        """, 'writer')
        self.capture(self.root / 'writer')
        self.assertFalse((self.mirror / 'left/stage').exists())
        self.assertFalse((self.mirror / 'right').exists())
        self.assertFalse((self.mirror / 'final/unused').exists())
        result = self.mirror / 'final/finished/value'
        self.assertEqual(result.read_text(), 'data')
        result.write_text('old')
        self.replay()
        self.assertEqual(result.read_text(), 'data')

    def test_python_zoneinfo(self):
        prefix = self.root / 'prefix'
        zones = prefix / 'share/zoneinfo'
        zones.mkdir(parents=True)
        (zones / 'sample').write_text('data\n')
        python = prefix / 'bin/python3.12'
        python.parent.mkdir()
        shutil.copy2('/bin/sh', python)
        self.capture(python, '-c', 'read line < "$1"; echo "$PYTHONTZPATH"', 'sh',
                     zones / 'sample')
        self.assertEqual(self.replay().split(':')[0], str(zones))

    def test_explicit_zoneinfo(self):
        self.env['PYTHONTZPATH'] = '/explicit'
        python = self.root / 'bin/python'
        python.parent.mkdir()
        shutil.copy2('/bin/sh', python)
        zones = self.root / 'share/zoneinfo'
        zones.mkdir(parents=True)
        self.capture(python, '-c', 'cd "$1"; echo "$PYTHONTZPATH"', 'sh', zones)
        self.assertEqual(self.replay(), '/explicit')

    def test_runtime_restored_on_error(self):
        self.capture('/bin/echo', 'ok')
        runtime = self.package / 'cde-exec'
        current = runtime.read_bytes()
        # Simulate the old filter without running a modified executable.
        legacy = current.replace(b',newfstatat', b'\0' * len(b',newfstatat'))
        self.assertNotEqual(current, legacy)
        runtime.write_bytes(legacy)
        with self.assertRaisesRegex(RuntimeError, 'interrupted'):
            with replay_runtime(self.package):
                self.assertEqual(runtime.read_bytes(), current)
                raise RuntimeError('interrupted')
        self.assertEqual(runtime.read_bytes(), legacy)
        runtime.write_bytes(b'custom')
        with replay_runtime(self.package):
            self.assertEqual(runtime.read_bytes(), b'custom')
