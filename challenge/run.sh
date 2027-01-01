#!/usr/bin/env bash
set -euo pipefail
PYTHONPATH="$PWD/sw:$PWD/sw/tests:$PWD/test" PEX_CLK_NS=20 python3 challenge/grader/controls.py
out=$(mktemp -d)
echo "Replay files in $out"
if [[ $1 == gate && -z ${M6_NETLIST:-} ]]; then
    export MODELS=$out M6_NETLIST=$out/m6.v
    base=https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l
    curl -fsSL --retry 3 "${base}_stdcell.v" -o "$out/stdcell.v"
    curl -fsSL --retry 3 "${base}_udp.v" -o "$out/udp.v"
    curl -fsSL --retry 3 https://github.com/shadow30812/tt-pex-jsc/releases/download/v1.11-submission/tt_um_shadow30812_pex_netlist.v.gz | gzip -dc > "$M6_NETLIST"
fi
for kind in fastest slowest; do
    sed "s/fastest/$kind/" sw/partition/examples/vane.json > "$out/$kind.json"
    python3 -m partition "$out/$kind.json" "$out/$kind"
    cmp "$out/$kind/e0.pex" challenge/packet/controller.pex
    bash challenge/sim.sh rtl "$out/$kind/e1.pex" "$out/$kind-rtl"
    if [[ $1 == gate ]]; then
        bash challenge/sim.sh gate "$out/$kind/e1.pex" "$out/$kind-gate"
    fi
    python3 challenge/replay.py "$out" "$kind" "$1"
done
