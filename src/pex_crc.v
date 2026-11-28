// pex_crc: serial programmable CRC unit (isa.md section 11).
//
// Bits are queued in line order (feed_bits[0] is the first bit on the line) into a 16-bit
// queue and consumed one per cycle by a W-bit LFSR, W = 1..32:
//     fb = R[W-1] ^ bit;  R = (R << 1) & mask(W);  if (fb) R = R ^ POLY
// Every target protocol spends at least 5 cycles per bit, so a 1-bit/cycle unit keeps up,
// at a fraction of the area of a parallel one. Parity is the W = 1 case.
// result = ((refout ? reverse_W(R) : R) ^ XOROUT)[15:0]; check compares raw R with RESID.
`default_nettype none

module pex_crc (
    input  wire        clk,
    input  wire        rst,
    // engine side
    input  wire        feed,          // queue feed_n bits
    input  wire [15:0] feed_bits,     // bit 0 first
    input  wire [4:0]  feed_n,        // 1..16
    input  wire        op_init,       // R = init (caller ensures the queue is empty)
    input  wire        op_preset,
    input  wire [2:0]  preset,
    output wire [4:0]  room,          // free queue entries
    output wire        busy,          // queue not empty
    output wire        match,         // R == RESID
    output wire [15:0] result,
    // host side (regs.yaml CRC_*)
    input  wire        cfg_we,
    input  wire        poly_lo_we,
    input  wire        poly_hi_we,
    input  wire        resid_lo_we,
    input  wire        resid_hi_we,
    input  wire [15:0] wdata,
    output wire [15:0] cfg_rd,
    output wire [31:0] poly_rd,
    output wire [31:0] resid_rd
);
  reg [4:0]  width_m1;
  reg        refout, init_ones, xor_ones;
  reg [31:0] poly, resid, r;
  reg [15:0] q;
  reg [4:0]  qc;

  wire [31:0] mask = {32{1'b1}} >> (5'd31 - width_m1);

  assign room   = 5'd16 - qc;
  assign busy   = (qc != 5'd0);
  assign match  = ((r & mask) == (resid & mask));
  assign cfg_rd = {8'd0, xor_ones, init_ones, refout, width_m1};
  assign poly_rd  = poly;
  assign resid_rd = resid;

  // bit-reverse within W bits: reverse all 32, then shift down by 32 - W
  reg [31:0] rev32;
  integer i;
  always @(*) for (i = 0; i < 32; i = i + 1) rev32[i] = r[31 - i];
  wire [31:0] rev_w   = rev32 >> (5'd31 - width_m1);
  wire [31:0] xorout  = xor_ones ? mask : 32'd0;
  wire [31:0] res32   = ((refout ? rev_w : r) & mask) ^ xorout;
  assign result = res32[15:0];

  // one LFSR step on the queue head
  wire        bit_in = q[0];
  wire        fb     = r[width_m1] ^ bit_in;
  wire [31:0] r_step = (((r << 1) & mask) ^ (fb ? (poly & mask) : 32'd0));

  // queue: consume the head, then append new bits after what remains
  wire [15:0] q_cons  = busy ? (q >> 1) : q;
  wire [4:0]  qc_cons = busy ? qc - 5'd1 : qc;
  wire [15:0] fmask   = (feed_n >= 5'd16) ? 16'hFFFF : ((16'd1 << feed_n) - 16'd1);
  wire [15:0] app     = (feed_bits & fmask) << qc_cons;

  always @(posedge clk) begin
    if (rst) begin
      width_m1 <= 5'd15; refout <= 1'b0; init_ones <= 1'b0; xor_ones <= 1'b0;
      poly <= 32'h0000_1021; resid <= 32'd0; r <= 32'd0;
      q <= 16'd0; qc <= 5'd0;
    end else begin
      if (busy) r <= r_step;
      if (op_init) r <= init_ones ? mask : 32'd0;
      q  <= q_cons | (feed ? app : 16'd0);
      qc <= qc_cons + (feed ? feed_n : 5'd0);
      // host configuration
      if (cfg_we) begin
        width_m1 <= wdata[4:0]; refout <= wdata[5]; init_ones <= wdata[6]; xor_ones <= wdata[7];
      end
      if (poly_lo_we)  poly[15:0]   <= wdata;
      if (poly_hi_we)  poly[31:16]  <= wdata;
      if (resid_lo_we) resid[15:0]  <= wdata;
      if (resid_hi_we) resid[31:16] <= wdata;
      // presets (isa.md 11); 6 and 7 keep the current configuration
      if (op_preset) begin
        case (preset)
          3'd0: begin width_m1 <= 5'd4;  refout <= 1'b1; init_ones <= 1'b1; xor_ones <= 1'b1;
                      poly <= 32'h05;   resid <= 32'h0C;   end
          3'd1: begin width_m1 <= 5'd15; refout <= 1'b1; init_ones <= 1'b1; xor_ones <= 1'b1;
                      poly <= 32'h8005; resid <= 32'h800D; end
          3'd2: begin width_m1 <= 5'd15; refout <= 1'b0; init_ones <= 1'b1; xor_ones <= 1'b0;
                      poly <= 32'h1021; resid <= 32'h0;    end
          3'd3: begin width_m1 <= 5'd14; refout <= 1'b0; init_ones <= 1'b0; xor_ones <= 1'b0;
                      poly <= 32'h4599; resid <= 32'h0;    end
          3'd4: begin width_m1 <= 5'd7;  refout <= 1'b0; init_ones <= 1'b0; xor_ones <= 1'b0;
                      poly <= 32'h07;   resid <= 32'h0;    end
          3'd5: begin width_m1 <= 5'd0;  refout <= 1'b0; init_ones <= 1'b0; xor_ones <= 1'b0;
                      poly <= 32'h1;    resid <= 32'h0;    end
          default: ;
        endcase
      end
    end
  end
  wire _unused = &{1'b0, res32[31:16]};
endmodule
