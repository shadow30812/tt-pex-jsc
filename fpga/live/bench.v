`timescale 1ns/1ps
module bench;
 reg clk=0,rx=1;
 wire tx;
 tri1 sda,scl;
 always #10 clk=~clk;
 bridge b(clk,1'b1,rx,tx,sda,scl);
 task send(input [7:0] v,input [7:0] expect_byte,input check);
 integer i;reg [7:0] got;
 begin
 rx=0;#8681;
 for(i=0;i<8;i=i+1)begin rx=v[i]; #8681;end
 rx=1; @(negedge tx); #13021;
 for(i=0;i<8;i=i+1)begin got[i]=tx; #8681;end
 if(!tx || (check && got!==expect_byte))$fatal(1,"%h != %h",got,expect_byte);
 #10000;
 end endtask
 initial begin
 #10000; send(0,'h79,1);send(5,'h79,1);
 send(0,0,0);send(0,0,0);send(0,0,0);send(0,'h50,1);send(0,'h45,1);
 if(!sda || !scl) $fatal(1,"idle");
 $display("PASS ID 5045");$finish; end
 initial #3000000 $fatal(1,"timeout");
endmodule
