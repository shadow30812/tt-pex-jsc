// Formal harness for pex_fifo (docs/formal.md). All inputs are free; the solver picks them.
// F-FIFO-1 and F-FIFO-3 are inside pex_fifo.v (`ifdef FORMAL), next to the state they need.
`default_nettype none
module check_fifo #(parameter DEPTH = 4) (
    input wire        clk,
    input wire        rst,
    input wire        flush,
    input wire        push,
    input wire [15:0] din,
    input wire        push2,
    input wire [15:0] din2,
    input wire        pop
);
  localparam LW = $clog2(DEPTH) + 1;
  wire [15:0]   dout;
  wire [LW-1:0] level;
  wire full, empty;
  pex_fifo #(.W(16), .DEPTH(DEPTH)) dut (
      .clk(clk), .rst(rst), .flush(flush), .push(push), .din(din), .push2(push2), .din2(din2), .pop(pop),
      .dout(dout), .level(level), .full(full), .empty(empty));

  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (rst);

  wire do_push = push & ~full;
  wire do_pop  = pop & ~empty;
  // push2 lands if there is room after this edge's pop and push
  wire do_push2 = push2 && (count + do_push - do_pop < DEPTH);

  // F-FIFO-2: level, full and empty follow a shadow occupancy counter
  reg [LW-1:0] count;
  always @(posedge clk)
    if (rst || flush) count <= 0;
    else              count <= count + do_push + do_push2 - do_pop;
  always @(*) if (f_past_valid && !rst) begin
    assert (level == count);
    assert (count <= DEPTH);
    assert (full  == (count == DEPTH));
    assert (empty == (count == 0));
  end

  always @(*) if (f_past_valid && !rst) cover (full);
  always @(*) if (f_past_valid && !rst) cover (do_push && do_push2 && do_pop);
endmodule
