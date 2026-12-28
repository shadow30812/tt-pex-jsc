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

module bridge #(parameter BOOT_LAST=99) (input wire clk, locked, rx, output wire tx, output wire ready);
 reg [7:0] release_pipe=0;
 always @(posedge clk) release_pipe <= locked ? {release_pipe[6:0],1'b1} : 0;
 wire rst_n=release_pipe[7];
 reg [8:0] rom[0:BOOT_LAST];
 reg [7:0] addr=0, phase=0;
 reg [2:0] bitidx=7;
 reg sck=0, cs=1, done=0;
 initial $readmemh("boot.hex",rom);
 wire [8:0] rec=rom[addr];
 wire mosi=rec[bitidx];
 always @(posedge clk) begin
   if(!rst_n) begin addr<=0; phase<=0; bitidx<=7; sck<=0; cs<=1; done<=0; end
   else if(!done) begin
     phase<=phase+1;
     if(phase==16) cs<=0;
     if(phase==24) sck<=1;
     if(phase==32) sck<=0;
     if(phase==36) begin
       bitidx<=bitidx-1;
       if(bitidx!=0) phase<=20;
       else if(!rec[8]) begin addr<=addr+1; phase<=20; end
     end
     if(phase==44) begin
       cs<=1; phase<=0;
       if(addr==BOOT_LAST) done<=1;
       else addr<=addr+1;
     end
   end
 end
 assign ready=done;
 wire [7:0] uo;
 tt_um_shadow30812_pex dut(.clk(clk),.rst_n(rst_n),.ena(1'b1),
   .ui_in({4'b0,rx,mosi,cs,sck}),.uio_in(8'hff),.uo_out(uo),.uio_out(),.uio_oe());
 // SPI mode 0 receiver. Only reconstructed MOSI bytes can start the return UART.
 reg prev=0;
 reg [2:0] count=0;
 reg [6:0] data=0;
 reg [9:0] shift=10'h3ff;
 reg [3:0] left=0;
 reg [8:0] timer=0;
 // The free-running receive divider can move completion by one tick.
 // Keep an elastic queue instead of dropping an early byte during stop.
 reg [7:0] queue[0:7];
 reg [3:0] wr=0, rd=0;
 wire full=(wr ^ rd)==4'd8;
 reg overflow=0;
 assign tx=overflow ? 1'b0 : shift[0];
 always @(posedge clk) begin
   prev<=uo[3];
   if(!done) begin wr<=0; rd<=0; overflow<=0; count<=0; left<=0; shift<=10'h3ff; timer<=0; end
   else begin
     if(left==0 && rd!=wr) begin
       shift<={1'b1,queue[rd[2:0]],1'b0};
       timer<=431; left<=10; rd<=rd+1;
     end
     if(left!=0) begin
       if(timer==0) begin
         shift<={1'b1,shift[9:1]}; timer<=431; left<=left-1;
       end else timer<=timer-1;
     end
     if(uo[3] && !prev) begin
       count<=count+1; data<={data[5:0],uo[4]};
       if(count==7) begin
         if(full) overflow<=1;
         else begin
           queue[wr[2:0]]<={data,uo[4]} ^ 8'ha5;
           wr<=wr+1;
         end
       end
     end
   end
 end
endmodule
