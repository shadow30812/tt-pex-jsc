// pex_clkdiv: fractional clock-enable divider, exactly the algorithm of isa.md section 3.
//   if cnt == 0: tick, {carry, acc} = acc + frac, cnt = int - 1 + carry
//   else:        cnt = cnt - 1
// int = 0 is treated as 1. The divider only advances while en (CTRL.en) is set and
// holds its phase otherwise; reset and restart clear the phase, so the first enabled
// cycle after them ticks.
`default_nettype none

module pex_clkdiv (
    input  wire        clk,
    input  wire        rst,
    input  wire        en,
    input  wire        restart,
    input  wire [15:0] div_int,
    input  wire [7:0]  div_frac,
    output wire        tick
);
  reg [15:0] cnt;
  reg [7:0]  acc;

  wire [15:0] int_eff = (div_int == 16'd0) ? 16'd1 : div_int;
  wire [8:0]  sum     = {1'b0, acc} + {1'b0, div_frac};

  assign tick = en & (cnt == 16'd0);

  always @(posedge clk) begin
    if (rst || restart) begin
      cnt <= 16'd0;
      acc <= 8'd0;
    end else if (!en) begin
      // hold
    end else if (cnt == 16'd0) begin
      acc <= sum[7:0];
      cnt <= int_eff - 16'd1 + {15'd0, sum[8]};
    end else begin
      cnt <= cnt - 16'd1;
    end
  end
endmodule
