# Sciunit issues and fixes on NASA-TERRAHYDRO

This report compares the branch with [master at 6dc4a30](https://github.com/radiant-systems-lab/sciunit/tree/6dc4a30).
The changes apply to Sciunit commands across projects. TerraHydro was one
workload used for validation. No TerraHydro installation or fixed workspace
path is required.

The branch keeps the original CLI version `0.4.post164.dev115100208` and
the default project layout under `~/sciunit/`. Use `git rev-parse HEAD` to
identify the source revision. For installation, configuration and transfer
steps, see the [replay guide](portability.md).

## Initial reports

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

## Additional capture and replay fixes

### 4. Packaged shared libraries could disappear from loader searches

On Linux x86-64, PTU redirected `openat` into the package but omitted
`newfstatat` from its trace filter. When the original prefix was absent on
the receiver, the loader could mark a directory as missing and skip it for
subsequent dependencies. This reproduced the TensorFlow and PyArrow import
failures as well as a failure in an independent two-library C program.

The [PTU patch](../native/ptu.patch) redirects pathname checks during replay
and leaves empty-path file descriptor checks alone. It preserves normal
loader search order. No new library links or `LD_LIBRARY_PATH` settings
are required. The fix requires the libraries to be in the capture.

### 5. Existing projects carry a copy of PTU

[Runtime selection](../sciunit2/runtime.py) checks the v1 package format,
x86-64 ELF header, PTU strings and legacy trace filter. For a match,
Sciunit temporarily installs the corrected runtime at the checkout's
`cde-exec` path, under the project lock. A `finally` block restores the
original after success or failure. Other runtime formats keep their own
executable. This detection is a compatibility check. Only replay trusted
packages. A forced process kill may require a fresh checkout.

### 6. A renamed directory could retain its temporary name in the archive

PTU copied the destination directory entry but left tracked children at
the source. For `rename` and `renameat`, capture now moves the mirrored tree
after the application succeeds. It resolves directory descriptors for each
operand, directory creation and removal. Replay passes the fourth syscall
argument in the Linux x86-64 register used by the kernel. A failed mirror
move causes capture to fail after tracing finishes. The change preserves
already tracked files and does not scan arbitrary directories for new inputs.

A hindcast wrote postprocessed data to an intermediate Zarr store, removed
the previous store, then renamed the processed directory. Both application
logs recorded the rename. A pre-fix checkout still contained the data at
the intermediate name. Such archives retain their original layout. Compare
outputs relative to their corresponding stores, including coordinates,
timestamps and masks. File counts or exit codes alone cannot establish a match.

### 7. Relocated Python could lose time-zone data

A Python build can retain a compiled-in zoneinfo path. When the entry point
is a Python interpreter under `bin` and its packaged prefix contains
`share/zoneinfo`, PTU makes that location available through `PYTHONTZPATH`
during replay, followed by standard system locations. An explicit setting,
including an empty value, takes precedence. Missing time-zone files still
need to be captured.

### 8. Failed applications could consume an execution ID

[Capture](../sciunit2/core.py) checks PTU's exit status before packaging.
A nonzero status returns to the caller without a revision. The capture
directory is cleaned up and the database transaction rolls back. This
also applies to programs that intentionally return a nonzero status.
Application writes to the original filesystem are outside the transaction.

PTU also retains the traced program's `exit_group` status if thread
cleanup finishes before the leader's final wait event. A regression
test checks that a program with a live worker thread exiting with status
23 does not create a revision.

### 9. Warm compilation caches could hide dependencies

An audit reused Numba machine code and never opened the compiler modules
`numba.core.runtime.context` and `numba.core.boxing`. The source modification
time changed in the capture. On replay Numba invalidated its cache and
needed those missing imports. The optional `numba_progress` import was
unrelated. A different CPU can also invalidate a cache entry.

* PTU retains modification times for copied regular files. Sciunit uses
  POSIX PAX headers to preserve fractional seconds through checkout.
* Every capture gives Numba an empty cache for the duration of the audit.
  This records the compilation path without importing Numba into Sciunit
  or adding library files by name. Other JIT engines can have their own
  cache settings. Untaken code paths remain outside the trace.
* The archive writer checks both tar and vv before saving metadata.
  Optional `exec --verify` tests a disposable replay before saving. See
  [capture guidance](portability.md#capturing-compiled-python-functions).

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

The checks below ran on Linux x86-64 with Python 3.11. CMake verifies the
original PTU archive and applies the bundled patch in the build tree. A
change to the patch triggers a clean PTU build.

| Check | Result |
|---|---|
| Targeted Python tests | 35 passed, including five [audit tests](../tests/test_audit.py), five [native tests](../tests/test_native.py) and seven [regression tests](../tests/test_regressions.py) for exclusions, invalid launch paths, failed directory changes and overlapping writers. |
| [CLI smoke test](../smoke-test.sh) | Passed with the workspace CLI and an installed wheel. Covered capture, checkout, repeat, commit, diff, local ZIP creation, import, revision removal and default folders. |
| [Transfer test](../tests/portability.py) | Passed from branch to branch and in both directions between the branch and original CLI. The test changed the original input, replayed, removed the sender directory, imported the ZIP under a different home and checked output contents and path. |
| TerraHydro hindcast | Two private replays of an existing capture passed, one with its original paths and one with a relocated environment absent from the host. Both returned 0 without library workarounds or logging errors. The original runtime was restored byte for byte. |

Each hindcast produced 36 Zarr files under the final name. Compared with
the preserved processed store under the old intermediate name, all eight
data variables, three coordinates, data timestamps and missing-value masks
matched exactly. Only the root `created_at` metadata differed. The rename
fix for new captures was tested separately with a C program that replaces a
file and moves a directory tree. A fresh full hindcast audit also saved
both Numba compiler modules and retained the source modification time
through extraction to nanosecond precision. After moving the original
application directory aside, a clean replay on the same host exited 0
and regenerated all 36 files. Every data chunk matched byte for byte.
Only the root creation timestamp differed in the two metadata files.

To repeat the CLI checks, install this branch in a fresh environment and put
its executable first on PATH. Both builds report the same version. Use a
writable home outside PTU exclusions and install `rsync` for the diff test.
Run from the repository root.

```bash
command -v sciunit
sciunit --version
python -m unittest -v tests.test_native tests.test_regressions tests.test_audit
bash smoke-test.sh
python tests/portability.py
```

Set `SCIUNIT_NUMBA_PYTHON` to a Python interpreter with Numba installed
to include the warm-cache regression. It precompiles a function, records
it, removes the original source and cache, and verifies the replay result
and captured compiler dependencies.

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
