#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
d=$(mktemp -d)
net=${1:?absolute path to M6 netlist}
cells=${2:?absolute path to cell models}
echo "cb1cc08f6e3eea19776fefc9f4e8cac2dcb7cbbaf07eac174b615df17ef40897  $net"|sha256sum -c -
sed -n '/^module bridge/,$p' ../gateway/adapter.v >"$d/bridge.v"
iverilog -g2012 -s bench -o "$d/test" "$cells/udp.v" "$cells/stdcell.v" ../../test/ip/ihp_sram/*.v "$net" "$d/bridge.v" bench.v
vvp "$d/test"
