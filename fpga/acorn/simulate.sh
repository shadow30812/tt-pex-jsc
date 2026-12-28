#!/bin/sh
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
iverilog -g2012 -DPEX_SRAM -DPEX_CODEC1 -s bench -o "$tmp" ../../src/pex_*.v ../../src/tt_um_shadow30812_pex.v adapter.v bench.v
vvp "$tmp"
iverilog -g2012 -DPEX_SRAM -DPEX_CODEC1 -s burst -o "$tmp" ../../src/pex_*.v ../../src/tt_um_shadow30812_pex.v adapter.v burst.v
vvp "$tmp"
