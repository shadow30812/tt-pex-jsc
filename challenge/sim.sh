#!/usr/bin/env bash
# Usage: bash challenge/sim.sh rtl|gate source.pex output-directory
set -euo pipefail
mode=$1
export ANSWER=$(realpath "$2")
export PEX_CAPTURES=$(realpath -m "$3")
mkdir "$PEX_CAPTURES"
cd "$(dirname "$0")/.."
export TARGET="${TARGET:-$PWD/challenge/packet/controller.pex}"
export PYTHONPATH="${GRADER:-$PWD/challenge/grader}:$PWD/sw:$PWD/sw/tests"
out=$PEX_CAPTURES
case "$mode" in
  rtl) flags=(SRAM=yes CODEC1=yes) ;;
  gate)
    models=${MODELS:?set MODELS to the directory containing udp.v and stdcell.v}
    nl=$(realpath "${M6_NETLIST:?set M6_NETLIST to the ungzipped M6 netlist}")
    udp=$(realpath "$models/udp.v")
    cells=$(realpath "$models/stdcell.v")
    sha256sum -c - <<HASH
cb1cc08f6e3eea19776fefc9f4e8cac2dcb7cbbaf07eac174b615df17ef40897  $nl
5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055  $udp
485945f1b167daa68354548f46c95bdbff7d931516fc5b4edd47f2e2cd555735  $cells
HASH
    sed '/\$dumpfile/d;/\$dumpvars/d' test/tb.v > "$out/tb.v"
    s=$PWD/test/ip/ihp_sram
    flags=(GATES=yes "VERILOG_SOURCES=$udp $cells $nl $s/RM_IHPSG13_1P_64x16_c2.v $s/RM_IHPSG13_1P_core_behavioral.v $out/tb.v") ;;
  *) exit 2;;
esac
make -C test "${flags[@]}" PEX_CLK_NS=20 COCOTB_TEST_MODULES="${PEX_GRADER_MODULE:-judge}" \
  SIM_BUILD="$out/build" COCOTB_PLUSARGS=-none COCOTB_RESULTS_FILE="$out/tests.xml" \
  2>&1 | tee "$out/sim.log"
python3 -m cocotb_tools.check_results "$out/tests.xml"
