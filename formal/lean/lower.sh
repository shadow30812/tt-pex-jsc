#!/usr/bin/env bash
# Lower the same sources for the proof and its fault controls.
set -euo pipefail
src=$1
out=$2
for block in clkdiv fifo crc pins engine0 engine1 barrier; do
  top=pex_$block
  checks="check -assert;"
  hierarchy="hierarchy -check -top $top;"
  # Leave child cells opaque for the engine and top-level cones. The extractor
  # fails if a selected output needs anything outside its named boundaries.
  case $block in
    engine[01])
      top=pex_engine
      e=${block#engine}
      hierarchy="chparam -set ENG $e -set HAS_CRC $((1-e)) -set HAS_CODEC $e -set IMEM_IMPL \"SRAM\" $top;"
      checks="" ;;
    barrier)
      top=tt_um_shadow30812_pex
      hierarchy=""
      checks="" ;;
  esac
  yosys -q -p "read_verilog -DPEX_SRAM -DPEX_CODEC1 \"$src/$top.v\"; $hierarchy proc; memory_map; opt_clean; techmap; simplemap; opt_clean; $checks write_json \"$out/$block.json\""
done
