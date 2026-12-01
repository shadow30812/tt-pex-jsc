# Mutation run, seed 1

Commit 0dfbe5e, tests: chip, lockstep. 496 candidate mutations, 40 sampled, 3 stillborn, 37 live, **21 killed (57 %)**.

| # | Result | Mutation |
|---|---|---|
| 0 | killed (chip) | src/pex_engine.v:424: `else if (tmr_expire)  n_flag = 1'b1;` -> `else if (tmr_expire)  n_flag = 1'b0;` |
| 1 | killed (lockstep) | src/pex_engine.v:781: `tmr_run <= 1'b0;  tmr_exp <= 1'b0;  tmr_pre <= 16'd0;` -> `tmr_run <= 1'b0;  tmr_exp <= 1'b1;  tmr_pre <= 16'd0;` |
| 2 | survived | src/pex_crc.v:94: `3'd1: begin width_m1 <= 5'd15; refout <= 1'b1; init_ones <= 1'b1; xor_ones <= 1'b1;` -> `3'd1: begin width_m1 <= 5'd15; refout <= 1'b1; init_ones <= 1'b1; xor_ones <= 1'b0;` |
| 3 | killed (chip) | src/pex_crc.v:54: `always @(*) for (i = 0; i < 32; i = i + 1) rev32[i] = r[31 - i];` -> `always @(*) for (i = 0; i < 32; i = i - 1) rev32[i] = r[31 - i];` |
| 4 | killed (chip) | src/pex_host_spi.v:210: `if (kind == K_READ \|\| kind == K_FRX) out_sr <= lo_q;` -> `if (kind == K_READ \|\| kind != K_FRX) out_sr <= lo_q;` |
| 5 | survived | src/pex_engine.v:368: `c_crc_feed = 1'b0;  crc_bits = 16'd0;  crc_n = 5'd0;  c_crc_init = 1'b0;  c_crc_preset = 1'b0;` -> `c_crc_feed = 1'b1;  crc_bits = 16'd0;  crc_n = 5'd0;  c_crc_init = 1'b0;  c_crc_preset = 1'b0;` |
| 6 | survived | src/pex_engine.v:543: `3'd5: begin src = crc_result; if (!HAS_CRC) illegal = 1'b1;` -> `3'd5: begin src = crc_result; if (!HAS_CRC) illegal = 1'b0;` |
| 7 | killed (lockstep) | src/pex_engine.v:407: `if (opr[4:0] > 5'd7) illegal = 1'b1;` -> `if (opr[4:0] >= 5'd7) illegal = 1'b1;` |
| 8 | killed (lockstep) | src/pex_engine.v:735: `if (is_sync && !sync_release && !sync_go) sync_arr <= 1'b1;` -> `if (is_sync && !sync_release && sync_go) sync_arr <= 1'b1;` |
| 9 | killed (chip) | src/pex_host_spi.v:204: `frx_pend <= ~frx_empty;              // popped (or err if empty) when its first bit goes` -> `frx_pend <= frx_empty;              // popped (or err if empty) when its first bit goes` |
| 10 | survived | src/pex_engine.v:718: `if (stepping && step_done && delay == 4'd1) begin stepping <= 1'b0; step_done <= 1'b0; end` -> `if (stepping && step_done && delay != 4'd1) begin stepping <= 1'b0; step_done <= 1'b0; end` |
| 11 | survived | src/pex_engine.v:723: `stepping <= 1'b0;  step_done <= 1'b0;` -> `stepping <= 1'b0;  step_done <= 1'b1;` |
| 12 | survived | src/pex_pins.v:133: `for (f = 0; f < 24; f = f + 1) begin` -> `for (f = 0; f <= 24; f = f + 1) begin` |
| 13 | killed (lockstep) | src/pex_engine.v:642: `3'd4: begin is_sync = 1'b1; if (!(sync_go \|\| sync_release)) blocked = 1'b1; end` -> `3'd4: begin is_sync = 1'b1; if (!(sync_go \|\| sync_release)) blocked = 1'b0; end` |
| 14 | survived | src/pex_host_spi.v:255: `if (!rst && reg_we)  addr      <= addr + 8'd1;` -> `if (rst && reg_we)  addr      <= addr + 8'd1;` |
| 15 | survived | src/pex_engine.v:500: `if (5'd16 - cdc_txn < n16) blocked = 1'b1;` -> `if (5'd16 - cdc_txn <= n16) blocked = 1'b1;` |
| 16 | killed (chip) | src/pex_engine.v:387: `if ({1'b0, opr[5:0]} >= DEPTH7) illegal = 1'b1;` -> `if ({1'b1, opr[5:0]} >= DEPTH7) illegal = 1'b1;` |
| 17 | killed (lockstep) | src/pex_engine.v:735: `if (is_sync && !sync_release && !sync_go) sync_arr <= 1'b1;` -> `if (is_sync && !sync_release \|\| !sync_go) sync_arr <= 1'b1;` |
| 18 | killed (chip) | src/pex_engine.v:279: `sum   = {1'b0, cnt} + {1'b0, n};` -> `sum   = {1'b1, cnt} + {1'b0, n};` |
| 19 | stillborn | src/pex_crc.v:102: `3'd5: begin width_m1 <= 5'd0;  refout <= 1'b0; init_ones <= 1'b0; xor_ones <= 1'b0;` -> `3'd5: begin width_m1 <= 5'd0;  refout <= 1'b0; init_ones < 1'b0; xor_ones <= 1'b0;` |
| 20 | stillborn | src/pex_crc.v:94: `3'd1: begin width_m1 <= 5'd15; refout <= 1'b1; init_ones <= 1'b1; xor_ones <= 1'b1;` -> `3'd1: begin width_m1 < 5'd15; refout <= 1'b1; init_ones <= 1'b1; xor_ones <= 1'b1;` |
| 21 | killed (chip) | src/pex_engine.v:680: `if (!running)` -> `if (running)` |
| 22 | survived | src/pex_engine.v:707: `if (tmr_expire) begin tmr_run <= 1'b0; tmr_exp <= 1'b1; end` -> `if (tmr_expire) begin tmr_run <= 1'b1; tmr_exp <= 1'b1; end` |
| 23 | killed (chip) | src/pex_pins.v:46: `for (p = 0; p < 24; p = p + 1) begin` -> `for (p = 0; p < 24; p = p - 1) begin` |
| 24 | killed (chip) | src/pex_host_spi.v:210: `if (kind == K_READ \|\| kind == K_FRX) out_sr <= lo_q;` -> `if (kind != K_READ \|\| kind == K_FRX) out_sr <= lo_q;` |
| 25 | killed (chip) | src/pex_host_spi.v:210: `if (kind == K_READ \|\| kind == K_FRX) out_sr <= lo_q;` -> `if (kind == K_READ && kind == K_FRX) out_sr <= lo_q;` |
| 26 | survived | src/pex_engine.v:164: `lowmask = (n >= 5'd16) ? 16'hFFFF : ((16'd1 << n) - 16'd1);` -> `lowmask = (n > 5'd16) ? 16'hFFFF : ((16'd1 << n) - 16'd1);` |
| 27 | survived | src/pex_host_spi.v:135: `frame_err <= 1'b0;` -> `frame_err <= 1'b1;` |
| 28 | killed (chip) | src/pex_engine.v:716: `if (tick && running && delay != 4'd0) begin` -> `if (tick \|\| running && delay != 4'd0) begin` |
| 29 | survived | src/pex_engine.v:572: `default: illegal = 1'b1;` -> `default: illegal = 1'b0;` |
| 30 | survived | src/pex_host_spi.v:158: `if (!frx_pend) frame_err <= 1'b1;` -> `if (!frx_pend) frame_err <= 1'b0;` |
| 31 | survived | src/pex_engine.v:515: `if (opr[6] && (isr_cnt < push_thr)) begin` -> `if (opr[6] && (isr_cnt <= push_thr)) begin` |
| 32 | stillborn | src/pex_fifo.v:49: `if (do_push \| do_push2) wp <= (do_push & do_push2) ? wp1 + 1'b1 : wp1;` -> `if (do_push \| do_push2) wp < (do_push & do_push2) ? wp1 + 1'b1 : wp1;` |
| 33 | killed (chip) | src/tt_um_shadow30812_pex.v:177: `irq_flags <= (irq_flags & ~clr_all) \| set_all;` -> `irq_flags <= (irq_flags & clr_all) \| set_all;` |
| 34 | killed (chip) | src/pex_engine.v:391: `2'd2: cond = pin_in[mod24({1'b0, jmp_pin})];` -> `2'd2: cond = pin_in[mod24({1'b1, jmp_pin})];` |
| 35 | killed (lockstep) | src/pex_crc.v:102: `3'd5: begin width_m1 <= 5'd0;  refout <= 1'b0; init_ones <= 1'b0; xor_ones <= 1'b0;` -> `3'd5: begin width_m1 <= 5'd0;  refout <= 1'b0; init_ones <= 1'b0; xor_ones <= 1'b1;` |
| 36 | survived | src/pex_engine.v:611: `2'd1: c_irq_clr[irq_idx] = 1'b1;` -> `2'd1: c_irq_clr[irq_idx] = 1'b0;` |
| 37 | killed (chip) | src/pex_engine.v:279: `sum   = {1'b0, cnt} + {1'b0, n};` -> `sum   = {1'b0, cnt} + {1'b1, n};` |
| 38 | survived | src/pex_engine.v:233: `assign crc_room = 5'd0;  assign crc_busy = 1'b0;  assign crc_match = 1'b0;` -> `assign crc_room = 5'd0;  assign crc_busy = 1'b1;  assign crc_match = 1'b0;` |
| 39 | killed (chip) | src/pex_engine.v:248: `assign halted = ~running;` -> `assign halted = running;` |
