// pex_host_spi: the host interface, a mode-0 SPI peripheral (regs.yaml host_spi).
//
// SCK, CS_N and MOSI are synchronized into the core clock and edge-detected, so the whole
// chip stays in one clock domain. The cost is speed: SCK must stay at or below fclk/8 (isa.md).
// MOSI is sampled on the detected rising edge of SCK; MISO moves to the next bit on that
// same detected edge, i.e. ~3 cycles after the host sampled it, which gives the host a full 
// SCK period of setup.
//
// Frame: CS_N low, command byte, payload, CS_N high. MISO byte 0 is the status byte.
//   0x00            read      addr, dummy, then 16-bit words out (auto-increment)
//   0x40            write     addr, then 16-bit words (auto-increment)
//   0x80 | e<<4     prog_load start addr, then 16-bit words into engine e's IMEM
//   0xC0 | e<<4     fifo_tx   16-bit words into engine e's TX FIFO
//   0xC8 | e<<4     fifo_rx   MISO: RX level byte, then 16-bit words popped
//
// fifo_rx shows each word (the FIFO head) as soon as the previous byte ends, so its first
// bit is ready for the host, but pops it only when the host clocks that first bit. A frame
// that ends after n words therefore pops exactly n words; nothing is lost if a word
// arrives just as the frame ends. Likewise the err for an empty FIFO is set only when the
// host clocks the first bit of a word that was not there.
// A word takes effect only when its 16th bit arrives, so an aborted frame never produces a
// partial write. Errors (bad command, engine out of range, program load while running,
// TX FIFO full, RX FIFO empty) set the err bit reported in the next frame's status byte.
`default_nettype none

module pex_host_spi #(
    parameter N_ENG = 2
) (
    input  wire        clk,
    input  wire        rst,
    // pads
    input  wire        sck,
    input  wire        cs_n,
    input  wire        mosi,
    output wire        miso,
    // status byte inputs
    input  wire        st_irq,
    input  wire        st_any_halted,
    input  wire        st_any_trap,
    // register bus (rd_data is combinational from reg_addr)
    output wire [7:0]  reg_addr,
    output reg         reg_we,
    output wire        reg_re,      // speculative fetch, no side effects
    input  wire [N_ENG-1:0] rx_selected, // decoded RX address with a valid head
    output wire [N_ENG-1:0] rx_commit,
    output reg  [15:0] reg_wdata,
    input  wire [15:0] reg_rdata,
    // program load
    // engine selected by the command byte (valid from the cycle the command byte ends)
    output wire [1:0]  sel_eng,
    output reg         prog_we,
    output reg  [7:0]  prog_addr,
    output reg  [15:0] prog_data,
    input  wire        prog_ok,        // engine sel_eng is halted
    // FIFOs of engine sel_eng
    output reg         ftx_we,
    output reg  [15:0] ftx_data,
    input  wire        ftx_full,
    output reg         frx_re,
    input  wire [15:0] frx_data,
    input  wire        frx_empty,
    input  wire [7:0]  frx_level
`ifdef FORMAL
    // internal state for the invariants of formal/check_spi.sv (docs/formal.md); formal only
  , output wire [51:0] f_state, output wire [N_ENG-1:0] f_rx_shown
`endif
);
  // ------------------------------------------------------------ synchronizers
  reg [2:0] sck_q;                 // [0],[1] synchronizer, [2] previous for edge detect
  reg [2:0] cs_q;
  reg [1:0] mosi_q;
  always @(posedge clk) begin
    if (rst) begin
      sck_q  <= 3'b000;
      cs_q   <= 3'b111;
      mosi_q <= 2'b00;
    end else begin
      sck_q  <= {sck_q[1:0], sck};
      cs_q   <= {cs_q[1:0], cs_n};
      mosi_q <= {mosi_q[0], mosi};
    end
  end
  wire sck_rise = sck_q[1] & ~sck_q[2];
  wire cs_act   = ~cs_q[1];
  wire cs_fall  = ~cs_q[1] &  cs_q[2];
  wire cs_rise  =  cs_q[1] & ~cs_q[2];
  wire mosi_s   = mosi_q[1];

  // ------------------------------------------------------------ frame state
  localparam ST_CMD   = 3'd0,
             ST_ADDR  = 3'd1,
             ST_DUMMY = 3'd2,
             ST_LEVEL = 3'd3,      // fifo_rx: level byte on MISO
             ST_HI    = 3'd4,      // high byte of a data word
             ST_LO    = 3'd5,      // low byte of a data word
             ST_SKIP  = 3'd6;      // bad frame: ignore the rest

  localparam K_READ = 3'd0, K_WRITE = 3'd1, K_PROG = 3'd2, K_FTX = 3'd3, K_FRX = 3'd4;

  reg [2:0]  st;
  reg [2:0]  kind;
  reg [2:0]  bitcnt;
  reg [6:0]  in_sr;
  reg [7:0]  out_sr;
  reg [7:0]  addr;
  reg [7:0]  hi_byte;
  reg [7:0]  lo_q;                 // low byte of the word being shifted out (reads)
  reg        frame_err, last_err;
  reg        frx_show;             // fifo_rx: a word is on MISO, waiting for its first bit
  reg        frx_pend;             // ... and it is the FIFO head (else the FIFO was empty: 0, err)
  reg [1:0]  eng_q;

  wire [7:0] in_byte  = {in_sr, mosi_s};
  wire [7:0] status   = {4'b1010, st_any_trap, last_err, st_any_halted, st_irq};
  wire       eng_ok   = (in_byte[5:4] < N_ENG);

  // reads fetch the next word while the previous one's low byte completes
  assign reg_addr = (kind == K_READ && st == ST_LO) ? addr + 8'd1 : addr;

  // Hold the selected FIFO alongside the 16 bits captured at fetch.
  // At the final bit reg_addr already names the next speculative word.
  wire read_edge = !rst && cs_act && !cs_fall && sck_rise &&
                   bitcnt == 3'd7 && kind == K_READ;
  assign reg_re = read_edge && (st == ST_DUMMY || st == ST_LO);
  reg [N_ENG-1:0] rx_shown;
  always @(posedge clk)
    if (rst || cs_fall) rx_shown <= 0;
    else if (reg_re) rx_shown <= rx_selected;
  assign rx_commit = (read_edge && st == ST_LO) ? rx_shown : 0;

  assign miso    = out_sr[7];
  assign sel_eng = (st == ST_CMD) ? in_byte[5:4] : eng_q;

  always @(posedge clk) begin
    reg_we  <= 1'b0;
    prog_we <= 1'b0;
    ftx_we  <= 1'b0;
    frx_re  <= 1'b0;
    if (rst) begin
      st        <= ST_CMD;
      kind      <= K_READ;
      bitcnt    <= 3'd0;
      in_sr     <= 7'd0;
      out_sr    <= 8'd0;
      addr      <= 8'd0;
      hi_byte   <= 8'd0;
      lo_q      <= 8'd0;
      frame_err <= 1'b0;
      last_err  <= 1'b0;
      frx_show  <= 1'b0;
      frx_pend  <= 1'b0;
      eng_q     <= 2'd0;
      prog_addr <= 8'd0;
      prog_data <= 16'd0;
      ftx_data  <= 16'd0;
      reg_wdata <= 16'd0;
    end else if (cs_fall) begin
      st        <= ST_CMD;
      bitcnt    <= 3'd0;
      frame_err <= 1'b0;
      frx_show  <= 1'b0;
      frx_pend  <= 1'b0;
      out_sr    <= status;
    end else if (cs_rise) begin
      last_err  <= frame_err;
      out_sr    <= 8'd0;
    end else if (cs_act && sck_rise) begin
      bitcnt <= bitcnt + 3'd1;
      if (frx_show && st == ST_HI && bitcnt == 3'd0) begin   // first bit of a shown word
        frx_re    <= frx_pend;                               // pop it, or it was empty: err
        if (!frx_pend) frame_err <= 1'b1;
        frx_show  <= 1'b0;
        frx_pend  <= 1'b0;
      end
      in_sr  <= {in_sr[5:0], mosi_s};
      if (bitcnt != 3'd7) begin
        out_sr <= {out_sr[6:0], 1'b0};
      end else begin
        out_sr <= 8'd0;                    // default next MISO byte
        case (st)
          ST_CMD: begin
            eng_q <= in_byte[5:4];
            if (in_byte == 8'h00) begin
              kind <= K_READ;  st <= ST_ADDR;
            end else if (in_byte == 8'h40) begin
              kind <= K_WRITE; st <= ST_ADDR;
            end else if (in_byte[7:6] == 2'b10 && in_byte[3:0] == 4'd0 && eng_ok) begin
              kind <= K_PROG;  st <= ST_ADDR;
            end else if (in_byte[7:6] == 2'b11 && in_byte[2:0] == 3'd0 && eng_ok) begin
              if (in_byte[3]) begin
                kind   <= K_FRX; st <= ST_LEVEL;
                out_sr <= frx_level;           // sel_eng = in_byte[5:4] this cycle
              end else begin
                kind   <= K_FTX; st <= ST_HI;
              end
            end else begin
              frame_err <= 1'b1;
              st        <= ST_SKIP;
            end
          end
          ST_ADDR: begin
            addr      <= in_byte;
            prog_addr <= in_byte;
            st        <= (kind == K_READ) ? ST_DUMMY : ST_HI;
          end
          ST_DUMMY, ST_LEVEL: begin
            // first read word: fetch it now, start shifting its high byte
            st <= ST_HI;
            if (kind == K_READ) begin
              lo_q   <= reg_rdata[7:0];
              out_sr <= reg_rdata[15:8];
            end else begin
              lo_q     <= frx_empty ? 8'd0 : frx_data[7:0];
              out_sr   <= frx_empty ? 8'd0 : frx_data[15:8];
              frx_show <= 1'b1;
              frx_pend <= ~frx_empty;              // popped (or err if empty) when its first bit goes
            end
          end
          ST_HI: begin
            hi_byte <= in_byte;
            st      <= ST_LO;
            if (kind == K_READ || kind == K_FRX) out_sr <= lo_q;
          end
          ST_LO: begin
            st <= ST_HI;
            case (kind)
              K_READ: begin
                addr   <= addr + 8'd1;
                lo_q   <= reg_rdata[7:0];                 // reg_addr is addr + 1 here
                out_sr <= reg_rdata[15:8];
              end
              K_WRITE: begin
                reg_we    <= 1'b1;
                reg_wdata <= {hi_byte, in_byte};
                // address advances on the cycle after the write strobe (below)
              end
              K_PROG: begin
                if (prog_ok) begin
                  prog_we   <= 1'b1;
                  prog_data <= {hi_byte, in_byte};
                end else begin
                  frame_err <= 1'b1;
                end
              end
              K_FTX: begin
                if (!ftx_full) begin
                  ftx_we   <= 1'b1;
                  ftx_data <= {hi_byte, in_byte};
                end else begin
                  frame_err <= 1'b1;
                end
              end
              default: begin                         // K_FRX
                lo_q     <= frx_empty ? 8'd0 : frx_data[7:0];
                out_sr   <= frx_empty ? 8'd0 : frx_data[15:8];
                frx_show <= 1'b1;
                frx_pend <= ~frx_empty;              // popped (or err if empty) when its first bit goes
              end
            endcase
          end
          default: ;                                  // ST_SKIP
        endcase
      end
    end
    // write and program-load addresses advance after their strobe has been used
    if (!rst && reg_we)  addr      <= addr + 8'd1;
    if (!rst && prog_we) prog_addr <= prog_addr + 8'd1;
  end

`ifdef FORMAL
  assign f_rx_shown = rx_shown;
  assign f_state = {frx_show, frx_pend, sck_q, cs_q, mosi_q, st, kind, bitcnt, in_sr, addr, hi_byte, eng_q, prog_addr};
`endif
endmodule
