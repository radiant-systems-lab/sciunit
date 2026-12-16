"""Exercise actual PTU capture, including replay after the source tree is gone."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def run(binary, home, cwd, *args, sender=False, scratch=False):
    env = dict(HOME=str(home), PATH=os.defpath, LANG='C.UTF-8')
    if scratch:
        env.update(SCIUNIT_SCRATCH=str(home / 'disk-A'), SCIUNIT_RESULTS=str(home / 'saved'))
    if sender:
        env['EXPERIMENT_VALUE'] = 'from-capture'
    cmd = [binary, *args]
    proc = subprocess.run(cmd, env=env, cwd=cwd, capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f'{cmd} failed: {proc.stderr} {proc.stdout}')
    return proc.stdout.strip()


def check(source_cli, destination_cli):
    # PTU ignores /tmp and /var/tmp for application inputs.
    with tempfile.TemporaryDirectory(dir=Path.home()) as base:
        root = Path(base)
        a, b = root / 'author', root / 'receiver'
        src = a / 'experiment'
        src.mkdir(parents=True)
        b.mkdir()
        (src / 'data').write_text('input-314159')
        (src / 'job.sh').write_text(
            'set -eu\nread -r item < data || test -n "$item"\n'
            'echo "$EXPERIMENT_VALUE:$item" > prediction.txt\n'
            'echo "$EXPERIMENT_VALUE:$item"\n')
        expected = 'from-capture:input-314159'
        run(source_cli, a, src, 'create', 'portability', sender=True)
        actual = run(source_cli, a, src, 'exec', '/bin/sh', 'job.sh', sender=True)
        assert actual == expected, actual
        (src / 'data').write_text('wrong-input')
        same = run(source_cli, a, src, 'repeat', 'e1', scratch=True)
        assert same == expected, same
        run(source_cli, a, src, 'copy', '-n')
        archive = b / 'transfer.zip'
        shutil.copyfile(a / 'sciunit/portability.zip', archive)
        shutil.rmtree(a)
        run(destination_cli, b, b, 'open', str(archive))
        result = run(destination_cli, b, b, 'repeat', 'e1')
        assert result == expected, result
        checkout = b / 'sciunit/portability/cde-package/cde-root'
        output = checkout / src.relative_to('/') / 'prediction.txt'
        assert output.read_text().strip() == expected, output
        assert not (b / 'sciunit-results').exists()
        print(f'PASS same host + transfer: {source_cli} -> {destination_cli}')


if __name__ == '__main__':
    cli = shutil.which('sciunit')
    if not cli:
        sys.exit('Put the Sciunit executable on PATH first')
    check(cli, cli)
    if len(sys.argv) == 2:
        other = str(Path(sys.argv[1]).resolve(strict=True))
        check(cli, other)
        check(other, cli)
