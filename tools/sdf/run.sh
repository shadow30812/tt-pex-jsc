#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
archive=$(realpath "$1")
models=$(realpath "$2")
corner=$3
work=$(realpath -m "$4")
mkdir -p "$work"
case "$corner" in
  slow) mode=max; hash=a3c51fc2bad3ebfde866d1a19bb327fcdae821cff02edb2576cc551409016d2b ;;
  fast) mode=min; hash=d363f4c6e4bad9a756a03d02499397bb87cbe90c26095d377db06f1ba591b577 ;;
  *) exit 2 ;;
esac
net="$archive/tt_submission/tt_submission/tt_um_shadow30812_pex.v"
sdf=("$archive"/GDS_logs/runs/wokwi/final/sdf/nom_"$corner"*/*.sdf)
sha256sum -c - <<HASH
a9d249cb5790de1627e06834f977f7d91934c819e6bb67f1d5dd308089dcf9dd  $net
$hash  $sdf
485945f1b167daa68354548f46c95bdbff7d931516fc5b4edd47f2e2cd555735  $models/stdcell.v
5491a3edf7468792b5222e7abe057e0583a407c01b2086d4fd44a55b6cf88055  $models/udp.v
HASH
python3 tools/sdf/prepare.py "$net" "$sdf" "$corner" "$work"
sed 's@1ns/10ps@1ns/1ps@g' "$models/stdcell.v" > "$work/cells.v"
sed -e "s|.*dumpfile.*|    \$sdf_annotate(\"$work/cells.sdf\", user_project);|" -e '/dumpvars/d' -e '/^endmodule/d' test/tb.v > "$work/tb.v"
cat >> "$work/tb.v" <<'VERILOG'
  always @(clk) if ($time < 100) $display("PIN %b %0t",clk,$realtime);
  always @(user_project.clkbuf_regs_0_clk.A) if ($time < 100)
    $display("WIRE %b %0t",user_project.clkbuf_regs_0_clk.A,$realtime);
  always @(user_project.clkbuf_regs_0_clk.X) if ($time < 100)
    $display("CELL %b %0t",user_project.clkbuf_regs_0_clk.X,$realtime);
endmodule
VERILOG
export PYTHONPATH="$PWD/sw:$PWD/test:${PYTHONPATH:-}"
case ${5:-core} in
  held) ns=20; module=bench.rtl_held; filter=challenge; count=3; export PEX_CAPTURES="$work/traces" ;;
  codes) ns=20; module=bench.rtl_codes; filter='mil1553|mfm'; count=6; export PEX_MEASURE_SKEW=1 ;;
  registers) ns=20; module=bench.rtl_register; filter='capture'; count=10; export PEX_CAPTURES="$work/traces" ;;
  core) ns=20; module=test; filter='test_project|test_spi_controller|test_i2c_write'; count=3 ;;
  usb) ns=20.832; module=test_usb_fs_device; filter='control_read|enumeration'; count=2 ;;
  ethernet) ns=25; module=bench.rtl_ethernet; filter='transmit|receive/case=0$'; count=3 ;;
  *) exit 2 ;;
esac
make -C test GATES=yes PEX_CLK_NS="$ns" FST= SIM_BUILD="$work/build" \
  VERILOG_SOURCES="$models/udp.v $work/cells.v $PWD/test/ip/ihp_sram/RM_IHPSG13_1P_core_behavioral.v $PWD/test/ip/ihp_sram/RM_IHPSG13_1P_64x16_c2.v $work/routed.v $work/tb.v" \
  COMPILE_ARGS="-g2012 -gspecify -T$mode -DSIM -DFUNCTIONAL -DGL_TEST" \
  COCOTB_TEST_MODULES="$module" COCOTB_TEST_FILTER="$filter" \
  COCOTB_RESULTS_FILE="$work/results.xml" 2>&1 | tee "$work/run.log"
python3 tools/sdf/check.py "$work" "$corner" "$count"
