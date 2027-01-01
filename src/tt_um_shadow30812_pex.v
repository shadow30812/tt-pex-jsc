// tt_um_shadow30812_pex: PEX top level for Tiny Tapeout (IHP SG13CMOS5L, 8x4 tiles).
//
//   ui_in[0] SCK, ui_in[1] CS_N, ui_in[2] MOSI  host SPI (mode 0, SCK <= fclk/8)
//   uo_out[0] MISO, uo_out[1] IRQ               host SPI and interrupt
//   uio[7:0]   = G0-G7   bidirectional / open-drain protocol pins
//   ui_in[7:3] = G8-G12  protocol inputs
//   uo_out[7:2]= G13-G18 protocol outputs
//
// Data path: host SPI -> registers / FIFOs / program memories -> engines -> pin subsystem
// -> pads. See docs/isa.md and docs/regs.yaml.
`default_nettype none

// IMEM implementation: flip-flops by default; define PEX_SRAM for the IHP SRAM macro.
`ifdef PEX_SRAM
  `define PEX_IMEM_IMPL "SRAM"
`else
  `define PEX_IMEM_IMPL "FF"
`endif
// Line codec (isa.md 13) and CRC unit (isa.md 11), one bit per engine. Default: CRC in every
// engine, no codec. PEX_CODEC adds pex_codec to every engine; PEX_CODEC1 adds it to engine 1
// only and drops engine 1's CRC unit (the area-limited hardened variant, docs/codec.md).
`ifdef PEX_CODEC1
  `define PEX_CODEC_MASK 4'b0010
  `define PEX_CRC_MASK   4'b1101
`elsif PEX_CODEC
  `define PEX_CODEC_MASK 4'b1111
  `define PEX_CRC_MASK   4'b1111
`else
  `define PEX_CODEC_MASK 4'b0000
  `define PEX_CRC_MASK   4'b1111
`endif

module tt_um_shadow30812_pex #(
    parameter N_ENG      = 2,
    parameter IMEM_DEPTH = 64,
    parameter IMEM_IMPL  = `PEX_IMEM_IMPL,
    parameter FIFO_DEPTH = 4,
    parameter [3:0] CODEC_MASK = `PEX_CODEC_MASK,   // bit e: engine e has the line codec
    parameter [3:0] CRC_MASK   = `PEX_CRC_MASK      // bit e: engine e has the CRC unit
) (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
  wire rst;
  pex_reset_sync u_rst (.clk(clk), .rst_n_async(rst_n), .rst(rst));

  // ------------------------------------------------------------------ host bridge
  wire [7:0]  reg_addr;
  wire        reg_we, reg_re;
  wire [N_ENG-1:0] ex_RXFIFO_re, rx_commit;
  wire [15:0] reg_wdata, reg_rdata;
  wire [1:0]  sel_eng;
  wire        prog_we, ftx_we, frx_re;
  wire [7:0]  prog_addr;
  wire [15:0] prog_data, ftx_data;
  wire        miso;
  reg         irq_q;

  wire [N_ENG-1:0] halted, st_bkpt, st_trap, tx_full, rx_empty;
  wire [N_ENG*8-1:0]  rx_level;
  wire [N_ENG*16-1:0] rxfifo_rd;

  wire sel_ok = (sel_eng < N_ENG);
  // per-engine signals padded to 4 engines so the 2-bit engine select can index them
  wire [3:0]  halted_p   = {{(4-N_ENG){1'b0}}, halted};
  wire [3:0]  tx_full_p  = {{(4-N_ENG){1'b1}}, tx_full};
  wire [3:0]  rx_empty_p = {{(4-N_ENG){1'b1}}, rx_empty};
  wire [31:0] rx_level_p = {{(4-N_ENG){8'd0}}, rx_level};
  wire [63:0] rxfifo_p   = {{(4-N_ENG){16'd0}}, rxfifo_rd};

  pex_host_spi #(.N_ENG(N_ENG)) u_spi (
      .clk(clk), .rst(rst), .sck(ui_in[0]), .cs_n(ui_in[1]), .mosi(ui_in[2]), .miso(miso),
      .st_irq(irq_q), .st_any_halted(|halted), .st_any_trap(|st_trap),
      .reg_addr(reg_addr), .reg_we(reg_we), .reg_re(reg_re),
      .rx_selected(ex_RXFIFO_re & ~rx_empty), .rx_commit(rx_commit), .reg_wdata(reg_wdata),
      .reg_rdata(reg_rdata),
      .sel_eng(sel_eng), .prog_we(prog_we), .prog_addr(prog_addr), .prog_data(prog_data),
      .prog_ok(sel_ok & halted_p[sel_eng]),
      .ftx_we(ftx_we), .ftx_data(ftx_data), .ftx_full(~sel_ok | tx_full_p[sel_eng]),
      .frx_re(frx_re), .frx_data(rxfifo_p[16*sel_eng +: 16]),
      .frx_empty(~sel_ok | rx_empty_p[sel_eng]), .frx_level(rx_level_p[8*sel_eng +: 8]));

  // ------------------------------------------------------------------ registers
  wire [15:0] r_CTRL, r_IRQ_EN, r_GPIO_OUT_LO, r_GPIO_OUT_HI, r_GPIO_OE_LO, r_GPIO_OE_HI;
  wire [15:0] r_PIN_OWNER0, r_PIN_OWNER1, r_PIN_OWNER2, r_PIN_OWNER3, r_PIN_OWNER4;
  wire [15:0] r_PIN_OD, r_PIN_INV_LO, r_PIN_INV_HI, r_PIN_FILT0, r_PIN_FILT1, r_PIN_FILT2;
  wire [3:0]  p_CTRL_restart;
  wire        p_CTRL_div_restart;
  wire        x_STATUS_we, x_IRQ_FLAGS_we;
  wire [15:0] x_STATUS_rd, x_IRQ_FLAGS_rd, x_TSTAMP_rd, x_GPIO_IN_LO_rd, x_GPIO_IN_HI_rd;

  wire [N_ENG*16-1:0] e_CLKDIV_INT, e_CLKDIV_FRAC, e_WRAP, e_EXECCTRL, e_SHIFTCTRL;
  wire [N_ENG*16-1:0] e_PINCTRL0, e_PINCTRL1, e_TMR_RELOAD0, e_TMR_RELOAD1, e_TMR_PRESCALE;
  wire [N_ENG-1:0] ex_PC_we, ex_X_we, ex_Y_we, ex_ISR_we, ex_OSR_we, ex_DBG_we, ex_TXFIFO_we;
  wire [N_ENG-1:0] ex_CRC_CFG_we, ex_CRC_POLY_LO_we, ex_CRC_POLY_HI_we;
  wire [N_ENG-1:0] ex_CRC_RESID_LO_we, ex_CRC_RESID_HI_we;
  wire [N_ENG*16-1:0] ex_PC_rd, ex_X_rd, ex_Y_rd, ex_ISR_rd, ex_OSR_rd, ex_DBG_rd;
  wire [N_ENG*16-1:0] ex_FIFO_STAT_rd, ex_CRC_CFG_rd, ex_CRC_POLY_LO_rd, ex_CRC_POLY_HI_rd;
  wire [N_ENG*16-1:0] ex_CRC_RESID_LO_rd, ex_CRC_RESID_HI_rd, ex_CRC_RESULT_rd;
  wire [N_ENG-1:0] ex_CDC_CTRL_we, ex_CDC_BITP_we, ex_CDC_PINS_we, ex_CDC_SYNC_we, ex_CDC_SMASK_we;
  wire [N_ENG*16-1:0] ex_CDC_CTRL_rd, ex_CDC_BITP_rd, ex_CDC_PINS_rd, ex_CDC_SYNC_rd;
  wire [N_ENG*16-1:0] ex_CDC_SMASK_rd, ex_CDC_STAT_rd;

  pex_csr #(.N_ENG(N_ENG)) u_csr (
      .clk(clk), .rst(rst),
      .wr_en(reg_we), .wr_addr(reg_addr), .wr_data(reg_wdata),
      .rd_en(reg_re), .rd_addr(reg_addr), .rd_data(reg_rdata),
      .x_ID_rd(16'h5045), .x_ID_we(), .x_ID_re(),
      .x_VERSION_rd(16'h0001), .x_VERSION_we(), .x_VERSION_re(),
      .r_CTRL(r_CTRL), .p_CTRL_restart(p_CTRL_restart), .p_CTRL_div_restart(p_CTRL_div_restart),
      .x_STATUS_rd(x_STATUS_rd), .x_STATUS_we(x_STATUS_we), .x_STATUS_re(),
      .r_IRQ_EN(r_IRQ_EN),
      .x_IRQ_FLAGS_rd(x_IRQ_FLAGS_rd), .x_IRQ_FLAGS_we(x_IRQ_FLAGS_we), .x_IRQ_FLAGS_re(),
      .x_TSTAMP_rd(x_TSTAMP_rd), .x_TSTAMP_we(), .x_TSTAMP_re(),
      .r_GPIO_OUT_LO(r_GPIO_OUT_LO), .r_GPIO_OUT_HI(r_GPIO_OUT_HI),
      .r_GPIO_OE_LO(r_GPIO_OE_LO), .r_GPIO_OE_HI(r_GPIO_OE_HI),
      .x_GPIO_IN_LO_rd(x_GPIO_IN_LO_rd), .x_GPIO_IN_LO_we(), .x_GPIO_IN_LO_re(),
      .x_GPIO_IN_HI_rd(x_GPIO_IN_HI_rd), .x_GPIO_IN_HI_we(), .x_GPIO_IN_HI_re(),
      .r_PIN_OWNER0(r_PIN_OWNER0), .r_PIN_OWNER1(r_PIN_OWNER1), .r_PIN_OWNER2(r_PIN_OWNER2),
      .r_PIN_OWNER3(r_PIN_OWNER3), .r_PIN_OWNER4(r_PIN_OWNER4),
      .r_PIN_OD(r_PIN_OD), .r_PIN_INV_LO(r_PIN_INV_LO), .r_PIN_INV_HI(r_PIN_INV_HI),
      .r_PIN_FILT0(r_PIN_FILT0), .r_PIN_FILT1(r_PIN_FILT1), .r_PIN_FILT2(r_PIN_FILT2),
      .e_CLKDIV_INT(e_CLKDIV_INT), .e_CLKDIV_FRAC(e_CLKDIV_FRAC), .e_WRAP(e_WRAP),
      .e_EXECCTRL(e_EXECCTRL), .e_SHIFTCTRL(e_SHIFTCTRL),
      .e_PINCTRL0(e_PINCTRL0), .e_PINCTRL1(e_PINCTRL1),
      .ex_PC_rd(ex_PC_rd), .ex_PC_we(ex_PC_we), .ex_PC_re(),
      .ex_X_rd(ex_X_rd), .ex_X_we(ex_X_we), .ex_X_re(),
      .ex_Y_rd(ex_Y_rd), .ex_Y_we(ex_Y_we), .ex_Y_re(),
      .ex_ISR_rd(ex_ISR_rd), .ex_ISR_we(ex_ISR_we), .ex_ISR_re(),
      .ex_OSR_rd(ex_OSR_rd), .ex_OSR_we(ex_OSR_we), .ex_OSR_re(),
      .ex_DBG_rd(ex_DBG_rd), .ex_DBG_we(ex_DBG_we), .ex_DBG_re(),
      .e_TMR_RELOAD0(e_TMR_RELOAD0), .e_TMR_RELOAD1(e_TMR_RELOAD1), .e_TMR_PRESCALE(e_TMR_PRESCALE),
      .ex_TXFIFO_rd({N_ENG{16'd0}}), .ex_TXFIFO_we(ex_TXFIFO_we), .ex_TXFIFO_re(),
      .ex_RXFIFO_rd(rxfifo_rd), .ex_RXFIFO_we(), .ex_RXFIFO_re(ex_RXFIFO_re),
      .ex_FIFO_STAT_rd(ex_FIFO_STAT_rd), .ex_FIFO_STAT_we(), .ex_FIFO_STAT_re(),
      // line codec registers (isa.md 13.1): storage in pex_codec, read 0 when not built
      .ex_CDC_CTRL_rd(ex_CDC_CTRL_rd), .ex_CDC_CTRL_we(ex_CDC_CTRL_we), .ex_CDC_CTRL_re(),
      .ex_CDC_BITP_rd(ex_CDC_BITP_rd), .ex_CDC_BITP_we(ex_CDC_BITP_we), .ex_CDC_BITP_re(),
      .ex_CDC_PINS_rd(ex_CDC_PINS_rd), .ex_CDC_PINS_we(ex_CDC_PINS_we), .ex_CDC_PINS_re(),
      .ex_CDC_SYNC_rd(ex_CDC_SYNC_rd), .ex_CDC_SYNC_we(ex_CDC_SYNC_we), .ex_CDC_SYNC_re(),
      .ex_CDC_SMASK_rd(ex_CDC_SMASK_rd), .ex_CDC_SMASK_we(ex_CDC_SMASK_we), .ex_CDC_SMASK_re(),
      .ex_CDC_STAT_rd(ex_CDC_STAT_rd), .ex_CDC_STAT_we(), .ex_CDC_STAT_re(),
      .ex_CRC_CFG_rd(ex_CRC_CFG_rd), .ex_CRC_CFG_we(ex_CRC_CFG_we), .ex_CRC_CFG_re(),
      .ex_CRC_POLY_LO_rd(ex_CRC_POLY_LO_rd), .ex_CRC_POLY_LO_we(ex_CRC_POLY_LO_we), .ex_CRC_POLY_LO_re(),
      .ex_CRC_POLY_HI_rd(ex_CRC_POLY_HI_rd), .ex_CRC_POLY_HI_we(ex_CRC_POLY_HI_we), .ex_CRC_POLY_HI_re(),
      .ex_CRC_RESID_LO_rd(ex_CRC_RESID_LO_rd), .ex_CRC_RESID_LO_we(ex_CRC_RESID_LO_we), .ex_CRC_RESID_LO_re(),
      .ex_CRC_RESID_HI_rd(ex_CRC_RESID_HI_rd), .ex_CRC_RESID_HI_we(ex_CRC_RESID_HI_we), .ex_CRC_RESID_HI_re(),
      .ex_CRC_RESULT_rd(ex_CRC_RESULT_rd), .ex_CRC_RESULT_we(), .ex_CRC_RESULT_re());

  // ------------------------------------------------------------------ shared state
  // timestamp: free-running cycle counter
  reg [15:0] tstamp;
  always @(posedge clk) tstamp <= rst ? 16'd0 : tstamp + 16'd1;

  // IRQ flags: set by engines (set wins), cleared by engines and host (write 1 to clear)
  reg  [7:0] irq_flags;
  wire [N_ENG*8-1:0] eng_irq_set, eng_irq_clr;
  reg  [7:0] set_all, clr_all;
  integer k;
  always @(*) begin
    set_all = 8'd0;
    clr_all = x_IRQ_FLAGS_we ? reg_wdata[7:0] : 8'd0;
    for (k = 0; k < N_ENG; k = k + 1) begin
      set_all = set_all | eng_irq_set[8*k +: 8];
      clr_all = clr_all | eng_irq_clr[8*k +: 8];
    end
  end
  always @(posedge clk) begin
    if (rst) begin
      irq_flags <= 8'd0;
      irq_q     <= 1'b0;
    end else begin
      irq_flags <= (irq_flags & ~clr_all) | set_all;
      irq_q     <= |(irq_flags & r_IRQ_EN[7:0]);
    end
  end

  // SYNC barrier: engine e is released when it and every engine in its mask have arrived
  wire [N_ENG-1:0]   arrived;
  wire [N_ENG*4-1:0] smask;
  wire [3:0] arrived4 = {{(4-N_ENG){1'b0}}, arrived};
  reg  [N_ENG-1:0]   release_e;
  always @(*)
    for (k = 0; k < N_ENG; k = k + 1)
      release_e[k] = arrived[k] && ((arrived4 & smask[4*k +: 4]) == smask[4*k +: 4]);

  // ------------------------------------------------------------------ engines
  wire [N_ENG*24-1:0] eng_out, eng_dir;
  wire [23:0]         pin_in, gpio_in;
  wire [N_ENG-1:0]    chain_push;
  wire [N_ENG*16-1:0] chain_data;
  wire [N_ENG-1:0]    en_v = r_CTRL[N_ENG-1:0];

  genvar e;
  generate for (e = 0; e < N_ENG; e = e + 1) begin : g_eng
    localparam integer NX = (e + 1) % N_ENG;              // chain target
    localparam integer PV = (e + N_ENG - 1) % N_ENG;      // chain source
    pex_engine #(.ENG(e), .IMEM_DEPTH(IMEM_DEPTH), .IMEM_IMPL(IMEM_IMPL),
                 .FIFO_DEPTH(FIFO_DEPTH), .HAS_CRC(CRC_MASK[e]), .HAS_CODEC(CODEC_MASK[e])) u_eng (
        .clk(clk), .rst(rst),
        .en(en_v[e]), .restart(p_CTRL_restart[e]), .div_restart(p_CTRL_div_restart),
        .cfg_clkdiv_int(e_CLKDIV_INT[16*e +: 16]), .cfg_clkdiv_frac(e_CLKDIV_FRAC[16*e +: 16]),
        .cfg_wrap(e_WRAP[16*e +: 16]), .cfg_execctrl(e_EXECCTRL[16*e +: 16]),
        .cfg_shiftctrl(e_SHIFTCTRL[16*e +: 16]), .cfg_pinctrl0(e_PINCTRL0[16*e +: 16]),
        .cfg_pinctrl1(e_PINCTRL1[16*e +: 16]), .cfg_tmr_reload0(e_TMR_RELOAD0[16*e +: 16]),
        .cfg_tmr_reload1(e_TMR_RELOAD1[16*e +: 16]), .cfg_tmr_prescale(e_TMR_PRESCALE[16*e +: 16]),
        .h_wdata(reg_wdata),
        .h_pc_we(ex_PC_we[e]), .h_x_we(ex_X_we[e]), .h_y_we(ex_Y_we[e]),
        .h_isr_we(ex_ISR_we[e]), .h_osr_we(ex_OSR_we[e]), .h_dbg_we(ex_DBG_we[e]),
        .h_txfifo_we(ex_TXFIFO_we[e] | (ftx_we && sel_eng == e)),
        .h_txfifo_data(ftx_we ? ftx_data : reg_wdata),
        .h_rxfifo_re(rx_commit[e] | (frx_re && sel_eng == e)),
        .h_crc_cfg_we(ex_CRC_CFG_we[e]), .h_crc_poly_lo_we(ex_CRC_POLY_LO_we[e]),
        .h_crc_poly_hi_we(ex_CRC_POLY_HI_we[e]), .h_crc_resid_lo_we(ex_CRC_RESID_LO_we[e]),
        .h_crc_resid_hi_we(ex_CRC_RESID_HI_we[e]),
        .h_cdc_ctrl_we(ex_CDC_CTRL_we[e]), .h_cdc_bitp_we(ex_CDC_BITP_we[e]),
        .h_cdc_pins_we(ex_CDC_PINS_we[e]), .h_cdc_sync_we(ex_CDC_SYNC_we[e]),
        .h_cdc_smask_we(ex_CDC_SMASK_we[e]),
        .h_cdc_ctrl_rd(ex_CDC_CTRL_rd[16*e +: 16]), .h_cdc_bitp_rd(ex_CDC_BITP_rd[16*e +: 16]),
        .h_cdc_pins_rd(ex_CDC_PINS_rd[16*e +: 16]), .h_cdc_sync_rd(ex_CDC_SYNC_rd[16*e +: 16]),
        .h_cdc_smask_rd(ex_CDC_SMASK_rd[16*e +: 16]), .h_cdc_stat_rd(ex_CDC_STAT_rd[16*e +: 16]),
        .h_clr_bkpt(x_STATUS_we & reg_wdata[4 + e]), .h_clr_trap(x_STATUS_we & reg_wdata[8 + e]),
        .h_pc_rd(ex_PC_rd[16*e +: 16]), .h_x_rd(ex_X_rd[16*e +: 16]), .h_y_rd(ex_Y_rd[16*e +: 16]),
        .h_isr_rd(ex_ISR_rd[16*e +: 16]), .h_osr_rd(ex_OSR_rd[16*e +: 16]),
        .h_dbg_rd(ex_DBG_rd[16*e +: 16]),
        .h_rxfifo_rd(rxfifo_rd[16*e +: 16]), .h_fifo_stat_rd(ex_FIFO_STAT_rd[16*e +: 16]),
        .h_crc_cfg_rd(ex_CRC_CFG_rd[16*e +: 16]), .h_crc_poly_lo_rd(ex_CRC_POLY_LO_rd[16*e +: 16]),
        .h_crc_poly_hi_rd(ex_CRC_POLY_HI_rd[16*e +: 16]),
        .h_crc_resid_lo_rd(ex_CRC_RESID_LO_rd[16*e +: 16]),
        .h_crc_resid_hi_rd(ex_CRC_RESID_HI_rd[16*e +: 16]),
        .h_crc_result_rd(ex_CRC_RESULT_rd[16*e +: 16]),
        .rx_level(rx_level[8*e +: 8]), .rx_empty(rx_empty[e]), .tx_full(tx_full[e]),
        .prog_we(prog_we && sel_eng == e), .prog_addr(prog_addr), .prog_data(prog_data),
        .halted(halted[e]), .st_bkpt(st_bkpt[e]), .st_trap(st_trap[e]),
        .pin_in(pin_in), .pin_out(eng_out[24*e +: 24]), .pin_dir(eng_dir[24*e +: 24]),
        .tstamp(tstamp), .irq_flags(irq_flags),
        .irq_set(eng_irq_set[8*e +: 8]), .irq_clr(eng_irq_clr[8*e +: 8]),
        .sync_arrived(arrived[e]), .sync_mask(smask[4*e +: 4]), .sync_release(release_e[e]),
        .chain_push(chain_push[e]), .chain_data(chain_data[16*e +: 16]),
        .chain_full(tx_full[NX]),
        .chain_in_push(chain_push[PV]), .chain_in_data(chain_data[16*PV +: 16]));
  end endgenerate

  // ------------------------------------------------------------------ status registers
  wire [3:0] halted4 = {{(4-N_ENG){1'b1}}, halted};
  wire [3:0] bkpt4   = {{(4-N_ENG){1'b0}}, st_bkpt};
  wire [3:0] trap4   = {{(4-N_ENG){1'b0}}, st_trap};
  assign x_STATUS_rd     = {4'd0, trap4, bkpt4, halted4};
  assign x_IRQ_FLAGS_rd  = {8'd0, irq_flags};
  assign x_TSTAMP_rd     = tstamp;
  assign x_GPIO_IN_LO_rd = gpio_in[15:0];
  assign x_GPIO_IN_HI_rd = {8'd0, gpio_in[23:16]};

  // ------------------------------------------------------------------ pins
  wire [5:0] uo_pins;
  pex_pins #(.N_ENG(N_ENG)) u_pins (
      .clk(clk), .rst(rst),
      .eng_out(eng_out), .eng_dir(eng_dir),
      .owner({r_PIN_OWNER4[11:0], r_PIN_OWNER3[14:0], r_PIN_OWNER2[14:0],
              r_PIN_OWNER1[14:0], r_PIN_OWNER0[14:0]}),
      .od(r_PIN_OD[7:0]), .inv({r_PIN_INV_HI[7:0], r_PIN_INV_LO}),
      .filt({r_PIN_FILT2, r_PIN_FILT1, r_PIN_FILT0}),
      .gpio_out({r_GPIO_OUT_HI[7:0], r_GPIO_OUT_LO}), .gpio_oe({r_GPIO_OE_HI[7:0], r_GPIO_OE_LO}),
      .loopback(r_CTRL[8]),
      .ui_pins(ui_in[7:3]), .uio_in(uio_in), .uo_pins(uo_pins),
      .uio_out(uio_out), .uio_oe(uio_oe), .pin_in(pin_in), .gpio_in(gpio_in));

  assign uo_out = {uo_pins, irq_q, miso};

  wire _unused = &{1'b0, ena, r_CTRL[15:9], r_CTRL[7:N_ENG], r_IRQ_EN[15:8], r_GPIO_OUT_HI[15:8],
                   r_GPIO_OE_HI[15:8], r_PIN_OWNER0[15], r_PIN_OWNER1[15], r_PIN_OWNER2[15],
                   r_PIN_OWNER3[15], r_PIN_OWNER4[15:12], r_PIN_OD[15:8], r_PIN_INV_HI[15:8],
                   p_CTRL_restart, rx_level};
endmodule
