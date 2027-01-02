#!/usr/bin/env bash
# Fresh Icarus trace comparisons using only public sources and binaries.
set -euo pipefail
export PYTHONPATH=$PWD/sw:$PWD/sw/tests
out=$(mktemp -d)
echo "Replay directory $out"
if [[ -z ${M6_NETLIST:-} ]]; then
    export MODELS=$out M6_NETLIST=$out/m6.v
    base=https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/89d42ee6d2fd9b50b86a1aada6fee6673c3e6008/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l
    curl -fsSL --retry 3 "${base}_stdcell.v" -o "$out/stdcell.v"
    curl -fsSL --retry 3 "${base}_udp.v" -o "$out/udp.v"
    curl -fsSL --retry 3 https://github.com/shadow30812/tt-pex-jsc/releases/download/v1.12-submission/tt_um_shadow30812_pex_netlist.v.gz | gzip -dc > "$M6_NETLIST"
fi
WIRE_OUT="$out" bash wire/replay.sh 01 02 03 04 05
python3 wire/verify.py "$out"
export GRADER="$PWD/draw/concurrency" PEX_GRADER_MODULE=replay
for mode in rtl gate; do
    bash challenge/sim.sh "$mode" "$GRADER/compare.py" "$out/$mode"
    (cd "$out/$mode" && sha256sum -c "$GRADER/traces.sha256")
done
python3 draw/concurrency/compare.py "$out/rtl" "$out/gate"
