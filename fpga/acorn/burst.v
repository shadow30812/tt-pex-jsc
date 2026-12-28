`timescale 1ns/1ps
// Stress the return path at 8.640 us per input bit. This deliberately
// differs from the lab's nominal 115200 baud and is not a board trace.
module burst;
 reg clk=0, rx=1, locked=0;
 always #10 clk=~clk;
 wire tx,ready;
 bridge b(clk,locked,rx,tx,ready);
 integer n,j,k,edges=0,received=0,errors=0,busy=0;
 reg [7:0] got,sent;
 localparam BIT=8640;
 always @(posedge b.uo[3]) if (ready) begin
   edges=edges+1;
   if(edges%8==0 && b.left!=0) busy=busy+1;
 end
 always begin
   @(negedge tx);
   #(BIT+BIT/2);
   for(k=0;k<8;k=k+1) begin got[k]=tx; #BIT; end
   if(tx!==1 || got!==(((received*73+35)&255)^165)) errors=errors+1;
   received=received+1;
 end
 initial begin
   #200 locked=1; wait(ready); #(BIT*5);
   for(n=0;n<32;n=n+1) begin
     sent=n*73+35; rx=0; #BIT;
     for(j=0;j<8;j=j+1) begin rx=sent[j]; #BIT; end
     rx=1; #BIT;
   end
   #(BIT*25);
   $display("sent=32 sck_edges=%d completions_during_tx=%d received=%d errors=%d",edges,busy,received,errors);
   if(edges!=256 || busy==0 || received!=32 || errors!=0) $fatal(1,"burst");
   $finish;
 end
 initial #5000000 $fatal(1,"timeout");
endmodule
