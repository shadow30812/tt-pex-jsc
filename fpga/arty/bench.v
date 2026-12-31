`timescale 1ns/1ps
module bench;
 reg clk=0,r=0,t=0,dv=0; reg [3:0] d=0;
 always #12.5 clk=~clk;
 always #20 r=~r;
 always #20.1 t=~t;
 wire tx,rx,ready,en; wire [3:0] q;
 station s(clk,1'b1,rx,tx,ready);
 media m(clk,r,dv,1'b0,d,t,en,q,ready,rx,tx);
 reg [3:0] a[0:143],b[0:143];
 integer i,n=0;
 always @(negedge t) if(en) begin
   if(n>=144 || q!==b[n]) $fatal(1,"nibble %d expected %h got %h",n,b[n],q);
   n=n+1;
 end
 always @(posedge clk) if(ready && (!s.cs || s.sck)) $fatal(1,"management traffic");
 task packet(input corrupt);
 begin
   for(i=0;i<144;i=i+1) begin
     @(negedge r); dv=1; d=a[i]^(corrupt && i==85);
   end
   @(negedge r); dv=0;
 end endtask
 initial begin
   $readmemh("req.hex",a); $readmemh("resp.hex",b);
   wait(ready); #50000; packet(1); #1900000;
   if(n!=0) $fatal(1,"bad FCS accepted");
   packet(0); #250000;
   if(n!=144) $fatal(1,"response count %d",n);
   $display("PASS bad FCS rejected, 144 MII nibbles matched"); $finish;
 end
 initial #6000000 $fatal(1,"timeout");
endmodule
