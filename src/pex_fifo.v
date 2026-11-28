// pex_fifo: first-word-fall-through FIFO (dout is the oldest word whenever !empty).
// DEPTH must be a power of two. A push when full or a pop when empty is ignored;
// callers that must not lose data check full/empty first (isa.md 5.5-5.7).
`default_nettype none

module pex_fifo #(
    parameter W     = 16,
    parameter DEPTH = 4
) (
    input  wire                     clk,
    input  wire                     rst,
    input  wire                     flush,
    input  wire                     push,
    input  wire [W-1:0]             din,
    input  wire                     pop,
    output wire [W-1:0]             dout,
    output wire [$clog2(DEPTH):0]   level,
    output wire                     full,
    output wire                     empty
);
  localparam AW = $clog2(DEPTH);

  reg [W-1:0] mem [0:DEPTH-1];
  reg [AW:0]  wp, rp;              // extra MSB tells full from empty

  wire do_push = push & ~full;
  wire do_pop  = pop  & ~empty;

  assign level = wp - rp;
  assign empty = (wp == rp);
  assign full  = (wp[AW] != rp[AW]) && (wp[AW-1:0] == rp[AW-1:0]);
  assign dout  = mem[rp[AW-1:0]];

  always @(posedge clk) begin
    if (rst || flush) begin
      wp <= 0;
      rp <= 0;
    end else begin
      if (do_push) wp <= wp + 1'b1;
      if (do_pop)  rp <= rp + 1'b1;
    end
    if (do_push) mem[wp[AW-1:0]] <= din;   // datapath: no reset needed
  end

`ifdef FORMAL
  // F-FIFO-1: level stays in [0, DEPTH]
  always @(*) if (!rst) assert (level <= DEPTH);
`endif
endmodule
