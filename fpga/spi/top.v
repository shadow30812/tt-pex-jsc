`default_nettype none
module top(input wire clk_p,clk_n,uart_rx, input wire miso, output wire uart_tx,sel_n,flash_do,wp_n,hold_n,tap_clk,tap_data);
 wire osc,fb,fb_buf,raw,clk,locked;
 IBUFDS refclk(.I(clk_p),.IB(clk_n),.O(osc));
 MMCME2_BASE #(.CLKIN1_PERIOD(5.0),.DIVCLK_DIVIDE(2),.CLKFBOUT_MULT_F(10.0),
   .CLKOUT0_DIVIDE_F(20.0)) mm(.CLKIN1(osc),.CLKFBIN(fb_buf),.CLKFBOUT(fb),
   .CLKOUT0(raw),.LOCKED(locked),.RST(1'b0),.PWRDWN(1'b0));
 BUFG feedback(.I(fb),.O(fb_buf));
 BUFG sysclk(.I(raw),.O(clk));
 wire cclk;
 assign wp_n=1;
 assign hold_n=1;
 STARTUPE2 startup(.CFGCLK(),.CFGMCLK(),.EOS(),.PREQ(),.CLK(1'b0),.GSR(1'b0),.GTS(1'b0),
   .KEYCLEARB(1'b1),.PACK(1'b0),.USRCCLKO(cclk),.USRCCLKTS(1'b0),
   .USRDONEO(1'b1),.USRDONETS(1'b1));
 bridge b(.clk(clk),.locked(locked),.rx(uart_rx),.tx(uart_tx),.ready(),
   .miso(miso),.sel_n(sel_n),.flash_clk(cclk),.flash_do(flash_do),
   .tap_clk(tap_clk),.tap_data(tap_data));
endmodule
