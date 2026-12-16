# Sciunit portable CLI

This build keeps the version and project layout of Sciunit 6dc4a30. It adds
optional local checkouts, replay checks, project locking and faster CLI startup.
It has no dependency on a particular home directory or a TerraHydro installation.

## Installation

Use compatible **x86-64 Linux** machines. The supplied wheel uses glibc 2.34+
and the C++ runtime (GLIBCXX_3.4.22 and CXXABI_1.3.13). The CLI needs Python
3.9+ (tested with 3.11), /bin/sh, GNU tar and an executable filesystem. PTU needs
permission to trace the child process. The diff command also needs rsync.
Use a fresh environment for the CLI. Both builds have the same package version,
so pip may skip installation over an existing copy. From the download directory:

```bash
python3 -m venv "$HOME/.venvs/sciunit"
"$HOME/.venvs/sciunit/bin/python" -m pip install ./sciunit2-*.whl
export PATH="$HOME/.venvs/sciunit/bin:$PATH"
sciunit --version
```

If using the source archive instead, extract it and run
`"$HOME/.venvs/sciunit/bin/python" -m pip install .` inside the extracted
directory. Building needs CMake 3.13+, make, C and C++ compilers, Linux headers
and coreutils, plus GNU patch. Native source archives are included with checksums and upstream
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

When PTU returns a nonzero status, Sciunit reports the failure without
saving an execution or consuming an ID. Check the exit code before using the
next execution ID. A failed application may still have written files outside
the package.

For an existing project, use `sciunit open experiment` instead of create.
Use the execution ID shown by list. Substituting a different command for
/bin/echo is sufficient. For example, a configured TerraHydro checkout can use
`sciunit exec python cms.py hindcast --local --config configs/sample/cm_paths.json`.

## Capturing compiled Python functions

Use the usual `sciunit exec` command. Each audit sets `NUMBA_CACHE_DIR` to
a fresh private directory for the command and its children. This makes
Numba compile the functions it uses, allowing PTU to record dependencies
that a warm cache can hide. Compilation may increase capture time. The
user's existing cache is left in place. Sciunit restores the original
cache setting in the recorded environment and deletes the private cache.
An application that overrides this variable itself can bypass isolation.

If an older revision lacks dependencies, capture again on the source
machine with the updated build. Repeat the new execution ID normally.
Existing revisions do not gain files from a new Sciunit installation.

### Optional replay before saving

For a noninteractive command that is safe to execute twice, use
`sciunit exec --verify <executable> [args...]`. Sciunit runs the captured
command in a disposable copy before committing. A nonzero replay status
prevents the revision from being saved. Verification uses extra time and
disk space. It can repeat external effects such as network requests or
writes to excluded paths. It only checks the exit status on the capture
machine. Compare application outputs separately.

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

### Replaying an older project

Install this branch on the receiving machine. When upgrading an existing
installation with the same version, use
`python -m pip install --force-reinstall --no-deps ./sciunit2-*.whl` in
the CLI environment if the dependencies are already installed.

For recognized older Linux x86-64 PTU v1 packages, `repeat` and `given` use
the installed runtime temporarily in the checkout. Sciunit restores the
embedded executable when replay returns. New captures include the corrected
runtime. The original ZIP and saved revision stay unchanged. Running
`cde.log` directly bypasses the compatibility step.

For programs that rename a directory of results, older captures may have
stored the tracked files under an intermediate name. Compare the contents
of the corresponding result trees. Recapture with this build to record
the corrected directory layout. See the [technical report](issues-and-fixes.md).

## Choosing storage on each host

By default, `sciunit repeat` and `sciunit checkout` expand the package in
`~/sciunit/<project>/cde-package/`. Replay outputs appear under `cde-root/`
at the recorded paths. For instance, a command that wrote `/home/user/job/out.txt`
will write `~/sciunit/<project>/cde-package/cde-root/home/user/job/out.txt`
during replay. A new checkout or repeat replaces this working tree. Use
`sciunit commit` to save changes as a revision before replacing the tree.

All settings below are optional. Use absolute paths for storage locations
and keep them consistent across commands on the same machine.

| Variable | Default | Purpose |
|---|---|---|
| SCIUNIT_HOME | ~/sciunit | Project database, recorded packages and default checkout |
| SCIUNIT_SCRATCH | Unset | Move expanded checkouts to a local disk and use it for capture |
| SCIUNIT_RESULTS | Unset | Save an extra copy of replay outputs under this directory |

* Capture uses the system temporary directory by default, falling back to
  `~/.cache/sciunit` if needed. PTU ignores /tmp as an input location, but
  Sciunit can use it as staging storage. Sciunit cleans the temporary capture
  directory on normal completion and handled errors.
* For faster replay on network filesystems, set `SCIUNIT_SCRATCH` to a writable
  directory on an executable local filesystem with space for the expanded
  package or two packages for diff. This moves the working tree for checkout,
  repeat, export, given and commit to the printed local path. Diff uses
  temporary directories there instead of the project's `Diff` folder. Commit
  changes before switching storage or recycling the machine.
* Only when `SCIUNIT_RESULTS` is set, repeat prints a unique results path
  and copies new or modified regular files,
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
