#!/usr/bin/env sh
cd "$(dirname "$0")/.." || exit 1
exec "${PYTHON_EXE:-python3}" code/irace-runner.py "$@"
