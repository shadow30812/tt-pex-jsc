// pex_codec: the line codec of one engine (isa.md section 13). Built only when the engine's
// HAS_CODEC = 1.
//
// One combinational block computes the whole cycle from the state at the start of the cycle
// and the engine's retired action (bits out, bits taken, a codec instruction), in the order
// of the isa.md 13.3 / 13.4 pseudo-code; every register then updates at the edge. The names
// follow sw/pexsim/codec.py, which transcribes the same pseudo-code.
`default_nettype none

module pex_codec (
    input  wire        clk,
    input  wire        rst,
    // host registers (regs.yaml CDC_*): storage is here
    input  wire [15:0] h_wdata,
    input  wire        h_ctrl_we, h_bitp_we, h_pins_we, h_sync_we, h_smask_we,
    output wire [15:0] h_ctrl_rd, h_bitp_rd, h_pins_rd, h_sync_rd, h_smask_rd, h_stat_rd,
    // line
    input  wire [23:0] pin_in,         // synchronized pins, as the engine reads them
    output wire        en,             // override active
    output wire [4:0]  p,              // tx pin; p+1 too when diff
    output wire        diff,
    output wire        drv,            // pin_dir of the codec pins
    output wire        vp, vn,         // pin_out of p and p+1
    // engine view, start of cycle
    output reg  [4:0]  txn,
    output reg  [4:0]  rxn,
    output reg  [15:0] rxb,            // oldest received bit in bit 0
    output reg  [1:0]  rstate,
    output reg         eop_req,
    output wire [5:0]  events,         // WAIT event 3..8 (isa.md 13.6)
    // engine actions (only on the cycle the instruction retires)
    input  wire [4:0]  put_n,          // out codec: number of bits (0 = none)
    input  wire [15:0] put_bits,       // in line order, first bit in bit 0, upper bits 0;
                                       // used only when put_n != 0
    input  wire [4:0]  take_n,         // in codec: number of bits taken (0 = none)
    input  wire        cmd_v,          // codec instruction
    input  wire [2:0]  cmd_op,
    input  wire [1:0]  cmd_arg
);
  localparam OFF = 2'd0, HUNT = 2'd1, ACTIVE = 2'd2, ENDED = 2'd3;
  localparam NRZ = 2'd0, NRZI = 2'd1, MANCH = 2'd2;

  // ------------------------------------------------------------------ registers
  reg [11:0] r_ctrl;
  reg [15:0] r_bitp, r_sync, r_smask;
  reg [9:0]  r_pins;

  always @(posedge clk) begin
    if (rst) begin
      r_ctrl <= 12'd0;  r_bitp <= 16'd0;  r_pins <= 10'd0;  r_sync <= 16'd0;  r_smask <= 16'd0;
    end else begin
      if (h_ctrl_we)  r_ctrl  <= h_wdata[11:0];
      if (h_bitp_we)  r_bitp  <= h_wdata;
      if (h_pins_we)  r_pins  <= h_wdata[9:0];
      if (h_sync_we)  r_sync  <= h_wdata;
      if (h_smask_we) r_smask <= h_wdata;
    end
  end

  function [4:0] mod24;
    input [4:0] v;
    mod24 = (v >= 5'd24) ? v - 5'd24 : v;
  endfunction

  assign en = r_ctrl[0];
  wire [1:0] coding      = (r_ctrl[2:1] == 2'd3) ? NRZ : r_ctrl[2:1];
  assign diff = r_ctrl[3];
  wire       stuff_en    = r_ctrl[4];
  wire       stuff_equal = r_ctrl[5];
  wire [3:0] stuff_n     = {1'b0, r_ctrl[8:6]} + 4'd1;
  wire       idle_drive  = r_ctrl[9];
  wire       idle_level  = r_ctrl[10];
  wire       inv         = r_ctrl[11];
  assign p = mod24(r_pins[4:0]);
  wire [4:0] p1     = (p == 5'd23) ? 5'd0 : p + 5'd1;
  wire [4:0] rx_pin = mod24(r_pins[9:5]);

  wire [17:0] P  = {2'b0, r_bitp};
  wire [17:0] H  = {3'b0, r_bitp[15:1]};
  wire [17:0] Q3 = ({2'b0, r_bitp} + {1'b0, r_bitp, 1'b0}) >> 2;    // (3P) >> 2
  wire [17:0] PH = P + H;

  // ------------------------------------------------------------------ state
  reg [15:0] txb;
  reg        busy, lvl, tlast, stuff, md, underrun, tv, tse0;
  reg [17:0] tacc, racc;
  reg [3:0]  trun, rrun;
  reg [1:0]  eop, sym;
  reg        seen, pl, rlast, stuff_err, overrun, lq;
  reg [15:0] hist;

  // line output (isa.md 13.2), from the registers
  wire sym_k   = (sym == 2'd2);
  wire sym_se0 = (sym == 2'd3);
  assign drv = busy | (sym != 2'd0) | idle_drive;
  assign vp  = busy ? (~tse0 & tv)  : (sym_se0 ? 1'b0 : (sym_k ? ~idle_level : idle_level));
  assign vn  = busy ? (~tse0 & ~tv) : (sym_se0 ? 1'b0 : (sym_k ? idle_level : ~idle_level));

  // receive line
  wire level = diff ? pin_in[p] : pin_in[rx_pin];
  wire se0   = diff & ~pin_in[p] & ~pin_in[p1];

  assign events = {rxn >= 5'd8, en & se0, stuff_err | overrun, rstate == ENDED,
                   rstate == ACTIVE, ~busy & (txn == 5'd0) & ~eop_req};
  assign h_ctrl_rd  = {4'd0, r_ctrl};
  assign h_bitp_rd  = r_bitp;
  assign h_pins_rd  = {6'd0, r_pins};
  assign h_sync_rd  = r_sync;
  assign h_smask_rd = r_smask;
  assign h_stat_rd  = {underrun, overrun, stuff_err, rstate, busy, rxn, txn};

  // ------------------------------------------------------------------ next state
  reg [15:0] n_txb, n_rxb, n_hist;
  reg [4:0]  n_txn, n_rxn;
  reg        n_busy, n_lvl, n_tlast, n_stuff, n_md, n_underrun, n_tv, n_tse0, n_eop_req;
  reg [17:0] n_tacc, n_racc, a;
  reg [3:0]  n_trun, n_rrun;
  reg [1:0]  n_eop, n_sym, n_rstate;
  reg        n_seen, n_pl, n_rlast, n_stuff_err, n_overrun;
  reg        slot, mid, bitv, d, rbit_v, rbit, listening, edg, add_v;
  reg [4:0]  pos;

  // stuffing run (isa.md 13.3 count), saturating at 15
  function [3:0] count;
    input       b;
    input [3:0] run;
    input       last;
    input       equal;
    reg   [3:0] inc;
    begin
      inc = (run == 4'd15) ? 4'd15 : run + 4'd1;
      if (equal) count = (run != 4'd0 && b == last) ? inc : 4'd1;
      else       count = b ? inc : 4'd0;
    end
  endfunction

  always @(*) begin
    n_txb = txb;  n_txn = txn;  n_busy = busy;  n_tacc = tacc;  n_lvl = lvl;  n_trun = trun;
    n_tlast = tlast;  n_stuff = stuff;  n_eop_req = eop_req;  n_eop = eop;  n_md = md;
    n_underrun = underrun;  n_sym = sym;  n_tv = tv;  n_tse0 = tse0;
    n_rstate = rstate;  n_seen = seen;  n_racc = racc;  n_pl = pl;  n_rrun = rrun;
    n_rlast = rlast;  n_hist = hist;  n_rxb = rxb;  n_rxn = rxn;  n_stuff_err = stuff_err;
    n_overrun = overrun;
    slot = 1'b0;  mid = 1'b0;  bitv = 1'b0;  d = 1'b0;  rbit_v = 1'b0;  rbit = 1'b0;
    add_v = 1'b0;  pos = 5'd0;  a = 18'd0;

    // ---------------------------------------------------------------- transmitter
    if (busy) begin
      a = tacc + 18'd16;
      if (a >= P) begin slot = 1'b1; a = a - P; end
      else if (tacc < H && H <= a) mid = 1'b1;
      n_tacc = a;
    end else if (txn != 5'd0 || eop_req) begin               // start of frame
      n_busy = 1'b1;  slot = 1'b1;  n_tacc = 18'd0;
      n_lvl = idle_level;  n_trun = 4'd0;  n_underrun = 1'b0;
    end

    if (slot) begin
      if (eop == (diff ? 2'd3 : 2'd1)) begin                 // end sequence done
        n_busy = 1'b0;  n_eop = 2'd0;  n_tacc = 18'd0;
      end else if (eop != 2'd0) begin
        n_eop = eop + 2'd1;
        n_tse0 = diff && (eop + 2'd1) < 2'd3;
        if (!n_tse0) n_tv = idle_level;
      end else if (stuff) begin
        bitv = stuff_equal ? ~tlast : 1'b0;
        n_stuff = 1'b0;
        d = 1'b1;
      end else if (txn != 5'd0) begin
        bitv = txb[0];
        n_txb = txb >> 1;
        n_txn = txn - 5'd1;
        d = 1'b1;
      end else begin                                         // nothing left: end of packet
        if (!eop_req) n_underrun = 1'b1;
        n_eop_req = 1'b0;  n_eop = 2'd1;
        n_tse0 = diff;
        if (!diff) n_tv = idle_level;
      end
      if (d) begin                                           // send(bitv); count(bitv)
        n_tse0 = 1'b0;
        case (coding)
          NRZI: begin
            if (!(bitv ^ inv)) n_lvl = ~n_lvl;
            n_tv = n_lvl;
          end
          MANCH: begin n_tv = ~(bitv ^ inv); n_md = bitv ^ inv; end
          default: n_tv = bitv ^ inv;
        endcase
        n_trun  = count(bitv, n_trun, tlast, stuff_equal);
        n_tlast = bitv;
        if (!stuff && stuff_en && n_trun == stuff_n) n_stuff = 1'b1;
      end
    end
    if (mid && coding == MANCH && n_eop == 2'd0) n_tv = md;

    // ---------------------------------------------------------------- receiver
    listening = (rstate == HUNT || rstate == ACTIVE) && !(diff && drv);
    if ((rstate == HUNT || rstate == ACTIVE) && diff && drv) n_seen = 1'b0;
    edg = (level != lq) && !se0;
    if (listening) begin
      if (!seen) begin
        if (edg && level != idle_level) begin               // start edge
          n_seen = 1'b1;  n_racc = 18'd0;  n_pl = idle_level;  n_rrun = 4'd0;
          if (r_smask == 16'd0) n_rstate = ACTIVE;
          if (coding == MANCH) begin rbit_v = 1'b1; rbit = level ^ inv; end
        end
      end else if (coding == MANCH) begin
        a = racc + 18'd16;
        if (edg && racc >= Q3) begin
          rbit_v = 1'b1;  rbit = level ^ inv;  n_racc = 18'd0;
        end else if (a >= PH) begin
          n_rstate = ENDED;
        end else begin
          n_racc = a;
        end
      end else begin
        if (edg) begin
          n_racc = 18'd0;
        end else begin
          a = racc + 18'd16;
          if (racc < H && H <= a) begin                      // sample point
            if (diff && se0) n_rstate = ENDED;
            else begin
              rbit_v = 1'b1;
              rbit   = ((coding == NRZI) ? (level == pl) : level) ^ inv;
              n_pl   = level;
            end
          end
          n_racc = (a >= P) ? a - P : a;
        end
      end
    end

    if (rbit_v) begin                                        // bit(rbit): destuff, deliver
      if (stuff_en && n_rrun == stuff_n) begin
        if (rbit != (stuff_equal ? ~rlast : 1'b0)) n_stuff_err = 1'b1;
        n_rrun  = count(rbit, n_rrun, rlast, stuff_equal);
        n_rlast = rbit;
      end else begin
        n_rrun  = count(rbit, n_rrun, rlast, stuff_equal);
        n_rlast = rbit;
        if (n_rstate == HUNT) begin
          n_hist = {rbit, hist[15:1]};
          if ((n_hist & r_smask) == (r_sync & r_smask)) n_rstate = ACTIVE;
        end else if (n_rstate == ACTIVE) begin
          pos = rxn - take_n;
          if (pos < 5'd16) add_v = 1'b1;
          else             n_overrun = 1'b1;
        end
      end
    end

    // ---------------------------------------------------------------- engine actions
    n_rxb = rxb >> take_n;
    n_rxn = rxn - take_n;
    if (add_v) begin
      n_rxb = n_rxb | ({15'd0, rbit} << pos);
      n_rxn = n_rxn + 5'd1;
    end
    if (put_n != 5'd0) n_txb = n_txb | (put_bits << n_txn);   // engine keeps txn + n <= 16
    n_txn = n_txn + put_n;
    if (cmd_v) begin
      case (cmd_op)
        3'd0: begin                                          // hunt
          n_rstate = HUNT;  n_seen = 1'b0;  n_rxn = 5'd0;  n_rxb = 16'd0;  n_hist = 16'hFFFF;
          n_stuff_err = 1'b0;  n_overrun = 1'b0;
        end
        3'd1: n_rstate = OFF;                                // rxoff
        3'd2: n_eop_req = 1'b1;                              // eop
        default: n_sym = cmd_arg;                            // line
      endcase
    end
  end

  always @(posedge clk) begin
    if (rst || !en) begin
      txb <= 16'd0;  txn <= 5'd0;  busy <= 1'b0;  tacc <= 18'd0;  lvl <= 1'b0;  trun <= 4'd0;
      tlast <= 1'b0;  stuff <= 1'b0;  eop_req <= 1'b0;  eop <= 2'd0;  md <= 1'b0;
      underrun <= 1'b0;  sym <= 2'd0;  tv <= 1'b0;  tse0 <= 1'b0;
      rstate <= OFF;  seen <= 1'b0;  racc <= 18'd0;  pl <= 1'b0;  rrun <= 4'd0;
      rlast <= 1'b0;  hist <= 16'hFFFF;  rxb <= 16'd0;  rxn <= 5'd0;
      stuff_err <= 1'b0;  overrun <= 1'b0;  lq <= 1'b0;
    end else begin
      txb <= n_txb;  txn <= n_txn;  busy <= n_busy;  tacc <= n_tacc;  lvl <= n_lvl;
      trun <= n_trun;  tlast <= n_tlast;  stuff <= n_stuff;  eop_req <= n_eop_req;
      eop <= n_eop;  md <= n_md;  underrun <= n_underrun;  sym <= n_sym;  tv <= n_tv;
      tse0 <= n_tse0;
      rstate <= n_rstate;  seen <= n_seen;  racc <= n_racc;  pl <= n_pl;  rrun <= n_rrun;
      rlast <= n_rlast;  hist <= n_hist;  rxb <= n_rxb;  rxn <= n_rxn;
      stuff_err <= n_stuff_err;  overrun <= n_overrun;  lq <= level;
    end
  end
endmodule
