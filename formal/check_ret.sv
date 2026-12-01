// F-RET-1 and F-RET-2 (docs/formal.md): ISA retirement checker for one real engine (pex_engine,
// 64-word FF IMEM, no CRC, no codec). The expected effect of every instruction below is
// written here from docs/isa.md section 5 alone, not from the RTL, and compared with the
// engine's architectural registers after each retirement. Every input is free: programs
// (any instruction words), configuration, pins, FIFOs, IRQ flags, host writes, halt, step,
// breakpoints, restart.
//   F-RET-1  when an instruction retires, the next cycle's PC, X, Y, ISR, OSR, isr_cnt and
//            FLAG are what isa.md says, for JMP, JMPF, SET (X, Y, FLAG, pins, pindirs), LDX,
//            LDY, ALU, MOV (sources X, Y, zero, ISR, OSR; every destination), IN (sources
//            X, Y, zero, ISR, OSR; autopush off), OUT (every destination but the codec;
//            autopull off), IRQ, TMR and SYS (nop, halt, bkpt, snap, sync); registers the
//            instruction does not name keep their values. Not checked: WAIT and PUSH/PULL
//            (their FLAG depends on timer and FIFO state), pin and STATUS sources.
//   F-RET-2  in a cycle with no retirement, no host register write and no restart, none of
//            those registers changes
// The checker sees the engine only from outside: the IR is a shadow copy of the program the
// host wrote (a retirement is checked once its word has been written since reset), and the
// registers are the host read ports (FIFO_STAT for isr_cnt and FLAG). osr_cnt is not visible
// there; the lockstep tests compare it on every retirement.
// Bounded model check from reset (riscv-formal style), not an induction proof.
`default_nettype none
module check_ret (
    input wire        clk,
    input wire        rst,
    input wire        restart,
    input wire        en,
    input wire [15:0] cfg_wrap,
    input wire [15:0] cfg_execctrl,
    input wire [15:0] cfg_shiftctrl,
    input wire [15:0] cfg_pinctrl0,
    input wire [15:0] h_wdata,
    input wire        h_pc_we, h_x_we, h_y_we, h_isr_we, h_osr_we, h_dbg_we,
    input wire        prog_we,
    input wire [7:0]  prog_addr,
    input wire [15:0] prog_data,
    input wire [23:0] pin_in
);
  wire [18:0] f_iss;
  wire [15:0] h_pc_rd, h_x_rd, h_y_rd, h_isr_rd, h_osr_rd, h_fifo_stat_rd;
  wire        halted;
  pex_engine #(.ENG(0), .IMEM_DEPTH(64), .IMEM_IMPL("FF"), .FIFO_DEPTH(2), .HAS_CRC(0)) dut (
      .clk(clk), .rst(rst), .restart(restart), .en(en),
      .cfg_wrap(cfg_wrap), .cfg_execctrl(cfg_execctrl), .cfg_shiftctrl(cfg_shiftctrl),
      .cfg_pinctrl0(cfg_pinctrl0), .h_wdata(h_wdata),
      .h_pc_we(h_pc_we), .h_x_we(h_x_we), .h_y_we(h_y_we), .h_isr_we(h_isr_we),
      .h_osr_we(h_osr_we), .h_dbg_we(h_dbg_we),
      .prog_we(prog_we), .prog_addr(prog_addr), .prog_data(prog_data), .pin_in(pin_in),
      .h_pc_rd(h_pc_rd), .h_x_rd(h_x_rd), .h_y_rd(h_y_rd), .h_isr_rd(h_isr_rd),
      .h_osr_rd(h_osr_rd), .h_fifo_stat_rd(h_fifo_stat_rd), .halted(halted), .f_iss(f_iss));
  wire retire = f_iss[15];

  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (rst);
  // The host bridge loads programs only into a halted engine and needs many cycles per SPI
  // frame before it can start it; the engine is not started in the cycle right after a write.
  reg pw = 1'b0;
  always @(posedge clk) pw <= prog_we & halted;
  always @(*) if (pw) assume (halted);

  // ---------------------------------------------------------------- shadow program
  reg [15:0] mem [0:63];
  reg [63:0] written = 64'd0;
  always @(posedge clk)
    if (rst) written <= 64'd0;
    else if (prog_we && halted) begin
      mem[prog_addr[5:0]] <= prog_data;
      written[prog_addr[5:0]] <= 1'b1;
    end

  // ---------------------------------------------------------------- architectural state
  wire [5:0]  pc   = h_pc_rd[5:0];
  wire [15:0] x    = h_x_rd, y = h_y_rd, isr = h_isr_rd, osr = h_osr_rd;
  wire [4:0]  icnt = h_fifo_stat_rd[13:9];
  wire        flag = h_fifo_stat_rd[8];
  wire [15:0] ir   = mem[pc];
  wire [3:0]  op   = ir[15:12];
  wire [7:0]  a    = ir[7:0];

  // ---------------------------------------------------------------- isa.md section 5
  wire [5:0] top = cfg_wrap[5:0], bottom = cfg_wrap[11:6];
  wire [5:0] seq = (pc == top) ? bottom : pc + 6'd1;          // 4.3
  wire       in_right = cfg_shiftctrl[10], out_right = cfg_shiftctrl[11];
  wire       autopush = cfg_shiftctrl[8],  autopull  = cfg_shiftctrl[9];
  wire [4:0] jmp_pin  = cfg_execctrl[9:5];
  wire [4:0] n        = (a[3:0] == 4'd0) ? 5'd16 : {1'b0, a[3:0]};

  function [15:0] mask(input [4:0] k);                        // k low ones, k = 1..16
    mask = (k == 5'd16) ? 16'hFFFF : ((16'd1 << k) - 16'd1);
  endfunction
  function [15:0] rev(input [15:0] v);
    integer i;
    for (i = 0; i < 16; i = i + 1) rev[i] = v[15 - i];
  endfunction
  function [15:0] regsrc(input [2:0] s, input [15:0] vx, vy, vi, vo);  // IN 5.5, MOV 5.8
    case (s)
      3'd1: regsrc = vx;  3'd2: regsrc = vy;  3'd6: regsrc = vi;  3'd7: regsrc = vo;
      default: regsrc = 16'd0;
    endcase
  endfunction

  reg        chk;                         // a retirement of this kind is checked
  reg [5:0]  e_pc;
  reg [15:0] e_x, e_y, e_isr, e_osr;
  reg [4:0]  e_icnt;
  reg        e_flag;
  reg [15:0] s, d, r, v;
  always @(*) begin
    chk = 1'b0;  e_pc = seq;  e_x = x;  e_y = y;  e_isr = isr;  e_osr = osr;
    e_icnt = icnt;  e_flag = flag;  s = 16'd0;  d = 16'd0;  r = 16'd0;  v = 16'd0;
    case (op)
      4'h0: begin                                             // JMP 5.2
        chk = 1'b1;
        case (a[7:6])
          2'd0: e_pc = a[5:0];
          2'd1: if (x == 16'd0) e_pc = a[5:0];
          2'd2: begin if (x != 16'd0) e_pc = a[5:0];  e_x = x - 16'd1; end
          2'd3: begin if (y != 16'd0) e_pc = a[5:0];  e_y = y - 16'd1; end
        endcase
      end
      4'h1: begin                                             // JMPF 5.3
        chk = !(a[7:6] == 2'd2 && jmp_pin > 5'd23);
        case (a[7:6])
          2'd0: if (y == 16'd0) e_pc = a[5:0];
          2'd1: if (x != y) e_pc = a[5:0];
          2'd2: if (pin_in[jmp_pin]) e_pc = a[5:0];
          2'd3: if (flag) e_pc = a[5:0];
        endcase
      end
      4'h3: if (!autopush && !a[4] && a[7:5] != 3'd0 && a[7:5] != 3'd4 && a[7:5] != 3'd5) begin
        chk = 1'b1;                                           // IN 5.5
        s = regsrc(a[7:5], x, y, isr, osr) & mask(n);
        if (in_right) e_isr = (n == 5'd16) ? s : ((isr >> n) | (s << (5'd16 - n)));
        else          e_isr = (n == 5'd16) ? s : ((isr << n) | s);
        e_icnt = ({1'b0, icnt} + {1'b0, n} > 6'd16) ? 5'd16 : icnt + n;
      end
      4'h4: if (!autopull && !a[4] && a[7:5] != 3'd4) begin   // OUT 5.6
        chk = 1'b1;
        if (out_right) begin d = osr & mask(n);  e_osr = (n == 5'd16) ? 16'd0 : osr >> n; end
        else begin d = (osr >> (5'd16 - n)) & mask(n);  e_osr = (n == 5'd16) ? 16'd0 : osr << n; end
        case (a[7:5])
          3'd1: e_x = d;
          3'd2: e_y = d;
          3'd6: e_pc = d[5:0];
          3'd7: begin e_isr = d;  e_icnt = n; end
          default: ;                                          // pins, null, pindirs
        endcase
      end
      4'h6: if (a[2:0] != 3'd0 && a[2:0] != 3'd4 && a[2:0] != 3'd5) begin  // MOV 5.8
        chk = 1'b1;
        s = regsrc(a[2:0], x, y, isr, osr);
        case (a[4:3])
          2'd0: v = s;
          2'd1: v = ~s;
          2'd2: v = rev(s);
          2'd3: v = {s[7:0], s[15:8]};
        endcase
        case (a[7:5])
          3'd1: e_x = v;
          3'd2: e_y = v;
          3'd3: e_flag = (v != 16'd0);
          3'd4: e_pc = v[5:0];
          3'd5: begin e_isr = v;  e_icnt = 5'd0; end
          3'd6: e_osr = v;
          default: ;                                          // pins, pindirs
        endcase
      end
      4'h7: if (a[7:5] <= 3'd4) begin                         // SET 5.9
        chk = 1'b1;
        case (a[7:5])
          3'd1: e_x = {11'd0, a[4:0]};
          3'd2: e_y = {11'd0, a[4:0]};
          3'd4: e_flag = a[0];
          default: ;                                          // pins, pindirs
        endcase
      end
      4'h8: begin chk = 1'b1;  e_x = {x[7:0], a}; end         // LDX 5.10
      4'h9: begin chk = 1'b1;  e_y = {y[7:0], a}; end         // LDY 5.10
      4'hA: begin                                             // ALU 5.11
        chk = 1'b1;
        r = a[4] ? y : x;
        case (a[7:5])
          3'd0: r = r + {12'd0, a[3:0]};
          3'd1: r = r - {12'd0, a[3:0]};
          3'd2: r = r + (a[4] ? x : y);
          3'd3: r = r - (a[4] ? x : y);
          3'd4: r = r ^ (a[4] ? x : y);
          3'd5: r = r & (a[4] ? x : y);
          3'd6: r = r << a[3:0];
          3'd7: r = r >> a[3:0];
        endcase
        if (a[4]) e_y = r; else e_x = r;
        e_flag = (r == 16'd0);
      end
      4'hC, 4'hD: chk = 1'b1;                                 // IRQ 5.13, TMR 5.14
      4'hF: chk = (a[7:5] <= 3'd4);                           // SYS 5.16
      default: ;
    endcase
  end

  // ---------------------------------------------------------------- compare
  wire host = h_pc_we | h_x_we | h_y_we | h_isr_we | h_osr_we | restart | rst;
  reg        c_ret = 1'b0, c_idle = 1'b0;
  reg [5:0]  q_pc;
  reg [15:0] q_x, q_y, q_isr, q_osr;
  reg [4:0]  q_icnt;
  reg        q_flag;
  always @(posedge clk) begin
    c_ret  <= f_past_valid && retire && chk && written[pc] && !host;
    c_idle <= f_past_valid && !retire && !host;
    if (retire) begin
      q_pc <= e_pc;  q_x <= e_x;  q_y <= e_y;  q_isr <= e_isr;  q_osr <= e_osr;
      q_icnt <= e_icnt;  q_flag <= e_flag;
    end else begin
      q_pc <= pc;  q_x <= x;  q_y <= y;  q_isr <= isr;  q_osr <= osr;
      q_icnt <= icnt;  q_flag <= flag;
    end
  end
  always @(*) if (c_ret || c_idle) begin
    assert (pc == q_pc);                                      // F-RET-1 / F-RET-2
    assert (x == q_x);
    assert (y == q_y);
    assert (isr == q_isr);
    assert (osr == q_osr);
    assert (icnt == q_icnt);
    assert (flag == q_flag);
  end

  // not vacuous: a checked retirement of each class, one cover each (docs/formal.md)
  reg [3:0] q_op = 4'd0;
  reg       q_jt = 1'b0;                                      // that jump was taken
  always @(posedge clk) begin q_op <= op;  q_jt <= (e_pc != seq); end
  always @(*) cover (c_ret && q_op == 4'h0 && q_jt);          // JMP, taken
  always @(*) cover (c_ret && q_op == 4'h0 && !q_jt);         // JMP, not taken
  always @(*) cover (c_ret && q_op == 4'h1 && q_jt);          // JMPF, taken
  always @(*) cover (c_ret && q_op == 4'h3);                  // IN
  always @(*) cover (c_ret && q_op == 4'h4);                  // OUT
  always @(*) cover (c_ret && q_op == 4'h6);                  // MOV
  always @(*) cover (c_ret && q_op == 4'h7);                  // SET
  always @(*) cover (c_ret && q_op == 4'h8);                  // LDX
  always @(*) cover (c_ret && q_op == 4'hA);                  // ALU
  always @(*) cover (c_ret && q_op == 4'hF);                  // SYS
endmodule
