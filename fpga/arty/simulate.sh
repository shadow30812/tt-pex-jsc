#!/bin/bash
set -eu
cd "$(dirname "$0")"
d=$(mktemp -d)
iverilog -g2012 -DPEX_SRAM -DPEX_CODEC1 -s bench -o "$d/test" ../../src/pex_*.v ../../src/tt_um_shadow30812_pex.v station.v media.v bench.v
cp boot.hex frames.py "$d/"
cd "$d"
python3 frames.py
vvp test
