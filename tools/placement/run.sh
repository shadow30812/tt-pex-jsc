#!/usr/bin/env bash
# Use a fresh results directory. Set M6_NETLIST, IHP_UDP and IHP_CELLS to
# include functional gate checks. No network or hardware access.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=$(realpath -m "${1:?pass a new results directory}")
mkdir "$out"
export PLACEMENTS="$out/images"
export PYTHONPATH="$PWD/tools/placement:$PWD/sw:$PWD/sw/tests"
python3 tools/placement/compare.py "$PLACEMENTS" | tee "$out/summary.log"
cmp tools/placement/results.json "$PLACEMENTS/summary.json"
python3 tools/placement/negative.py "$PLACEMENTS" | tee "$out/negative.log"
python3 tools/placement/check.py "$PLACEMENTS"
if [[ ${PACKED:-0} = 1 ]]; then
    python3 tools/placement/followup.py "$out/packed" | tee "$out/packed.log"
fi
if [[ ${EXTENDED:-0} = 1 ]]; then
    python3 tools/placement/sweep.py | tee "$out/sweep.log"
    python3 tools/placement/frontier.py "$out/auto" | tee "$out/frontier.log"
    python3 tools/placement/certificate.py "$out/auto"
    python3 tools/placement/bridge.py "$out/peer" | tee "$out/peer.log"
    python3 tools/placement/streaming.py "$out/blocks" | tee "$out/blocks.log"
fi
if [[ ${MODEL_ONLY:-0} = 1 ]]; then exit; fi
# Avoid a large FST and keep the tree's normal simulation build separate.
sed '/\$dumpfile/d;/\$dumpvars/d' test/tb.v > "$out/tb.v"
dirs=()
for mode in rtl gate; do
    export PEX_CAPTURES="$out/$mode"
    mkdir "$PEX_CAPTURES"
    if [[ $mode = rtl ]]; then
        flags=(SRAM=yes CODEC1=yes)
    else
        if [[ -z ${M6_NETLIST:-}${IHP_UDP:-}${IHP_CELLS:-} ]]; then
            echo 'Gate replay skipped. No gate inputs supplied.'
            break
        fi
        nl=$(realpath "$M6_NETLIST")
        udp=$(realpath "$IHP_UDP")
        cells=$(realpath "$IHP_CELLS")
        sha256sum -c - <<HASH
cb1cc08f6e3eea19776fefc9f4e8cac2dcb7cbbaf07eac174b615df17ef40897  $nl
5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055  $udp
485945f1b167daa68354548f46c95bdbff7d931516fc5b4edd47f2e2cd555735  $cells
HASH
        sram="$PWD/test/ip/ihp_sram"
        flags=(GATES=yes "VERILOG_SOURCES=$udp $cells $nl $sram/RM_IHPSG13_1P_64x16_c2.v $sram/RM_IHPSG13_1P_core_behavioral.v $out/tb.v")
    fi
    make -C test "${flags[@]}" PEX_CLK_NS=20 SIM_BUILD="$out/build-$mode" \
        COCOTB_TEST_MODULES=pins,bench.rtl_cfi_boundary COCOTB_RESULTS_FILE="$out/$mode.xml" \
        2>&1 | tee "$out/$mode.log"
    python3 -m cocotb_tools.check_results "$out/$mode.xml"
    dirs+=("$PEX_CAPTURES")
    python3 tools/placement/check.py "$PLACEMENTS" "${dirs[@]}"
    if [[ ${PACKED:-0} = 1 ]]; then
        PLACEMENTS="$out/packed" make -C test "${flags[@]}" PEX_CLK_NS=20 \
            SIM_BUILD="$out/build-$mode" COCOTB_TEST_MODULES=pins \
            COCOTB_RESULTS_FILE="$out/packed-$mode.xml" 2>&1 | tee "$out/packed-$mode.log"
        python3 -m cocotb_tools.check_results "$out/packed-$mode.xml"
        for trace in "$out/rtl"/D-*.json; do
            cmp "$trace" "$PEX_CAPTURES/$(basename "$trace")"
        done
    fi
    if [[ ${EXTENDED:-0} = 1 ]]; then
        for suite in auto blocks peer memories; do
            module=pins
            if [[ $suite = peer ]]; then module=peer_pins; fi
            if [[ $suite = memories ]]; then module=bench.rtl_memories; fi
            PLACEMENTS="$out/$suite" make -C test "${flags[@]}" PEX_CLK_NS=20 \
                SIM_BUILD="$out/build-$mode" COCOTB_TEST_MODULES="$module" \
                COCOTB_RESULTS_FILE="$out/$suite-$mode.xml" 2>&1 | tee "$out/$suite-$mode.log"
            python3 -m cocotb_tools.check_results "$out/$suite-$mode.xml"
        done
        python3 tools/placement/certificate.py "$out/auto" "${dirs[@]}"
        for trace in "$out/rtl"/{block-*,peer-*,flash,page}.json; do
            cmp "$trace" "$PEX_CAPTURES/$(basename "$trace")"
        done
    fi
    for placement in target reader; do
        cmp "$out/rtl/cfi-$placement.json" "$PEX_CAPTURES/cfi-$placement.json"
    done
done
