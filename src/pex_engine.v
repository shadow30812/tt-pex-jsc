// pex_engine: one PEX engine (isa.md sections 2-9), with its IMEM, FIFOs and CRC unit.
//
// Every cycle the engine works out, combinationally, what its current instruction
// (IR = IMEM[PC]) would do if attempted now, and whether it may complete:
//
//   attempt = tick & running & delay == 0
//   then, in priority order: breakpoint (halt before executing), trap (illegal encoding:
//   halt, nothing executes), blocked (side-set on the first attempt only, PC holds),
//   retire (all effects, delay = D, PC = next PC).
//
// All effects land at the clock edge, so they are visible from the next cycle (isa.md 4.1).
// The registered IMEM read is addressed with the *next* PC, so IR is always IMEM[PC].
`default_nettype none

module pex_engine #(
    parameter ENG        = 0,      // this engine's index (relative IRQ numbering)
    parameter IMEM_DEPTH = 64,
    parameter IMEM_IMPL  = "FF",
    parameter FIFO_DEPTH = 4,
    parameter HAS_CRC    = 1,
    parameter [0:0] HAS_CODEC = 1'b0   // line codec (isa.md 13, pex_codec)
) (
    input  wire        clk,
    input  wire        rst,
    // control (CTRL)
    input  wire        en,
    input  wire        restart,
    input  wire        div_restart,
    // configuration registers (storage in pex_csr)
    input  wire [15:0] cfg_clkdiv_int,
    input  wire [15:0] cfg_clkdiv_frac,
    input  wire [15:0] cfg_wrap,
    input  wire [15:0] cfg_execctrl,
    input  wire [15:0] cfg_shiftctrl,
    input  wire [15:0] cfg_pinctrl0,
    input  wire [15:0] cfg_pinctrl1,
    input  wire [15:0] cfg_tmr_reload0,
    input  wire [15:0] cfg_tmr_reload1,
    input  wire [15:0] cfg_tmr_prescale,
    // host access to engine-owned registers
    input  wire [15:0] h_wdata,
    input  wire        h_pc_we, h_x_we, h_y_we, h_isr_we, h_osr_we, h_dbg_we,
    input  wire        h_txfifo_we,
    input  wire [15:0] h_txfifo_data,
    input  wire        h_rxfifo_re,
    input  wire        h_crc_cfg_we, h_crc_poly_lo_we, h_crc_poly_hi_we,
    input  wire        h_crc_resid_lo_we, h_crc_resid_hi_we,
    input  wire        h_clr_bkpt, h_clr_trap,
    input  wire        h_cdc_ctrl_we, h_cdc_bitp_we, h_cdc_pins_we, h_cdc_sync_we, h_cdc_smask_we,
    output wire [15:0] h_cdc_ctrl_rd, h_cdc_bitp_rd, h_cdc_pins_rd, h_cdc_sync_rd,
    output wire [15:0] h_cdc_smask_rd, h_cdc_stat_rd,
    output wire [15:0] h_pc_rd, h_x_rd, h_y_rd, h_isr_rd, h_osr_rd, h_dbg_rd,
    output wire [15:0] h_rxfifo_rd, h_fifo_stat_rd,
    output wire [15:0] h_crc_cfg_rd, h_crc_poly_lo_rd, h_crc_poly_hi_rd,
    output wire [15:0] h_crc_resid_lo_rd, h_crc_resid_hi_rd, h_crc_result_rd,
    output wire [7:0]  rx_level,
    output wire        rx_empty,
    output wire        tx_full,
    // program load
    input  wire        prog_we,
    input  wire [7:0]  prog_addr,
    input  wire [15:0] prog_data,
    // status
    output wire        halted,
    output reg         st_bkpt,
    output reg         st_trap,
    // pins
    input  wire [23:0] pin_in,
    output wire [23:0] pin_out,        // po / pd with the codec override (isa.md 13.2)
    output wire [23:0] pin_dir,
    // shared state
    input  wire [15:0] tstamp,
    input  wire [7:0]  irq_flags,
    output wire [7:0]  irq_set,
    output wire [7:0]  irq_clr,
    output wire        sync_arrived,
    output wire [3:0]  sync_mask,
    input  wire        sync_release,
    // FIFO chaining: our PUSH with chain goes to engine (e+1)'s TX FIFO
    output wire        chain_push,
    output wire [15:0] chain_data,
    input  wire        chain_full,       // next engine's TX FIFO is full
    input  wire        chain_in_push,    // previous engine pushes into our TX FIFO
    input  wire [15:0] chain_in_data
`ifdef FORMAL
    // issue signals for formal/check_iss.sv (docs/formal.md); formal only
  , output wire [18:0] f_iss
`endif
);
  localparam AW = $clog2(IMEM_DEPTH);
  localparam LW = $clog2(FIFO_DEPTH) + 1;
  localparam [1:0] ENG2 = ENG;
  localparam [6:0] DEPTH7 = IMEM_DEPTH;

  // ------------------------------------------------------------------ state
  reg [AW-1:0] pc;
  reg [15:0]   x, y, isr, osr;
  reg [4:0]    isr_cnt, osr_cnt;
  reg          flag;
  reg [3:0]    delay;
  reg [7:0]    snap;
  reg [15:0]   tmr_cnt, tmr_pre;
  reg          tmr_run, tmr_exp;
  reg          stalled;            // current instruction has had a failed attempt
  reg          halt;               // DBG.halt
  reg          bp_en;
  reg [5:0]    bp_addr;
  reg          bp_skip;            // resume past the breakpoint we stopped at
  reg          stepping;           // DBG.step in progress
  reg          step_done;          // the stepped instruction has retired
  reg          sync_go;            // barrier released, sync may retire
  reg          sync_arr;           // arrival bit (isa.md 8); counts only while running (Q23)

  reg [23:0]   po, pd;             // the engine's own pin registers

  wire [15:0] ir;

  // ------------------------------------------------------------------ config fields
  wire [2:0] ss_count_raw = cfg_execctrl[2:0];
  wire [2:0] ss_count     = (ss_count_raw > 3'd4) ? 3'd4 : ss_count_raw;
  wire       ss_opt       = cfg_execctrl[3];
  wire       ss_pindirs   = cfg_execctrl[4];
  wire [4:0] jmp_pin      = cfg_execctrl[9:5];
  wire [3:0] push_thr_raw = cfg_shiftctrl[3:0];
  wire [3:0] pull_thr_raw = cfg_shiftctrl[7:4];
  wire [4:0] push_thr     = (push_thr_raw == 4'd0) ? 5'd16 : {1'b0, push_thr_raw};
  wire [4:0] pull_thr     = (pull_thr_raw == 4'd0) ? 5'd16 : {1'b0, pull_thr_raw};
  wire       autopush     = cfg_shiftctrl[8];
  wire       autopull     = cfg_shiftctrl[9];
  wire       in_right     = cfg_shiftctrl[10];
  wire       out_right    = cfg_shiftctrl[11];
  wire       chain_out    = cfg_shiftctrl[14];
  wire [4:0] in_base      = cfg_pinctrl0[4:0];
  wire [4:0] out_base     = cfg_pinctrl0[9:5];
  wire [4:0] out_count_r  = cfg_pinctrl0[14:10];
  wire [4:0] out_count    = (out_count_r > 5'd16) ? 5'd16 : out_count_r;
  wire [4:0] set_base     = cfg_pinctrl1[4:0];
  wire [2:0] set_count_r  = cfg_pinctrl1[7:5];
  wire [4:0] set_count    = (set_count_r > 3'd5) ? 5'd5 : {2'd0, set_count_r};
  wire [4:0] ss_base      = cfg_pinctrl1[12:8];
  wire [AW-1:0] wrap_top    = cfg_wrap[AW-1:0];
  wire [AW-1:0] wrap_bottom = cfg_wrap[6 +: AW];

  // ------------------------------------------------------------------ helpers
  function [4:0] mod24;                   // index 0..46 -> 0..23
    input [5:0] v;
    mod24 = (v >= 6'd24) ? v[4:0] - 5'd24 : v[4:0];
  endfunction

  /* verilator lint_off UNUSEDSIGNAL */   // upper half of t is the discarded copy
  function [23:0] rotl24;
    input [23:0] v;
    input [4:0]  b;                       // 0..23
    reg   [47:0] t;
    begin
      t = {v, v} >> (5'd24 - b);          // b = 0 gives v (shift by 24)
      rotl24 = t[23:0];
    end
  endfunction
  /* verilator lint_on UNUSEDSIGNAL */

  function [15:0] lowmask;                // n ones, n = 0..16
    input [4:0] n;
    lowmask = (n >= 5'd16) ? 16'hFFFF : ((16'd1 << n) - 16'd1);
  endfunction

  function [15:0] rev16;
    input [15:0] v;
    integer k;
    for (k = 0; k < 16; k = k + 1) rev16[k] = v[15 - k];
  endfunction

  // write `count` bits of `val` (LSB first) into a 24-bit pin vector at `base`
  function [23:0] winwrite;
    input [23:0] old;
    input [15:0] val;
    input [4:0]  base;
    input [4:0]  count;
    reg   [23:0] m, d;
    begin
      m = rotl24({8'd0, lowmask(count)}, mod24({1'b0, base}));
      d = rotl24({8'd0, val}, mod24({1'b0, base}));
      winwrite = (old & ~m) | (d & m);
    end
  endfunction

  // 16-bit window of pins starting at base
  wire [4:0]  in_b   = mod24({1'b0, in_base});
  wire [47:0] in_dbl = {pin_in, pin_in} >> in_b;
  wire [15:0] inwin  = in_dbl[15:0];

  // ------------------------------------------------------------------ FIFOs
  wire [15:0] tx_dout, rx_dout;
  wire [LW-1:0] tx_lvl, rx_lvl;
  wire        tx_empty, rx_full;
  reg         c_tx_pop, c_rx_push, c_chain_push;
  reg  [15:0] rx_din, c_chain_data;
  wire        tx_pop, rx_push;

  pex_fifo #(.W(16), .DEPTH(FIFO_DEPTH)) u_tx (
      .clk(clk), .rst(rst), .flush(1'b0),
      .push(chain_in_push), .din(chain_in_data),       // chained word first,
      .push2(h_txfifo_we), .din2(h_txfifo_data),       // then the host's (Q22)
      .pop(tx_pop), .dout(tx_dout), .level(tx_lvl), .full(tx_full), .empty(tx_empty));

  pex_fifo #(.W(16), .DEPTH(FIFO_DEPTH)) u_rx (
      .clk(clk), .rst(rst), .flush(1'b0),
      .push(rx_push), .din(rx_din), .push2(1'b0), .din2(16'd0),
      .pop(h_rxfifo_re), .dout(rx_dout), .level(rx_lvl), .full(rx_full), .empty(rx_empty));

  assign rx_level = {{(8-LW){1'b0}}, rx_lvl};

  // ------------------------------------------------------------------ CRC unit
  reg         c_crc_feed, c_crc_init, c_crc_preset;
  wire        crc_feed, crc_init, crc_preset;
  reg  [15:0] crc_bits;
  reg  [4:0]  crc_n;
  wire [4:0]  crc_room;
  wire        crc_busy, crc_match;
  wire [15:0] crc_result, crc_cfg_rd;
  wire [31:0] crc_poly_rd, crc_resid_rd;

  generate if (HAS_CRC) begin : g_crc
    pex_crc u_crc (
        .clk(clk), .rst(rst),
        .feed(crc_feed), .feed_bits(crc_bits), .feed_n(crc_n),
        .op_init(crc_init), .op_preset(crc_preset), .preset(ir[2:0]),
        .room(crc_room), .busy(crc_busy), .match(crc_match), .result(crc_result),
        .cfg_we(h_crc_cfg_we), .poly_lo_we(h_crc_poly_lo_we), .poly_hi_we(h_crc_poly_hi_we),
        .resid_lo_we(h_crc_resid_lo_we), .resid_hi_we(h_crc_resid_hi_we), .wdata(h_wdata),
        .cfg_rd(crc_cfg_rd), .poly_rd(crc_poly_rd), .resid_rd(crc_resid_rd));
  end else begin : g_nocrc
    assign crc_room = 5'd0;  assign crc_busy = 1'b0;  assign crc_match = 1'b0;
    assign crc_result = 16'd0;  assign crc_cfg_rd = 16'd0;
    assign crc_poly_rd = 32'd0;  assign crc_resid_rd = 32'd0;
    wire _unused_crc = &{1'b0, crc_feed, crc_init, crc_preset, crc_bits, crc_n, ir[2:0],
                         h_crc_cfg_we, h_crc_poly_lo_we, h_crc_poly_hi_we,
                         h_crc_resid_lo_we, h_crc_resid_hi_we};
  end endgenerate

  // ------------------------------------------------------------------ divider and run state
  wire tick;
  pex_clkdiv u_div (
      .clk(clk), .rst(rst), .en(en), .restart(restart | div_restart),
      .div_int(cfg_clkdiv_int), .div_frac(cfg_clkdiv_frac[7:0]), .tick(tick));

  wire running = en & (~halt | stepping);
  assign halted = ~running;

  // ------------------------------------------------------------------ timer (isa.md 7)
  wire tmr_dec    = tmr_run & (tmr_pre == cfg_tmr_prescale);
  wire tmr_expire = tmr_dec & (tmr_cnt == 16'd1);

  // ------------------------------------------------------------------ IMEM
  reg  [AW-1:0] pc_next;
  pex_imem #(.DEPTH(IMEM_DEPTH), .IMPL(IMEM_IMPL)) u_imem (
      .clk(clk), .raddr(pc_next), .rdata(ir),
      .we(prog_we & halted), .waddr(prog_addr[AW-1:0]), .wdata(prog_data));

  // ------------------------------------------------------------------ decode
  wire [3:0] op  = ir[15:12];
  wire [3:0] ds  = ir[11:8];
  wire [7:0] opr = ir[7:0];

  // side-set and delay split of the D/S field
  wire [2:0] nd        = 3'd4 - ss_count;                  // delay bits
  wire [3:0] dly       = ds & ((4'd1 << nd) - 4'd1);
  wire [3:0] ss_field  = ds >> nd;
  wire       ss_enable = (ss_count != 3'd0) && (!ss_opt || ds[3]);
  wire [2:0] ss_n      = ss_opt ? ((ss_count == 3'd0) ? 3'd0 : ss_count - 3'd1) : ss_count;
  wire [3:0] ss_val    = ss_field & ((4'd1 << ss_n) - 4'd1);

  wire [4:0] n16 = (opr[3:0] == 4'd0) ? 5'd16 : {1'b0, opr[3:0]};   // IN/OUT bit count
  // Compare the fetched width against space left before the threshold.
  // The saturating sum still supplies the next counter value.
  wire [4:0] push_remaining = (isr_cnt >= push_thr) ? 5'd0 : push_thr - isr_cnt;
  wire push_now_fast = autopush && (n16 >= push_remaining);


  // min(16, cnt + n) for the shift counters; the sum needs 6 bits (16 + 16 = 32)
  function [4:0] sat16(input [4:0] cnt, input [4:0] n);
    reg [5:0] sum;
    begin
      sum   = {1'b0, cnt} + {1'b0, n};
      sat16 = (sum > 6'd16) ? 5'd16 : sum[4:0];
    end
  endfunction

  // engine STATUS word for MOV (isa.md 5.8)
  wire [2:0] tx_sat = (tx_lvl > 7) ? 3'd7 : tx_lvl[2:0];
  wire [2:0] rx_sat = (rx_lvl > 7) ? 3'd7 : rx_lvl[2:0];
  wire [15:0] status_word = {5'd0, tmr_exp, tmr_run, flag, rx_full, tx_empty, rx_sat, tx_sat};

  wire [4:0] ev_cdc = opr[4:0] - 5'd3;                  // WAIT codec event 3..8 -> 0..5

  // relative IRQ index
  wire [2:0] irq_idx = opr[5] ? {opr[2], opr[1:0] + ENG2} : opr[2:0];

  // ------------------------------------------------------------------ line codec
  wire [4:0]  cdc_txn, cdc_rxn;
  wire [15:0] cdc_rxb;
  wire [1:0]  cdc_rstate;
  wire        cdc_eop_req;
  wire [5:0]  cdc_events;
  reg  [4:0]  c_cdc_put_n, c_cdc_take_n;
  reg  [15:0] c_cdc_put_bits;
  reg         c_cdc_cmd;
  wire        cdc_put, cdc_take, cdc_cmd;

  generate if (HAS_CODEC) begin : g_codec
    wire       k_en, k_diff, k_drv, k_vp, k_vn;
    wire [4:0] k_p;
    pex_codec u_codec (
        .clk(clk), .rst(rst), .h_wdata(h_wdata),
        .h_ctrl_we(h_cdc_ctrl_we), .h_bitp_we(h_cdc_bitp_we), .h_pins_we(h_cdc_pins_we),
        .h_sync_we(h_cdc_sync_we), .h_smask_we(h_cdc_smask_we),
        .h_ctrl_rd(h_cdc_ctrl_rd), .h_bitp_rd(h_cdc_bitp_rd), .h_pins_rd(h_cdc_pins_rd),
        .h_sync_rd(h_cdc_sync_rd), .h_smask_rd(h_cdc_smask_rd), .h_stat_rd(h_cdc_stat_rd),
        .pin_in(pin_in), .en(k_en), .p(k_p), .diff(k_diff), .drv(k_drv), .vp(k_vp), .vn(k_vn),
        .txn(cdc_txn), .rxn(cdc_rxn), .rxb(cdc_rxb), .rstate(cdc_rstate),
        .eop_req(cdc_eop_req), .events(cdc_events),
        .put_n(cdc_put ? c_cdc_put_n : 5'd0), .put_bits(c_cdc_put_bits),
        .take_n(cdc_take ? c_cdc_take_n : 5'd0),
        .cmd_v(cdc_cmd), .cmd_op(opr[7:5]), .cmd_arg(opr[1:0]));
    // override pin p (and p+1 when differential) while the codec is enabled
    wire [23:0] m = k_en ? ((24'd1 << k_p) | (k_diff ? rotl24(24'd2, k_p) : 24'd0)) : 24'd0;
    wire [23:0] v = (k_vp ? (24'd1 << k_p) : 24'd0) | (k_vn ? rotl24(24'd2, k_p) : 24'd0);
    assign pin_out = (po & ~m) | (v & m);
    assign pin_dir = (pd & ~m) | ({24{k_drv}} & m);
  end else begin : g_nocodec
    assign cdc_txn = 5'd0;  assign cdc_rxn = 5'd0;  assign cdc_rxb = 16'd0;
    assign cdc_rstate = 2'd0;  assign cdc_eop_req = 1'b0;  assign cdc_events = 6'd0;
    assign h_cdc_ctrl_rd = 16'd0;  assign h_cdc_bitp_rd = 16'd0;  assign h_cdc_pins_rd = 16'd0;
    assign h_cdc_sync_rd = 16'd0;  assign h_cdc_smask_rd = 16'd0;  assign h_cdc_stat_rd = 16'd0;
    assign pin_out = po;  assign pin_dir = pd;
    wire _unused_cdc = &{1'b0, h_cdc_ctrl_we, h_cdc_bitp_we, h_cdc_pins_we, h_cdc_sync_we,
                         h_cdc_smask_we, cdc_put, cdc_take, cdc_cmd, c_cdc_put_n, c_cdc_take_n,
                         c_cdc_put_bits};
  end endgenerate

  // ------------------------------------------------------------------ attempt logic
  wire attempt  = tick & running & (delay == 4'd0);
  wire bp_hit   = attempt & bp_en & (pc == bp_addr[AW-1:0]) & ~bp_skip & ~stalled;

  // per-instruction results, computed below
  reg          illegal, blocked, jump;
  reg [AW-1:0] jtarget;
  reg [15:0]   n_x, n_y, n_isr, n_osr;
  reg [4:0]    n_isr_cnt, n_osr_cnt;
  reg          n_flag;
  reg [23:0]   n_out, n_dir;
  reg [7:0]    n_snap;
  reg          tmr_start, tmr_stop;
  reg [15:0]   tmr_value;
  reg          do_halt, do_bkpt, is_sync;
  reg          irq_set_first;              // set-wait: set on the first attempt only
  reg [7:0]    c_irq_set, c_irq_clr;

  // scratch
  reg [15:0] src, sval, ins, dval, osr_eff, mres;
  reg [4:0]  cnt_eff;
  reg        pull_now, push_now, cond, wcond;
  reg [31:0] wide;
  reg [15:0] alu_o;

  always @(*) begin
    illegal = 1'b0;  blocked = 1'b0;  jump = 1'b0;  jtarget = opr[AW-1:0];
    n_x = x;  n_y = y;  n_isr = isr;  n_osr = osr;  n_isr_cnt = isr_cnt;  n_osr_cnt = osr_cnt;
    n_flag = flag;  n_out = po;  n_dir = pd;  n_snap = snap;
    tmr_start = 1'b0;  tmr_stop = 1'b0;  tmr_value = 16'd0;
    do_halt = 1'b0;  do_bkpt = 1'b0;  is_sync = 1'b0;  irq_set_first = 1'b0;
    c_tx_pop = 1'b0;  c_rx_push = 1'b0;  rx_din = isr;  c_chain_push = 1'b0;  c_chain_data = isr;
    c_crc_feed = 1'b0;  crc_bits = 16'd0;  crc_n = 5'd0;  c_crc_init = 1'b0;  c_crc_preset = 1'b0;
    c_irq_set = 8'd0;  c_irq_clr = 8'd0;
    c_cdc_put_n = 5'd0;  c_cdc_put_bits = 16'd0;  c_cdc_take_n = 5'd0;  c_cdc_cmd = 1'b0;
    src = 16'd0;  sval = 16'd0;  ins = 16'd0;  dval = 16'd0;  osr_eff = osr;  mres = 16'd0;
    cnt_eff = osr_cnt;  pull_now = 1'b0;  push_now = 1'b0;  cond = 1'b0;  wcond = 1'b0;
    wide = 32'd0;  alu_o = 16'd0;

    case (op)
      4'h0: begin                                             // JMP
        if ({1'b0, opr[5:0]} >= DEPTH7) illegal = 1'b1;
        case (opr[7:6])
          2'd0: cond = 1'b1;
          2'd1: cond = (x == 16'd0);
          2'd2: begin cond = (x != 16'd0); n_x = x - 16'd1; end
          default: begin cond = (y != 16'd0); n_y = y - 16'd1; end
        endcase
        jump = cond;
      end
      4'h1: begin                                             // JMPF
        if ({1'b0, opr[5:0]} >= DEPTH7) illegal = 1'b1;
        case (opr[7:6])
          2'd0: cond = (y == 16'd0);
          2'd1: cond = (x != y);
          2'd2: cond = pin_in[mod24({1'b0, jmp_pin})];
          default: cond = flag;
        endcase
        jump = cond;
      end
      4'h2: begin                                             // WAIT
        case (opr[6:5])
          2'd0: begin
            if (opr[4:0] > 5'd23) illegal = 1'b1;
            wcond = pin_in[mod24({1'b0, opr[4:0]})];
          end
          2'd1: begin
            if (opr[4:0] > 5'd23) illegal = 1'b1;
            wcond = pin_in[mod24({1'b0, in_b} + {1'b0, opr[4:0]})];
          end
          2'd2: begin
            if (opr[4:0] > 5'd7) illegal = 1'b1;
            wcond = irq_flags[opr[2:0]];
          end
          default: begin
            case (opr[4:0])
              5'd0: wcond = tmr_exp;
              5'd1: wcond = tx_empty;
              5'd2: wcond = (inwin[7:0] != snap);
              5'd3, 5'd4, 5'd5, 5'd6, 5'd7, 5'd8: begin                // codec (13.6)
                if (!HAS_CODEC) illegal = 1'b1;
                wcond = cdc_events[ev_cdc[2:0]];
              end
              default: illegal = 1'b1;
            endcase
          end
        endcase
        if (wcond == opr[7]) n_flag = 1'b0;
        else if (tmr_expire)  n_flag = 1'b1;
        else                  blocked = 1'b1;
      end
      4'h3: begin                                             // IN
        case (opr[7:5])
          3'd0: src = inwin;
          3'd1: src = x;
          3'd2: src = y;
          3'd3: src = 16'd0;
          3'd5: src = tstamp;
          3'd6: src = isr;
          3'd7: src = osr;
          default: begin                                      // codec (13.5): oldest bit first
            if (!HAS_CODEC) illegal = 1'b1;
            src = in_right ? cdc_rxb : (rev16(cdc_rxb) >> (5'd16 - n16));
            c_cdc_take_n = n16;
          end
        endcase
        if (opr[4] && !HAS_CRC) illegal = 1'b1;
        sval = src & lowmask(n16);
        if (in_right) begin
          wide = {isr, 16'd0} >> n16;
          ins  = wide[31:16] | (sval << (5'd16 - n16));
        end else begin
          wide = {16'd0, isr} << n16;
          ins  = wide[15:0] | sval;
        end
        n_isr     = ins;
        n_isr_cnt = sat16(isr_cnt, n16);
        push_now  = push_now_fast;
            if (push_now && (chain_out ? chain_full : rx_full)) blocked = 1'b1;
        if (opr[4] && (crc_room < n16)) blocked = 1'b1;
        if (opr[4]) begin
          c_crc_feed = 1'b1;  crc_n = n16;
          crc_bits = in_right ? sval : (rev16(sval) >> (5'd16 - n16));
        end
        if (push_now) begin
          if (chain_out) begin c_chain_push = 1'b1; c_chain_data = ins; end
          else           begin c_rx_push = 1'b1;    rx_din = ins;     end
          n_isr = 16'd0;  n_isr_cnt = 5'd0;
        end
        if (opr[7:5] == 3'd4) begin
          n_flag = 1'b0;
          if (cdc_rxn < n16) begin                            // not enough bits
            blocked = (cdc_rstate == 2'd1) || (cdc_rstate == 2'd2);
            n_flag = 1'b1;  n_isr = isr;  n_isr_cnt = isr_cnt;  c_cdc_take_n = 5'd0;
            c_rx_push = 1'b0;  c_chain_push = 1'b0;  c_crc_feed = 1'b0;
          end
        end
      end
      4'h4: begin                                             // OUT
        if (opr[7:5] == 3'd4 && !HAS_CODEC) illegal = 1'b1;   // codec
        if (opr[4] && !HAS_CRC) illegal = 1'b1;
        pull_now = autopull && (osr_cnt >= pull_thr);
        if (pull_now) begin
          if (tx_empty) blocked = 1'b1;
          osr_eff = tx_dout;  cnt_eff = 5'd0;  c_tx_pop = 1'b1;
        end
        if (out_right) begin
          dval  = osr_eff & lowmask(n16);
          wide  = {16'd0, osr_eff} >> n16;
          n_osr = wide[15:0];
        end else begin
          wide  = {16'd0, osr_eff} << n16;
          dval  = wide[31:16];
          n_osr = wide[15:0];
        end
        n_osr_cnt = sat16(cnt_eff, n16);
        case (opr[7:5])
          3'd0: n_out = winwrite(po, dval, out_base, out_count);
          3'd1: n_x = dval;
          3'd2: n_y = dval;
          3'd5: n_dir = winwrite(pd, dval, out_base, out_count);
          3'd6: begin jump = 1'b1; jtarget = dval[AW-1:0]; end
          3'd7: begin n_isr = dval; n_isr_cnt = n16; end
          3'd4: begin                                         // codec, in line order
            if (5'd16 - cdc_txn < n16) blocked = 1'b1;
            c_cdc_put_n = n16;
            c_cdc_put_bits = out_right ? dval : (rev16(dval) >> (5'd16 - n16));
          end
          default: ;                                          // discard
        endcase
        if (opr[4] && (crc_room < n16)) blocked = 1'b1;
        if (opr[4]) begin
          c_crc_feed = 1'b1;  crc_n = n16;
          crc_bits = out_right ? dval : (rev16(dval) >> (5'd16 - n16));
        end
      end
      4'h5: begin                                             // PUSH / PULL
        if (opr[3:0] != 4'd0) illegal = 1'b1;
        if (!opr[7]) begin                                    // PUSH
          if (opr[6] && (isr_cnt < push_thr)) begin
            // skipped by ifc: nothing, FLAG unchanged
          end else if (opr[4] ? chain_full : rx_full) begin
            if (opr[5]) blocked = 1'b1;
            else        n_flag = 1'b1;
          end else begin
            if (opr[4]) begin c_chain_push = 1'b1; c_chain_data = isr; end
            else        begin c_rx_push = 1'b1;    rx_din = isr;     end
            n_isr = 16'd0;  n_isr_cnt = 5'd0;  n_flag = 1'b0;
          end
        end else begin                                        // PULL
          if (opr[4]) illegal = 1'b1;
          if (opr[6] && (osr_cnt < pull_thr)) begin
          end else if (tx_empty) begin
            if (opr[5]) blocked = 1'b1;
            else        n_flag = 1'b1;
          end else begin
            c_tx_pop = 1'b1;  n_osr = tx_dout;  n_osr_cnt = 5'd0;  n_flag = 1'b0;
          end
        end
      end
      4'h6: begin                                             // MOV
        case (opr[2:0])
          3'd0: src = inwin;
          3'd1: src = x;
          3'd2: src = y;
          3'd3: src = 16'd0;
          3'd4: src = status_word;
          3'd5: begin src = crc_result; if (!HAS_CRC) illegal = 1'b1;
                      if (crc_busy) blocked = 1'b1; end
          3'd6: src = isr;
          default: src = osr;
        endcase
        case (opr[4:3])
          2'd0: mres = src;
          2'd1: mres = ~src;
          2'd2: mres = rev16(src);
          default: mres = {src[7:0], src[15:8]};
        endcase
        case (opr[7:5])
          3'd0: n_out = winwrite(po, mres, out_base, out_count);
          3'd1: n_x = mres;
          3'd2: n_y = mres;
          3'd3: n_flag = (mres != 16'd0);
          3'd4: begin jump = 1'b1; jtarget = mres[AW-1:0]; end
          3'd5: begin n_isr = mres; n_isr_cnt = 5'd0; end
          3'd6: begin n_osr = mres; n_osr_cnt = 5'd0; end
          default: n_dir = winwrite(pd, mres, out_base, out_count);
        endcase
      end
      4'h7: begin                                             // SET
        case (opr[7:5])
          3'd0: n_out = winwrite(po, {11'd0, opr[4:0]}, set_base, set_count);
          3'd1: n_x = {11'd0, opr[4:0]};
          3'd2: n_y = {11'd0, opr[4:0]};
          3'd3: n_dir = winwrite(pd, {11'd0, opr[4:0]}, set_base, set_count);
          3'd4: n_flag = opr[0];
          default: illegal = 1'b1;
        endcase
      end
      4'h8: n_x = {x[7:0], opr};                              // LDX
      4'h9: n_y = {y[7:0], opr};                              // LDY
      4'hA: begin                                             // ALU
        case (opr[7:5])
          3'd0: alu_o = (opr[4] ? y : x) + {12'd0, opr[3:0]};
          3'd1: alu_o = (opr[4] ? y : x) - {12'd0, opr[3:0]};
          3'd2: alu_o = (opr[4] ? y : x) + (opr[4] ? x : y);
          3'd3: alu_o = (opr[4] ? y : x) - (opr[4] ? x : y);
          3'd4: alu_o = (opr[4] ? y : x) ^ (opr[4] ? x : y);
          3'd5: alu_o = (opr[4] ? y : x) & (opr[4] ? x : y);
          3'd6: alu_o = (opr[4] ? y : x) << opr[3:0];
          default: alu_o = (opr[4] ? y : x) >> opr[3:0];
        endcase
        if (opr[7:5] >= 3'd2 && opr[7:5] <= 3'd5 && opr[3:0] != 4'd0) illegal = 1'b1;
        if (opr[4]) n_y = alu_o; else n_x = alu_o;
        n_flag = (alu_o == 16'd0);
      end
      4'hB: begin                                             // CRC
        if (!HAS_CRC) illegal = 1'b1;
        case (opr[7:5])
          3'd0: begin if (crc_busy) blocked = 1'b1; c_crc_init = 1'b1; end
          3'd1: begin
            if (opr[4:0] == 5'd0 || opr[4:0] > 5'd16) illegal = 1'b1;
            if (crc_room < opr[4:0]) blocked = 1'b1;
            c_crc_feed = 1'b1;  crc_n = opr[4:0];
            crc_bits = rev16(x) >> (5'd16 - opr[4:0]);     // X[k-1] first
          end
          3'd2: begin if (crc_busy) blocked = 1'b1; n_flag = crc_match; end
          3'd3: begin if (crc_busy) blocked = 1'b1; c_crc_preset = 1'b1; end
          default: illegal = 1'b1;
        endcase
      end
      4'hC: begin                                             // IRQ
        if (opr[4:3] != 2'd0) illegal = 1'b1;
        case (opr[7:6])
          2'd0: c_irq_set[irq_idx] = 1'b1;
          2'd1: c_irq_clr[irq_idx] = 1'b1;
          2'd2: begin
            if (!stalled) begin irq_set_first = 1'b1; blocked = 1'b1; end
            else if (irq_flags[irq_idx]) blocked = 1'b1;
          end
          default: begin
            if (!irq_flags[irq_idx]) blocked = 1'b1;
            else c_irq_clr[irq_idx] = 1'b1;
          end
        endcase
      end
      4'hD: begin                                             // TMR
        case (opr[7:6])
          2'd0: begin tmr_start = 1'b1; tmr_value = cfg_tmr_reload0; end
          2'd1: begin tmr_start = 1'b1; tmr_value = cfg_tmr_reload1; end
          2'd2: begin tmr_start = 1'b1; tmr_value = {10'd0, opr[5:0]}; end
          default: tmr_stop = 1'b1;
        endcase
      end
      4'hE: begin                                             // CODEC (5.15)
        if (!HAS_CODEC || opr[7] || (opr[7:5] != 3'd3 && opr[4:0] != 5'd0)
            || (opr[7:5] == 3'd3 && opr[4:2] != 3'd0)) illegal = 1'b1;
        if (opr[7:5] == 3'd2 && cdc_eop_req) blocked = 1'b1;
        c_cdc_cmd = 1'b1;
      end
      default: begin                                          // SYS
        case (opr[7:5])
          3'd0: ;
          3'd1: do_halt = 1'b1;
          3'd2: begin do_halt = 1'b1; do_bkpt = 1'b1; end
          3'd3: n_snap = inwin[7:0];
          3'd4: begin is_sync = 1'b1; if (!(sync_go || sync_release)) blocked = 1'b1; end
          default: illegal = 1'b1;
        endcase
      end
    endcase
  end

  // events that actually happen this cycle
  wire exec    = attempt & ~bp_hit & ~illegal;
  wire trap    = attempt & ~bp_hit &  illegal;
  wire retire  = exec & ~blocked;
  wire first   = exec & ~stalled;                  // side-set happens now

  // side-set on top of the instruction's own pin writes (side-set wins)
  wire [23:0] ss_mask = rotl24({20'd0, (4'd1 << ss_n) - 4'd1}, mod24({1'b0, ss_base}));
  wire [23:0] ss_data = rotl24({20'd0, ss_val}, mod24({1'b0, ss_base}));
  wire        do_ss   = first & ss_enable;
  wire [23:0] out_i   = retire ? n_out : po;
  wire [23:0] dir_i   = retire ? n_dir : pd;
  wire [23:0] out_fin = (do_ss && !ss_pindirs) ? ((out_i & ~ss_mask) | (ss_data & ss_mask)) : out_i;
  wire [23:0] dir_fin = (do_ss &&  ss_pindirs) ? ((dir_i & ~ss_mask) | (ss_data & ss_mask)) : dir_i;

  // FIFO, CRC and IRQ side effects happen only when the instruction retires
  // (set-wait sets its flag on its first, failing, attempt)
  assign tx_pop     = retire & c_tx_pop;
  // Only IN and PUSH write these FIFOs. Decode already suppresses the
  // requests on codec underflow, skipped PUSH and PUSH to a full FIFO.
  // Check IN destination space and both encodings locally so WAIT, IRQ
  // and unrelated stalls do not drive the other engine's FIFO.
  wire in_can_push = (op == 4'h3) && (opr[7:5] != 3'd4 || HAS_CODEC)
                  && (!opr[4] || (HAS_CRC && crc_room >= n16));
  wire push_valid = (op == 4'h5) && !opr[7] && (opr[3:0] == 4'd0);
  wire fifo_issue = attempt && !bp_hit && (in_can_push || push_valid);
  assign rx_push    = fifo_issue && c_rx_push && !rx_full;
  assign chain_push = fifo_issue && c_chain_push && !chain_full;
  assign chain_data = c_chain_data;
  assign crc_feed   = retire & c_crc_feed;
  assign crc_init   = retire & c_crc_init;
  assign crc_preset = retire & c_crc_preset;
  assign irq_set    = (retire ? c_irq_set : 8'd0) | ((first & irq_set_first) ? (8'd1 << irq_idx) : 8'd0);
  assign irq_clr    = retire ? c_irq_clr : 8'd0;
  assign cdc_put    = retire & (c_cdc_put_n != 5'd0);
  assign cdc_take   = retire & (c_cdc_take_n != 5'd0);
  assign cdc_cmd    = retire & c_cdc_cmd;

  always @(*) begin
    if (!running)
      pc_next = pc;
    else if (retire && jump)
      pc_next = jtarget;
    else if (retire)
      pc_next = (pc == wrap_top) ? wrap_bottom : pc + 1'b1;
    else
      pc_next = pc;
    if (h_pc_we && halted) pc_next = h_wdata[AW-1:0];
  end

  // ------------------------------------------------------------------ registers
  always @(posedge clk) begin
    if (rst) begin
      pc <= {AW{1'b0}};  x <= 16'd0;  y <= 16'd0;  isr <= 16'd0;  osr <= 16'd0;
      isr_cnt <= 5'd0;  osr_cnt <= 5'd16;  flag <= 1'b0;  delay <= 4'd0;  snap <= 8'd0;
      po <= 24'd0;  pd <= 24'd0;
      tmr_cnt <= 16'd0;  tmr_pre <= 16'd0;  tmr_run <= 1'b0;  tmr_exp <= 1'b0;
      stalled <= 1'b0;  halt <= 1'b1;  bp_en <= 1'b0;  bp_addr <= 6'd0;  bp_skip <= 1'b0;
      stepping <= 1'b0;  step_done <= 1'b0;  sync_go <= 1'b0;  sync_arr <= 1'b0;
      st_bkpt <= 1'b0;  st_trap <= 1'b0;
    end else begin
      // timer runs every cycle (isa.md 7)
      if (tmr_run) begin
        if (tmr_dec) begin
          tmr_pre <= 16'd0;
          tmr_cnt <= tmr_cnt - 16'd1;
          if (tmr_expire) begin tmr_run <= 1'b0; tmr_exp <= 1'b1; end
        end else begin
          tmr_pre <= tmr_pre + 16'd1;
        end
      end

      // barrier
      if (sync_release) begin sync_arr <= 1'b0; sync_go <= 1'b1; end

      if (tick && running && delay != 4'd0) begin
        delay <= delay - 4'd1;
        if (stepping && step_done && delay == 4'd1) begin stepping <= 1'b0; step_done <= 1'b0; end
      end

      if (bp_hit) begin
        halt <= 1'b1;  st_bkpt <= 1'b1;  bp_skip <= 1'b1;
        stepping <= 1'b0;  step_done <= 1'b0;
      end

      if (trap) begin
        halt <= 1'b1;  st_trap <= 1'b1;  stepping <= 1'b0;  step_done <= 1'b0;
      end

      po <= out_fin;
      pd <= dir_fin;

      if (exec && blocked) begin
        stalled <= 1'b1;
        if (is_sync && !sync_release && !sync_go) sync_arr <= 1'b1;
      end

      if (retire) begin
        stalled <= 1'b0;  bp_skip <= 1'b0;
        pc <= pc_next;
        x <= n_x;  y <= n_y;  isr <= n_isr;  osr <= n_osr;
        isr_cnt <= n_isr_cnt;  osr_cnt <= n_osr_cnt;  flag <= n_flag;  snap <= n_snap;
        delay <= dly;
        if (tmr_start) begin
          tmr_cnt <= tmr_value;  tmr_pre <= 16'd0;
          tmr_run <= (tmr_value != 16'd0);  tmr_exp <= (tmr_value == 16'd0);
        end
        if (tmr_stop) tmr_run <= 1'b0;
        if (is_sync) begin sync_go <= 1'b0; sync_arr <= 1'b0; end
        if (do_halt) halt <= 1'b1;
        if (do_bkpt) st_bkpt <= 1'b1;
        if (stepping) begin
          if (dly == 4'd0) begin stepping <= 1'b0; step_done <= 1'b0; end
          else step_done <= 1'b1;
        end
      end

      if (!running) begin stalled <= 1'b0; sync_arr <= 1'b0; end   // halted: not at the barrier

      // host writes (registers only while halted, isa.md 9)
      if (halted) begin
        if (h_pc_we)  pc  <= h_wdata[AW-1:0];
        if (h_x_we)   x   <= h_wdata;
        if (h_y_we)   y   <= h_wdata;
        if (h_isr_we) isr <= h_wdata;
        if (h_osr_we) osr <= h_wdata;
      end
      if (h_dbg_we) begin
        halt    <= h_wdata[0];
        bp_en   <= h_wdata[2];
        bp_addr <= h_wdata[8:3];
        stepping  <= h_wdata[1] & h_wdata[0] & halt;      // step: write halt=1, step=1
        step_done <= 1'b0;
      end
      if (h_clr_bkpt) st_bkpt <= 1'b0;
      if (h_clr_trap) st_trap <= 1'b0;

      // restart (isa.md 9)
      if (restart) begin
        isr <= 16'd0;  isr_cnt <= 5'd0;  osr_cnt <= 5'd16;  delay <= 4'd0;
        tmr_run <= 1'b0;  tmr_exp <= 1'b0;  tmr_pre <= 16'd0;
        stalled <= 1'b0;  sync_go <= 1'b0;  sync_arr <= 1'b0;
      end
    end
  end

  // ------------------------------------------------------------------ host read values
  assign h_pc_rd   = {{(16-AW){1'b0}}, pc};
  assign h_x_rd    = x;
  assign h_y_rd    = y;
  assign h_isr_rd  = isr;
  assign h_osr_rd  = osr;
  assign h_dbg_rd  = {7'd0, bp_addr, bp_en, 1'b0, halt};
  assign h_rxfifo_rd    = rx_empty ? 16'd0 : rx_dout;
  wire [7:0] tx_l8 = {{(8-LW){1'b0}}, tx_lvl};
  wire [3:0] tx_l4 = tx_l8[3:0];
  wire [3:0] rx_l4 = rx_level[3:0];
  assign h_fifo_stat_rd = {2'd0, isr_cnt, flag, rx_l4, tx_l4};
  assign h_crc_cfg_rd      = crc_cfg_rd;
  assign h_crc_poly_lo_rd  = crc_poly_rd[15:0];
  assign h_crc_poly_hi_rd  = crc_poly_rd[31:16];
  assign h_crc_resid_lo_rd = crc_resid_rd[15:0];
  assign h_crc_resid_hi_rd = crc_resid_rd[31:16];
  assign h_crc_result_rd   = crc_result;
  assign sync_mask = opr[3:0];
  assign sync_arrived = sync_arr & running;

`ifdef FORMAL
  wire [5:0] f_pc6 = {{(6-AW){1'b0}}, pc};
  assign f_iss = {tick, running, attempt, retire, exec & blocked, delay, dly, f_pc6};
`endif

  wire _unused = &{1'b0, cfg_clkdiv_frac[15:8], cfg_wrap[15:12], cfg_execctrl[15:10],
                   cfg_shiftctrl[15], cfg_shiftctrl[13:12], cfg_pinctrl0[15], cfg_pinctrl1[15:13],
                   prog_addr[7:AW], in_dbl[47:16], tx_l8[7:4], ev_cdc[4:3]};
endmodule
