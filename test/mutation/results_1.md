# Mutation run, seed 1

Commit e111dff (pinned with `--rev`), tests: chip, lockstep. 496 candidate mutations, 40 sampled, 3 stillborn, 37 live, **28 killed (76 %)**.
The 9 survivors were each read by hand: 5 are equivalent (no input can tell them from the original), 3 sit in hardware that the default build does not contain, and 1 is covered by a formal proof but by no simulation test. Of the 29 that can fail in the tested build, 28 are killed (97 %).
The first run of this seed (commit 0dfbe5e) killed 21 of 37; the tests written for its survivors kill 7 more.

| # | Result | Mutation |
|---|---|---|
| 0 | killed (chip) | src/pex_engine.v:424: `else if (tmr_expire)  n_flag = 1'b1;` -> `else if (tmr_expire)  n_flag = 1'b0;` |
| 1 | killed (lockstep) | src/pex_engine.v:781: `tmr_run <= 1'b0;  tmr_exp <= 1'b0;  tmr_pre <= 16'd0;` -> `tmr_run <= 1'b0;  tmr_exp <= 1'b1;  tmr_pre <= 16'd0;` |
| 2 | killed (lockstep) | src/pex_crc.v:94: `3'd1: begin width_m1 <= 5'd15; refout <= 1'b1; init_ones <= 1'b1; xor_ones <= 1'b1;` -> `3'd1: begin width_m1 <= 5'd15; refout <= 1'b1; init_ones <= 1'b1; xor_ones <= 1'b0;` |
| 3 | killed (chip) | src/pex_crc.v:54: `always @(*) for (i = 0; i < 32; i = i + 1) rev32[i] = r[31 - i];` -> `always @(*) for (i = 0; i < 32; i = i - 1) rev32[i] = r[31 - i];` |
| 4 | killed (chip) | src/pex_host_spi.v:210: `if (kind == K_READ \|\| kind == K_FRX) out_sr <= lo_q;` -> `if (kind == K_READ \|\| kind != K_FRX) out_sr <= lo_q;` |
| 5 | survived (equivalent: crc_bits = 0 and crc_n = 0, so a stray feed queues no bits) | src/pex_engine.v:368: `c_crc_feed = 1'b0;  crc_bits = 16'd0;  crc_n = 5'd0;  c_crc_init = 1'b0;  c_crc_preset = 1'b0;` -> `c_crc_feed = 1'b1;  crc_bits = 16'd0;  crc_n = 5'd0;  c_crc_init = 1'b0;  c_crc_preset = 1'b0;` |
| 6 | survived (not built in the tested builds: only an engine without a CRC unit (CODEC1 engine 1) has this line; covered by the lockstep `nocrc` scenario on CODEC1) | src/pex_engine.v:543: `3'd5: begin src = crc_result; if (!HAS_CRC) illegal = 1'b1;` -> `3'd5: begin src = crc_result; if (!HAS_CRC) illegal = 1'b0;` |
| 7 | killed (lockstep) | src/pex_engine.v:407: `if (opr[4:0] > 5'd7) illegal = 1'b1;` -> `if (opr[4:0] >= 5'd7) illegal = 1'b1;` |
| 8 | killed (lockstep) | src/pex_engine.v:735: `if (is_sync && !sync_release && !sync_go) sync_arr <= 1'b1;` -> `if (is_sync && !sync_release && sync_go) sync_arr <= 1'b1;` |
| 9 | killed (chip) | src/pex_host_spi.v:204: `frx_pend <= ~frx_empty;              // popped (or err if empty) when its first bit goes` -> `frx_pend <= frx_empty;              // popped (or err if empty) when its first bit goes` |
| 10 | killed (lockstep) | src/pex_engine.v:718: `if (stepping && step_done && delay == 4'd1) begin stepping <= 1'b0; step_done <= 1'b0; end` -> `if (stepping && step_done && delay != 4'd1) begin stepping <= 1'b0; step_done <= 1'b0; end` |
| 11 | survived (equivalent: step_done is only read while stepping, which this line clears) | src/pex_engine.v:723: `stepping <= 1'b0;  step_done <= 1'b0;` -> `stepping <= 1'b0;  step_done <= 1'b1;` |
| 12 | survived (equivalent: the loop index 24 is outside every array, so the extra pass writes nothing) | src/pex_pins.v:133: `for (f = 0; f < 24; f = f + 1) begin` -> `for (f = 0; f <= 24; f = f + 1) begin` |
| 13 | killed (lockstep) | src/pex_engine.v:642: `3'd4: begin is_sync = 1'b1; if (!(sync_go \|\| sync_release)) blocked = 1'b1; end` -> `3'd4: begin is_sync = 1'b1; if (!(sync_go \|\| sync_release)) blocked = 1'b0; end` |
| 14 | survived (covered by formal only: no simulation test writes two registers in one frame; F-SPI-1 proves the address sequence) | src/pex_host_spi.v:255: `if (!rst && reg_we)  addr      <= addr + 8'd1;` -> `if (rst && reg_we)  addr      <= addr + 8'd1;` |
| 15 | survived (not built in the tested builds: codec TX room check (CODEC builds only)) | src/pex_engine.v:500: `if (5'd16 - cdc_txn < n16) blocked = 1'b1;` -> `if (5'd16 - cdc_txn <= n16) blocked = 1'b1;` |
| 16 | killed (chip) | src/pex_engine.v:387: `if ({1'b0, opr[5:0]} >= DEPTH7) illegal = 1'b1;` -> `if ({1'b1, opr[5:0]} >= DEPTH7) illegal = 1'b1;` |
| 17 | killed (lockstep) | src/pex_engine.v:735: `if (is_sync && !sync_release && !sync_go) sync_arr <= 1'b1;` -> `if (is_sync && !sync_release \|\| !sync_go) sync_arr <= 1'b1;` |
| 18 | killed (chip) | src/pex_engine.v:279: `sum   = {1'b0, cnt} + {1'b0, n};` -> `sum   = {1'b1, cnt} + {1'b0, n};` |
| 19 | stillborn | src/pex_crc.v:102: `3'd5: begin width_m1 <= 5'd0;  refout <= 1'b0; init_ones <= 1'b0; xor_ones <= 1'b0;` -> `3'd5: begin width_m1 <= 5'd0;  refout <= 1'b0; init_ones < 1'b0; xor_ones <= 1'b0;` |
| 20 | stillborn | src/pex_crc.v:94: `3'd1: begin width_m1 <= 5'd15; refout <= 1'b1; init_ones <= 1'b1; xor_ones <= 1'b1;` -> `3'd1: begin width_m1 < 5'd15; refout <= 1'b1; init_ones <= 1'b1; xor_ones <= 1'b1;` |
| 21 | killed (chip) | src/pex_engine.v:680: `if (!running)` -> `if (running)` |
| 22 | killed (lockstep) | src/pex_engine.v:707: `if (tmr_expire) begin tmr_run <= 1'b0; tmr_exp <= 1'b1; end` -> `if (tmr_expire) begin tmr_run <= 1'b1; tmr_exp <= 1'b1; end` |
| 23 | killed (chip) | src/pex_pins.v:46: `for (p = 0; p < 24; p = p + 1) begin` -> `for (p = 0; p < 24; p = p - 1) begin` |
| 24 | killed (chip) | src/pex_host_spi.v:210: `if (kind == K_READ \|\| kind == K_FRX) out_sr <= lo_q;` -> `if (kind != K_READ \|\| kind == K_FRX) out_sr <= lo_q;` |
| 25 | killed (chip) | src/pex_host_spi.v:210: `if (kind == K_READ \|\| kind == K_FRX) out_sr <= lo_q;` -> `if (kind == K_READ && kind == K_FRX) out_sr <= lo_q;` |
| 26 | survived (equivalent: n = 16 gives ((1 << 16) - 1) = 0xFFFF in 16 bits anyway) | src/pex_engine.v:164: `lowmask = (n >= 5'd16) ? 16'hFFFF : ((16'd1 << n) - 16'd1);` -> `lowmask = (n > 5'd16) ? 16'hFFFF : ((16'd1 << n) - 16'd1);` |
| 27 | survived (equivalent: cs_q resets to 1, so the CS fall always clears frame_err before any CS rise reads it) | src/pex_host_spi.v:135: `frame_err <= 1'b0;` -> `frame_err <= 1'b1;` |
| 28 | killed (chip) | src/pex_engine.v:716: `if (tick && running && delay != 4'd0) begin` -> `if (tick \|\| running && delay != 4'd0) begin` |
| 29 | killed (lockstep) | src/pex_engine.v:572: `default: illegal = 1'b1;` -> `default: illegal = 1'b0;` |
| 30 | killed (chip) | src/pex_host_spi.v:158: `if (!frx_pend) frame_err <= 1'b1;` -> `if (!frx_pend) frame_err <= 1'b0;` |
| 31 | killed (lockstep) | src/pex_engine.v:515: `if (opr[6] && (isr_cnt < push_thr)) begin` -> `if (opr[6] && (isr_cnt <= push_thr)) begin` |
| 32 | stillborn | src/pex_fifo.v:49: `if (do_push \| do_push2) wp <= (do_push & do_push2) ? wp1 + 1'b1 : wp1;` -> `if (do_push \| do_push2) wp < (do_push & do_push2) ? wp1 + 1'b1 : wp1;` |
| 33 | killed (chip) | src/tt_um_shadow30812_pex.v:177: `irq_flags <= (irq_flags & ~clr_all) \| set_all;` -> `irq_flags <= (irq_flags & clr_all) \| set_all;` |
| 34 | killed (chip) | src/pex_engine.v:391: `2'd2: cond = pin_in[mod24({1'b0, jmp_pin})];` -> `2'd2: cond = pin_in[mod24({1'b1, jmp_pin})];` |
| 35 | killed (lockstep) | src/pex_crc.v:102: `3'd5: begin width_m1 <= 5'd0;  refout <= 1'b0; init_ones <= 1'b0; xor_ones <= 1'b0;` -> `3'd5: begin width_m1 <= 5'd0;  refout <= 1'b0; init_ones <= 1'b0; xor_ones <= 1'b1;` |
| 36 | killed (lockstep) | src/pex_engine.v:611: `2'd1: c_irq_clr[irq_idx] = 1'b1;` -> `2'd1: c_irq_clr[irq_idx] = 1'b0;` |
| 37 | killed (chip) | src/pex_engine.v:279: `sum   = {1'b0, cnt} + {1'b0, n};` -> `sum   = {1'b0, cnt} + {1'b1, n};` |
| 38 | survived (not built in the default build: engines without a CRC unit only; there it is also equivalent, since the illegal CRC op traps and the trap has priority over blocked) | src/pex_engine.v:233: `assign crc_room = 5'd0;  assign crc_busy = 1'b0;  assign crc_match = 1'b0;` -> `assign crc_room = 5'd0;  assign crc_busy = 1'b1;  assign crc_match = 1'b0;` |
| 39 | killed (chip) | src/pex_engine.v:248: `assign halted = ~running;` -> `assign halted = running;` |
