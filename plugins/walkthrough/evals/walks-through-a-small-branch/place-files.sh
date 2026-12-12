#!/usr/bin/env bash
# Make the test repository of this test case in the current folder.
set -eu
python3 -I "$(dirname "$0")/../fixture/make_case.py" first-page .
