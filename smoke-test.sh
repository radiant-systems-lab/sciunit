#!/bin/bash
# Test using an isolated project and real PTU capture. PTU ignores /tmp as a source.
set -euo pipefail
command -v sciunit >/dev/null
command -v rsync >/dev/null
unset SCIUNIT_HOME SCIUNIT_RESULTS SCIUNIT_SCRATCH
home_dir=$(mktemp -d "$HOME/.sciunit-test-XXXXXXXX")
scratch=$(mktemp -d)
export SCIUNIT_SCRATCH="$scratch"
export HOME="$home_dir"
trap 'cd /; rm -r -- "$home_dir" "$scratch"' EXIT
cd "$HOME"
sciunit create test
sciunit exec /bin/echo first
sciunit exec /bin/echo second
sciunit list
sciunit show e2
sciunit checkout e1
sciunit repeat e1 | grep -x first
sciunit commit
sciunit diff e1 e2 2>&1 | grep 'Files only in e1'
sciunit copy -n
sciunit open "$HOME/sciunit/test.zip"
sciunit repeat e2 | grep -x second
sciunit open test
sciunit rm e3
sciunit list
