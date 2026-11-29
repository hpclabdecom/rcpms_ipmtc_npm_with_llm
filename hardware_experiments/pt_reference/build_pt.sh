#!/usr/bin/env bash
# Builds the PT of the authors (calmels_pt_brkga_git/PT-FMS, not modified) into ./bin with their compile line.
# Usage: bash build_pt.sh            (CXX=g++-12 bash build_pt.sh to choose the compiler;
#        PT_STATIC=1 bash build_pt.sh links statically, recommended under MSYS2/UCRT64)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
PT="$ROOT/calmels_pt_brkga_git/PT-FMS"
BIN="$HERE/bin"
CXX="${CXX:-g++}"
FLAGS=(-Wshadow -Wall -O3 -Wno-unused-result -lpthread)
EXTRA=()
if [ "${PT_STATIC:-0}" = "1" ]; then EXTRA=(-static); fi
mkdir -p "$BIN"

build() {
  local out="$1" dir="$2" main="$3"
  echo "== $out  ($dir)"
  if (cd "$dir" && "$CXX" "$main" ./src/*.cpp -std=c++20 "${FLAGS[@]}" "${EXTRA[@]}" -o "$BIN/$out" 2>"$BIN/$out.log"); then
    echo "   ok (-std=c++20)"
  elif (cd "$dir" && "$CXX" "$main" ./src/*.cpp -std=c++17 "${FLAGS[@]}" "${EXTRA[@]}" -o "$BIN/$out" 2>"$BIN/$out.log"); then
    echo "   ok (-std=c++17; -std=c++20 failed with this compiler)"
  else
    echo "   FAILED, see $BIN/$out.log"; return 1
  fi
}

build mainRCPMS "$PT/RCPMS/source" mainRCPMS.cpp
build mainIPMTC "$PT/IPMTC/source" mainIPMTC.cpp

echo "== harness2  (validator_PT)"
(cd "$ROOT/validator_PT" && "$CXX" -O2 "${EXTRA[@]}" -o "$BIN/harness2" harness2.cpp example/RCPMS.cpp example/IPMTC.cpp example/SSP.cpp)
echo "   ok"
ls -l "$BIN"
