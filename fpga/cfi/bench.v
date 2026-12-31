`timescale 1ns/1ps
module bench;
 reg clk=0,ds=0,dc=0;
 always #10 clk=~clk;
 tri1 sda,scl;
 assign sda=ds?1'b0:1'bz;
 assign scl=dc?1'b0:1'bz;
 wire ready;
 wire cs,sck,mosi;
 reg miso=1;
 bridge #(.BOOT_LAST(279)) b(clk,1'b1,miso,scl,sda,ready,cs,sck,mosi);
 integer edges=0, frames=0;
 reg [255:0] id;
 reg [7:0] cmd;
 always @(posedge clk) if(ready && (!b.cs || b.sck)) $fatal(1,"host activity");
 always @(negedge cs) begin edges=0; cmd=0; end
 always @(posedge sck) if(!cs) begin
   if(edges<8) cmd={cmd[6:0],mosi};
   edges=edges+1;
   if(edges==8 && cmd!==8'h9f) $fatal(1,"opcode %h",cmd);
 end
 always @(negedge sck) if(!cs && edges>=8 && edges<264) miso<=id[263-edges];
 always @(posedge cs) if(ready && edges>0) begin
   if(edges<16 || edges>264 || edges%8!=0) $fatal(1,"edges %d",edges);
   frames=frames+1;
 end
 integer stretch=0;
 task high;
 begin dc=0; #2000; if(!scl) stretch=stretch+1; wait(scl); #15000; end
 endtask
 task start;
 begin ds=0; #15000; high; ds=1; #15000; dc=1; #15000; end
 endtask
 task stop;
 begin ds=1; #15000; high; ds=0; #15000; end
 endtask
 task bitio(input d,output q);
 begin ds=!d; #15000; high; q=sda; dc=1; #15000; end
 endtask
 task send(input [7:0] v,input nack);
 integer i; reg q;
 begin for(i=7;i>=0;i=i-1) bitio(v[i],q);
 bitio(1,q); if(q!==nack) $fatal(1,"ACK %h %b",v,q); end
 endtask
 task recv(input [7:0] want,input last);
 integer i; reg [7:0] got; reg q;
 begin
   for(i=7;i>=0;i=i-1) bitio(1,got[i]);
   bitio(last,q);
   if(got!==want || q!==last) $fatal(1,"read %h != %h",got,want);
 end endtask
 task select_byte(input [7:0] v);
 begin start; send('ha4,0); send(v,0); end
 endtask
 task read_byte(input [7:0] want);
 begin start; send('ha5,0); recv(want,1); stop; end
 endtask
 integer i;
 initial begin
   wait(ready); #50000; start; send('ha6,1); stop;
   read_byte('hff);
   select_byte(255); read_byte('hff);
   if(frames) $fatal(1,"invalid command");
   id={$random,$random,$random,$random,$random,$random,$random,$random};
   select_byte(0); stop; start; send('ha5,0);
   for(i=0;i<5;i=i+1) recv(id[255-8*i-:8],i==4);
   stop;
   select_byte(30); start; send('ha5,0);
   recv(id[15:8],0); recv(id[7:0],0); recv(255,1); stop;
   select_byte(32); read_byte(255);
   select_byte(3); read_byte(id[231:224]);
   if(frames!=8 || stretch<8) $fatal(1,"frames %d stretch %d",frames,stretch);
   $display("PASS %d flash transactions, %d stretches",frames,stretch); $finish;
 end
 initial #60000000 $fatal(1,"timeout");
endmodule
