#!/usr/bin/env sh
cd "$(dirname "$0")/.." || exit 1
seed="$3"; instance="$4"; shift 4
out=$("${PYTHON_EXE:-python3}" code/gemini_irace_runner.py --instance "$instance" --seed "$seed" --time-limit "${IRACE_RCPMS_TIME_LIMIT:-300}" --workers "${IRACE_RCPMS_WORKERS:-1}" "$@" 2>&1) || { echo "$out" >&2; exit 1; }
echo "$out" | grep -oE -- '-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?' | tail -n 1
