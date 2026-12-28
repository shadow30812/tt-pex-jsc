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

module bridge #(parameter SERVICE_DELAY=1000000) (input wire clk, locked, inout wire scl,sda, output wire ready);
 reg [7:0] release_pipe=0;
 always @(posedge clk) release_pipe <= locked ? {release_pipe[6:0],1'b1} : 0;
 wire rst_n=release_pipe[7];
 localparam POLL=172, LAST=POLL+11;
 reg [8:0] rom[0:LAST];
 wire [7:0] uo,pins,oe;
 reg [7:0] sampled=0,reply=0;
 reg [19:0] delay_count=0;
 reg [7:0] addr=0, phase=0;
 reg [2:0] bitidx=7;
 reg sck=0, cs=1, done=0;
 initial $readmemh("boot.hex",rom);
 wire [8:0] rec=rom[addr];
 wire mosi=(addr==LAST-1) ? reply[bitidx] : rec[bitidx];
 always @(posedge clk) begin
   if(!rst_n) begin addr<=0; phase<=0; bitidx<=7; sck<=0; cs<=1; done<=0; delay_count<=0; end
   else if(delay_count!=0) delay_count<=delay_count-1;
   else begin
     phase<=phase+1;
     if(phase==16) cs<=0;
     if(phase==24) begin sck<=1; sampled<={sampled[6:0],uo[0]}; end
     if(phase==32) sck<=0;
     if(phase==36) begin
       bitidx<=bitidx-1;
       if(bitidx!=0) phase<=20;
       else if(!rec[8]) begin addr<=addr+1; phase<=20; end
     end
     if(phase==44) begin
       cs<=1; phase<=0;
       if(addr==POLL-1) begin addr<=POLL; done<=1; end
       else if(addr==POLL+4 && sampled[7:4]==0) addr<=POLL;
       else if(addr==POLL+8) begin
         reply<=sampled ^ 8'ha5;
         delay_count<=SERVICE_DELAY;
         addr<=addr+1;
       end
       else if(addr==LAST) addr<=POLL;
       else addr<=addr+1;
     end
   end
 end
 assign ready=done;
 // Physical drivers can only sink current. Read the actual pad levels.
 assign sda = done && oe[0] && !pins[0] ? 1'b0 : 1'bz;
 assign scl = done && oe[1] && !pins[1] ? 1'b0 : 1'bz;
 tt_um_shadow30812_pex dut(.clk(clk),.rst_n(rst_n),.ena(1'b1),
   .ui_in({5'b0,mosi,cs,sck}),.uio_in({6'h3f,scl,sda}),.uo_out(uo),.uio_out(pins),.uio_oe(oe));
endmodule
