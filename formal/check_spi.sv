// F-SPI-1..5 (docs/formal.md): the host SPI bridge acts only on complete 16-bit words of
// well-formed frames, with the right address and data. SCK, CS_N and MOSI are free (any
// timing, any abort), and so are every status and FIFO input.
//
// The harness rebuilds each frame from the pads with the spec's sampling rule (regs.yaml
// host_spi, isa.md D14: pads pass a 2-flop synchronizer; a bit is taken on a detected rising
// edge of SCK while CS_N is low; nothing is taken in the cycle CS_N is seen falling). From
// the bits alone it predicts every strobe, one cycle after the bit that completes a word:
//   F-SPI-1  reg_we    exactly at the end of each data word of a 0x40 frame, wdata = that
//                      word, reg_addr = start address + word index (mod 256)
//   F-SPI-2  prog_we   same for 0x80|e<<4 frames (e < N_ENG), and only if prog_ok
//   F-SPI-3  ftx_we    same for 0xC0|e<<4 frames, words start after the command byte, and
//                      only if the TX FIFO is not full
//   F-SPI-4  frx_re    for 0xC8|e<<4 frames (regs.yaml: "RX level byte, then 16-bit words
//                      popped"): a word is popped when the host clocks its first bit, and
//                      only if the FIFO was not empty when that word was put on MISO (at
//                      the end of the level byte, or of the previous word). So a frame
//                      that ends after n words pops exactly n words.
//   F-SPI-5  rx_commit at the sampling edge for bit 16 of a register read,
//                      conditional on the RX head being present at fetch.
`default_nettype none
module check_spi (
    input wire        clk,
    input wire        rst,
    input wire        sck,
    input wire        cs_n,
    input wire        mosi,
    input wire        st_irq,
    input wire        st_any_halted,
    input wire        st_any_trap,
    input wire [15:0] reg_rdata,
    input wire [1:0] rx_empty,
    input wire        prog_ok,
    input wire        ftx_full,
    input wire [15:0] frx_data,
    input wire        frx_empty,
    input wire [7:0]  frx_level
);
  wire        miso, reg_we, reg_re, prog_we, ftx_we, frx_re;
  wire [7:0]  reg_addr, prog_addr;
  wire [1:0]  sel_eng;
  wire [15:0] reg_wdata, prog_data, ftx_data;
  wire [1:0] rx_commit, rx_shown;
  wire [1:0] selected = {reg_addr == 8'h71, reg_addr == 8'h51} & ~rx_empty;
  pex_host_spi #(.N_ENG(2)) dut (
      .clk(clk), .rst(rst), .sck(sck), .cs_n(cs_n), .mosi(mosi), .miso(miso),
      .st_irq(st_irq), .st_any_halted(st_any_halted), .st_any_trap(st_any_trap),
      .reg_addr(reg_addr), .reg_we(reg_we), .reg_re(reg_re), .reg_wdata(reg_wdata),
      .rx_selected(selected), .rx_commit(rx_commit), .f_rx_shown(rx_shown),
      .reg_rdata(reg_rdata), .sel_eng(sel_eng), .prog_we(prog_we), .prog_addr(prog_addr),
      .prog_data(prog_data), .prog_ok(prog_ok), .ftx_we(ftx_we), .ftx_data(ftx_data),
      .ftx_full(ftx_full), .frx_re(frx_re), .frx_data(frx_data), .frx_empty(frx_empty),
      .frx_level(frx_level), .f_state(f_state));
  wire [51:0] f_state;
  wire       d_show, d_pend;
  wire [2:0] d_sck, d_cs, d_st, d_kind, d_bitcnt;
  wire [1:0] d_mosi, d_eng;
  wire [6:0] d_in;
  wire [7:0] d_addr, d_hi, d_paddr;
  assign {d_show, d_pend, d_sck, d_cs, d_mosi, d_st, d_kind, d_bitcnt, d_in, d_addr, d_hi, d_eng, d_paddr} = f_state;
  localparam ST_CMD = 3'd0, ST_ADDR = 3'd1, ST_DUMMY = 3'd2, ST_LEVEL = 3'd3, ST_HI = 3'd4,
             ST_LO = 3'd5, ST_SKIP = 3'd6;
  localparam K_READ = 3'd0, K_WRITE = 3'd1, K_PROG = 3'd2, K_FTX = 3'd3, K_FRX = 3'd4;

  reg f_past_valid = 1'b0;
  always @(posedge clk) f_past_valid <= 1'b1;
  always @(*) if (!f_past_valid) assume (rst);

  // ---- the pads as the spec samples them
  reg [2:0] s_sck, s_cs;
  reg [1:0] s_mosi;
  always @(posedge clk)
    if (rst) begin s_sck <= 3'b000; s_cs <= 3'b111; s_mosi <= 2'b00; end
    else begin s_sck <= {s_sck[1:0], sck}; s_cs <= {s_cs[1:0], cs_n}; s_mosi <= {s_mosi[0], mosi}; end
  wire start = ~s_cs[1] & s_cs[2];                       // CS_N seen falling: a new frame
  wire take  = ~s_cs[1] & ~start & s_sck[1] & ~s_sck[2]; // a bit is taken
  wire b     = s_mosi[1];

  // ---- the frame so far
  reg        live;          // a frame is open (CS_N low since `start`, no reset)
  reg [5:0]  n;             // bits taken, saturating at 63
  reg [3:0]  ph;            // bits taken mod 16
  reg [7:0]  cmd, adr;      // byte 0, byte 1
  reg [15:0] last16;        // the 16 most recent bits
  reg [7:0]  widx;          // completed data words (mod 256)
  wire [5:0]  n1  = (n == 6'd63) ? n : n + 6'd1;
  wire [3:0]  ph1 = ph + 4'd1;
  wire [15:0] w1  = {last16[14:0], b};
  // which kind of frame, from the command byte (the byte that is complete at bit n1 = 8
  // comes from w1, later from cmd)
  wire [7:0] c   = (n1 == 6'd8) ? w1[7:0] : cmd;
  wire [1:0] ce  = c[5:4];
  wire is_wr  = (c == 8'h40);
  wire is_pl  = (c[7:6] == 2'b10) && (c[3:0] == 4'd0) && (ce < 2'd2);
  wire is_tx  = (c[7:6] == 2'b11) && (c[3:0] == 4'd0) && (ce < 2'd2);
  wire is_rx  = (c[7:6] == 2'b11) && (c[3:0] == 4'd8) && (ce < 2'd2);
  // a data word completes with this bit
  wire word_end = (is_wr || is_pl) ? (n1 >= 6'd32 && ph1 == 4'd0) :
                  is_tx            ? (n1 >= 6'd24 && ph1 == 4'd8) : 1'b0;
  // fifo_rx shows the FIFO head after the level byte (bit 16) and after each word (bit 32,
  // 48, ...), and pops it when the host clocks its first bit (bit 17, 33, ...)
  wire show_pt  = is_rx && n1 >= 6'd16 && ph1 == 4'd0;
  wire pop_pt   = is_rx && n1 >= 6'd17 && ph1 == 4'd1;
  // F-SPI-5: check each fetch address and retire the prior snapshot only
  // at bit 40, 56, ... even when the live empty flags have changed.
  wire fetch = live && take && cmd == 0 && n1 >= 24 && ph1 == 8;
  wire [7:0] fetch_addr = adr + widx + {7'd0, n1 >= 6'd40};
  reg [1:0] expected_rx;
  always @(posedge clk)
    if (rst || start) expected_rx <= 0;
    else if (fetch) expected_rx <= {fetch_addr == 8'h71, fetch_addr == 8'h51} & ~rx_empty;
  always @(*) if (f_past_valid && !rst) begin
    assert (reg_re == fetch);
    if (fetch) assert (reg_addr == fetch_addr);
    assert (rx_shown == expected_rx);
    assert (rx_commit == ((fetch && n1 >= 40) ? expected_rx : 2'b00));
  end
  always @(*) cover (f_past_valid && !rst && |rx_commit);
  reg  pend;    // the word on MISO is the FIFO head
  reg  shown;   // a word is on MISO, its first bit not yet clocked

  always @(posedge clk) begin
    if (rst) last16 <= 16'd0;
    if (rst || !(~s_cs[1])) begin
      live <= 1'b0;
    end else if (start) begin
      live <= 1'b1; n <= 6'd0; ph <= 4'd0; widx <= 8'd0; pend <= 1'b0; shown <= 1'b0;
    end else if (take && live) begin
      n <= n1; ph <= ph1; last16 <= w1;
      if (n1 == 6'd8)  cmd <= w1[7:0];
      if (n1 == 6'd16) adr <= w1[7:0];
      // words done; a program load refused (engine running) sets err and does not advance
      if ((fetch && n1 >= 40) || (word_end && !(is_pl && !prog_ok))) widx <= widx + 8'd1;
      if (show_pt) begin pend <= !frx_empty; shown <= 1'b1; end
      if (pop_pt)  begin pend <= 1'b0;       shown <= 1'b0; end
    end
  end

  // ---- predictions for the next cycle
  reg        e_we, e_pl, e_tx, e_rx;
  reg [15:0] e_data;
  reg [7:0]  e_addr;
  reg [1:0]  e_eng;
  always @(posedge clk) begin
    e_we <= 1'b0; e_pl <= 1'b0; e_tx <= 1'b0; e_rx <= 1'b0;
    if (!rst && live && take && !start && ~s_cs[1]) begin
      e_we <= word_end && is_wr;
      e_pl <= word_end && is_pl && prog_ok;
      e_tx <= word_end && is_tx && !ftx_full;
      e_rx <= pop_pt && pend;
    end
    e_data <= w1;
    e_addr <= adr + widx;
    e_eng  <= ce;
  end

  always @(*) if (f_past_valid && !rst) begin
    assert (reg_we  == e_we);                                   // F-SPI-1
    if (reg_we) assert (reg_wdata == e_data && reg_addr == e_addr);
    assert (prog_we == e_pl);                                   // F-SPI-2
    if (prog_we) assert (prog_data == e_data && prog_addr == e_addr && sel_eng == e_eng);
    assert (ftx_we  == e_tx);                                   // F-SPI-3
    if (ftx_we) assert (ftx_data == e_data && sel_eng == e_eng);
    assert (frx_re  == e_rx);                                   // F-SPI-4
    if (frx_re) assert (sel_eng == e_eng);
  end

  // ---- invariants: the bridge's state is what the bits so far imply (k-induction only)
  wire is_rd = (cmd == 8'h00);
  wire [7:0] lo_k = last16 >> ph[2:0];               // the byte completed ph[2:0] bits ago
  always @(*) if (f_past_valid && !rst) begin
    assert (d_sck == s_sck && d_cs == s_cs && d_mosi == s_mosi);
    assert (live == ~s_cs[2]);
    assert (d_in == last16[6:0]);
    if (live) begin
      assert (d_bitcnt == ph[2:0]);
      assert (n[3:0] == ph || n == 6'd63);
      if (n < 6'd8) assert (d_st == ST_CMD);
      else begin
        assert (d_eng == cmd[5:4]);
        if (is_wr || is_pl) begin
          assert (d_kind == (is_wr ? K_WRITE : K_PROG));
          if (n < 6'd16) assert (d_st == ST_ADDR);
          else begin
            assert (d_st == (ph[3] ? ST_LO : ST_HI));
            if (is_wr) assert (d_addr  == adr + widx - {7'd0, reg_we}  && d_paddr == adr);
            else       assert (d_paddr == adr + widx - {7'd0, prog_we} && d_addr  == adr);
          end
        end else if (is_rd) begin
          assert (d_kind == K_READ);
          if (n >= 16) assert (d_addr == adr + widx);
          if (n < 6'd16) assert (d_st == ST_ADDR);
          else if (n < 6'd24) assert (d_st == ST_DUMMY);
          else assert (d_st == (ph[3] ? ST_HI : ST_LO));
        end else if (is_tx) begin
          assert (d_kind == K_FTX);
          assert (d_st == (ph[3] ? ST_HI : ST_LO));
        end else if (is_rx) begin
          assert (d_kind == K_FRX);
          if (n < 6'd16) assert (d_st == ST_LEVEL);
          else assert (d_st == (ph[3] ? ST_LO : ST_HI));
        end else
          assert (d_st == ST_SKIP);
        if (d_st == ST_LO) assert (d_hi == lo_k);
        if (is_rx) assert (d_pend == pend && d_show == shown && (!pend || shown));
        else       assert (!d_pend && !d_show);
      end
      if (n < 6'd16) assert (widx == 8'd0 && !pend && !d_pend && !shown && !d_show);
    end
  end

  // not vacuous: two register writes in one frame, a program load, a push and a pop
  reg [1:0] n_we = 2'd0;
  always @(posedge clk) if (rst || start) n_we <= 2'd0; else if (reg_we && n_we != 2'd3) n_we <= n_we + 2'd1;
  always @(*) cover (f_past_valid && n_we == 2'd2);
  always @(*) cover (f_past_valid && prog_we);
  always @(*) cover (f_past_valid && ftx_we);
  always @(*) cover (f_past_valid && frx_re);
endmodule
