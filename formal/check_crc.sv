// F-CRC-1 (docs/formal.md): the serial CRC unit equals a combinational CRC spec for every message
// of up to MAXN bits, fed in any split into 1-16 bit pieces, and every RESID.
//
// One run per configuration, so the spec's shifts are constants (a variable width makes the
// solver build barrel shifters and it does not finish):
//   PRESET 0-5: the unit loads preset PRESET (`crc preset`), and the harness also checks
//               that CRC_CFG / CRC_POLY read back that preset's values;
//   PRESET 7:   width W, from host writes: POLY, refout, init and xorout are all free.
//
// The spec is the textbook definition, not the unit's LFSR step: for a message
// M = m0 m1 ... m(n-1) in line order,
//     R = ( INIT * x^n  +  M(x) * x^W )  mod  G(x),    G(x) = x^W + POLY(x),
//     M(x) = m0 x^(n-1) + ... + m(n-1),
// computed by long division over GF(2). The result and the residue check are then compared
// through the unit's outputs (result, match), so nothing inside pex_crc is read.
`default_nettype none
module check_crc #(
    parameter MAXN   = 24,
    parameter PRESET = `PRESET_N,
    parameter W      = 32           // PRESET 7 only
) (
    input wire        clk,
    input wire        rst,
    input wire        feed,
    input wire [15:0] feed_bits,
    input wire [4:0]  feed_n,
    input wire        op_init,
    input wire        op_preset,
    input wire [2:0]  preset,
    input wire        cfg_we,
    input wire        poly_lo_we,
    input wire        poly_hi_we,
    input wire        resid_lo_we,
    input wire        resid_hi_we,
    input wire [15:0] wdata
);
  wire [4:0]  room;
  wire        busy, match;
  wire [15:0] result, cfg_rd;
  wire [31:0] poly_rd, resid_rd;
  pex_crc dut (
      .clk(clk), .rst(rst), .feed(feed), .feed_bits(feed_bits), .feed_n(feed_n),
      .op_init(op_init), .op_preset(op_preset), .preset(preset), .room(room), .busy(busy),
      .match(match), .result(result), .cfg_we(cfg_we), .poly_lo_we(poly_lo_we),
      .poly_hi_we(poly_hi_we), .resid_lo_we(resid_lo_we), .resid_hi_we(resid_hi_we),
      .wdata(wdata), .cfg_rd(cfg_rd), .poly_rd(poly_rd), .resid_rd(resid_rd));

  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (rst);

  // ---- the caller's contract (what pex_engine guarantees, isa.md 11)
  wire cfg_change = cfg_we | poly_lo_we | poly_hi_we | op_preset;
  always @(*) begin
    if (feed) assume (feed_n >= 5'd1 && feed_n <= 5'd16 && feed_n <= room);
    if (op_init || op_preset) assume (!busy);
  end

  // ---- the configuration under test (isa.md 11 table)
  localparam integer WW = PRESET == 0 ? 5 : PRESET == 1 ? 16 : PRESET == 2 ? 16 :
                          PRESET == 3 ? 15 : PRESET == 4 ? 8 : PRESET == 5 ? 1 : W;
  localparam [31:0] PPOLY = PRESET == 0 ? 32'h05 : PRESET == 1 ? 32'h8005 :
                            PRESET == 2 ? 32'h1021 : PRESET == 3 ? 32'h4599 :
                            PRESET == 4 ? 32'h07 : 32'h1;
  localparam [3:0] PFLAGS = PRESET == 0 ? 4'b111 : PRESET == 1 ? 4'b111 :   // {xor, init, refout}
                            PRESET == 2 ? 4'b010 : 4'b000;
  localparam [31:0] MASK = WW == 32 ? 32'hFFFF_FFFF : (32'd1 << WW) - 32'd1;
  always @(*) begin
    if (PRESET < 7) begin
      assume (!cfg_we && !poly_lo_we && !poly_hi_we);   // only the preset sets the config
      if (op_preset) assume (preset == PRESET);
    end else begin
      assume (!op_preset);
      if (cfg_we) assume (wdata[4:0] == WW - 1);         // width fixed, flags free
    end
  end

  // ---- harness state: the message fed since the last init, in line order
  reg        active = 1'b0;                   // an init happened and the config has not changed
  reg [31:0] init_v;                     // INIT for that message
  reg [MAXN-1:0] msg;                    // msg[i] = i-th bit fed
  reg [6:0]  fed;                        // bits fed so far
  wire [15:0] fmask = (feed_n >= 5'd16) ? 16'hFFFF : ((16'd1 << feed_n) - 16'd1);
  always @(*) if (active) assume (!feed || fed + feed_n <= MAXN);

  // config as the host reads it back
  wire [4:0]  wm1    = cfg_rd[4:0];
  wire        refout = cfg_rd[5], init1 = cfg_rd[6], xor1 = cfg_rd[7];
  wire [31:0] mask   = MASK;
  wire [31:0] poly_c = PRESET < 7 ? PPOLY : poly_rd;   // the polynomial the spec divides by
  reg cfg_ok = 1'b0;                                           // the unit holds the config under test
  always @(posedge clk)
    if (rst)                         cfg_ok <= 1'b0;
    else if (PRESET < 7 && op_preset) cfg_ok <= 1'b1;   // cfg writes are assumed away
    else if (PRESET == 7 && cfg_we)   cfg_ok <= 1'b1;   // width is assumed to be W

  always @(posedge clk) begin
    if (rst || cfg_change) begin
      active <= 1'b0;
    end else if (op_init && cfg_ok) begin
      active <= 1'b1;
      init_v <= init1 ? mask : 32'd0;
      msg    <= feed ? (feed_bits & fmask) : {MAXN{1'b0}};
      fed    <= feed ? feed_n : 7'd0;
    end else if (feed && active) begin
      msg <= msg | ((feed_bits & fmask) << fed);
      fed <= fed + feed_n;
    end
  end

  // ---- the spec, by long division
  // n is variable, so the message is first aligned: A = M(x) x^W + INIT x^n is built by
  // shifting a fixed MAXN-bit window, then divided with constant shifts only.
  function [31:0] crc_spec(input [31:0] init, input [MAXN-1:0] m, input [6:0] n,
                           input [31:0] g_low);
    reg [MAXN+31:0] a, g;
    reg [MAXN-1:0]  mr;
    integer i, d;
    begin
      for (i = 0; i < MAXN; i = i + 1) mr[MAXN-1-i] = m[i];   // m0 at the top
      // M(x) = m0 x^(n-1) + ...: take the top n bits of mr; INIT x^n
      a = (({{32{1'b0}}, mr} >> (MAXN - n)) << WW) ^ ({{MAXN{1'b0}}, init} << n);
      g = ({{MAXN{1'b0}}, g_low & MASK}) | ({{(MAXN+31){1'b0}}, 1'b1} << WW);
      for (d = MAXN + 31; d >= WW; d = d - 1)              // a mod g, top bit down
        if (a[d]) a = a ^ (g << (d - WW));
      crc_spec = a[31:0];
    end
  endfunction

  function [31:0] rev_w(input [31:0] v);              // reverse the low W bits
    integer i;
    begin
      rev_w = 32'd0;
      for (i = 0; i < WW; i = i + 1) rev_w[WW - 1 - i] = v[i];
    end
  endfunction

  wire [6:0]  consumed = fed - (7'd16 - {2'b0, room});
  wire [31:0] r_spec   = crc_spec(init_v, msg, consumed, poly_c);
  wire [31:0] res_spec = ((refout ? rev_w(r_spec) : r_spec) ^ (xor1 ? mask : 32'd0));

  always @(*) if (f_past_valid && !rst && active) begin
    if (PRESET < 7) begin                                               // preset loaded right
      assert (wm1 == WW - 1 && {xor1, init1, refout} == PFLAGS[2:0]);
      assert (poly_rd == PPOLY);
    end
    assert (result == res_spec[15:0]);                                  // F-CRC-1 result
    assert (match == ((r_spec & mask) == (resid_rd & mask)));           // F-CRC-1 check
  end

  // the check is not vacuous: a full message is consumed with a wide CRC
  always @(*) cover (f_past_valid && !rst && active && !busy && consumed == MAXN);
endmodule
