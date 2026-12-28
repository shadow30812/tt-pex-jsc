#!/bin/sh
set -eu
d=${1:?empty output directory}
mkdir -p "$d"
head -n 10 fpga/acorn/adapter.v >"$d/ram.v"
verilator --cc --exe --build -j 4 -Wno-fatal --Mdir "$d" --top-module tt_um_shadow30812_pex -DPEX_CODEC1 -DPEX_SRAM src/pex_*.v src/tt_um_shadow30812_pex.v "$d/ram.v" "$PWD/tools/fresh/driver.cpp"
