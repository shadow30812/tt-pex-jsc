`timescale 1ns/1ps
module bench;
 reg clk=0, rx=1, locked=0;
 always #10 clk=~clk;
 wire tx,ready;
 bridge b(clk,locked,rx,tx,ready);
 integer i, received=0, edges=0;
 reg [7:0] got;
 localparam BIT=8681;
 always @(posedge b.uo[3]) if (ready) edges=edges+1;
 task send(input [7:0] v, input stop);
 integer j;
 begin
   rx=0; #BIT;
   for(j=0;j<8;j=j+1) begin rx=v[j]; #BIT; end
   rx=stop; #BIT;
 end
 endtask
 always begin
   @(negedge tx);
   #(BIT+BIT/2);
   for(i=0;i<8;i=i+1) begin got[i]=tx; #BIT; end
   if(tx!==1) $fatal(1,"bad stop");
   case(received)
     0: if(got!==8'hff) $fatal(1,"5A mismatch %h",got);
     1: if(got!==8'ha5) $fatal(1,"00 mismatch %h",got);
     2: if(got!==8'h5a) $fatal(1,"FF mismatch %h",got);
     3: if(got!==8'h64) $fatal(1,"C1 mismatch %h",got);
     default: $fatal(1,"extra output");
   endcase
   $display("decoded %02x",got);
   received=received+1;
 end
 initial begin
   #200 locked=1; wait(ready); #(BIT*5);
   send(8'h5a,1); send(0,1); send(255,1);
   #(BIT*15); send(8'h33,0); #(BIT*16); rx=1; #(BIT*6);
   send(8'hc1,1); #(BIT*20);
   if(received!=4 || edges!=32) $fatal(1,"rx %d sck %d",received,edges);
   $display("PASS: 4 returns, 32 SPI clocks, framing error rejected"); $finish;
 end
 initial #3000000 $fatal(1,"timeout");
endmodule
