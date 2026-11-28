// pex_reset_sync: asynchronous assert, synchronous deassert (isa.md / plan 11.4).
// rst goes high as soon as rst_n falls and stays high for two clock edges after
// rst_n rises, so every other flop can use a plain synchronous reset.
`default_nettype none

module pex_reset_sync (
    input  wire clk,
    input  wire rst_n_async,
    output wire rst
);
  reg [1:0] q;
  always @(posedge clk or negedge rst_n_async)
    if (!rst_n_async) q <= 2'b00;
    else              q <= {q[0], 1'b1};
  assign rst = ~q[1];
endmodule
