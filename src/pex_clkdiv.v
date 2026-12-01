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

`ifdef FORMAL
  // Checked by formal/clkdiv.sby (docs/formal.md). Not synthesized.
  // f_gap counts enabled cycles since the last tick. A window starts at a tick and is
  // "clean" while INT and FRAC keep the values they had at that tick.
  reg        f_seen  = 1'b0;            // a tick since the last reset/restart
  reg        f_fresh = 1'b1;            // no enabled cycle since the last reset/restart
  reg        f_clean = 1'b0;
  reg [16:0] f_gap;
  reg [15:0] f_int;
  reg [7:0]  f_frac;
  wire       f_same = (int_eff == f_int) && (div_frac == f_frac);
  always @(posedge clk)
    if (rst || restart) begin
      f_seen <= 1'b0;  f_fresh <= 1'b1;  f_clean <= 1'b0;
    end else if (en) begin
      f_fresh <= 1'b0;
      if (tick) begin
        f_seen <= 1'b1;  f_clean <= 1'b1;  f_gap <= 17'd1;
        f_int  <= int_eff;  f_frac <= div_frac;
      end else begin
        f_gap   <= f_gap + 17'd1;
        f_clean <= f_clean & f_same;
      end
    end else
      f_clean <= f_clean & f_same;

  always @(*) if (!rst && !restart) begin
    // F-DIV-1: the first tick comes on the first enabled cycle after reset or restart
    if (f_fresh) assert (cnt == 16'd0);
    if (f_seen && f_clean && f_same) begin
      // invariant: cycles elapsed + cycles left = INT, or INT + 1 after a carry
      assert ({1'b0, cnt} + f_gap == {1'b0, f_int} ||
              ({1'b0, cnt} + f_gap == {1'b0, f_int} + 17'd1 && f_frac != 8'd0));
      // F-DIV-2: so every tick spacing is INT or INT + 1 cycles, exactly INT when FRAC = 0
      if (tick) assert (f_gap == {1'b0, f_int} || (f_gap == {1'b0, f_int} + 17'd1 && f_frac != 8'd0));
    end
    cover (tick && f_seen && f_clean && f_same && f_gap == {1'b0, f_int} + 17'd1);
  end
`endif
endmodule
