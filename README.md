[![gds](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/gds.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/gds.yaml)
[![test](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/test.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/test.yaml)
[![pex](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/pex.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/pex.yaml)
[![docs](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/docs.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/docs.yaml)

# PEX: a programmable protocol emulator chip

[Physical I²C target](fpga/i2c/README.md) passed 13 cases on the Acorn with a Raspberry Pi controller. Both wires crossed the connector. The FPGA wrapper serviced PEX over internal SPI. The Pi observed 12 clock stretches and both wrong-address probes received NACK.

[Physical serial captures](fpga/serial/README.md) on the Acorn FPGA matched eight LIN frames and eight short DMX512 packets. The Pi received logic-level bytes directly from PEX. The test excludes LIN and RS-485 transceivers.

PEX is a chip whose job is to speak other chips' protocols. It has two small I/O processors
("engines") with cycle-exact timing, so UART, SPI, I2C, USB low speed, NEC infrared and
protocols nobody planned for are written as **firmware**, not built as fixed logic. A host
microcontroller loads the programs over SPI after power-up, so the same silicon can learn a
new protocol in the field.

[RTL-to-synthesis equivalence](docs/formal.md#rtl-to-synthesis) passed for 5,478 boundary bits in Yosys and ABC. The check assumes matching SRAM reads.

[Follow-up tests](docs/recovery.md) check Ethernet CRC-32 on E0 and flush stale USB replies after reset.

[Physical Acorn test](fpga/acorn/README.md) used a Pi UART, both PEX engines and
an internal SPI receiver. The first run returned 510 of 512 burst bytes.
With a buffered return path, all 3,343 bytes matched, including three recovery probes.
The FPGA prototype uses the released ASIC RTL with FPGA instruction memories.

[Four single-word programs](docs/after-v17.md) add Apple Desktop Bus and move DALI, RC5 and Sony SIRC into dedicated firmware. [Five programs on one Acorn image](fpga/live/README.md) include an independent AI implementation and a separate challenge written after synthesis.

[51 protocol families](docs/protocols.md) run on the 50 MHz design at
their listed clocks. [Linux configured the simulated USB device](docs/usb_full_speed.md#linux-and-reset-coverage)
at 48 MHz. At 40 MHz [the Ethernet responders](docs/frozen-challenges.md#two-ethernet-filters)
answered fixed ARP and echo requests without management traffic.
[All 26 v1.8 replay cases](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52335236672) passed on RTL and functional gates. [See the release evidence and remaining limitations](docs/after-v17.md).

It is my entry for the Jane Street protocol-emulator ASIC competition, built for
[Tiny Tapeout](https://tinytapeout.com) on the IHP SG13CMOS5L 130 nm process (8x4 tiles,
nominal 50 MHz with a 20 ns timing constraint). The RTL, golden model, assembler, firmware, tests, formal proofs
and hardened layout are available under Apache-2.0.

[50 MHz layout and measured timing](docs/hardening.md) · [Protocol matrix and test evidence](docs/protocols.md) · [Run ledger](tools/timing/runs.tsv)

After [hardening the 48 MHz design](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51924651173)
at `85429ac`, I added [eight firmware demos](docs/firmware_examples.md)
without changing the chip. All eight passed RTL simulation and
[gate simulation on the archived netlist](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51949373707).
The [50 MHz layout](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52041031270) adds
[APA102 and Microwire](docs/clocked-pins.md) to the original 23 families.
After routing, I loaded [eleven more wire formats](docs/stream-replay.md)
through one three-instruction transmitter. The host prepares these frames.
All three [public draw transactions](docs/blind-challenge.md) passed on RTL and gates. The [SDF replay](tools/sdf/README.md) passed 24 cases at each of two corners in [CI](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52127388310).

[Sigrok](docs/verification.md#independent-pin-decoding) independently decodes 15 traces at 48 MHz and [five more at 50 MHz](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52050595150). At 50 MHz it also checks [four streams](docs/stream-replay.md), [six post-route transactions](docs/blind-challenge.md) and [ten register cases](docs/register-reads.md). The [non-SPI draw and follow-up](docs/diverse-draw.md) add five more. These 45 checks include simulated peer responses and negative tests.

At 48 MHz the two engines handle a 12 Mbit/s USB enumeration sequence
with a scheduled host. At 40 MHz, engine 1 sends or checks a 64-byte
Ethernet broadcast at 10 Mbit/s, with two clocks per Manchester half-bit.
The host supplies the expected Ethernet FCS. These are digital tests.
Neither protocol has been tested on physical hardware.

The UART-to-SPI bridge moves bytes in all four modes with zero host frames
during transfer. The [mutation campaign](test/mutation/results_1.md) caught
28 of 29 detectable faults. The [physical design scripts](docs/hardening.md)
check cell types and connectivity before changing drive strength or routing.

## Explore PEX

| Site | What to try |
|---|---|
| [Playground](https://shadow30812.github.io/tt-pex-jsc/playground/) | Edit firmware and run the assembler and golden model in your browser. Move the USB reply across its [5 µs deadline](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=usb_deadline) by changing the timer one tick. |
| [Die tour](https://shadow30812.github.io/tt-pex-jsc/tour/) | Zoom from the submitted layout to a single transistor, then trace the [slowest timing path](https://shadow30812.github.io/tt-pex-jsc/tour/#timing). |
| [Signal Detective](https://shadow30812.github.io/tt-pex-jsc/signal-detective/) | Identify five mystery captures from the PEX model. Use the sample guides and hints to explain which edges give the protocol away. |
| [After the Freeze](https://shadow30812.github.io/tt-pex-jsc/after-the-freeze/) | Explore the frozen die in 3D, inspect the 38 kHz infrared carrier and change the pulse duration to see when the NEC receiver samples the wrong bit. The [case study](docs/case_study.md) records the original eight-minute RTL result. |
| [Two Engines, One Bridge](https://shadow30812.github.io/tt-pex-jsc/two-engines-one-bridge/) | Choose a byte and follow it from the UART pin through the FIFO to the SPI output, one event at a time. The [RTL test](docs/tests.md#uart-to-spi-bridge-and-usb-deadline) independently counts host frames during transfer. |

The three exhibits replay captures generated by the software model. For RTL and gate-level results, see the [verification report](docs/verification.md). The original 37 MHz [submission release](https://github.com/shadow30812/tt-pex-jsc/releases/tag/v1.2-submission) contains the hardened layout.

![Layout of PEX: standard cells, with the two SRAM instruction memories in the bottom corners](docs/figures/layout.png)

*The 50 MHz layout (8x4 tiles, 1724 x 711 um). The two green blocks in the bottom corners
are the IHP SRAM macros that hold each engine's 64-instruction program.*

The design in four pages: [docs/summary.md](docs/summary.md). The full design story, with
waveform figures of every protocol: [docs/writeup.md](docs/writeup.md).

The playground also shows [PS/2 recovery](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=ps2_fault)
after a cut-off frame and [UART edges with their source instructions](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=uart_edges).

## What PEX does that a PIO cannot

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
| 50 MHz release, two independent builds | [Setup, hold and electrical warnings](docs/hardening.md#50-mhz-release) | [Integrated GDS and gate results](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52060174204) |
| Firmware added after routing | [Protocol matrix](docs/protocols.md), [public draw](docs/blind-challenge.md) | [Register and line-code results](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52108747223) |
| Independent decoding and delayed simulation | [40 decoder cases](docs/verification.md#independent-pin-decoding), [SDF scope](tools/sdf/README.md) | [Fast and slow replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52127388310) |
| NEC infrared after the RTL freeze, including the 38 kHz carrier | [docs/case_study.md](docs/case_study.md), chip test `test_nec_ir` | `make -C test COCOTB_TEST_FILTER=test_nec_ir` |
| Original chip regression at 27 ns | [protocol table](#highlights), [write-up section 4](docs/writeup.md#4-protocols-on-the-pins) | `make -C test SRAM=yes CODEC1=yes` (30 chip tests) |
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
  | CAN 2.0A data frames, TX and RX at 1 Mbit/s: CRC-15 from engine 0's CRC unit, stuffing and bit timing from engine 1's codec (no arbitration or ACK check) | `can_crc` + `can_tx`, `can_rx` | reference frame encoder/decoder from the Bosch CAN 2.0 spec, 1 % clock error |

  The codec's Manchester mode (IEEE 802.3 polarity) is tested on the chip too (`test_manchester`).

  Beyond the protocols, **a logic analyzer in 5 instructions** (`logic_analyzer`): every change
  on 8 pins comes back as (time stamp, levels), exact to the cycle, so the chip can watch and
  decode a bus, including one driven by its other engine (`test_logic_analyzer`; on the model it
  decodes an I2C write it sniffs on the same chip).

- [50 MHz layout](docs/hardening.md) with 34.33% utilisation and 6.992 mW estimated power.
  Setup is +0.6188 ns. Hold is +0.1142 ns.
  [Layout, precheck and gate results](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52041031270).
  The [48 MHz fallback](tools/timing/campaign.md) clears both margins.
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
bugs. Every claim in this repository is backed by a command that reproduces it. Details,
including what went wrong: [docs/ai_use.md](docs/ai_use.md).

## Status and limits

- Two engines. Four would be about 35 700 cells (+89 %, generic Yosys), more than the
  24 600-cell build that already failed routing on 8x4.
- 64 instructions per engine and four FIFO words. See the [protocol measurements](tools/timing/protocol-clocks.md)
  for the fixed Ethernet frame and scheduled USB enumeration. Neither is a general network stack.
- The line codec is in engine 1 only and the CRC unit in engine 0 only, to fit the area.
- Protocol scope: I2C does not detect an already-busy bus, after arbitration loss the host
  must wait for the winning controller to finish before queuing a retry, and `i2c_target`
  watches `G0–G7` so `G2–G7` must stay quiet while it is active; CAN lacks arbitration and
  ACK checking; USB has no real-PC enumeration; JTAG and PS/2 passed model and gate tests.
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
