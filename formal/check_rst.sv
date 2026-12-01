// F-RST-1 (docs/formal.md): after reset, no pad is driven until the host writes PIN_OWNER.
// The real pex_csr (register file) drives the real pex_pins, wired exactly as in
// tt_um_shadow30812_pex.v. The register write bus, the engines' pin outputs and directions,
// and the pad inputs are all free; the host may write any other register (GPIO_OE,
// PIN_OD, PIN_INV, CTRL.loopback, ...) as often as it likes. Proven by k-induction.
`default_nettype none
module check_rst (
    input wire        clk,
    input wire        rst,
    input wire        wr_en,
    input wire [7:0]  wr_addr,
    input wire [15:0] wr_data,
    input wire [47:0] eng_out,
    input wire [47:0] eng_dir,
    input wire [4:0]  ui_pins,
    input wire [7:0]  uio_in
);
  wire [15:0] r_CTRL, r_GPIO_OUT_LO, r_GPIO_OUT_HI, r_GPIO_OE_LO, r_GPIO_OE_HI;
  wire [15:0] r_PIN_OWNER0, r_PIN_OWNER1, r_PIN_OWNER2, r_PIN_OWNER3, r_PIN_OWNER4;
  wire [15:0] r_PIN_OD, r_PIN_INV_LO, r_PIN_INV_HI, r_PIN_FILT0, r_PIN_FILT1, r_PIN_FILT2;
  // every other csr port is left open; setundef in crc/rst.sby makes open inputs free
  pex_csr #(.N_ENG(2)) u_csr (
      .clk(clk), .rst(rst), .wr_en(wr_en), .wr_addr(wr_addr), .wr_data(wr_data),
      .rd_en(1'b0), .rd_addr(8'd0),
      .r_CTRL(r_CTRL), .r_GPIO_OUT_LO(r_GPIO_OUT_LO), .r_GPIO_OUT_HI(r_GPIO_OUT_HI),
      .r_GPIO_OE_LO(r_GPIO_OE_LO), .r_GPIO_OE_HI(r_GPIO_OE_HI),
      .r_PIN_OWNER0(r_PIN_OWNER0), .r_PIN_OWNER1(r_PIN_OWNER1), .r_PIN_OWNER2(r_PIN_OWNER2),
      .r_PIN_OWNER3(r_PIN_OWNER3), .r_PIN_OWNER4(r_PIN_OWNER4), .r_PIN_OD(r_PIN_OD),
      .r_PIN_INV_LO(r_PIN_INV_LO), .r_PIN_INV_HI(r_PIN_INV_HI), .r_PIN_FILT0(r_PIN_FILT0),
      .r_PIN_FILT1(r_PIN_FILT1), .r_PIN_FILT2(r_PIN_FILT2));

  wire [5:0]  uo_pins;
  wire [7:0]  uio_out, uio_oe;
  wire [23:0] pin_in, gpio_in;
  pex_pins #(.N_ENG(2)) u_pins (
      .clk(clk), .rst(rst), .eng_out(eng_out), .eng_dir(eng_dir),
      .owner({r_PIN_OWNER4[11:0], r_PIN_OWNER3[14:0], r_PIN_OWNER2[14:0],
              r_PIN_OWNER1[14:0], r_PIN_OWNER0[14:0]}),
      .od(r_PIN_OD[7:0]), .inv({r_PIN_INV_HI[7:0], r_PIN_INV_LO}),
      .filt({r_PIN_FILT2, r_PIN_FILT1, r_PIN_FILT0}),
      .gpio_out({r_GPIO_OUT_HI[7:0], r_GPIO_OUT_LO}), .gpio_oe({r_GPIO_OE_HI[7:0], r_GPIO_OE_LO}),
      .loopback(r_CTRL[8]), .ui_pins(ui_pins), .uio_in(uio_in), .uo_pins(uo_pins),
      .uio_out(uio_out), .uio_oe(uio_oe), .pin_in(pin_in), .gpio_in(gpio_in));

  // ---- has the host written a PIN_OWNER register (0x10-0x14) since reset?
  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (rst);

  wire owner_wr = wr_en && wr_addr >= 8'h10 && wr_addr <= 8'h14;
  reg  f_reset_seen = 1'b0;       // reset happened, and no PIN_OWNER write since
  always @(posedge clk)
    if (rst) f_reset_seen <= 1'b1;
    else if (owner_wr) f_reset_seen <= 1'b0;

  always @(*) if (f_reset_seen && !rst) begin
    // the register file holds every owner at "nobody" ...
    assert ({r_PIN_OWNER4, r_PIN_OWNER3, r_PIN_OWNER2, r_PIN_OWNER1, r_PIN_OWNER0} == 80'd0);
    // ... so no uio pad is enabled and no protocol output is high (F-RST-1)
    assert (uio_oe == 8'd0);
    assert (uio_out == 8'd0);
    assert (uo_pins == 6'd0);
  end

  // not vacuous: the host writes other pin registers while the pads stay quiet, and an
  // owner write does release a pad
  always @(*) cover (f_reset_seen && !rst && r_PIN_OD != 0 && r_GPIO_OE_LO != 0 && r_PIN_INV_LO != 0);
  always @(posedge clk) cover (f_past_valid && !rst && !f_reset_seen && uio_oe != 8'd0);
endmodule
