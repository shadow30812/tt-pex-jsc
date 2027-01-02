# Verification details: lockstep and protocol tests

Start with [Tally Four](../tally/README.md) and [deadline placement](../allocate/README.md).
Run `make judge` for the offline replay or `make judge-full` for the model sweep
and negative controls. See the [release archive](../docs/history.md) for prior experiments.

[Version 1.11 tests](independent.md#reproduce-locally) cover 774 software tests, restricted SPI certificates, continuous transfers and simulated memory targets. The blind AI hand-ins remain private.

[Replay the two physical sessions](six-experiments.md) to check 117 in-range flash bytes on Sycamore and 32 Ethernet replies on the Arty. The [learning](unknown-signals.md) and [delayed-edge](wire-stress.md) experiments use simulated peers.

For the [M6 tests](m6-autonomy.md), compare the partition workflow’s two capture archives. The workflow checks each pair of JSON files byte for byte.

[Run the autonomous transaction tests](autonomous-transactions.md#reproduce) to check CAN contention, USB at addresses 0, 7 and 127 and Ethernet payload echo at 50, 48 and 40 MHz respectively.

The [transaction compiler](partition.md) generated both programs for a physical [I²C to SPI gateway](../fpga/gateway/README.md). A Pi on Sycamore read flash ID 01 02 19. PEX handled each request after boot without management SPI. [M3](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577875166) and [the archived layout](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577527567) each matched five RTL records on functional gates.

[Replay the board evidence](five-minutes.md) with Python. On [Sycamore](../fpga/i2c/random/README.md), the Pi served the I²C target over UART and checked 32 address rejections followed by 32 valid transfers. A second load repeated the same cases.

[The v1.9 firmware](wire-recovery.md) handles USB retries through status OUT and answers two ARP senders without reloading after a rejected frame.

Run [the Lean regression](../formal/lean/README.md) to check the divider and FIFO against Yosys output and replay two injected faults.

Check [the physical flash records](../fpga/spi/README.md) with `python3 fpga/spi/check.py fpga/spi/evidence/results.jsonl`. Run `bash fpga/spi/simulate.sh` for the separate exhaustive opcode simulation.

[The v1.8 replay](after-v17.md) adds seven cases to the original 19. Compare 22 JSON files byte for byte. Use [compare_native.py](../sw/bench/compare_native.py) for the four G0 traces. To recheck the physical sessions, run `python3 fpga/live/check.py fpga/live/evidence/trial1/results.jsonl` and repeat with `trial2`. Expect 17 and 27 cases, with the first 17 repeated.

Run `python3 fpga/i2c/check.py fpga/i2c/evidence/results.jsonl` to reconstruct the [13 physical I²C cases](../fpga/i2c/README.md) from SDA samples. Use `bash fpga/i2c/simulate.sh` for a separate shortened-delay regression.

Check [the direct serial captures](../fpga/serial/README.md) with `python3 fpga/serial/check.py fpga/serial/evidence/results.jsonl`. Expect 16 matching records. The independent checker recomputes LIN parity and checksum and preserves the DMX start code.

[Replay both Acorn captures](../fpga/acorn/README.md) with `python3 fpga/acorn/check.py fpga/acorn/evidence/run{1,2}/results.jsonl` from the checkout root in Bash. The checker expects the first burst to fall two bytes short.

[Follow-up tests](recovery.md) cover queued USB replies during reset and a full-frame Ethernet CRC-32 check on the same layout.

[Run the frozen tests](frozen-challenges.md#reproduce) for the public draw, Linux USB, ARP and echo, pulse learning, Joybus and SHT1x.

[Reproduce the autonomy tests](host-independence.md#reproduction) for UART, SPI, USB service delays, HDQ recovery and stock OpenOCD.

Use the [non-SPI replay instructions](diverse-draw.md) for the three scored cases and five follow-up tests per mode. The SWIM target supplies ACK, NACK or no reply.

[Bus recovery and two transmitters](bus-recovery.md) covers I²C bus clear, DCC packets at 50 MHz and an S/PDIF stereo pair at 49.150 MHz.

[Six pin tests](line-codes.md) cover MIL-STD-1553 command words and MFM write pulses. MFM counts separately as a line code.

The [register reader](register-reads.md) covers seven I²C devices and SMBus Read Word with host PEC checking.

The [field tests](field-interfaces.md) add six wire formats, two motion
interfaces, two converter reads and an optional I²C line check at 50 MHz.
[Ethernet packet replay](packet-replay.md) sends up to 54 payload bytes at
40 MHz and includes 13 host-built packet examples. These examples share one
transmitter and have a separate count from protocol families.

The [public draw and follow-up](blind-challenge.md) add six SPI-loaded programs at 50 MHz. The tests check four-slot TDM audio and five device transactions on RTL and the archived netlist, with independent sigrok decoding.

## New pin tests at 50 MHz

[APA102 and Microwire](clocked-pins.md) run dedicated firmware.
[Eleven further examples](stream-replay.md) share a timed output program.
The host prepares their frames. The same routed netlist supports the
40 MHz Ethernet and 48 MHz USB tests by changing the input clock.

The [peripheral tests](device-pins.md) exercise an NES controller,
an HX711 ADC, a flash ID read, SD card entry to idle and two display
interfaces. None required changes to the layout.

## Eight more protocols at 50 MHz

See [the waveform and response checks](firmware_examples.md).

From the repository root after activating the environment, run the pin tests with

```sh
PYTHONPATH="$PWD/sw:$PYTHONPATH" make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.rtl_examples
```

## Clock-specific protocol tests

From the repository root with the project environment active, run

```sh
export PYTHONPATH="$PWD/sw:${PYTHONPATH:-}"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20
python -m cocotb_tools.check_results test/results.xml
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_usb_fs_line,test_usb_fs_device,test_usb_target
python -m cocotb_tools.check_results test/results.xml
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=test_spi_modes,test_uart_spi_bridge,test_usb_target,bench.rtl_extra_pins
python -m cocotb_tools.check_results test/results.xml
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=25 COCOTB_TEST_MODULES=test_manchester_10m,bench.rtl_ethernet
python -m cocotb_tools.check_results test/results.xml
```

Use an even number of picoseconds for the period. RTL and gate simulation read
CLOCK_PERIOD from src/config.json (20 ns). The commands run 30 baseline
cases at 50 MHz, three full-speed and two low-speed USB cases at 48 MHz and 16 additional
cases at 50 MHz, including PS/2 timeout recovery and JTAG IDCODE. At 25 ns the Ethernet and Manchester tests run 25 cases.
See the [gate and RTL results](../tools/timing/protocol-clocks.md).

Levels:

| Level | What | Where | State |
|---|---|---|---|
| L1 | Each infrastructure block against a small Python reference | `test/unit` ([blocks](blocks.md)) | done |
| L2 | Model directed tests: every opcode, timing rule and corner case | `sw/tests` ([model](model.md)) | done (model side) |
| L3 | Random lockstep: RTL against the model, random programs | `test/lockstep` | clean; in CI on every push |
| L4 | Protocols against third-party models (`cocotbext-uart/spi/i2c`) | `test/test.py`, `test/test_pairs.py`, `test/test_reset.py`, `test/test_host.py` | UART TX, SPI controller, I2C write (ACK and NACK); 8 concurrent pairs incl. full-duplex UART and controller-vs-target SPI and I2C on one chip; I2C under two-cycle glitches with PIN_FILT; reset mid-transfer and reload |
| L5 | Gate level: L4 smoke test on the hardened netlist | `gds` workflow | passes on the submitted layout ([hardening.md](hardening.md)) |
| F | Formal properties | [formal.md](formal.md) | six block checks in CI, separate bounded retirement and CRC runs |

---

### Design choices

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| Replay the bridge's strobes into the model | Model the SPI bridge in pexsim | The bridge already has its own L1 bench; the model stays independent of it | The bench depends on bridge signal names |
| Compare every cycle | Compare only final FIFO data | Points at the first wrong cycle and instruction | The model must be cycle-exact (it is) |
| Random seeds by default, fixed with `SEED=` | Fixed seed list | Every CI run explores new cases; any failure replays exactly | A rare bug can show up on one CI run and not the next (the seed is in the log) |

## What lockstep has found

| # | Found | Verdict | Fix |
|---|---|---|---|
| 1 | Model "stayed" on the retired PC | bench bug | compare the RTL PC with the model's `next_pc` |
| 2 | ISR after `in tstamp` off by one | bench bug: model started one cycle late | start from the synchronized reset; check TSTAMP every cycle |
| 3 | Model retired at PC 28, RTL did not | spec: IMEM is undefined until loaded (X in the RTL, 0 in the model) | isa.md 2 now says the host must load every reachable word; the bench loads all 64 |
| 4 | Seed 113: after `out pindirs, 16` with an empty OSR, RTL `osr_cnt` = 0, model 16 | **RTL bug** | `min(16, cnt + n)` was computed in 5 bits, so 16 + 16 wrapped to 0 and an empty OSR looked full. The same bug was in IN's `isr_cnt`. Fixed with a 6-bit sum (`sat16` in `pex_engine.v`) |

| 5 | Seeds 201–204 (after adding host recovery): RTL divider one tick ahead of the model after a `CTRL.restart` | **spec gap, RTL changed** | The generated register block made w1s triggers (restart, div_restart) registered pulses, so they acted one edge after the write; every other host write acts at its own edge. isa.md 9 now says all effects of a host write land at the write's edge, and `gen.py` emits w1s pulses combinationally |
| 6 | Volume run, seed 700996577 (cycle 25224 of 20000-cycle seeds): engine 0 `sync 0b0011`, engine 1 `sync 0b0101` (names engine 2, which does not exist). The model released both, the RTL only engine 0 | **spec gap, model changed** | isa.md 8 said "all of them are released" without saying whose mask counts. Decided: an engine is released only when every engine in its own mask has arrived, so a retired `sync m` guarantees all of m arrived; the RTL already did this. Model test `test_sync_named_by_another_mask_waits_for_its_own` (fails on the old model); the seed is now a regression (20000 cycles) |
| 7 | Codec lockstep (`PEX_CODEC=1`): a blocked `out codec` ORed undefined data into the codec's TX buffer | **RTL bug** | Page [codec](codec.md#tests) |
| 8 | Volume run 2, seeds 2974239515 (`mov y, status`: RTL TX level 1, model 2) and 1115662597 (engine 1's `pull` stalled in the RTL only) | **RTL bug** | A TX FIFO has two writers: the host and the previous engine's `push` with chain. The RTL FIFO had one push port (`chain_in_push \| h_txfifo_we`, chained data chosen), so a host word written in the same cycle as a chained push was lost. `pex_fifo` now has a second port `push2` (the host): the chained word goes in first, then the host's if there is room once that edge's pop and push are counted, as the model and spec_questions Q22 already said. Formal F-FIFO-1..3 extended to both ports; unit bench drives both; both seeds are regressions |
| 9 | Volume run 3, seed 530883849: `mov osr, ::crc` gave 0x0100 in the RTL, 0x2110 in the model (CRC result 0x0001 vs 0x1021) | **spec gap, model changed** | CRC-16/CCITT left R = 0x1021, then the parity preset (W = 1) ran without `crc init`. The RTL ignores R's bits at or above W in `result` and `check`; the model used the whole R. isa.md 11 now says so (and to `crc init` after a configuration change); model test `test_width_change_without_init_hides_upper_bits` fails on the old model; the seed is a regression |
| 10 | Volume run 4, seeds 4271486750 and 4166433136 (1460 seeds, 7.85M retirements, both the same cause): engine 0's `sync` naming engine 1 retired in the model, stalled in the RTL | **spec gap, RTL and model changed** | Engine 1 was waiting at `sync 0b1110` (names engines that do not exist) when the bench's recovery halted it and loaded a new program. Both sides kept engine 1's arrival bit through the halt, so it counted for engine 0. But the RTL takes the mask from the current instruction, so the new IMEM word changed engine 1's mask and released it; the model had latched the mask. isa.md 8 now says a halted or disabled engine has not arrived (its bit clears; it arrives again when the `sync` is re-attempted on resume); a release already granted is kept. RTL: `sync_arrived = sync_arr & running`, cleared while not running. Model test `test_sync_halted_engine_has_not_arrived` fails on the old model; both seeds are regressions |

**Volume totals.** Six chunks of `volume.py` (20000-cycle seeds, 4 in parallel, each from a
frozen worktree): 8687 seeds, 45.2 M compared retirements. Chunks 1-4 found #6, #8, #9 and
#10 above, each rarer than the last. Chunks 5 and 6, on the final RTL (e1677b0), were clean:
SRAM IMEM 1938 seeds / 10.03 M retirements, FF IMEM 1918 seeds / 10.02 M. Volume stopped there
(two clean chunks in a row, one per IMEM build); new directed tests now find more than more
random seeds.


### Found by the concurrency tests

| # | Found | Verdict | Fix |
|---|---|---|---|
| 6 | `test_pairs.uart_full`, SEED=9: one received UART byte (0x8b) missing, about 1 run in 10 | **RTL bug in the host bridge** | A `fifo_rx` frame of n words popped n + 1: after each word the bridge loaded the next one (so its first bit is ready on MISO) and popped it at once. When the frame ended there, that word was gone. It only bit when a byte arrived in the ~2 µs before a frame ended. Now the bridge shows the next word but pops it only when the host clocks its first bit, and the empty-FIFO err is set at that point too (it used to be set after the last word of every frame that emptied the FIFO). New unit test `fifo_rx_pops_only_words_read` (fails on the old RTL) |

How it was found: a passive cocotb watcher on the RX FIFO's push and pop showed the byte
pushed at 538.9 µs and popped 0.3 µs later, at the end of the host's 1-word read frame. Adding
host reads to debug made it pass, because the timing moved; only passive watchers keep a
timing bug reproducible.

Why the formal proof did not catch it: F-SPI-4 was written to match what the RTL did ("a pop
after the level byte and after each word") instead of what `regs.yaml` says (n words read, n
words popped). The property has been rewritten from the spec and fails on the old RTL (bounded
counterexample at depth 80). Lesson kept ([formal.md](formal.md)): write every property from `docs/`, never from
the RTL.

Bug 4 is the kind lockstep exists for. Lint was clean (every operand really was 5 bits), the
UART test never shifts 16 bits into an empty OSR, and nobody would have written a directed test
for it. Seeds that found something are kept in `REGRESSION` in `test_lockstep.py` and run every
time.

## Reproduce

```bash
. ./env.sh
cd test/lockstep
python -m pytest -q                                     # regression seeds + 4 random, ~1 min
SEEDS=10 CYCLES=20000 python -m pytest -q               # longer
SEED=7 CYCLES=6000 python -m pytest -q -s -k one        # replay one seed; -s shows "N retirements compared"
```

## L4: SPI modes 0–3

`test/test_spi_modes.py` runs the eight controller and peripheral programs against
`cocotbext-spi`. Each controller sends one byte per CS frame, checks the echoed byte from
the previous frame and verifies SCK returns to idle after eight clocks. Each peripheral
receives frames of one to four bytes, checks the replies in both directions, and sends
0x00 for a byte with no queued reply. The external controller runs at fclk/32 (about
1.16 MHz at 27 ns). `test_spi_periph_uninterrupted_burst` in `sw/tests/test_e2e.py` also
checks four back-to-back bytes in each mode, with no gap between bytes.

Run `make -C test COCOTB_TEST_MODULES=test_spi_modes`, then run the same command with
`SRAM=yes CODEC1=yes` for the submitted RTL configuration. Both passed at 27 ns. These
eight tests are separate from the default 30 chip tests. The normal SPI and paired tests
below show mode 0. The host link also uses mode 0, regardless of the firmware under test.

## UART-to-SPI bridge and USB deadline

[Two Engines, One Bridge](https://shadow30812.github.io/tt-pex-jsc/two-engines-one-bridge/) replays a model capture for any byte from 00 to FF. Follow the UART input samples, the FIFO handoff and the SPI sample edges, then compare with the independent RTL measurements below.

The playground runs the bridge at 50 MHz (20 ns) and USB at 48 MHz (20.832 ns in simulation). The UART-to-SPI waveform
shows 250 kbaud UART RX on G8 and SPI on G14–G16. With the stock input `PEX`, MOSI decodes
to `50 45 58` in each mode. SCK idles low in modes 0 and 1 and high in modes 2 and 3.
The first UART start edge is at cycle 200 and the first SCK edge at cycle 1922 in each
stock capture (1722 cycles apart, 34.440 µs).

The chip tests watch the host link's CS_N while 32 UART bytes cross the bridge. All 32
bytes matched in every mode, and the monitor counted 0 host SPI frames during each
transfer on the flip-flop and SRAM+CODEC1 RTL builds. Mode 0 is in the default `test_pairs`
suite. Run modes 1–3 separately:

```bash
make -C test SRAM=yes CODEC1=yes COCOTB_TEST_MODULES=test_uart_spi_bridge
```

The USB waveform marks EOP, the 7.5-bit deadline and the first edge of the reply. At
1.5 Mbit/s the deadline is 5000 ns; the 27 ns chip test uses codec `CDC_BITP=0x018b`
(666.5625 ns per bit). Both runs use a reference USB host. The playground services the
FIFOs through model registers; the SRAM+CODEC1 chip test uses the host SPI link. Real-PC
enumeration is still outside the check.

| Host packet | Device reply | 20.832 ns playground EOP to reply | 27 ns SRAM+CODEC1 RTL EOP to reply |
|---|---|---|---|
| SETUP data | ACK (`D2`) | 1437.408 ns (2.156 bit times) | 2430 ns (3.645 bit times) |
| IN, TX FIFO empty | NAK (`5A`) | 1437.408 ns (2.156 bit times) | 1836 ns (2.754 bit times) |
| IN, reply queued | DATA1 (`4B 12 01 10 01 00 00 00 08 11 77`) | 1437.408 ns (2.156 bit times) | 1836 ns (2.754 bit times) |
| Zero-length OUT status data | ACK (`D2`) | 1437.408 ns (2.156 bit times) | 1836 ns (2.754 bit times) |

```bash
python3 playground/driver.py usb_deadline uart_spi_m0 uart_spi_m1 uart_spi_m2 uart_spi_m3
sh playground/build.sh
make -C test SRAM=yes CODEC1=yes COCOTB_TEST_FILTER='test.test_usb_dev$|test_pairs.bridge_uart_spi$'
python -m cocotb_tools.check_results test/results.xml
```

### One timer tick across the USB deadline

Open the [USB low-speed reply deadline](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=usb_deadline)
scene. Run with 231 ticks and then with 232. The result above the waveform shows the
measured reply time and verdict for each run. The timer field changes only
`tmr_reload0`. The demo uses `tmr reload0` in place of the stock
firmware's six-bit `tmr start 60` immediate. It assembles to the same 59 words, and the
default reload of 60 gives the stock model timing above. The host keeps listening past
the deadline so that it can decode the late reply and report its margin.

| Test and period | Timer reload, on time / late | Slowest reply | On time | Late |
|---|---|---|---|---|
| Playground model, 20.832 ns | 231 / 232 | All four tie | 240 cycles, 4999.680 ns | 241 cycles, 5020.512 ns |
| SRAM+CODEC1 RTL, 20.832 ns | 232 / 233 | All four tie | 240 cycles, 4999.680 ns | 241 cycles, 5020.512 ns |
| SRAM+CODEC1 RTL, 27 ns host SPI FIFO service | 155 / 156 | SETUP data ACK | 185 cycles, 4995 ns (+5 ns) | 186 cycles, 5022 ns (−22 ns) |

At 27 ns the other three RTL replies take 163 cycles (4401 ns) at reload 155 and 164 cycles
(4428 ns) at reload 156. The read succeeds at the packet level in both cases. Only the
SETUP ACK misses its deadline in the second RTL run. These are adjacent settings for
the stock control-transfer stimulus with the stated FIFO service and clock.

```bash
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=27 COCOTB_TEST_MODULES=test_usb_turnaround
python -m cocotb_tools.check_results test/results.xml
python -m pytest -q sw/tests/test_playground.py -k usb
```

## PS/2 recovery and UART edge attribution

Both demos run on the model at 20 ns. The PS/2 keyboard trace sends four bits of `5A`,
holds CLK high, then sends a complete `1C` frame. The two receivers share G8 CLK and
G9 DATA. CLK stops at cycle 18000. The timeout receiver raises IRQ 0 at cycle 68006
(1000.120 µs later) and delivers valid `1C` at cycle 122504. The plain receiver delivers
`C2` with invalid framing at cycle 106503. The demo checks that the partial frame is
discarded and that the complete frame is the timeout receiver's only output.

In the UART scene, select an edge on G13 to see the engine, PC and source line. With
`55` as the input, PC 1 sets TX low at cycle 3 and the pad falls at cycle 5. PC 2
writes the first data bit high at cycle 15 and the pad rises at cycle 17. Change
`[3]` to `[2]` on the start bit. The rise moves to cycle 14 and the start pulse goes
from 240 ns (12 cycles) to 180 ns (9 cycles). Both runs decode `55`. A blocked
instruction may apply side-set before retiring, so the viewer reports whether an
instruction retired on the write cycle. PS/2 keyboard edges and USB host, codec and
pull-up transitions show the source of the level on the wire.

```bash
python3 playground/driver.py ps2_fault uart_edges
sh playground/build.sh
python -m pytest -q sw/tests/test_playground.py
```

All 14 stock playground runs passed. The 12 playground cases are included in the
664 passing software tests.

## L4: SPI controller against an independent target

`test_spi_controller` in `test/test.py` loads `sw/firmware/spi_ctrl_m0` (timing-checked at 4 ticks per SCK) into **engine 1**. SCK is on G14, MOSI
on G15, MISO on G8, and chip select on G16, driven by the host GPIO register. The target is
`cocotbext-spi`'s `SpiSlaveLoopback`, which returns each frame's MOSI byte on MISO during the
next frame. So one run checks the MOSI waveform (the target decodes it) and MISO sampling (the
engine's RX FIFO gets the echo). At 27 ns the test checks a 432 ns SCK period.

The bench needed G8 as its own 1-bit reg so a bus model can drive it: `tb.v` now has `g8` and
`ui_hi[7:4]`.

## L4: SPI peripheral, clocked by an independent controller

`sw/firmware/spi_periph_m0.pex` makes an engine an SPI **peripheral** (target): mode 0, MSB
first, 8-bit bytes, any number of bytes per chip-select frame. The external controller drives
SCK (G9), CS_N (G10) and MOSI (G8); the engine drives MISO (G13). Received bytes go to the RX
FIFO; the host queues reply bytes in the TX FIFO ahead of time, and an empty FIFO sends 0x00.

How it works, and the three problems the model tests found while writing it:

- **MISO without losing the byte.** The engine shows the next bit with `mov pins, ::osr`
  (OSR bit-reversed, so OSR[15] lands on the single OUT pin) and only shifts OSR after the
  rising edge (`out null, 1`). So the next reply byte can be loaded and shown before the
  controller has decided whether another byte follows, and kept for the next frame if not.
- **Frame end between bytes.** An engine `wait` sees one pin, but between bytes it must
  notice either SCK rising or CS_N rising. It waits for SCK with a timer timeout (WAIT with
  the timer running retires with FLAG = 1 when the timer expires, isa.md 5.4) and checks CS_N
  on each timeout. The first version checked CS_N once, right after the last falling edge,
  and missed a CS_N that rose a few cycles later: every later reply moved one byte.
- **The timer must stop.** Left running, the timeout fired inside a later bit's `wait` at
  slow SCK. `tmr stop` after the edge fixed it.

Speed limit, measured on the model by sweeping SCK half period, CS_N-to-SCK lead and the gap
between frames (290 combinations each): SCK high and low each need at least 8 cycles
(f_sck <= f_clk / 16, about 2.31 MHz at a 27 ns clock). 7 cycles fails for some phases, 6 always.
`test_spi_periph_too_fast_fails` keeps that check honest.

Tests: `sw/tests/test_e2e.py -k spi_periph` (model: three speeds, random frames with 1-cycle
gaps, late replies, the too-fast case) and `test_spi_peripheral` in `test/test.py` (chip, FF
and SRAM builds: `cocotbext-spi`'s `SpiMaster` uses a 540 ns SCK period at the 27 ns chip
clock and sends 3 frames of 1 to 4 bytes; the
engine's RX FIFO must hold the MOSI bytes and the controller must read the queued replies).
It passed on the chip on the first run. `tb.v` gained 1-bit regs `g9` and `g10` (ORed into
`ui_in`) so a bus model can drive them.

## L4: I2C target, driven by an independent controller

`sw/firmware/i2c_target.pex` makes an engine an I2C **target** with a 7-bit address (the
host's first TX word): write and read transactions, repeated START, and clock stretching.
SDA = G0 and SCL = G1, open drain. Written bytes arrive in the RX FIFO; bytes the controller
reads come from the TX FIFO (as `byte << 8`). An address that does not match gets no ACK. 61
instructions, so it needs the 64-word IMEM (it does not fit the 32-word fallback build).

How it sees the bus:

- **START**: `wait 0` on SDA, then `jmpf pin` on SCL (EXECCTRL.jmp_pin = SCL): SDA fell
  while SCL was high.
- **STOP and repeated START during a write.** After sampling each bit, the engine snapshots
  the IN window (`snap`) and waits for the pin-change event. If SCL is still high when it
  fires, SDA changed: a STOP if the sampled bit was 0 (SDA rose), a repeated START if it was 1.
  The event covers G0-G7, so G2-G7 must stay still while the target receives.
- **Clock stretching**: SCL is the side-set pin. After each written byte the engine holds SCL
  low (`side 0`) around `push block`, and before each read byte around `pull block`. A slow
  host therefore slows the bus down; no byte is lost.

Speed limit, measured on the model: SCL high and low phases of 7 cycles or more work, 6 fail.
The header asks for 8 (160 ns at 50 MHz). I2C fast mode (400 kHz) has 600 ns high and 1300 ns
low, so it is well inside.

Tests: `sw/tests/test_e2e.py -k i2c_target` (model, with a cycle-level controller model that
respects stretching: write and read at three speeds, another address ignored, write +
repeated START + read, a 6-byte write with the host not reading). A copy of the firmware with
the data-byte ACK removed fails the write test (mutation check). `test_i2c_target` in
`test/test.py` (chip): `cocotbext-i2c`'s `I2cMaster` at 400 kHz runs the same four cases. The
stretched write takes 321 µs against about 158 µs without stretching.

One bench lesson: the host's `fifo_rx` frame sends the RX level first, then pops. A word that
arrives between the two is popped and returned too, so the host must not decide "empty" from
the level byte of the same frame. The tests read `FIFO_STAT` first.

## L4: I2C write against an independent target

`test_i2c_write` runs `sw/firmware/i2c_write` on engine 0 with SDA on G0 and SCL on G1, both
open drain (`PIN_OD`). The target is `cocotbext-i2c`'s `I2cDevice` at address 0x50, which
records the bytes written to it.

I2C needs a real open-drain bus, so `tb.v` models one. Each line is the AND of the pull-up,
the chip (driving low only when `uio_oe` = 1 and `uio_out` = 0), the target model
(`sda_dev`, `scl_dev`) and the bench (`uio_drv`). The chip's `uio_in` reads the bus. So the
chip sees the target's ACK and clock stretching, and the target sees the chip's START,
data and STOP, exactly as on a board with pull-ups.

The test checks both outcomes:

1. Address 0x50 then 0x5A: the target ACKs both and records `[0x5A]`, IRQ flag 0 stays clear,
   the engine returns to `pull block` and both lines are released.
2. Address 0x51: nobody ACKs, the firmware raises IRQ flag 0, sends STOP, discards the data
   byte, and the target records nothing new.

The bench-driven inputs on `uio` are now called `uio_drv` (lockstep randomizes them).

## L4: two protocols at once (pairwise concurrency)

`test/test_pairs.py` runs two protocols on the two engines at the same time, each against
its own `cocotbext` model, while a third coroutine makes random host reads (ID, TSTAMP must
keep counting, STATUS, engine PCs) on the same SPI bridge:

| Test | Engine 0 | Engine 1 |
|---|---|---|
| `uart_spi` | UART TX on G13 | SPI controller (G14 SCK, G15 MOSI, G8 MISO, G16 CS) |
| `uart_i2c` | I2C write (G0 SDA, G1 SCL, open drain) | UART TX on G13 |
| `spi_i2c` | I2C write | SPI controller |
| `uart_full` | UART TX on G13, 1 Mbaud | UART RX on G8, 250 kbaud, at the same time |
| `spi_ctrl_periph` | SPI peripheral (G8 MOSI, G9 SCK, G10 CS, G13 MISO) | SPI controller at f/20 (G14 SCK, G15 MOSI, G11 MISO, G16 CS) clocking engine 0 |
| `i2c_ctrl_target` | I2C write (G0 SDA, G1 SCL) | I2C target moved to G6 SDA, G7 SCL, on the same open-drain bus |
| `i2c_arbitration` | I2C write (G0 SDA, G1 SCL) | I2C write moved to G6 SDA, G7 SCL, racing for the same bus and target |
| `bridge_uart_spi` | UART RX on G8, 250 kbaud, `chain_out` set | SPI controller (G14 SCK, G15 MOSI, G9 MISO, G16 CS), autopush off |

`spi_ctrl_periph` and `i2c_ctrl_target` are controller-versus-target tests: both ends of the bus are PEX
firmware, and the bench is only wires (one cycle each way; for I2C each line is the AND of
both pins' drives). The I2C target is re-assembled with its pins moved (`asm()` in the test
replaces its `.config` line), because its pin-change event watches 8 pins from `in_base`:
on G6/G7 that window (G6-G13) leaves out the controller's G0/G1. The SPI test checks both
directions of every byte (the controller gets the peripheral's queued reply, the peripheral
receives the controller's byte); the I2C test also checks that a write to another address is
NACKed.

**Glitch injection** (`test.py::test_i2c_glitch`). The bench waits 150–349 core cycles between injection attempts and pulls a high SDA or SCL low for two cycles (40 ns at 50 MHz). The controller writes four bytes at 400 kHz and reads two
back without spikes (the bench controller has no filter of its own). With `PIN_FILT` length
3 on G0/G1 all three seeds are exact after 21-31 spikes each; with the filter off all three
fail (NACKs, lost bytes), so the spikes do reach the engine and the filter is what stops
them.

**Arbitration** (`test_pairs.i2c_arbitration`): `i2c_write` reads SDA back while SCL is high
after every bit; a 1 sent but read as 0 means another controller won. Both engines run
`i2c_write` (engine 1 moved to G6/G7) with both transfers queued while the engines are
disabled, then started on one CTRL write. Same address with data 0x5A against 0x3C: engine 0
loses at the second data bit, raises IRQ 1, releases the bus and drops its last byte, and the
`cocotbext-i2c` target receives engine 1's bytes intact. A second race loses in the address
byte. The model tests (`sw/tests/test_e2e.py`) also start the second controller 1 and 3 cycles
late. Not covered: a controller that starts while another transfer is already running
(`i2c_write` does not watch for a START it did not make), so the host retries after the
other transfer's STOP.

**Bridge with the host idle** (`test_pairs.bridge_uart_spi`): a UART-to-SPI bridge from the
two unchanged programs `uart_rx` and `spi_ctrl_m0`, by configuration only. Engine 0's
`SHIFTCTRL.chain_out` sends each received byte to engine 1's TX FIFO instead of its own RX
FIFO; engine 1's autopush is off, so the MISO bits it shifts in are dropped instead of filling
an RX FIFO nobody reads (which would stall it). The host sets CS_N low once, then makes no SPI
frame at all (a coroutine counts falling edges of the host's `cs_n`: 0) while 32 random bytes
cross; a mode 0 receiver on G14/G15 gets all 32 in order. The bench drives the UART line high
before engine 0 starts: a low idle line read as a start bit garbled the first 7 bytes until the
receiver fell back into frame.

A pass means more than "each protocol works": the engines share the pin block, the
register file and the host bridge, and none of them disturbs the other's bit timing.

Two things the bench needed:

- **One host, several coroutines.** Each stream makes its own host accesses, so
  `SpiHost.frame` takes a lock and frames never interleave. Read-modify-write sequences
  (CTRL, PIN_OWNER) happen in setup, before the streams start.
- **Host bandwidth is real.** Receiving one UART byte costs the host two frames (FIFO_STAT,
  pop), about 13 us with the 3 MHz bench SPI clock. At 1 Mbaud a byte arrives every 10 us
  and the 4-word RX FIFO overflows, so RX runs at 250 kbaud. On a board the host must poll
  at least that fast (or use the IRQ flag); [info.md](info.md) says so.

The first run failed in the bench itself: it read address 0x04 as TSTAMP (it is IRQ_EN).
The file now uses the generated register names (`pex_regs`), never raw addresses.

```bash
make -C test                         # default RTL, 26 run and four codec cases skipped
make -C test SRAM=yes CODEC1=yes     # all 30 baseline cases on the submitted configuration
SEED=123 make -C test                # replay the random host traffic of one run
```

The pair tests are in `COCOTB_TEST_MODULES`, so the `gds` workflow also runs them on the
hardened netlist.

## L4: reset in the middle of a transfer, then reload

`test/test_reset.py`. Each round both engines send UART bytes (engine A on G13, engine B open
drain on G2), the host drives G3 as a GPIO, and random host reads share the SPI bridge. At a
random cycle, and at a random point inside the clock period (rst_n is asynchronous), rst_n
goes low for 1-29 cycles, often in the middle of a host SPI frame. Then:

1. From the second clock edge after rst_n falls until the host writes PIN_OWNER, a monitor
   checks every cycle that `uio_oe = 0` and `uo_out[7:2] = 0` (F-RST-1, by
   simulation). This covers the reset itself, the quiet time after it, and the whole boot
   sequence up to and including enabling and running the engines.
2. ID reads back, CTRL, IRQ_EN and all PIN_OWNER registers read 0.
3. The host reloads everything with the two engines' jobs swapped, so each IMEM gets
   reloaded and the old contents can't help. The streams in the final round must arrive
   intact.

`SEED=` fixes the timings and data; `ROUNDS=` (default 4). With seed 1: 4 resets, 40,569
cycles checked with no pad driven, both final streams intact, 14 s on RTL.

**Mutation check.** With the reset of `PIN_OWNER0` removed from `pex_csr.v`, the test fails
at its first check (25 µs). Gate-level simulation starts every flop at X, so a flop without
a reset fails check 1 or 2 there in the same way. This stands in for a random
initial values (Verilator `--x-initial unique`), which the Icarus bench can't do.

```bash
cd test && SEED=1 make COCOTB_TEST_MODULES=test_reset
```

## L4: the line codec on the chip (USB, CAN, Manchester)

Four baseline cases require a codec. Run them on the submitted configuration with `make -C test SRAM=yes CODEC1=yes`. On the default and SRAM-only builds, the Makefile sets `PEX_TEST_CODEC=0` and cocotb marks all four skipped.

| Test | What it checks |
|---|---|
| `test_usb_ls` | USB low-speed packet out of D+/D- read by the reference USB decoder, and one received from the reference waveform ([codec.md](codec.md)) |
| `test_usb_dev` | USB control transfer against the reference host, including handshake timing and the CRC-16 checked by engine 0 |
| `test_can` | CAN 2.0A at 1 Mbit/s (50 cycles per bit at 50 MHz). Engine 0 (`can_crc.pex`) computes the CRC-15 of the frame the host gives it, engine 1 (`can_tx.pex`) sends the frame on G0, and the reference decoder (`sw/tests/can_ref.py`, written from the Bosch CAN 2.0 spec before the firmware) reads the pad: identifier, data, CRC, stuff bits, recessive trailer. The pad must also equal the reference bus levels cycle for cycle. Then `can_rx.pex` receives a different frame driven 1 % fast on G3, and engine 0's CRC over the received bits is 0. Two frames, one with long runs of equal bits so stuffing is exercised |
| `test_manchester` | Manchester (IEEE 802.3 polarity) at 20 cycles per bit: 64 bits on G0 equal the reference encoder cycle for cycle; four words received from the reference waveform driven 5 % slow on G3 |

Before these, Manchester and CAN-style stuffing were only tested on the model and in codec
lockstep; now they run on the RTL and, through the `gds` workflow, on the gate-level netlist.
The CAN firmware is not a full controller: it does not read the bus back, so there is no
arbitration, ACK check or error frame.

```bash
make -C test SRAM=yes CODEC1=yes COCOTB_TEST_MODULES=test COCOTB_TEST_FILTER=test_can
make -C test SRAM=yes CODEC1=yes COCOTB_TEST_MODULES=test COCOTB_TEST_FILTER=test_manchester
python -m pytest -q sw/tests/test_can.py
```

## Protocol operating points and limits

Low-speed USB passed at 50 MHz. Full-speed enumeration uses 48.003 MHz and
10 Mbit/s Ethernet uses 40 MHz on the same layout. See the [test matrix](protocols.md)
and [proposed extensions](protocol-limits.md).

Run `PYTHONPATH=sw:sw/tests python3 tools/check_register_peer.py` to
check 135 SPI reader configurations in the cycle model. The driver
injects 675 FIFO requests in place of E0 and runs E1 at divider four.
It checks headers, select counts, data, invalid addresses and recovery.
The [two-engine tests](partition.md#reading-a-range-of-registers) use
the actual dividers and simulated I²C and SPI peers.
