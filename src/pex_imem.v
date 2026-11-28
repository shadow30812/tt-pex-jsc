// pex_imem: one engine's instruction memory, with a registered (one-cycle) read.
//
// rdata in cycle c+1 is mem[raddr] as of cycle c. The engine drives raddr with its
// *next* PC, so the registered output is always IMEM[PC] (isa.md 4): fetch needs no extra
// cycle and jumps are free.
//
// IMPL = "FF": flip-flop array (the always-available fallback; keep it building and
// tested). IMPL = "SRAM": IHP RM_IHPSG13_1P_64x16_c2 macro, added in phase 8 behind the
// same ports. Writes come from the host program loader and are only accepted while the
// engine is halted (gated by the caller), so they never collide with a fetch that matters.
`default_nettype none

module pex_imem #(
    parameter DEPTH = 64,
    parameter IMPL  = "FF"
) (
    input  wire                     clk,
    input  wire [$clog2(DEPTH)-1:0] raddr,
    output reg  [15:0]              rdata,
    input  wire                     we,
    input  wire [$clog2(DEPTH)-1:0] waddr,
    input  wire [15:0]              wdata
);
  generate if (IMPL == "FF") begin : g_ff
    reg [15:0] mem [0:DEPTH-1];
    always @(posedge clk) begin
      if (we) mem[waddr] <= wdata;
      rdata <= mem[raddr];
    end
  end else begin : g_unsupported
    // phase 8: SRAM macro instance goes here
    initial begin
      $display("pex_imem: IMPL %s not implemented", IMPL);
      $finish;
    end
  end endgenerate
endmodule
