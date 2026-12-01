// Formal harness for pex_clkdiv (docs/formal.md). All inputs are free; the properties are in
// pex_clkdiv.v (`ifdef FORMAL) because they need the internal counter.
`default_nettype none
module check_clkdiv (
    input wire        clk,
    input wire        rst,
    input wire        en,
    input wire        restart,
    input wire [15:0] div_int,
    input wire [7:0]  div_frac
);
  wire tick;
  pex_clkdiv dut (.clk(clk), .rst(rst), .en(en), .restart(restart),
                  .div_int(div_int), .div_frac(div_frac), .tick(tick));
  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (rst);
endmodule
