// Formal harness for pex_pins with 2 engines (docs/formal.md). Every input is free.
`default_nettype none
module check_pins (
    input wire        clk,
    input wire        rst,
    input wire [47:0] eng_out,
    input wire [47:0] eng_dir,
    input wire [71:0] owner,
    input wire [7:0]  od,
    input wire [23:0] inv,
    input wire [47:0] filt,
    input wire [23:0] gpio_out,
    input wire [23:0] gpio_oe,
    input wire        loopback,
    input wire [4:0]  ui_pins,
    input wire [7:0]  uio_in
);
  wire [5:0]  uo_pins;
  wire [7:0]  uio_out, uio_oe;
  wire [23:0] pin_in, gpio_in;
  pex_pins #(.N_ENG(2)) dut (
      .clk(clk), .rst(rst), .eng_out(eng_out), .eng_dir(eng_dir), .owner(owner), .od(od),
      .inv(inv), .filt(filt), .gpio_out(gpio_out), .gpio_oe(gpio_oe), .loopback(loopback),
      .ui_pins(ui_pins), .uio_in(uio_in), .uo_pins(uo_pins), .uio_out(uio_out),
      .uio_oe(uio_oe), .pin_in(pin_in), .gpio_in(gpio_in));

  reg [1:0] f_ok = 2'd0;                 // cycles since reset was last released, saturating
  always @(posedge clk) f_ok <= rst ? 2'd0 : (f_ok == 2'd3 ? 2'd3 : f_ok + 2'd1);
  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (rst);

  // last cycle's inputs (the output register adds one cycle), and inputs from 2 cycles ago
  reg [71:0] q_owner;
  reg [47:0] q_eng_out, q_eng_dir;
  reg [23:0] q_inv, q_gpio_out, q_gpio_oe;
  reg [7:0]  q_od, q_uio, q2_uio;
  reg [4:0]  q_ui, q2_ui;
  reg        q_rst, q_lb, q2_lb;
  always @(posedge clk) begin
    q_owner <= owner;  q_eng_out <= eng_out;  q_eng_dir <= eng_dir;  q_inv <= inv;
    q_gpio_out <= gpio_out;  q_gpio_oe <= gpio_oe;  q_od <= od;  q_rst <= rst;
    q_uio <= uio_in;  q2_uio <= q_uio;  q_ui <= ui_pins;  q2_ui <= q_ui;
    q_lb <= loopback;  q2_lb <= q_lb;
  end

  genvar p;
  generate for (p = 0; p < 8; p = p + 1) begin : g_uio
    wire [2:0] o = q_owner[3*p +: 3];
    wire want_val = (o == 3'd1) ? q_gpio_out[p] :
                    (o == 3'd2) ? q_eng_out[p]  : q_eng_out[24 + p];
    wire want_dir = (o == 3'd1) ? q_gpio_oe[p]  :
                    (o == 3'd2) ? q_eng_dir[p]  : q_eng_dir[24 + p];
    wire val = want_val ^ q_inv[p];
    always @(*) if (f_past_valid && !q_rst && !rst) begin
      // F-PIN-1: a pad is driven only if it has an owner, and only by that owner
      if (o == 3'd0 || o > 3'd3) begin
        assert (uio_oe[p] == 1'b0);
        assert (uio_out[p] == 1'b0);
      end else if (q_od[p]) begin
        // F-PIN-2: open drain never drives high, and pulls low exactly when the owner wrote 0
        assert (uio_out[p] == 1'b0);
        assert (uio_oe[p] == ~val);
      end else begin
        assert (uio_out[p] == val);
        assert (uio_oe[p] == want_dir);
      end
    end
  end endgenerate

  generate for (p = 13; p < 19; p = p + 1) begin : g_uo
    wire [2:0] o = q_owner[3*p +: 3];
    wire want_val = (o == 3'd1) ? q_gpio_out[p] :
                    (o == 3'd2) ? q_eng_out[p]  : q_eng_out[24 + p];
    always @(*) if (f_past_valid && !q_rst && !rst) begin
      if (o == 3'd0 || o > 3'd3) assert (uo_pins[p - 13] == 1'b0);
      else                       assert (uo_pins[p - 13] == (want_val ^ q_inv[p]));
    end
  end endgenerate

  // F-PIN-3: outputs are quiet in and right after reset
  always @(*) if (f_past_valid && q_rst) begin
    assert (uio_oe == 8'd0);
    assert (uio_out == 8'd0);
    assert (uo_pins == 6'd0);
  end

  // F-PIN-4: inputs reach gpio_in exactly 2 cycles late (isa.md 10), no loopback
  generate for (p = 0; p < 8; p = p + 1) begin : g_in
    always @(*) if (f_ok == 2'd3 && !rst && !q2_lb)
      assert (gpio_in[p] == q2_uio[p]);
  end endgenerate
  generate for (p = 0; p < 5; p = p + 1) begin : g_ui
    always @(*) if (f_ok == 2'd3 && !rst && !q2_lb)
      assert (gpio_in[8 + p] == q2_ui[p]);
  end endgenerate
endmodule
