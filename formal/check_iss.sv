// F-ISS-1 and F-ISS-2 (docs/formal.md): issue timing of one real engine (pex_engine, 4-word IMEM,
// no CRC). Every input is free: program loads (so any instructions), configuration (divider,
// side-set split), pins, FIFOs, IRQ flags, barrier, host writes, halt, step, breakpoints,
// restart.
//   F-ISS-1  after an instruction retires with delay D, the engine attempts its successor on
//            exactly the (D+1)-th tick on which it is running, and on none before
//   F-ISS-2  after a blocked attempt, the engine attempts the same instruction again on the
//            very next tick on which it is running, so it completes on the first tick its
//            condition holds
// "Ticks on which it is running": the divider ticks while the engine is enabled and not
// halted; a halt pauses the count (isa.md 4, 9). A restart or a host PC write ends tracking.
`default_nettype none
module check_iss (
    input wire        clk,
    input wire        rst,
    input wire        restart,
    input wire        h_pc_we
);
  wire [18:0] f_iss;
  pex_engine #(.ENG(0), .IMEM_DEPTH(4), .IMEM_IMPL("FF"), .FIFO_DEPTH(2), .HAS_CRC(0)) dut (
      .clk(clk), .rst(rst), .restart(restart), .h_pc_we(h_pc_we), .f_iss(f_iss));
  wire       tick, running, attempt, retire, stall;
  wire [3:0] delay, dly;
  wire [5:0] pc;
  assign {tick, running, attempt, retire, stall, delay, dly, pc} = f_iss;

  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (rst);

  wire rtick = tick & running;                       // a tick on which the engine runs
  reg       trk  = 1'b0;                             // tracking since a retire
  reg [3:0] left = 4'd0;                             // running ticks still to wait
  reg       blk  = 1'b0;                             // the last attempt was blocked
  reg [5:0] blk_pc = 6'd0;
  always @(posedge clk) begin
    if (rst || restart || h_pc_we) begin
      trk <= 1'b0;  blk <= 1'b0;
    end else begin
      if (retire) begin trk <= 1'b1; left <= dly; end
      else if (rtick && left != 4'd0) left <= left - 4'd1;
      if (attempt) begin blk <= stall; blk_pc <= pc; end
    end
  end

  always @(*) if (f_past_valid && !rst) begin
    if (trk) begin
      assert (delay == left);                        // invariant
      if (rtick) assert (attempt == (left == 4'd0)); // F-ISS-1
    end
    if (blk) begin
      assert (delay == 4'd0 && pc == blk_pc);        // invariant
      if (rtick) assert (attempt);                   // F-ISS-2
    end
  end

  // not vacuous: a delay of 3 or more is waited out, and a blocked instruction retries
  reg [3:0] seen_d = 4'd0;
  always @(posedge clk) if (retire) seen_d <= dly;
  always @(*) cover (f_past_valid && !rst && trk && seen_d >= 4'd3 && rtick && attempt);
  always @(*) cover (f_past_valid && !rst && blk && rtick && attempt && !stall);
endmodule
