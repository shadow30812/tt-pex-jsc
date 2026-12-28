#!/bin/bash
set -eu
cd "$(dirname "$0")"
d=$(mktemp -d)
CCACHE_DISABLE=1 verilator --binary --timing -j 2 -Wno-fatal --Mdir "$d" --top-module bench \
  -DPEX_SRAM -DPEX_CODEC1 ../../src/pex_*.v ../../src/tt_um_shadow30812_pex.v adapter.v bench.v
"$d/Vbench"
