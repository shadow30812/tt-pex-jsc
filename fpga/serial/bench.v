`timescale 1ns/1ps
module bench;
 reg clk=0,rx=1;
 always #10 clk=~clk;
 wire tx,ready;
 bridge b(clk,1'b1,rx,tx,ready);
 integer n,i,k,period;
 reg [7:0] v;
 initial begin
   #1000;
   for(n=0;n<2;n=n+1) begin
     rx=0; repeat(n ? 510000 : 60000) @(negedge clk); rx=1;
     period=n ? 4000 : 52080;
     @(negedge tx); @(posedge tx);
     for(i=0;i<(n ? 3 : 5);i=i+1) begin
       @(negedge tx); #(period/2);
       if(tx!==0) $fatal(1,"start");
       for(k=0;k<8;k=k+1) begin #period; v[k]=tx; end
       #period; if(tx!==1) $fatal(1,"stop");
       $display("%02x",v);
       if(v!==(n ? (24'he71200 >> (8*i)) & 255 : (40'h8dab349255 >> (8*i)) & 255)) $fatal(1,"byte");
       if(n) begin #period; if(tx!==1) $fatal(1,"second stop"); end
     end
     #100000;
   end
   $display("PASS"); $finish;
 end
 initial #20000000 $fatal(1,"timeout");
endmodule
