#!/bin/bash
# Test using an isolated project and real PTU capture. PTU ignores /tmp as a source.
set -euo pipefail
command -v sciunit >/dev/null
command -v rsync >/dev/null
unset SCIUNIT_HOME SCIUNIT_RESULTS SCIUNIT_SCRATCH
home_dir=$(mktemp -d "$HOME/.sciunit-test-XXXXXXXX")
export HOME="$home_dir"
trap 'cd /; rm -r -- "$home_dir"' EXIT
cd "$HOME"
sciunit create test
sciunit exec /bin/echo first
sciunit exec /bin/echo second
sciunit list
sciunit show e2
sciunit checkout e1
sciunit repeat e1 | grep -x first
test -d "$HOME/sciunit/test/cde-package/cde-root"
test ! -e "$HOME/sciunit-results"
sciunit commit
sciunit diff e1 e2 2>&1 | grep 'Files only in e1'
test -d "$HOME/sciunit/test/Diff/e1/cde-package"
sciunit copy -n
sciunit open "$HOME/sciunit/test.zip"
sciunit repeat e2 | grep -x second
sciunit open test
sciunit rm e3
sciunit list
