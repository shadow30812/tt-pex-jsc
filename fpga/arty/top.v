`default_nettype none
module top(input wire clk100, eth_rx_clk,eth_tx_clk,eth_rx_dv,eth_rxerr,
 input wire [3:0] eth_rxd, output wire [3:0] eth_txd,
 output wire eth_tx_en,eth_ref_clk,eth_rstn,eth_mdc,inout wire eth_mdio);
 wire fb,raw,ref25,clk,locked,ready,rx,tx;
 MMCME2_BASE #(.CLKIN1_PERIOD(10.0),.CLKFBOUT_MULT_F(10.0),
   .CLKOUT0_DIVIDE_F(25.0),.CLKOUT1_DIVIDE(40)) mm(.CLKIN1(clk100),.CLKFBIN(fb),
   .CLKFBOUT(fb),.CLKOUT0(raw),.CLKOUT1(ref25),.LOCKED(locked),.RST(1'b0),.PWRDWN(1'b0));
 BUFG sys(.I(raw),.O(clk));
 ODDR #(.DDR_CLK_EDGE("SAME_EDGE")) refout(.C(ref25),.CE(1'b1),.D1(1'b1),.D2(1'b0),.Q(eth_ref_clk),.R(1'b0),.S(1'b0));
 reg [21:0] timer=0;
 always @(posedge clk) if(!locked) timer<=0; else if(!(&timer)) timer<=timer+1;
 assign eth_rstn=timer[21];
 // Clause 22 BMCR, PHY address 1. Enable and restart auto-negotiation.
 wire [63:0] word={32'hffffffff,4'b0101,5'd1,5'd0,2'b10,16'h1200};
 wire writing=timer[21:12]==10'h300;
 assign eth_mdc=writing && timer[5];
 assign eth_mdio=writing ? word[63-timer[11:6]] : 1'bz;
 station s(clk,locked,rx,tx,ready);
 media m(clk,eth_rx_clk,eth_rx_dv,eth_rxerr,eth_rxd,eth_tx_clk,eth_tx_en,eth_txd,ready,rx,tx);
endmodule
