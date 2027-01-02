#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD/tools/placement:$PWD/sw:$PWD/sw/tests"
export PLACEMENTS=$(realpath -m "${1:?new output directory}")
spec=${2:-allocate/frame.json}
python3 allocate/place.py "$spec" "$PLACEMENTS"
python3 allocate/verify.py "$spec" "$PLACEMENTS"
if [[ ${MODEL_ONLY:-0} == 1 ]]; then exit; fi
for mode in rtl gate; do
    out=$PLACEMENTS/$mode
    if [[ $mode == rtl ]]; then
        flags=(SRAM=yes CODEC1=yes)
    else
        if [[ -z ${M6_NETLIST:-}${IHP_UDP:-}${IHP_CELLS:-} ]]; then
            echo "No gate inputs supplied. Skipping functional gates."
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
        sed '/\$dumpfile/d;/\$dumpvars/d' test/tb.v > "$PLACEMENTS/tb.v"
        sram="$PWD/test/ip/ihp_sram"
        flags=(GATES=yes "VERILOG_SOURCES=$udp $cells $nl $sram/RM_IHPSG13_1P_64x16_c2.v $sram/RM_IHPSG13_1P_core_behavioral.v $PLACEMENTS/tb.v")
    fi
    mkdir "$out"
    export PEX_CAPTURES="$out"
    make -C test "${flags[@]}" PEX_CLK_NS=20 SIM_BUILD="$out/build" \
        COCOTB_TEST_MODULES=pins COCOTB_RESULTS_FILE="$out/results.xml" 2>&1 | tee "$out/run.log"
    python3 -m cocotb_tools.check_results "$out/results.xml"
    python3 allocate/verify.py "$spec" "$PLACEMENTS" "$out"
done
