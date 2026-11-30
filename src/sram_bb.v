// Black-box declaration of the IHP SRAM macro used by pex_imem (IMPL = "SRAM"), for
// synthesis and linting. The layout comes from macro/ (MACROS in src/config.json).
// Simulation uses IHP's behavioural model in test/ip/ihp_sram instead, so this file is
// skipped when SIM is defined. Pattern from TinyTapeout/ttihp-cmos5l-sram-example.
`default_nettype none

`ifndef SIM
/* verilator lint_off UNDRIVEN */
/* verilator lint_off UNUSEDSIGNAL */
(* blackbox *)
module RM_IHPSG13_1P_64x16_c2 (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [5:0]  A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output wire [15:0] A_DOUT
);
endmodule
/* verilator lint_on UNUSEDSIGNAL */
/* verilator lint_on UNDRIVEN */
`endif
