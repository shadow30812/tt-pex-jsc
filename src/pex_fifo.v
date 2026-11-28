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
  // Checked by formal/fifo.sby (guide/07). Not synthesized.
  // F-FIFO-1: level stays in [0, DEPTH]
  always @(*) if (!rst) assert (level <= DEPTH);

  // F-FIFO-3: one word, chosen by the solver, is followed from push to pop and must come
  // out unchanged and in order. `ahead` = words in front of it. The slot invariant
  // (mem at rp + ahead holds the tag) is what lets k-induction close.
  (* anyconst *) reg [W-1:0] f_tag;
  (* anyseq *)   reg         f_choose;
  reg         f_tracking = 1'b0;
  reg [AW:0]  f_ahead;
  wire [AW:0] f_slot = rp + f_ahead;
  always @(posedge clk)
    if (rst || flush) f_tracking <= 1'b0;
    else if (!f_tracking) begin
      if (do_push && din == f_tag && f_choose) begin
        f_tracking <= 1'b1;
        f_ahead    <= level - {{AW{1'b0}}, do_pop};
      end
    end else if (do_pop) begin
      if (f_ahead == 0) f_tracking <= 1'b0;
      else              f_ahead    <= f_ahead - 1'b1;
    end
  always @(*) if (!rst && f_tracking) begin
    assert (f_ahead < level);
    assert (mem[f_slot[AW-1:0]] == f_tag);
    if (f_ahead == 0) assert (dout == f_tag);
  end
  always @(*) if (!rst) cover (f_tracking && f_ahead == DEPTH - 1);
`endif
endmodule
