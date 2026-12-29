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

module bridge #(parameter BOOT_LAST=283) (input wire clk, locked, miso, inout wire scl,sda, output wire ready, sel_n, flash_clk, flash_do);
 reg [7:0] release_pipe=0;
 always @(posedge clk) release_pipe <= locked ? {release_pipe[6:0],1'b1} : 0;
 wire rst_n=release_pipe[7];
 reg [8:0] rom[0:BOOT_LAST];
 reg [8:0] addr=0;
 reg [7:0] phase=0;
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
 wire [7:0] uo,pins,oe;
 assign sda = done && oe[0] && !pins[0] ? 1'b0 : 1'bz;
 assign scl = done && oe[1] && !pins[1] ? 1'b0 : 1'bz;
 tt_um_shadow30812_pex dut(.clk(clk),.rst_n(rst_n),.ena(1'b1),
   .ui_in({3'b0,miso,1'b1,mosi,cs,sck}),.uio_in({6'h3f,scl,sda}),.uo_out(uo),.uio_out(pins),.uio_oe(oe));
 // User CCLK needs three startup cycles. Supply eight with CS inactive.
 reg [7:0] startup=0;
 reg armed=0;
 always @(posedge clk) begin
   if(!rst_n) begin startup<=0; armed<=0; end
   else begin
     if(!startup[7]) startup<=startup+1;
     if(done && uo[4]) armed<=1;
   end
 end
 assign sel_n=!armed || uo[4];
 assign flash_clk=startup[7] ? (!sel_n && uo[3]) : startup[3];
 assign flash_do=sel_n ? 1'b0 : uo[6];

endmodule
