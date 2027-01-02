#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH=$PWD/sw:$PWD/sw/tests
out=$(mktemp -d)
echo "HDL records in $out"
if [[ -z ${M6_NETLIST:-} ]]; then
    export MODELS=$out M6_NETLIST=$out/m6.v
    base=https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l
    curl -fsSL --retry 3 "${base}_stdcell.v" -o "$out/stdcell.v"
    curl -fsSL --retry 3 "${base}_udp.v" -o "$out/udp.v"
    curl -fsSL --retry 3 https://github.com/shadow30812/tt-pex-jsc/releases/download/v1.13-submission/tt_um_shadow30812_pex_netlist.v.gz | gzip -dc > "$M6_NETLIST"
fi
export GRADER="$PWD/pebble/grader" PEX_GRADER_MODULE=pebble_hdl
for mode in rtl gate; do
    for order in msb lsb; do
        folder=entries
        if [[ "$order" == lsb ]]; then folder=lsb; fi
        PEBBLE_ORDER=$order bash challenge/sim.sh "$mode" "pebble/$folder" "$out/$mode-$order"
        cmp "$out/$mode-$order/result.json" "pebble/records/$order-hdl.json"
    done
    GRADER="$PWD/reed/grader" PEX_GRADER_MODULE=reed_hdl bash challenge/sim.sh "$mode" reed/reed.pex "$out/$mode-reed"
    cmp "$out/$mode-reed/result.json" reed/hdl.json
    GRADER="$PWD/duel" PEX_GRADER_MODULE=duel_hdl bash challenge/sim.sh "$mode" /dev/null "$out/$mode-duel"
    python3 duel/tournament.py "$out/$mode-duel"
done
IHP_UDP="$MODELS/udp.v" IHP_CELLS="$MODELS/stdcell.v" bash allocate/replay.sh "$out/allocate"
for mode in rtl gate; do
    for frame in 0 1; do
        cmp "$out/allocate/$mode/frame-$frame.json" "allocate/records/frame-$frame.json"
    done
done
