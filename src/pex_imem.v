// pex_imem: one engine's instruction memory, with a registered (one-cycle) read.
//
// rdata in cycle c+1 is mem[raddr] as of cycle c. The engine drives raddr with its
// *next* PC, so the registered output is always IMEM[PC] (isa.md 4): fetch needs no extra
// cycle and jumps are free.
//
// IMPL = "FF": flip-flop array (the always-available fallback; keep it building and
// tested). IMPL = "SRAM": one IHP RM_IHPSG13_1P_64x16_c2 macro (single port, registered
// read, DEPTH <= 64). Writes come from the host program loader and are only accepted while
// the engine is halted (gated by the caller), so they never collide with a fetch that
// matters.
//
// The one difference between the two: in a write cycle the single-port SRAM cannot also
// read, so on the next cycle rdata still holds the previous read (FF: mem[raddr] before
// the write). The engine is halted then, and the cycle after that both agree again.
`default_nettype none

module pex_imem #(
    parameter DEPTH = 64,
    parameter [31:0] IMPL = "FF"   // "FF" or "SRAM" (sized, so both compare without width warnings)
) (
    input  wire                     clk,
    input  wire [$clog2(DEPTH)-1:0] raddr,
    output wire [15:0]              rdata,
    input  wire                     we,
    input  wire [$clog2(DEPTH)-1:0] waddr,
    input  wire [15:0]              wdata
);
  // Separate if blocks (no else-if chain), so the SRAM's hierarchical name is exactly
  // <imem>.g_sram.u_sram: src/config.json MACROS refers to it by that name.
  generate if (IMPL == "FF") begin : g_ff
    reg [15:0] mem [0:DEPTH-1];
    reg [15:0] q;
    always @(posedge clk) begin
      if (we) mem[waddr] <= wdata;
      q <= mem[raddr];
    end
    assign rdata = q;
  end endgenerate

  generate if (IMPL == "SRAM" && DEPTH <= 64) begin : g_sram
    // A smaller DEPTH uses the low words; the unused address bits are tied to 0.
    wire [5:0] a_wr = waddr;
    wire [5:0] a_rd = raddr;
    // Keep the entire word in SRAM. Mirror the six bits that launch all
    // paths below the projected 60 MHz margin on layout 52060174204.
    wire [15:0] raw;
    wire _unused_mirrored_sram_outputs = &{1'b0, raw[12], raw[7:6], raw[2:0]};
    wire [5:0] early;
    wire [5:0] mirror = {wdata[12], wdata[7:6], wdata[2:0]};
    // Split the address across the existing read boundary. Capture the row
    // in every bank and the bank selector together. Hold both on a write.
    reg [2:0] bank;
    wire [5:0] replies [0:7];
    always @(posedge clk) if (!we) bank <= a_rd[5:3];
    assign early = replies[bank];
    genvar b;
    for (b = 0; b < 8; b = b + 1) begin : g_bank
      reg [5:0] rows [0:7];
      reg [5:0] q;
      always @(posedge clk) begin
        if (we && a_wr[5:3] == b) rows[a_wr[2:0]] <= mirror;
        if (!we) q <= rows[a_rd[2:0]];
      end
      assign replies[b] = q;
    end
    assign rdata = {raw[15:13], early[5], raw[11:8], early[4:3], raw[5:3], early[2:0]};
    RM_IHPSG13_1P_64x16_c2 u_sram (
        .A_CLK(clk), .A_MEN(1'b1), .A_WEN(we), .A_REN(~we),
        .A_ADDR(we ? a_wr : a_rd), .A_DIN(wdata), .A_DLY(1'b1), .A_DOUT(raw));
  end endgenerate

  generate if (!(IMPL == "FF") && !(IMPL == "SRAM" && DEPTH <= 64)) begin : g_unsupported
    initial begin
      $display("pex_imem: IMPL %s with DEPTH %0d not supported", IMPL, DEPTH);
      $finish;
    end
  end endgenerate
endmodule
