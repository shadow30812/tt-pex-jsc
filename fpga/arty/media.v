`default_nettype none
// One outstanding frame. Source holds RAM and length until the toggle
// handshake returns. No MAC address, EtherType, checksum or payload logic.
module media(input wire clk, rx_clk, dv, err, input wire [3:0] rxd,
             input wire tx_clk, output reg en=0, output reg [3:0] txd=0,
             input wire ready, output wire rx, input wire tx);
 reg [3:0] inbuf[0:4095],outbuf[0:4095];
 reg [11:0] wr=0, length=0;
 reg request=0, accepted=0, bad=0, seen=0, have_sfd=0;
 (* ASYNC_REG="TRUE" *) reg [2:0] ack=0, req=0;
 always @(posedge rx_clk) begin
   ack<={ack[1:0],accepted};
   if(dv) begin
     seen<=1;
     if(err || request!=ack[2] || &wr) bad<=1;
     if(!have_sfd) begin
       if(rxd==13) have_sfd<=1;
       else if(rxd!=5) bad<=1;
     end else begin inbuf[wr]<=rxd; wr<=wr+1; end
   end else begin
     if(seen && have_sfd && !bad && wr!=0 && request==ack[2]) begin
       length<=wr; request<=!request;
     end
     seen<=0; bad<=0; wr<=0; have_sfd<=0;
   end
 end
 reg [12:0] idx=0;
 reg [3:0] phase=0, nib=0;
 reg playing=0;
 reg [15:0] gap=0;
 wire [3:0] sym=idx<15 ? 5 : idx==15 ? 13 : nib;
 assign rx=playing && (sym[phase[3:2]] ^ !phase[1]);
 always @(posedge clk) begin
   req<={req[1:0],request};
   nib<=inbuf[idx[11:0]-12'd16+(phase==15)];
   if(playing) begin
     phase<=phase+1;
     if(phase==15) begin
       idx<=idx+1;
       if(idx==length+13'd15) begin
         playing<=0; accepted<=req[2]; gap<=65535;
       end
     end
   end else if(gap!=0) gap<=gap-1;
   else if(ready && req[2]!=accepted) begin
     idx<=0; phase<=0; playing<=1;
   end
 end
 // First high is the second half of preamble bit 1. Capture one
 // Manchester pair every four clocks. Idle low ends the packet.
 reg collecting=0, first=0, send=0, sent=0;
 reg [1:0] sub=0, bitno=0;
 reg [2:0] bits=0;
 reg [11:0] count=0, total=0, pos=0;
 (* ASYNC_REG="TRUE" *) reg [2:0] go=0, complete=0;
 always @(posedge clk) begin
   complete<={complete[1:0],sent};
   if(!collecting) begin
     if(tx && send==complete[2]) begin
       collecting<=1; count<=0; bits<=4; bitno<=1; sub<=0;
     end
   end else begin
     sub<=sub+1;
     if(sub==1) first<=tx;
     if(sub==3) begin
       if(first==tx || &count) begin
         collecting<=0;
         if(!tx && !first && bitno==0 && count>16 && !(&count)) begin
           total<=count; send<=!send;
         end
       end else begin
         bits<={tx,bits[2:1]}; bitno<=bitno+1;
         if(bitno==3) begin outbuf[count]<={tx,bits}; count<=count+1; end
       end
     end
   end
 end
 always @(posedge tx_clk) begin
   go<={go[1:0],send};
   if(go[2]!=sent) begin
     en<=1; txd<=outbuf[pos]; pos<=pos+1;
     if(pos==total-1) begin sent<=go[2]; pos<=0; end
   end else begin en<=0; txd<=0; end
 end
endmodule
