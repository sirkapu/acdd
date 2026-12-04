#!/bin/sh
# Runs every test from the repo root; exits non-zero on any failure.
cd "$(dirname "$0")/.." || exit 1
exec python3 -m unittest discover -s tests -t . "$@"
