// pex_pins: the pin subsystem of isa.md section 10.
//
// Pin space G0-G23: G0-G7 = uio[0..7] (bidirectional, open-drain capable),
// G8-G12 = ui_in[3..7] (inputs), G13-G18 = uo_out[2..7] (outputs), G19-G23 virtual.
//
// Output side: per pin, PIN_OWNER picks nobody, the host GPIO registers or one engine;
// the chosen value is inverted by PIN_INV, turned into out/oe (open-drain on uio pins
// with PIN_OD), and registered once. This module is the only place that drives pads,
// which is what makes "one driver per pad" and "open-drain never drives high" provable.
//
// Input side: every pin's raw value goes through two synchronizer flops, then an optional
// glitch filter, so engines see the pad exactly 2 cycles late (+ filter length).
`default_nettype none

module pex_pins #(
    parameter N_ENG = 2
) (
    input  wire                 clk,
    input  wire                 rst,
    // engine drive and direction vectors, engine e in bits [24e+23:24e]
    input  wire [N_ENG*24-1:0]  eng_out,
    input  wire [N_ENG*24-1:0]  eng_dir,
    // configuration (regs.yaml)
    input  wire [71:0]          owner,      // 3 bits per pin, pin p in [3p+2:3p]
    input  wire [7:0]           od,         // G0-G7 only
    input  wire [23:0]          inv,
    input  wire [47:0]          filt,       // 2 bits per pin: 0 off, 1 L=2, 2 L=3, 3 L=7
    input  wire [23:0]          gpio_out,
    input  wire [23:0]          gpio_oe,
    input  wire                 loopback,
    // pads
    input  wire [4:0]           ui_pins,    // ui_in[7:3]
    input  wire [7:0]           uio_in,
    output wire [5:0]           uo_pins,    // uo_out[7:2]
    output wire [7:0]           uio_out,
    output wire [7:0]           uio_oe,
    // to engines and the host
    output wire [23:0]          pin_in,     // synchronized and filtered
    output wire [23:0]          gpio_in     // synchronized, unfiltered
);
  // ------------------------------------------------------------------ outputs
  reg  [23:0] val_c, dir_c;
  reg  [23:0] owned_c;
  integer p, e;
  always @(*) begin
    for (p = 0; p < 24; p = p + 1) begin
      val_c[p]   = 1'b0;
      dir_c[p]   = 1'b0;
      owned_c[p] = 1'b0;
      if (owner[3*p +: 3] == 3'd1) begin
        val_c[p] = gpio_out[p];  dir_c[p] = gpio_oe[p];  owned_c[p] = 1'b1;
      end
      for (e = 0; e < N_ENG; e = e + 1)
        if (owner[3*p +: 3] == 3'd2 + e[2:0]) begin
          val_c[p]   = eng_out[24*e + p];
          dir_c[p]   = eng_dir[24*e + p];
          owned_c[p] = 1'b1;
        end
      if (owned_c[p]) val_c[p] = val_c[p] ^ inv[p];
    end
  end

  // one output register for every pin (virtual pins too, so their read-back timing
  // matches real pins)
  reg [23:0] val_q;
  reg [7:0]  uio_out_q, uio_oe_q;
  integer i;
  always @(posedge clk) begin
    if (rst) begin
      val_q     <= 24'd0;
      uio_out_q <= 8'd0;
      uio_oe_q  <= 8'd0;
    end else begin
      val_q <= val_c;
      for (i = 0; i < 8; i = i + 1) begin
        if (!owned_c[i]) begin
          uio_out_q[i] <= 1'b0;
          uio_oe_q[i]  <= 1'b0;
        end else if (od[i]) begin
          uio_out_q[i] <= 1'b0;            // open drain: only ever pull low
          uio_oe_q[i]  <= ~val_c[i];
        end else begin
          uio_out_q[i] <= val_c[i];
          uio_oe_q[i]  <= dir_c[i];
        end
      end
    end
  end

  assign uo_pins = val_q[18:13];
  assign uio_out = uio_out_q;
  assign uio_oe  = uio_oe_q;

  // ------------------------------------------------------------------- inputs
  reg [23:0] raw;
  integer q;
  always @(*) begin
    for (q = 0; q < 8; q = q + 1)
      raw[q] = loopback ? (uio_oe_q[q] ? uio_out_q[q] : 1'b1) : uio_in[q];
    for (q = 0; q < 5; q = q + 1)
      raw[8 + q] = loopback ? val_q[14 + q] : ui_pins[q];
    raw[23:13] = val_q[23:13];             // outputs and virtual pins read back
  end

  reg [23:0] s1, s2;
  always @(posedge clk) begin
    if (rst) begin
      s1 <= 24'd0;
      s2 <= 24'd0;
    end else begin
      s1 <= raw;
      s2 <= s1;
    end
  end
  assign gpio_in = s2;

  // glitch filter: the filtered value takes the synchronized value once that value
  // has differed from it for L consecutive cycles (L = 2, 3 or 7). The compare is >= so
  // that shortening L while a count is in progress cannot strand the counter.
  function [2:0] flen;                    // filter length for a PIN_FILT code
    input [1:0] code;
    case (code)
      2'd1:    flen = 3'd2;
      2'd2:    flen = 3'd3;
      default: flen = 3'd7;
    endcase
  endfunction

  reg [23:0] fq;
  reg [2:0]  fcnt [0:23];
  integer f;
  always @(posedge clk) begin
    for (f = 0; f < 24; f = f + 1) begin
      if (rst) begin
        fq[f]   <= 1'b0;
        fcnt[f] <= 3'd0;
      end else if (filt[2*f +: 2] == 2'd0 || s2[f] == fq[f]) begin
        fq[f]   <= s2[f];
        fcnt[f] <= 3'd0;
      end else if ({1'b0, fcnt[f]} + 4'd1 >= {1'b0, flen(filt[2*f +: 2])}) begin
        fq[f]   <= s2[f];
        fcnt[f] <= 3'd0;
      end else begin
        fcnt[f] <= fcnt[f] + 3'd1;
      end
    end
  end

  genvar g;
  generate for (g = 0; g < 24; g = g + 1) begin : g_in
    assign pin_in[g] = (filt[2*g +: 2] == 2'd0) ? s2[g] : fq[g];
  end endgenerate

endmodule
