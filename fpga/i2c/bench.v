`timescale 1ns/1ps
module bench;
 reg clk=0,ds=0,dc=0;
 always #10 clk=~clk;
 tri1 sda,scl;
 assign sda=ds?1'b0:1'bz;
 assign scl=dc?1'b0:1'bz;
 wire ready;
 bridge #(.SERVICE_DELAY(12000)) b(clk,1'b1,scl,sda,ready);
 integer stretch=0;
 task high;
 begin dc=0; #200; if(!scl) stretch=stretch+1; wait(scl); #1000; end
 endtask
 task start;
 begin ds=0; #1000; high; ds=1; #1000; dc=1; #1000; end
 endtask
 task stop;
 begin ds=1; #1000; high; ds=0; #1000; end
 endtask
 task bitio(input d,output q);
 begin ds=!d; #1000; high; q=sda; dc=1; #1000; end
 endtask
 task send(input [7:0] v,input nack);
 integer i; reg q;
 begin for(i=7;i>=0;i=i-1) bitio(v[i],q);
 bitio(1,q); if(q!==nack) $fatal(1,"ACK %h %b",v,q); end
 endtask
 task exchange(input [7:0] d);
 integer i; reg [7:0] got; reg q;
 begin start; send('ha4,0); send(d,0); start; send('ha5,0);
 for(i=7;i>=0;i=i-1) bitio(1,got[i]);
 bitio(1,q); stop;
 if(got!==(d^8'ha5)) $fatal(1,"bad reply %h %h",d,got);
 $display("%h -> %h",d,got); end
 endtask
 initial begin wait(ready); #2000; start; send('ha6,1); stop;
 exchange(8'h5a); exchange(8'ha5); exchange(8'hc3);
 if(stretch!=3) $fatal(1,"stretch %d",stretch);
 $display("PASS"); $finish; end
 initial #4000000 $fatal(1,"timeout");
endmodule
