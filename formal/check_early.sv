// Single-port contract of RM_IHPSG13_1P_64x16_c2 with MEN=1 and REN=!WEN.
// Neither the macro nor the mirror promises initial memory contents.
module RM_IHPSG13_1P_64x16_c2(input A_CLK, A_MEN, A_WEN, A_REN,
    input [5:0] A_ADDR, input [15:0] A_DIN, input A_DLY, output reg [15:0] A_DOUT);
  reg [15:0] mem [0:63];
  always @(posedge A_CLK) begin
    assert(A_MEN && A_DLY && (A_REN != A_WEN));
    if (A_WEN) mem[A_ADDR] <= A_DIN;
    if (A_REN) A_DOUT <= mem[A_ADDR];
  end
endmodule

// Compare the integrated 16-bit output against a reference word at an
// arbitrary constant address. Check every subsequent write-hold cycle too.
module check_early(input clk);
  (* anyconst *) reg [5:0] watched;
  (* anyseq *) reg [5:0] wr, rd;
  (* anyseq *) reg [15:0] din;
  (* anyseq *) reg we;
  wire [15:0] dout;
  pex_imem #(.IMPL("SRAM")) dut(clk, rd, dout, we, wr, din);
  reg valid = 0, checking = 0;
  reg [15:0] stored, expected;
  always @(posedge clk) begin
    if (we && wr == watched) begin
      valid <= 1;
      stored <= din;
    end
    if (!we) begin
      checking <= valid && rd == watched;
      expected <= stored;
    end
    if (checking) assert(dout == expected);
  end
endmodule
