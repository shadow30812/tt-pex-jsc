// Bench wrapper for pex_host_spi: a 256-word register file, per-engine program
// memories and real pex_fifo TX/RX FIFOs, so the bench can check every command end to end.
`default_nettype none
`timescale 1ns / 1ps

module tb_host_spi (
    input  wire       clk,
    input  wire       rst,
    input  wire       sck,
    input  wire       cs_n,
    input  wire       mosi,
    output wire       miso,
    input  wire [1:0] halted,          // per engine, gates program loads
    input  wire [1:0] rx_push,         // bench pushes rx_din into engine e's RX FIFO
    input  wire [15:0] rx_din,
    input  wire [1:0] tx_pop,          // bench pops engine e's TX FIFO
    output wire [31:0] tx_dout,
    output wire [5:0]  tx_level
);
  wire [7:0]  reg_addr;
  wire        reg_we, reg_re;
  wire [15:0] reg_wdata;
  reg  [15:0] regs [0:255];
  wire [1:0]  sel;
  wire        prog_we, ftx_we, frx_re;
  wire [7:0]  prog_addr;
  wire [15:0] prog_data, ftx_data;
  reg  [15:0] prog0 [0:255];
  reg  [15:0] prog1 [0:255];
  integer reads;                       // count of reg_re strobes, read by the bench

  wire [15:0] rx_dout0, rx_dout1;
  wire [2:0]  rx_lvl0, rx_lvl1, tx_lvl0, tx_lvl1;
  wire        rx_e0, rx_e1, tx_f0, tx_f1, rx_f0, rx_f1, tx_e0, tx_e1;

  pex_host_spi #(.N_ENG(2)) dut (
      .clk(clk), .rst(rst), .sck(sck), .cs_n(cs_n), .mosi(mosi), .miso(miso),
      .st_irq(1'b1), .st_any_halted(|halted), .st_any_trap(1'b0),
      .reg_addr(reg_addr), .reg_we(reg_we), .reg_re(reg_re), .reg_wdata(reg_wdata),
      .rx_selected(2'b00), .rx_commit(),
      .reg_rdata(regs[reg_addr]),
      .sel_eng(sel), .prog_we(prog_we), .prog_addr(prog_addr), .prog_data(prog_data),
      .prog_ok(halted[sel[0]]),
      .ftx_we(ftx_we), .ftx_data(ftx_data), .ftx_full(sel[0] ? tx_f1 : tx_f0),
      .frx_re(frx_re), .frx_data(sel[0] ? rx_dout1 : rx_dout0),
      .frx_empty(sel[0] ? rx_e1 : rx_e0), .frx_level({5'd0, sel[0] ? rx_lvl1 : rx_lvl0}));

  always @(posedge clk) begin
    if (rst) reads <= 0;
    if (reg_we) regs[reg_addr] <= reg_wdata;
    if (reg_re) reads <= reads + 1;
    if (prog_we && sel == 2'd0) prog0[prog_addr] <= prog_data;
    if (prog_we && sel == 2'd1) prog1[prog_addr] <= prog_data;
  end

  pex_fifo #(.DEPTH(4)) u_tx0 (.clk(clk), .rst(rst), .flush(1'b0), .push(1'b0), .din(16'd0),
      .push2(ftx_we && sel == 2'd0), .din2(ftx_data), .pop(tx_pop[0]), .dout(tx_dout[15:0]), .level(tx_lvl0), .full(tx_f0), .empty(tx_e0));
  pex_fifo #(.DEPTH(4)) u_tx1 (.clk(clk), .rst(rst), .flush(1'b0), .push(1'b0), .din(16'd0),
      .push2(ftx_we && sel == 2'd1), .din2(ftx_data), .pop(tx_pop[1]), .dout(tx_dout[31:16]), .level(tx_lvl1), .full(tx_f1), .empty(tx_e1));
  pex_fifo #(.DEPTH(4)) u_rx0 (.clk(clk), .rst(rst), .flush(1'b0), .push(rx_push[0]),
      .din(rx_din), .push2(1'b0), .din2(16'd0), .pop(frx_re && sel == 2'd0), .dout(rx_dout0), .level(rx_lvl0), .full(rx_f0), .empty(rx_e0));
  pex_fifo #(.DEPTH(4)) u_rx1 (.clk(clk), .rst(rst), .flush(1'b0), .push(rx_push[1]),
      .din(rx_din), .push2(1'b0), .din2(16'd0), .pop(frx_re && sel == 2'd1), .dout(rx_dout1), .level(rx_lvl1), .full(rx_f1), .empty(rx_e1));
  assign tx_level = {tx_lvl1, tx_lvl0};

  wire _unused = &{1'b0, rx_f0, rx_f1, tx_e0, tx_e1};
endmodule
