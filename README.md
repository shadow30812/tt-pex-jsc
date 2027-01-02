# PEX · A programmable protocol emulator

Load two 64-word programs over SPI to teach a fixed chip a new wire protocol.
A first-try AI program ran on an unchanged FPGA, and the PEX compiler can split a transfer between engines when a tighter deadline demands it.

[Watch Pebble Echo in 90 seconds](https://github.com/shadow30812/tt-pex-jsc/releases/download/v1.14-submission/pex_pebble.mp4) · [Explore its interactive traces](https://shadow30812.github.io/tt-pex-jsc/pebble/) · [Replay offline](docs/v1.15.md)

## At a Glance

| Area | What PEX demonstrates |
|---|---|
| Silicon | [50 MHz on IHP 130 nm](docs/hardening.md), 8 × 4 Tiny Tapeout tiles. Extracted setup and hold slack of +1.1551 ns and +0.1139 ns. The slow corner has 211 fanout, 41 slew and 5 capacitance warnings. No fabricated chip has been tested. |
| Protocols | [51 dedicated families](docs/protocols.md). Linux configured the [simulated USB device](docs/frozen-challenges.md#linux-as-usb-host) at 48 MHz. [10 Mbit/s Ethernet](docs/wire-recovery.md) ran at 40 MHz on RTL and gates. |
| Physical FPGA | An [I²C to SPI gateway](fpga/cfi/README.md) read 117 identification and parameter bytes on Sycamore. [Linux on Pi 7](fpga/arty/README.md) received 32 diagnostic replies over Ethernet and saw no replies to eight invalid frames. A Pi also captured [three reads of an external SPI flash ID](fpga/spi/README.md) and checked [UART](fpga/acorn/README.md), [eight I²C addresses](fpga/i2c/random/README.md), [LIN and DMX512](fpga/serial/README.md). [Five programs](fpga/live/README.md) ran on one unchanged FPGA image. |
| Verification | [99 matching SRAM RTL and M6 gate captures in one CI run](docs/m6-autonomy.md) cover [CAN contention, USB and Ethernet](docs/autonomous-transactions.md) and [runtime CRC](docs/partition.md#late-input-and-hardware-crc). [22 Lean 4 theorems](formal/lean/README.md), [45.2 million lockstep instructions](docs/verification.md), [equivalence across 5,478 boundary bits](docs/formal.md#rtl-to-synthesis), 45 sigrok cases and [29 replay cases](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52396838166) on both RTL and gates. |
| Interactive Exhibits | [Run firmware](https://shadow30812.github.io/tt-pex-jsc/playground/), [tour the die](https://shadow30812.github.io/tt-pex-jsc/tour/) or [explore all eight exhibits](#explore-pex). |

## Judge reading map

1. [Overview and offline replay](docs/v1.15.md) · three minutes
2. [Physical hardware](tally/README.md) · the first submitted program on a remote FPGA
3. [Silicon and signoff](docs/hardening.md) · margins and electrical limits
4. [Verification](docs/verification.md) · what the models, gates and proofs cover
5. [Interactive exhibits](#explore-pex) · choose a trace or write firmware

## One unfamiliar request

A parking sensor sends four occupancy bits and their complement. Read each
pulse 15 ms after its falling edge. At that instant a short pulse has ended
and a long pulse is still low.

```asm
    wait 0 gpio 1 [15]
    nop [13]
    ; At +15 ms a short pulse reads high, a long one low.
    in pins, 1
```

The [32-word program](tally/tally.pex) returns one pulse plus the number of
free spaces. On the FPGA all 16 valid requests got the right count. All
eight damaged requests were silent and the next request always worked.
Run `make judge` to check the Pi records and the compiler example below.

## When to use the second engine

Keep the SPI payload fixed and move byte twelve's deadline from clock 416
to 411. The [compiler](allocate/README.md) switches from one engine to two.
E0 now streams ten bytes while E1 drives the pins. At 410 none of the 37
supported schedules fits. Both accepted programs matched SRAM RTL and
functional M6 gates. A [single engine](duel/README.md) also met all 42
deadlines in a different workload.

**Limits.** The [M6 audit](docs/submission-audit.md) identifies 21 SRAM
inputs and four outputs outside characterized ranges. SPI read prefetch
can pop RXFIFO. Scheduled USB writes assume an isolated peer and Linux
enumeration uses host assistance. No fabricated chip has been tested.

## One request through both engines

A Raspberry Pi writes an index over I²C. E0 holds the clock low while E1 reads the selected identification byte from a real SPI flash. The hardware returned 01 02 19. All 23 valid reads showed stretching. Nine invalid or missing selections returned FF.

The [transaction compiler](docs/partition.md) generates the two programs. For fixed UART and SPI frames it searches instruction placements and checks FIFO stalls and deadlines. The gateway and USB use specialized templates. [Replay the physical record](fpga/gateway/README.md) or [compare the generated programs on M6 gates](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52686133565).

## Explore PEX

Eight public exhibits run in a browser. For the physical layout, the
[project root](https://shadow30812.github.io/tt-pex-jsc/) opens Tiny Tapeout’s
3D viewer. For live compilation, run `make wire-lab` locally using the
[Wire Lab instructions](wire/live/README.md).

| Site | What to try |
|---|---|
| [Pebble Echo 8](https://shadow30812.github.io/tt-pex-jsc/pebble/) | Follow a damaged reply, a retry and a concurrent pulse, then change the reply bit order. |
| [Playground](https://shadow30812.github.io/tt-pex-jsc/playground/) | Edit firmware and run the assembler and golden model in your browser. Move the USB reply across its [5 µs deadline](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=usb_deadline) by changing the timer one tick. |
| [Die tour](https://shadow30812.github.io/tt-pex-jsc/tour/) | Zoom from the submitted layout to a single transistor, then trace the [slowest timing path](https://shadow30812.github.io/tt-pex-jsc/tour/#timing). |
| [Signal Detective](https://shadow30812.github.io/tt-pex-jsc/signal-detective/) | Identify five mystery captures from the PEX model. Use the sample guides and hints to explain which edges give the protocol away. |
| [After the Freeze](https://shadow30812.github.io/tt-pex-jsc/after-the-freeze/) | Explore the frozen die in 3D, inspect the 38 kHz infrared carrier and change the pulse duration to see when the NEC receiver samples the wrong bit. The [case study](docs/case_study.md) records the original eight-minute RTL result. |
| [Two requests](https://shadow30812.github.io/tt-pex-jsc/overlap/) | Shift the second request by one clock to see where the original dispatcher misses. A [57-word replacement](duel/README.md) meets all 42 deadlines. |
| [The unexpected sensor](https://shadow30812.github.io/tt-pex-jsc/challenge/) | Inspect the recorded wire timing of a retry, broken check byte or recovery at two clock settings. |
| [Two Engines, One Bridge](https://shadow30812.github.io/tt-pex-jsc/two-engines-one-bridge/) | Choose a byte and follow it from the UART pin through the FIFO to the SPI output, one event at a time. The [RTL test](docs/tests.md#uart-to-spi-bridge-and-usb-deadline) independently counts host frames during transfer. |

Signal Detective, After the Freeze and Two Engines, One Bridge replay captures from the software model. See the [verification report](docs/verification.md) for RTL and gate results.

![Layout of PEX: standard cells, with the two SRAM instruction memories in the bottom corners](docs/figures/layout.png)

*The 50 MHz layout (8x4 tiles, 1724 x 711 um). The two green blocks in the bottom corners
are the IHP SRAM macros that hold each engine's 64-instruction program.*

The design in four pages: [docs/summary.md](docs/summary.md). The full design story, with
waveform figures of every protocol: [docs/writeup.md](docs/writeup.md).

The playground also shows [PS/2 recovery](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=ps2_fault)
after a cut-off frame and [UART edges with their source instructions](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=uart_edges).

[Release archive](docs/history.md) · [AI use](docs/ai_use.md)

[![gds](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/gds.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/gds.yaml)
[![test](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/test.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/test.yaml)
[![pex](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/pex.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/pex.yaml)
[![docs](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/docs.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/docs.yaml)

<details>
<summary>Engineering reference, firmware, tests, limits and credits</summary>

## Hardware support for firmware

PEX starts from the RP2040's PIO (small engines, side-set, autopush and autopull, delays
exact to the cycle) and moves into the engines the jobs a PIO hands back to the CPU or a DMA
channel. On PEX the host sits behind a slow SPI link, so anything with a deadline has to
happen on the chip.

| A PIO state machine (RP2040) | PEX engine | What it makes possible |
|---|---|---|
| No CRC or line-coding hardware: CRC, NRZI and bit stuffing beyond simple cases are CPU work | A CRC unit fed by IN/OUT as bits pass (USB, CCITT, CAN, SMBus, custom), and a line codec (NRZI, Manchester, bit stuffing, SYNC hunt, clock recovery) | A USB low-speed device that answers ACK, NAK or DATA within 7.5 bit times, with the CRC-16 checked on chip ([write-up 4](docs/writeup.md#4-protocols-on-the-pins)) |
| No timer: delays up to 31 cycles, longer waits are counted loops, and a WAIT can hang forever | A timer with prescaler; any WAIT gives up when it expires and sets FLAG | Receivers that recover from a cut-off frame (`ps2_rx_resync`, 17 words) and answer timeouts (`sdi12`) without the host |
| One engine's received words reach another engine only through the CPU or DMA | `chain_out` sends them straight into the next engine's TX FIFO; virtual pins G19-G23 and shared IRQ flags link the engines | A UART-to-SPI bridge with 0 host frames; the two-engine USB device |
| 5-bit constants; X/Y can only be decremented and compared | 16-bit constants (LDX/LDY), an ALU (add, subtract, xor, and, shifts), a `sync` barrier | Counts above 31 without setup from the host (HD44780's 4.2 ms wait, DHT22's bit timing) and bit counting for any Wiegand length |
| No way to read the time | IN from a free-running cycle counter, WAIT on any change of 8 pins | A logic analyzer in 5 instructions: every change on 8 pins with its time stamp, exact to the cycle |
| Open drain emulated with pin directions; no input filter | Open drain per pin in hardware, glitch filter per pin (2, 3 or 7 cycles), pin ownership checked by a formal proof | I2C with glitch injection and multi-controller arbitration |
| No breakpoints or single step | Halt, single step, breakpoint, trap on reserved encodings | Host-controlled firmware debugging over SPI in chip simulation |

Where a PIO is ahead: an RP2040 has 8 state machines at up to 133 MHz; PEX has 2 engines at
50 MHz with 64 instructions each.

## Where to look

If you only have a few minutes, these are the parts I would check. Commands run from the
repository root after the setup in [Running the tests](#running-the-tests) (`. ./env.sh` in
each shell).

| What | Where | Command |
|---|---|---|
| 50 MHz release, two independent builds and main | [Setup, hold and electrical warnings](docs/hardening.md#50-mhz-release) | [M6 GDS and gate results](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52710053354) |
| Firmware added after routing | [Protocol matrix](docs/protocols.md), [public draw](docs/blind-challenge.md) | [Register and line-code results](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52108747223) |
| Independent decoding and delayed simulation | [45 decoder cases](docs/verification.md#independent-pin-decoding), [SDF scope](tools/sdf/README.md) | [Fast and slow replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52127388310) |
| NEC infrared after the RTL freeze, including the 38 kHz carrier | [docs/case_study.md](docs/case_study.md), chip test `test_nec_ir` | `make -C test COCOTB_TEST_FILTER=test_nec_ir` |
| Original chip regression at 27 ns | [protocol table](#highlights), [write-up section 4](docs/writeup.md#4-protocols-on-the-pins) | `make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=27` (30 chip tests) |
| SPI modes 0–3, both roles, against independent bus models | [SPI tests](docs/tests.md#l4-spi-modes-03) | `make -C test COCOTB_TEST_MODULES=test_spi_modes` |
| Both ends of a bus on one chip: SPI controller against SPI peripheral, I2C controller against I2C target, two I2C controllers in arbitration, and a UART-to-SPI bridge that needs no host (`chain_out`) | `test/test_pairs.py` | `make -C test COCOTB_TEST_MODULES=test_pairs` |
| UART-to-SPI bridge in modes 1–3, zero host frames during a 32-byte transfer | `test/test_uart_spi_bridge.py` | `make -C test SRAM=yes CODEC1=yes COCOTB_TEST_MODULES=test_uart_spi_bridge` |
| A golden model written without access to the RTL, from `docs/` only (two separate AI sessions; see [docs/ai_use.md](docs/ai_use.md)). Lockstep comparison over 45.2 M retired instructions found 5 RTL bugs and 5 spec gaps | [docs/verification.md](docs/verification.md) | `python -m pytest -q test/lockstep -k regression` |
| Formal: six block-level k-induction checks (pads, FIFOs, divider, host bridge and issue timing); BMC retirement and CRC checks are run separately | [docs/formal.md](docs/formal.md) | `sh formal/run.sh` |
| Mutation testing of the tests: 28 of the 29 mutants that can fail are killed; the survivors are listed with reasons | [test/mutation/results_1.md](test/mutation/results_1.md) | `python -u test/mutation/mutate.py --n 40 --seed 1 --jobs 4` (hours) |
| The playground source: `driver.py` reuses the test setups, `build.sh` copies `sw/` | [playground/](playground/) | `sh playground/build.sh && python3 -m http.server -d playground/_site` |

Not done: no silicon yet; I2C does not detect a bus that is already busy; four engines do not
fit in 8x4 tiles. The Ethernet and USB demos cover specific digital transactions
([Status and limits](#status-and-limits)).

[Host independence](docs/host-independence.md) measures where the UART bridge loses bytes,
how USB responds while management SPI is idle and how a second engine
frames display writes. A separate [OpenOCD test](docs/host-independence.md#openocd-with-a-simulated-jtag-target)
scans a simulated JTAG target through the PEX pins.

## Highlights

- **Flexibility test.** After the hardware was frozen, the short freeze hash selected NEC infrared
  from six candidate protocols and implemented as
  firmware only, with the 38 kHz carrier generated by the engine:
  [docs/case_study.md](docs/case_study.md).
- **51 protocol families, 11 host-framed streams (three overlap), 18 device transactions and two motion interfaces.** USB speeds count together. See [eight firmware examples](docs/firmware_examples.md) for the exact operations and their limits.

  | Protocol | Firmware | Checked against |
  |---|---|---|
  | ADB, DALI, RC5, SIRC | `adb_command`, `dali`, `rc5`, `sirc` | [One FIFO word per frame](docs/after-v17.md) |
  | Joybus poll and SHT1x status | `joy_poll`, `sht_status` | [Requests and recovery at 50 MHz](docs/frozen-challenges.md) |
  | HDQ8 read, UART to MAX7219 | `hdq_read`, `uart_checked`, `uart_display` | [Turnaround, timeouts and display recovery](docs/host-independence.md) |
  | USB Power Delivery, EM4100, native SD | `pd_crc`, `em4100`, `sd_native` | [Three non-SPI selections](docs/diverse-draw.md) |
  | Qi, RC6, SWIM | `qi_strength`, `rc6`, `swim_srst` | [Unscored alternatives](docs/diverse-draw.md#unscored-follow-up) |
  | I²C bus clear, DCC and S/PDIF | `i2c_clear`, `dcc`, `spdif` | [Recovery and framing](docs/bus-recovery.md) |
  | MIL-STD-1553 command and MFM pulse encoding | `mil1553`, `mfm` | [Line coding tests](docs/line-codes.md) |
  | I²C direct and repeated START reads, SMBus Read Word | `i2c_read` | [Ten register tests](docs/register-reads.md) |
  | ARINC 429, SENT, SSI, BiSS-C, IrDA SIR, J1850 VPW | `arinc429`, `sent`, `ssi_encoder`, `biss_c`, `irda_sir`, `j1850_vpw` | [Field interfaces](docs/field-interfaces.md) |
  | Motion signals and converter reads | `step_dir`, `quadrature`, `mcp3008`, `max6675` | [Motion and converter tests](docs/field-interfaces.md#motion-signals-and-device-reads) |
  | Four-slot audio | `tdm_audio` | [One 64-bit frame](docs/blind-challenge.md) |
  | RGB LED, AVR ISP, CC1101, TLC5620, nRF24L01 | `rgb_led_spi`, `avr_isp`, `cc1101`, `tlc5620`, `nrf24l01` | [Five device transactions](docs/blind-challenge.md) |
  | NES controller, HX711 | `nes_pad`, `hx711` | [Button states and 24-bit ADC read](docs/device-pins.md) |
  | SPI flash, SD, MAX7219, TLC5947 | `flash_id`, `sd_idle`, `max7219`, `tlc5947` | [Four device transactions](docs/device-pins.md) |
  | APA102, Microwire | `apa102`, `microwire` | Two LED pixels, 16-bit EEPROM read |
  | Host-framed examples | `pin_stream` | [Eleven payload and timing checks](docs/stream-replay.md) |
  | 1-Wire, HDMI-CEC | `onewire`, `cec` | Presence and conversion command, logical-address poll and ACK |
  | SWD, MDIO | `swd`, `mdio` | DPIDR read with parity, Clause 22 write |
  | I²S, DShot600 | `i2s`, `dshot` | Two stereo pairs, throttle frame with checksum |
  | LIN, DMX512 | `lin`, `dmx512` | Two-byte publisher frame, two lighting channels |
  | UART TX and RX (8N1, +-3 % baud) | `uart_tx`, `uart_rx` | `cocotbext-uart` |
  | SPI controller and peripheral (modes 0–3, MSB first, 8 bits) | `spi_ctrl_m{0,1,2,3}`, `spi_periph_m{0,1,2,3}` | `cocotbext-spi`; see the [SPI setup](sw/README.md#spi-modes) |
  | I2C controller write and target (repeated START, clock stretching, multi-controller arbitration; no busy-bus detection) | `i2c_write`, `i2c_target` | `cocotbext-i2c` on an open-drain bus; two PEX controllers racing |
  | USB low speed, TX and RX (NRZI, bit stuffing, SYNC/EOP) | in `test_codec.py` | reference USB 2.0 encoder/decoder |
  | USB low-speed device: ACK/NAK/DATA within the 7.5-bit turnaround, CRC-16 checked on chip (no real-PC enumeration) | `usb_dev` + `usb_crc` (both engines) | reference USB host (USB 2.0 chapter 8) |
  | NEC infrared TX (own carrier) and RX, repeat codes | `nec_tx`, `nec_rx` | reference NEC model |
  | WS2812 addressable LEDs (800 kbit/s, pulse-width coded) | `ws2812` | reference receiver from the datasheet timing windows |
  | DHT22 / AM2302 temperature and humidity sensor (one open-drain line, pulse-width coded) | `dht22` | sensor model with the datasheet timing windows (minimum, maximum, random) |
  | TM1637 7-segment display driver (two open-drain wires, LSB first, ACK per byte) | `tm1637` | TM1637 model and command set from the datasheet |
  | HD44780 character LCD (4-bit bus, initialisation by instruction, busy times by timing) | `hd44780` | HD44780 controller model from the datasheet (E timing, setup/hold, every busy time) |
  | SDI-12 data recorder (1200 baud 7E1, negative logic, one half-duplex line, break + marking, answer timeout) | `sdi12` | SDI-12 sensor model from the specification (timing windows, parity, standby, two sensors) |
  | Wiegand card reader and controller (DATA0/DATA1 pulses, any length, H10301 26-bit cards) | `wiegand_tx`, `wiegand_rx` | reference reader waveforms (random 20-100 us pulses, 0.2-2 ms spaces) and decoder |
  | JTAG controller (TAP reset, IR/DR scans, chains; TCK bit pump with the TAP logic in host software) | `jtag` + `sw/host/pex_jtag.py` | IEEE 1149.1 TAP model, chains of up to three TAPs (model and pin tests) |
  | PS/2 keyboard receiver (device-clocked, odd parity; a variant with a clock timeout resynchronises after a cut-off frame) | `ps2_rx`, `ps2_rx_resync` | keyboard model from the PS/2 spec: scan code set 2, 10-16.7 kHz clock (model and pin tests) |
  | Ethernet broadcast TX and fixed-frame RX at 40 MHz | `eth_tx`, `eth_rx` | 10 Mbit/s Manchester, two headers, 16 receive phases, four corruptions |
  | USB full-speed enumeration sequence at 48 MHz | `usb_fs_dev`, `usb_fs_crc` | [12 Mbit/s transactions](docs/usb_full_speed.md), ACK in 7 bit times |
  | CAN 2.0A data frames, TX and RX at 1 Mbit/s: CRC-15 from engine 0's CRC unit, stuffing and bit timing from engine 1's codec (the [GPIO contender](docs/autonomous-transactions.md) handles arbitration, ACK and retries for payloads of zero through eight bytes) | `can_crc` + `can_tx`, `can_rx` | reference frame encoder/decoder from the Bosch CAN 2.0 spec, 1 % clock error |

  The codec's Manchester mode (IEEE 802.3 polarity) is tested on the chip too (`test_manchester`).

  Beyond the protocols, **a logic analyzer in 5 instructions** (`logic_analyzer`): every change
  on 8 pins comes back as (time stamp, levels), exact to the cycle, so the chip can watch and
  decode a bus, including one driven by its other engine (`test_logic_analyzer`; on the model it
  decodes an I2C write it sniffs on the same chip).

- [50 MHz layout](docs/hardening.md) with 34.36% utilisation and 7.002 mW estimated power.
  Setup is +1.1551 ns. Hold is +0.1139 ns.
  [Layout, precheck and gate results](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52710053354).
  See the [timing campaign](tools/timing/campaign.md) for earlier builds and failed experiments.
- **Verified four independent ways**: a golden Python model written from the spec by a
  separate AI session that never saw the RTL, random lockstep of RTL against that model
  (45.2 million retired instructions, 8687 seeds, clean), k-induction proofs of the FIFOs,
  pins, divider, host bridge and issue timing, an ISA retirement checker (every register
  instruction's effect against the spec, any program, bounded), and protocol tests against
  third-party bus models. Together they found 5 RTL bugs and 5 spec gaps, all fixed with
  regression tests ([docs/verification.md](docs/verification.md)).

## How it works

```mermaid
flowchart LR
  H[Host MCU<br/>RP2350] -- SPI mode 0 --> B[Host bridge<br/>registers, IMEM load,<br/>FIFO data]
  B --> E0[Engine 0<br/>64-word SRAM IMEM<br/>CRC unit]
  B --> E1[Engine 1<br/>64-word SRAM IMEM<br/>line codec]
  E0 <--> P[Pin subsystem<br/>ownership, open drain,<br/>sync + glitch filter]
  E1 <--> P
  P <--> G[19 external pins G0-G18<br/>uio, ui, uo]
  P <--> V[5 internal signals G19-G23]
  E0 -. IRQ flags, SYNC barrier .- E1
  B -- IRQ --> H
```

Each engine is a tiny processor built for pins, in the spirit of the RP2040's PIO:

- **16-bit instructions**, 16 opcodes: JMP (with X/Y decrement), JMPF (pin, flag, X != Y),
  WAIT (pin, IRQ, timer, FIFO, pin change), IN/OUT shift registers with autopush/autopull,
  PUSH/PULL, MOV, SET, 16-bit constants (LDX/LDY), a small ALU, CRC, IRQ, TMR and SYS.
- **Deterministic timing**: each unstalled instruction takes 1 + D ticks (D is a delay field in the
  instruction), and side-set changes pins in the same tick. A fractional clock divider sets
  the tick rate (16.8 bits). The assembler prints the timing of every instruction.
- **Per engine**: 4-word TX and RX FIFOs, X/Y registers, a timer with timeouts, 8 shared IRQ
  flags, a SYNC barrier across engines, debug (halt, single step, breakpoint, trap on
  reserved encodings).
- **Hardware helpers** for per-bit chores firmware cannot do fast enough: a serial CRC unit
  (CRC-5/16 USB, CCITT, CAN, SMBus, custom) in engine 0, and in engine 1 a line codec (NRZ,
  NRZI, Manchester, bit stuffing, sync hunt, clock recovery, differential pairs).

The full specification is [docs/isa.md](docs/isa.md) (ISA and timing),
[docs/regs.md](docs/regs.md) (register map, generated from `regs.yaml`) and
[docs/spec_questions.md](docs/spec_questions.md) (39 places where the spec had to choose).

## Writing firmware

A UART transmitter is five instructions (`sw/firmware/uart_tx.pex`):

```
.program uart_tx
.side_set 1 opt
.config pull_thresh=8 out_shift=right
.wrap_target
        pull  block      side 1      ; line idles high until a byte arrives
        set   x, 7       side 0 [3]  ; start bit: 4 ticks low
bit:    out   pins, 1           [2]  ; data bit, LSB first: 3 ticks ...
        jmp   x--, bit               ; ... + 1 tick = 4 ticks per bit
        nop              side 1 [3]  ; stop bit
.wrap
```

```bash
cd sw && ../pex/bin/python -m pexasm firmware/uart_tx.pex -o firmware/uart_tx.hex --timing --fclk 48e6
```

`pexasm` writes the program words and the register settings; `pexsim` (the golden model) runs
them cycle by cycle; the host loads them into the chip over SPI. A new protocol is a new
`.pex` file: see "Adding a protocol" in [sw/README.md](sw/README.md) and the worked example in
[docs/case_study.md](docs/case_study.md).

## Pins

| Pins | Use |
|---|---|
| `ui[0]` SCK, `ui[1]` CS_N, `ui[2]` MOSI, `uo[0]` MISO | host SPI (mode 0, SCK up to fclk/8) |
| `uo[1]` | IRQ to the host |
| `uio[7:0]` = G0-G7 | bidirectional, open-drain capable |
| `ui[7:3]` = G8-G12 | inputs |
| `uo[7:2]` = G13-G18 | outputs |
| G19-G23 | virtual pins inside the chip (engine to engine) |

A pin is driven only after the host gives it an owner (an engine or the host GPIO register);
this is formally proven (F-RST-1).

## Running the tests

```bash
git clone https://github.com/shadow30812/tt-pex-jsc pex && cd pex
uv venv pex --python 3.12                           # Python env with cocotb and the bus models
UV_LINK_MODE=copy uv pip install --python pex -r sw/requirements.txt
. ./env.sh                                          # every shell; needs iverilog, verilator, yosys
make -C test                                        # chip tests, flip-flop IMEM build
make -C test SRAM=yes CODEC1=yes                    # chip tests, the submitted build
make -C test COCOTB_TEST_MODULES=test_spi_modes       # both SPI roles in all four modes
python -m pytest -q sw/tests       # golden model, assembler, firmware
python -m pytest -q test/lockstep -k regression   # RTL vs model lockstep
sh formal/run.sh                               # six block-level k-induction proofs
```

Tools and versions: [docs/setup.md](docs/setup.md). The design and every result in detail:
[blocks](docs/blocks.md), [engine](docs/engine.md), [model](docs/model.md),
[verification](docs/tests.md), [formal](docs/formal.md), [hardening](docs/hardening.md),
[SRAM](docs/sram.md), [codec](docs/codec.md).

## Repository

The RTL, model, assembler, firmware, tests and layout are available under [Apache-2.0](LICENSE). The [run ledger](tools/timing/runs.tsv) records timing experiments. The [post-layout evidence](docs/after-v17.md) covers the firmware trials, [USB recovery](docs/recovery.md) and repeated Ethernet replies.

The [repository map](TREE.md) groups the source, tests, exhibits and layout tools by folder.

```
docs/        specification (isa.md, regs.yaml, spec_questions.md), datasheet page, case study
src/         RTL (Verilog 2005); pex_csr.v is generated from docs/regs.yaml
sw/pexsim    golden model        sw/pexasm   assembler        sw/firmware  protocol programs
sw/tests     model, assembler and firmware tests, protocol reference models
test/        cocotb chip tests (RTL and gate level), unit tests, random lockstep
formal/      SymbiYosys proofs   configs/    alternative LibreLane configs (flip-flop IMEM, no codec)
playground/  the model in the browser (Pyodide)     tour/   the interactive die tour
signal-detective/   after-the-freeze/   two-engines-one-bridge/   browser exhibits
tapeout-assets/     shared assets and the offline page builder
```

## How this was built, and the use of AI

PEX was built by one person with heavy use of AI tools including Claude Code, which the
competition explicitly allows: the initial RTL, model, tests and green layout took four days
of git history (2026-11-28 to 2026-12-01), after a written plan. The method mattered more than
the tool: the spec in `docs/` was the only channel between an RTL session and a verification
session that never saw the RTL, so the model could disagree with the hardware and expose real
bugs. Details,
including what went wrong: [docs/ai_use.md](docs/ai_use.md).

## Status and limits

- Two engines. Four would be about 35 700 cells (+89 %, generic Yosys), more than the
  24 600-cell build that already failed routing on 8x4.
- 64 instructions per engine and four FIFO words. See the [protocol measurements](tools/timing/protocol-clocks.md)
  for the fixed Ethernet frame and scheduled USB enumeration. Neither is a general network stack.
- The line codec is in engine 1 only and the CRC unit in engine 0 only, to fit the area.
- Protocol scope: I2C does not detect an already-busy bus, after arbitration loss the host
  must wait for the winning controller to finish before queuing a retry, and `i2c_target`
  watches `G0–G7` so `G2–G7` must stay quiet while it is active; CAN contention uses a scheduled digital peer. A [separate station](docs/m6-autonomy.md#delivery-and-re-entry) recovers from bus-off. USB enumeration used a simulated device; JTAG and PS/2 passed model and gate tests.
- Not yet on silicon: Tiny Tapeout chips arrive after the shuttle; the bring-up plan is in
  [docs/bringup.md](docs/bringup.md).

## Credits

The layout of the [PEX die tour](https://shadow30812.github.io/tt-pex-jsc/tour/) is inspired by
[Reverse engineering an ASIC](https://kjartanvandriel.github.io/asic/) by Kjartan van Driel and
Leander Post, their write-up of Jane Street's ASIC reverse-engineering puzzle. The tour's code,
text and data are this project's own.

The bundled EB Garamond font uses the [SIL Open Font License](tapeout-assets/fonts/OFL.txt).

## Protocol operating points and limits

[Bus recovery and two transmitters](docs/bus-recovery.md) covers I²C bus clear, DCC packets at 50 MHz and an S/PDIF stereo pair at 49.150 MHz.

[Six pin tests](docs/line-codes.md) cover MIL-STD-1553 command words and MFM write pulses. MFM counts separately as a line code.

The [register reader](docs/register-reads.md) covers seven I²C devices and SMBus Read Word with host PEC checking.

The [field tests](docs/field-interfaces.md) add six wire formats, two motion
interfaces, two converter reads and an optional I²C line check at 50 MHz.
[Ethernet packet replay](docs/packet-replay.md) sends up to 54 payload bytes at
40 MHz and includes 13 host-built packet examples. These examples share one
transmitter and have a separate count from protocol families.

Low-speed USB passed at 50 MHz. Full-speed enumeration uses 48.003 MHz and
10 Mbit/s Ethernet uses 40 MHz on the same layout. See the [test matrix](docs/protocols.md)
and [proposed extensions](docs/protocol-limits.md).

</details>
