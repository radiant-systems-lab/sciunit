# Sciunit issues and fixes on NASA-TERRAHYDRO

This report compares the branch with [master at 6dc4a30](https://github.com/radiant-systems-lab/sciunit/tree/6dc4a30).
The changes apply to Sciunit commands across projects. TerraHydro was one
workload used for validation. No TerraHydro installation or fixed workspace
path is required.

The branch keeps the original CLI version `0.4.post164.dev115100208` and
the default project layout under `~/sciunit/`. Use `git rev-parse HEAD` to
identify the source revision. For installation, configuration and transfer
steps, see the [replay guide](portability.md).

## Three reported failures

| Symptom on the baseline | Behavior on this branch | What to do |
|---|---|---|
| Capture succeeded in an excluded directory, then replay of `echo` failed with status 127. | Sciunit checks the launch path before execution and validates the generated package before saving a revision. | Move the source and required inputs outside the exclusions and capture again. |
| Replay of `pwd` printed a directory error followed by `/` and exited with status 0. | A missing recorded directory or launcher stops replay. A failed directory change in the replay script also stops the shell. | Check the path in the error. Recapture if the package is incomplete. |
| Two writers could both pick `e1`, causing a SQLite uniqueness error at commit. | A conflicting writer receives a busy error. After the active writer finishes, a retry can allocate the next ID. | Wait for the active operation to finish and retry. |

### 1. PTU could omit the working directory and launcher

PTU packages an executable and a separate launcher in the recorded working
directory. With the default exclusions, running `sciunit exec /bin/echo hello`
from a subdirectory of `/tmp` or `/var/tmp` could print `hello` and leave the
binary in the package while omitting `echo.cde`. The recorded command still
referred to that launcher.

* [exec](../sciunit2/command/exec_/__init__.py) checks the expected launcher
  before starting a normal or interactive capture. It reads a local
  `cde.options` when present and otherwise checks the default temporary paths.
* [Validation](../sciunit2/validation.py) handles exact, prefix and substring
  rules, including redirect precedence. After capture it checks the generated
  options and reads the launch instructions in `cde.log`.
* [Core](../sciunit2/core.py) and the [commit path](../sciunit2/command/mixin.py)
  check that the working directory resolves inside `cde-root`, the recorded
  launcher is present and executable, and the package contains an executable
  `cde-exec`. An invalid package is rejected before check-in.

A rule discovered only after execution may leave application side effects.
These checks cover launch requirements. They cannot establish that every
application input or external dependency was captured. Moving an incomplete
ZIP cannot recover omitted files. Temporary space remains usable for internal
capture storage even when PTU excludes it as an application source.

### 2. A failed directory change could masquerade as a successful replay

The original replay shell continued after a failed `cd`. A successful final
command could then hide the failure. [Replay](../sciunit2/core.py) validates
the package before running it, including when opening older captures. It runs
`/bin/sh -e cde.log` so a failed directory change also stops execution if the
directory disappears after validation. The CLI propagates a nonzero exit.
The regression tests include a marker command to detect accidental execution.

### 3. Overlapping writers could allocate the same revision

The old lock contexts closed connections without acquiring a lock. Writers
read the maximum revision ID before inserting the next row. Two independent
connections could therefore choose the same ID. The original reproduction
demonstrated a metadata collision. It did not establish package corruption.

* [ExecutionManager](../sciunit2/records.py) uses a nonblocking shared or
  exclusive file lock on the persistent project's `.sciunit.lock`. Writers
  using different scratch directories still coordinate on the same file.
* The writer holds the lock through ID selection, package check-in and
  metadata commit. SQLite `BEGIN IMMEDIATE` reserves the database writer
  before ID selection, including for direct metadata callers.
* [given](../sciunit2/command/given.py) keeps one lock from checkout through
  replay and commit. Readers such as `list` and `show` use shared locks.
  ZIP creation omits the local lock file.

Shared storage must support coherent file and SQLite locks. Avoid mixed
writers using older clients that ignore the file lock. For independent
machines, transfer a finished ZIP. Locking does not make the archive and
SQLite database a single crash-atomic transaction.

## Other changes and trade-offs

| Area | Change and effect |
|---|---|
| Capture and checkout | PTU writes into a separate temporary directory for each capture. Sciunit avoids a system-wide filesystem flush and checks available space before checkout. Extraction checks the exit status of both the archive reader and tar. |
| Default storage | `repeat` and `checkout` use `~/sciunit/<project>/cde-package/`. Results appear under `cde-root/` at their recorded paths. A new checkout can replace the working tree. Run `sciunit commit` first to keep it as a revision. Comparisons use the project's `Diff/` directory. |
| Network filesystems | Expanding many small files on NFS can still be slow. Set `SCIUNIT_SCRATCH` to a writable, executable local directory to move expanded trees off shared storage. Keep the same setting through commit. The project database and deduplicated archive stay in the project. |
| Optional storage | `SCIUNIT_HOME` selects a different project root. Only an explicit `SCIUNIT_RESULTS` requests extra replay copies. `SCIUNIT_RESULT_DIRS` selects complete output trees for those copies. No separate results folder is created by default. |
| CLI and ZIP creation | Load commands and remote-service dependencies on demand. ZIP writing uses 1 MiB buffers and DEFLATE level 1. Lower compression can increase archive size. Local `copy -n` does not upload. |
| Command behavior | `export` copies from the validated recorded working directory, removing the assumption that it lives under `/home/<user>`. Invalid `given` options return usage status 2 even if no files match. The SQLite backend reports that `sort` is unsupported. |
| Build | [CMake](../CMakeLists.txt) verifies bundled sources for PTU `c67135b`, scripter `fca9454` and vvpkg `64f496f` using SHA-256. The build no longer sets a Git identity or runs the native vvpkg test step. Python uses standard-library replacements for two backports. [Packaging](../setup.py) targets Linux x86-64 with Python 3.9 or later. |

## Validation and reproduction

The checks below ran on Linux x86-64 with Python 3.11. The final default
layout was tested at `3e3f141`. The changes after that revision in this
report's commit are documentation and its inclusion in the source distribution.

| Check | Result |
|---|---|
| Targeted Python tests | 25 passed, including seven [regression tests](../tests/test_regressions.py) for exclusions, invalid launch paths, failed directory changes and overlapping writers. |
| [CLI smoke test](../smoke-test.sh) | Passed with the workspace CLI and an installed wheel. Covered capture, checkout, repeat, commit, diff, local ZIP creation, import, revision removal and default folders. |
| [Transfer test](../tests/portability.py) | Passed from branch to branch and in both directions between the branch and original CLI. The test changed the original input, replayed, removed the sender directory, imported the ZIP under a different home and checked output contents and path. |
| TerraHydro hindcast | An existing capture replayed in an isolated environment on the same host during development. The final layout change still needs a fresh full hindcast capture and replay. |

To repeat the CLI checks, install this branch in a fresh environment and put
its executable first on PATH. Both builds report the same version. Use a
writable home outside PTU exclusions and install `rsync` for the diff test.
Run from the repository root.

```bash
command -v sciunit
sciunit --version
bash smoke-test.sh
python tests/portability.py
```

For an interoperability check, pass the absolute path of the original
executable as the final argument to `python tests/portability.py`. The test
uses temporary projects and local ZIP files. Only replay trusted archives
because captured commands execute code and may include sensitive data.

**Remaining validation.** Two isolated environments on one host exercised
transfer. A separate physical host, the full test suite, remote upload
services and every supported Python version remain unverified. On a second
compatible host, follow the [transfer procedure](portability.md#transfer-a-capture-to-a-compatible-machine)
and compare exit status and application outputs. Record the filesystem and
scratch settings when measuring performance. No universal speedup is claimed.
