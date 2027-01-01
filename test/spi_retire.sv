// Run with iverilog -g2012 -s spi_retire -DFUNCTIONAL -DPEX_SRAM -DPEX_CODEC1
//   test/spi_retire.sv src/{pex*,tt*}.v test/ip/ihp_sram/*.v
`timescale 1ns/1ps
module spi_retire;
  reg clk=0, rst_n=0, cs=1, sck=0, mosi=0;
  wire [7:0] out;
  always #10 clk=~clk;
  tt_um_shadow30812_pex d(.clk(clk),.rst_n(rst_n),.ena(1'b1),
    .ui_in({5'd0,mosi,cs,sck}),.uio_in(8'd0),.uo_out(out));
  integer phase, e, i, errors=0;
  reg [63:0] y;
  reg [7:0] base;
  task frame(input [63:0] x, input integer bits);
    integer k;
    begin
      y=0; @(negedge clk); #(phase); cs=0; #160;
      for(k=bits-1;k>=0;k=k-1) begin
        mosi=x[k]; #80; sck=1; y={y[62:0],out[0]}; #80; sck=0;
      end
      #80; cs=1; #160;
    end
  endtask
  task level(input [3:0] want);
    begin
      frame({8'd0,base+8'h12,24'd0},40);
      if (y[7:4] !== want) begin
        $display("E%0d phase %0d bits %0d expected level %0d got %0d",e,phase,i,want,y[7:4]);
        errors=errors+1;
      end
    end
  endtask
  initial begin
    for (phase=1;phase<20;phase=phase+3) for(e=0;e<2;e=e+1) begin
      rst_n=0; #125; rst_n=1; #160;
      base=e ? 8'h60 : 8'h40;
      frame({8'h40,base+8'ha,16'hbeef},32);
      frame({e ? 8'h90 : 8'h80,40'h005000f020},48);
      frame({8'h40,base+8'hc,16'd0},32);
      frame({16'h4002,16'd1<<e},32);
      i=-1; level(1);
      // Abort each prefix independently, before the burst regression.
      for(i=0;i<16;i=i+1) begin
        frame({8'd0,base+8'h11,8'd0} << i,24+i);
        level(1);
      end
      i=-1;
      frame({8'd0,base+8'hf,40'd0},56);
      level(1);
      frame({8'd0,base+8'h10,40'd0},56);
      if(y[15:0] !== 16'hbeef) errors=errors+1;
      level(0);
    end
    if(errors) $fatal(1,"%0d failures",errors);
    $display("PASS both engines, prefetch, aborts, burst and phase sweep");
    $finish;
  end
endmodule
