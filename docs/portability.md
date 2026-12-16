# Sciunit portable CLI

This build is based on Sciunit 6dc4a30. It uses the original project format and
adds host-local work areas, replay checks, project locking and faster CLI startup.
It has no dependency on a particular home directory or a TerraHydro installation.

## Installation

Use compatible **x86-64 Linux** machines. The supplied wheel uses glibc 2.34+
and the C++ runtime (GLIBCXX_3.4.22 and CXXABI_1.3.13). The CLI needs Python
3.9+ (tested with 3.11), /bin/sh, tar and an executable filesystem. PTU needs
permission to trace the child process. The diff command also needs rsync.
Use a separate environment for the CLI. On each machine, from the download directory:

```bash
python3 -m venv "$HOME/.venvs/sciunit"
"$HOME/.venvs/sciunit/bin/python" -m pip install ./sciunit2-*.whl
export PATH="$HOME/.venvs/sciunit/bin:$PATH"
sciunit --version
```

If using the source archive instead, extract it and run
`"$HOME/.venvs/sciunit/bin/python" -m pip install .` inside the extracted
directory. Building needs CMake 3.13+, make, C and C++ compilers, Linux headers
and coreutils. Native source archives are included with checksums and upstream
revisions in CMakeLists.txt. Building the CLI locally does not rebuild the
executables inside an existing capture. Python installation may need package
index access. Packages installed in the CLI environment can differ from those
used by the application being recorded. For the latter, activate the desired
application environment first and then prepend the CLI bin directory or invoke
the CLI by absolute path.

## Capture and repeat on the same machine

Run from a regular application directory, outside PTU exclusions such as /tmp
and /var/tmp. Keep program inputs and scripts outside excluded paths as well.
Use the application's absolute interpreter path to select a specific runtime.

```bash
sciunit create experiment
sciunit exec /bin/echo hello
sciunit list
sciunit repeat e1
```

For an existing project, use `sciunit open experiment` instead of create.
Use the execution ID shown by list. Substituting a different command for
/bin/echo is sufficient. For example, a configured TerraHydro checkout can use
`sciunit exec python cms.py hindcast --local --config configs/sample/cm_paths.json`.

## Transfer a capture to a compatible machine

On A, with the desired project open, create a local ZIP. This command has no
upload step. Back up a previous ZIP of the same name before replacing it.

```bash
sciunit copy -n
cd "${SCIUNIT_HOME:-$HOME/sciunit}"
sha256sum experiment.zip > experiment.zip.sha256
```

Transfer the ZIP and checksum via a trusted channel. Treat archives as sensitive
executable content. PTU can record environment variables, file contents and
credentials. Use a clean capture environment and review before sharing.

On B, install Sciunit, enter the directory containing the transferred files and run:

```bash
sha256sum -c experiment.zip.sha256
sciunit open "$PWD/experiment.zip"
sciunit list
sciunit repeat e1
```

Open selects the imported project. There is no need to transfer the original
machine's scratch files or .activated file. The same steps apply to project1.zip.
Only replay trusted projects. The CLI does not provide a security sandbox.
Executables, CPU instructions, kernel features and host libraries must be
compatible. Network services, devices, excluded files and resources that the
recorded execution never accessed may still be needed on B. Replay cannot
restore files missing from an older capture.

## Choosing storage on each host

The defaults work without setting environment variables. Use absolute paths
for storage locations, and keep them consistent across commands on the same machine.

| Variable | Default | Purpose |
|---|---|---|
| SCIUNIT_HOME | ~/sciunit | Persistent project database and recorded packages |
| SCIUNIT_SCRATCH | Python temporary directory, falling back to ~/.cache/sciunit if unsuitable | Writable local execution storage |
| SCIUNIT_RESULTS | ~/sciunit-results | Persistent replay output copies |

* Keep the scratch drive executable and large enough for the expanded package
  or two packages for diff. PTU ignores /tmp as an input location, but Sciunit
  can use it as staging storage. A failed capture may leave diagnostic files in
  the printed scratch directory.
* Checkout, repeat, export, given and diff use local staging. The most recent
  checkout remains local for commit. Run `sciunit commit` before another checkout,
  before changing scratch directories, or before recycling the machine if you
  need the full modified tree. Use the same CLI for checkout and commit.
* Repeat prints a unique results path. It saves new or modified regular files,
  and the captured working directory's outputs and logs trees by default.
  Set `SCIUNIT_RESULT_DIRS` to a colon-separated list of relative paths to
  retain other complete trees, or set it to an empty string for changes only. Paths under
  that folder mirror the original absolute paths. This copy excludes symlinks,
  deleted files and changes outside the captured root. It is not a full snapshot.
* The project lock coordinates updated clients on filesystems that support
  coherent flock and SQLite locking. A conflicting writer gets a busy error.
  Retry after the operation finishes. For independent machines transfer a
  finished archive. Avoid concurrent writes by older clients or over filesystems
  without working locks. The lock file is excluded from ZIP exports.
* Standard projects and deduplicated archives remain persistent. Faster ZIP
  compression may increase file size. External services and CPU time still
  affect performance.

## Checks

From the source directory after installation, with the installed CLI on PATH:

```bash
python -m unittest discover -s tests -v
python tests/portability.py
bash smoke-test.sh
```

Use the CLI environment's Python for the unit tests. Place HOME outside
excluded paths. An optional original executable path on the portability
test command line tests interoperability in both directions. That test
changes the input after capture, replays locally, then deletes the disposable
sender directory before importing the ZIP into a fresh environment. A true
two-host check still requires transferring the ZIP and running the recipient
commands on the second host.
