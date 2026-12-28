`default_nettype none
module top(input wire clk_p,clk_n,uart_rx, output wire uart_tx, inout wire scl,sda);
 wire osc,fb,fb_buf,raw,clk,locked;
 IBUFDS refclk(.I(clk_p),.IB(clk_n),.O(osc));
 MMCME2_BASE #(.CLKIN1_PERIOD(5.0),.DIVCLK_DIVIDE(2),.CLKFBOUT_MULT_F(10.0),
   .CLKOUT0_DIVIDE_F(20.0)) mm(.CLKIN1(osc),.CLKFBIN(fb_buf),.CLKFBOUT(fb),
   .CLKOUT0(raw),.LOCKED(locked),.RST(1'b0),.PWRDWN(1'b0));
 BUFG feedback(.I(fb),.O(fb_buf));
 BUFG sysclk(.I(raw),.O(clk));
 bridge b(.clk(clk),.locked(locked),.rx(uart_rx),.tx(uart_tx),.sda(sda),.scl(scl));
endmodule
