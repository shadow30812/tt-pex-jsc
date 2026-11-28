`default_nettype none
`timescale 1ns / 1ps

/* Testbench top for test/test.py (RTL and gate level). It instantiates the PEX top level
   and names the pins the tests use, so the same test runs on the hardened netlist. */
module tb ();

  initial begin
    $dumpfile("tb.fst");
    $dumpvars(0, tb);
    #1;
  end

  reg clk;
  reg rst_n;
  reg ena;
  reg       g8;             // protocol input G8 (its own reg so a bus model can drive it)
  reg [7:4] ui_hi;          // protocol inputs G9-G12
  reg [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;

  // host SPI on ui_in[2:0] / uo_out[1:0]
  reg  sck, cs_n, mosi;
  wire miso = uo_out[0];
  wire irq  = uo_out[1];
  // protocol pins, by PEX pin number (docs/isa.md 10.1)
  wire g13 = uo_out[2];
  wire g14 = uo_out[3];
  wire g15 = uo_out[4];
  wire g16 = uo_out[5];

  wire [7:0] ui_in = {ui_hi, g8, mosi, cs_n, sck};

  tt_um_shadow30812_pex user_project (
      .ui_in  (ui_in),
      .uo_out (uo_out),
      .uio_in (uio_in),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (ena),
      .clk    (clk),
      .rst_n  (rst_n)
  );

endmodule
