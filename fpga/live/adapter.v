`default_nettype none
// Only the single-port mode used by pex_imem. Output holds during writes.
module RM_IHPSG13_1P_64x16_c2(input wire A_CLK,A_MEN,A_WEN,A_REN,A_DLY,
 input wire [5:0] A_ADDR, input wire [15:0] A_DIN, output reg [15:0] A_DOUT);
 reg [15:0] mem[0:63];
 always @(posedge A_CLK) if(A_MEN) begin
   if(A_WEN) mem[A_ADDR] <= A_DIN;
   else if(A_REN) A_DOUT <= mem[A_ADDR];
 end
endmodule
// Host sends length then one byte at a time, waiting for each return byte.
// Zero length resets PEX. No program memory outside the two engine RAMs.
module bridge #(parameter BIT=434)(input wire clk,locked,rx, output wire tx,inout wire sda,scl);
 (* ASYNC_REG="TRUE" *) reg [1:0] sync_rx=3;
 reg [7:0] reset_pipe=0;
 reg [8:0] timer=0,tx_timer=0;
 reg [3:0] count=0,left=0;
 reg [7:0] data=0,remaining=0,shift=0;
 reg [9:0] outbits=10'h3ff;
 reg [7:0] phase=0;
 wire [7:0] uo,oe,pins;
 reg miso=0;
 wire cs=remaining==0;
 wire sck=phase!=0 && phase[3];
 wire rst_n=reset_pipe[7];
 assign tx=outbits[0];
 always @(posedge clk) begin
   sync_rx<={sync_rx[0],rx};
   reset_pipe<={reset_pipe[6:0],locked};
   if(left!=0) begin
     if(tx_timer!=0) tx_timer<=tx_timer-1;
     else begin tx_timer<=BIT-1; left<=left-1;outbits<={1'b1,outbits[9:1]};end
   end
   if(phase!=0) begin
     phase<=phase+1;
     if(phase[3:0]==7) miso<=uo[0];
     if(phase[3:0]==15) shift<={shift[6:0],miso};
     if(phase==132) begin
       phase<=0; remaining<=remaining-1;
       outbits<={1'b1,shift,1'b0}; left<=10; tx_timer<=BIT-1;
     end
   end
   if(count==0) begin
     if(!sync_rx[1]) begin count<=1;timer<=BIT/2-1;end
   end else if(timer!=0) timer<=timer-1;
   else begin
     timer<=BIT-1; count<=count+1;
     if(count==1 && sync_rx[1]) count<=0;
     if(count>=2 && count<=9) data<={sync_rx[1],data[7:1]};
     if(count==10) begin
       count<=0;
       if(!sync_rx[1]) begin reset_pipe<=0;remaining<=0;phase<=0;end
       else if(cs) begin
         remaining<=data;
         if(data==0) reset_pipe<=0;
         outbits<={1'b1,8'h79,1'b0};left<=10;tx_timer<=BIT-1;
       end else begin shift<=data;phase<=1;end
     end
   end
 end
 assign sda = rst_n && oe[0] && !pins[0] ? 1'b0 : 1'bz;
 assign scl = rst_n && oe[1] && !pins[1] ? 1'b0 : 1'bz;
 tt_um_shadow30812_pex dut(.clk(clk),.rst_n(rst_n),.ena(1'b1),
   .ui_in({2'b11,scl,sda,scl,shift[7],cs,sck}),.uio_in({6'h3f,scl,sda}),
   .uo_out(uo),.uio_out(pins),.uio_oe(oe));
endmodule
