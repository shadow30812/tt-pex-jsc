`timescale 1ns/1ps
module bench;
 reg clk=0, rx=1, locked=0, miso=1;
 always #10 clk=~clk;
 wire tx,ready,cs,sck,mosi,tc,td;
 bridge b(clk,locked,rx,miso,tx,ready,cs,sck,mosi,tc,td);
 integer candidate;
 integer edges=0, frames=0,received=0,i;
 reg [7:0] got,cmd;
 reg [23:0] id=24'h012019;
 reg [31:0] trace;
 always @(negedge cs) begin edges=0;cmd=0; end
 always @(posedge sck) if(!cs) begin
   if(edges<8) cmd={cmd[6:0],mosi};
   edges=edges+1;
   if(edges==8 && cmd!==8'h9f) $fatal(1,"opcode %h",cmd);
 end
 always @(negedge sck) if(!cs && edges>=8 && edges<32) miso<=id[31-edges];
 always @(posedge tc) trace={trace[30:0],td};
 always @(posedge cs) if(ready && edges>0) begin
   if(edges!=32 || trace!=={8'h9f,id}) $fatal(1,"witness %h %d",trace,edges);
   frames=frames+1;
 end
 always begin
   @(negedge tx); #13021;
   for(i=0;i<8;i=i+1) begin got[i]=tx; #8681; end
   if(tx!==1 || got!==id[23-8*(received%3)-:8]) $fatal(1,"bad return %h",got);
   received=received+1;
 end
 task send(input [7:0] v,input stop);
 integer j;
 begin
   rx=0; #8681;
   for(j=0;j<8;j=j+1) begin rx=v[j]; #8681; end
   rx=stop; #8681; rx=1; #35000;
 end
 endtask
 initial begin
   #200 locked=1; wait(ready); #2000000;
   for(candidate=0;candidate<256;candidate=candidate+1) begin
     if(candidate!=159) begin
       send(candidate[7:0],1); #1700000;
       if(frames || received || !cs) $fatal(1,"invalid opcode accepted %h",candidate);
     end
   end
   send(8'h9f,0); #4000000;
   if(frames || received || !cs) $fatal(1,"unexpected access");
   send(8'h9f,1); #52000000;
   if(frames!=1 || received!=3) $fatal(1,"missing first response %d %d %d",frames,received,edges);
   id=24'ha55ac3; send(8'h9f,1); #52000000;
   if(frames!=2 || received!=6) $fatal(1,"missing second response");
   $display("PASS two flash IDs, witness and UART, 255 invalid commands and bad stop rejected"); $finish;
 end
 initial #650000000 $fatal(1,"timeout");
endmodule
