[![gds](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/gds.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/gds.yaml)
[![test](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/test.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/test.yaml)
[![pex](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/pex.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/pex.yaml)
[![docs](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/docs.yaml/badge.svg)](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/docs.yaml)

**[Playground](https://shadow30812.github.io/tt-pex-jsc/playground/)** (run PEX firmware in the browser) ·
**[Die tour](https://shadow30812.github.io/tt-pex-jsc/tour/)** (a scrolling walk through the layout)

# PEX: a programmable protocol emulator chip

PEX is a chip whose job is to speak other chips' protocols. It has two small I/O processors
("engines") with cycle-exact timing, so UART, SPI, I2C, USB low speed, NEC infrared and
protocols nobody planned for are written as **firmware**, not built as fixed logic. A host
microcontroller loads the programs over SPI after power-up, so the same silicon can learn a
new protocol in the field.

It is my entry for the Jane Street protocol-emulator ASIC competition, built for
[Tiny Tapeout](https://tinytapeout.com) on the IHP SG13CMOS5L 130 nm process (8x4 tiles,
nominal 37 MHz with a 27 ns timing constraint). Everything here is open source under
Apache-2.0, including the RTL, golden model, assembler, firmware, tests, formal proofs
and hardened layout.

## Start here

| What to check | What you will see |
|---|---|
| [NEC infrared added after the RTL freeze](docs/case_study.md) | Firmware generates and receives the 38 kHz remote-control signal. The first RTL test passed eight minutes after the protocol was chosen. |
| [USB reply deadline](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=usb_deadline) | Change the timer by one tick and watch the reply cross the 5 µs deadline at a 27 ns clock. |
| [UART-to-SPI bridge](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=uart_spi_m0) | The two engines pass bytes directly between protocols. The [RTL test](docs/tests.md#uart-to-spi-bridge-and-usb-deadline) records zero host SPI frames during transfer. |

The browser demos run the software model. See the [verification report](docs/verification.md)
for RTL and gate-level evidence and the [submission release](../../releases/tag/v1.2-submission)
for the hardened layout.

![Layout of PEX: standard cells, with the two SRAM instruction memories in the bottom corners](docs/figures/layout.png)

*The hardened layout (8x4 tiles, 1724 x 711 um). The two orange blocks in the bottom corners
are the IHP SRAM macros that hold each engine's 64-instruction program.*

The design in four pages: [docs/summary.md](docs/summary.md). The full design story, with
waveform figures of every protocol: [docs/writeup.md](docs/writeup.md).

The playground also shows [PS/2 recovery](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=ps2_fault)
after a cut-off frame and [UART edges with their source instructions](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=uart_edges).

And a [die tour](https://shadow30812.github.io/tt-pex-jsc/tour/): a scrolling essay with a
3D view of the layout. It zooms from the whole die to single cells and one transistor, maps
the engines, SRAM, CRC unit and codec, traces the [slowest timing path](https://shadow30812.github.io/tt-pex-jsc/tour/#timing), and follows a CAN frame
from the host to the pin. Its source and data tools are in [tour/](tour/).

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
37 MHz with 64 instructions each.

## Where to look

If you only have a few minutes, these are the parts I would check. Commands run from the
repository root after the setup in [Running the tests](#running-the-tests) (`. ./env.sh` in
each shell).

| What | Where | Command |
|---|---|---|
| NEC infrared after the RTL freeze, including the 38 kHz carrier | [docs/case_study.md](docs/case_study.md), chip test `test_nec_ir` | `make -C test COCOTB_TEST_FILTER=test_nec_ir` |
| Chip-level protocol tests at 27 ns | [protocol table](#highlights), [write-up section 4](docs/writeup.md#4-protocols-on-the-pins) | `make -C test SRAM=yes CODEC1=yes` (30 chip tests) |
| SPI modes 0–3, both roles, against independent bus models | [SPI tests](docs/tests.md#l4-spi-modes-03) | `make -C test COCOTB_TEST_MODULES=test_spi_modes` |
| Both ends of a bus on one chip: SPI controller against SPI peripheral, I2C controller against I2C target, two I2C controllers in arbitration, and a UART-to-SPI bridge that needs no host (`chain_out`) | `test/test_pairs.py` | `make -C test COCOTB_TEST_MODULES=test_pairs` |
| UART-to-SPI bridge in modes 1–3, zero host frames during a 32-byte transfer | `test/test_uart_spi_bridge.py` | `make -C test SRAM=yes CODEC1=yes COCOTB_TEST_MODULES=test_uart_spi_bridge` |
| A golden model written without access to the RTL, from `docs/` only (two separate AI sessions; see [docs/ai_use.md](docs/ai_use.md)). Lockstep comparison over 45.2 M retired instructions found 5 RTL bugs and 5 spec gaps | [docs/verification.md](docs/verification.md) | `python -m pytest -q test/lockstep -k regression` |
| Formal: six block-level k-induction checks (pads, FIFOs, divider, host bridge and issue timing); BMC retirement and CRC checks are run separately | [docs/formal.md](docs/formal.md) | `sh formal/run.sh` |
| Mutation testing of the tests: 28 of the 29 mutants that can fail are killed; the survivors are listed with reasons | [test/mutation/results_1.md](test/mutation/results_1.md) | `python -u test/mutation/mutate.py --n 40 --seed 1 --jobs 4` (hours) |
| The playground source: `driver.py` reuses the test setups, `build.sh` copies `sw/` | [playground/](playground/) | `sh playground/build.sh && python3 -m http.server -d playground/_site` |
| Submitted 8x4 layout: DRC/LVS/antenna 0, +1.43 ns setup slack | [submitted layout run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/46576076682) and [release](../../releases/tag/v1.2-submission) | [latest GDS runs](../../actions/workflows/gds.yaml) |

Not done: no silicon yet; I2C does not detect a bus that is already busy; four engines do not
fit in 8x4 tiles; 10BASE-T and USB full speed are out of reach at 37 MHz
([Status and limits](#status-and-limits)).

## Highlights

- **Flexibility test.** After the hardware was frozen, a protocol was picked at
  random from a list of six the design had never seen (NEC infrared) and implemented as
  firmware only, with the 38 kHz carrier generated by the engine:
  [docs/case_study.md](docs/case_study.md).
- **Fifteen protocol demonstrations, each checked against an independent model:**

  | Protocol | Firmware | Checked against |
  |---|---|---|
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
  | JTAG controller (TAP reset, IR/DR scans, chains; TCK bit pump with the TAP logic in host software) | `jtag` + `sw/host/pex_jtag.py` | IEEE 1149.1 TAP model, chains of up to three TAPs (model tests) |
  | PS/2 keyboard receiver (device-clocked, odd parity; a variant with a clock timeout resynchronises after a cut-off frame) | `ps2_rx`, `ps2_rx_resync` | keyboard model from the PS/2 spec: scan code set 2, 10-16.7 kHz clock (model tests) |
  | CAN 2.0A data frames, TX and RX at 1 Mbit/s: CRC-15 from engine 0's CRC unit, stuffing and bit timing from engine 1's codec (no arbitration or ACK check) | `can_crc` + `can_tx`, `can_rx` | reference frame encoder/decoder from the Bosch CAN 2.0 spec, 1 % clock error |

  The codec's Manchester mode (IEEE 802.3 polarity) is tested on the chip too (`test_manchester`).

  Beyond the protocols, **a logic analyzer in 5 instructions** (`logic_analyzer`): every change
  on 8 pins comes back as (time stamp, levels), exact to the cycle, so the chip can watch and
  decode a bus, including one driven by its other engine (`test_logic_analyzer`; on the model it
  decodes an I2C write it sniffs on the same chip).

- **Hardened and green**: DRC, LVS and antenna clean, setup slack +1.43 ns at the slow corner
  (27 ns clock), hold +0.109 ns, 33.5 % utilisation, 5.2 mW. The gate-level netlist passes the
  same chip tests as the RTL.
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
- **Deterministic timing**: every instruction takes 1 + D ticks (D is a delay field in the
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
cd sw && ../pex/bin/python -m pexasm firmware/uart_tx.pex -o firmware/uart_tx.hex --timing --fclk 37e6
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

Every file with a one-line description: [TREE.md](TREE.md).

```
docs/        specification (isa.md, regs.yaml, spec_questions.md), datasheet page, case study
src/         RTL (Verilog 2005); pex_csr.v is generated from docs/regs.yaml
sw/pexsim    golden model        sw/pexasm   assembler        sw/firmware  protocol programs
sw/tests     model, assembler and firmware tests, protocol reference models
test/        cocotb chip tests (RTL and gate level), unit tests, random lockstep
formal/      SymbiYosys proofs   configs/    alternative LibreLane configs (flip-flop IMEM, no codec)
playground/  the model in the browser (Pyodide)
```

## How this was built, and the use of AI

PEX was built by one person with heavy use of an AI assistant (Claude Code), which the
competition explicitly allows: the initial RTL, model, tests and green layout took four days
of git history (2026-11-28 to 2026-12-01), after a written plan. The method mattered more than
the tool: the spec in `docs/` was the only channel between an RTL session and a verification
session that never saw the RTL, so the model could disagree with the hardware and expose real
bugs. Every claim in this repository is backed by a command that reproduces it. Details,
including what went wrong: [docs/ai_use.md](docs/ai_use.md).

## Status and limits

- Two engines. Four would be about 35 700 cells (+89 %, generic Yosys), more than the
  24 600-cell build that already failed routing on 8x4.
- 64 instructions per engine; protocols up to a few MHz of bit rate (37 MHz clock). 10BASE-T
  and USB full speed are out of reach and the reasons are written down in [docs/codec.md](docs/codec.md).
- The line codec is in engine 1 only and the CRC unit in engine 0 only, to fit the area.
- Protocol scope: I2C does not detect an already-busy bus, after arbitration loss the host
  must wait for the winning controller to finish before queuing a retry, and `i2c_target`
  watches `G0–G7` so `G2–G7` must stay quiet while it is active; CAN lacks arbitration and
  ACK checking; USB has no real-PC enumeration; JTAG and PS/2 are verified on the model.
- Not yet on silicon: Tiny Tapeout chips arrive after the shuttle; the bring-up plan is in
  [docs/bringup.md](docs/bringup.md).

## Credits

The layout of the [PEX die tour](https://shadow30812.github.io/tt-pex-jsc/tour/) is inspired by
[Reverse engineering an ASIC](https://kjartanvandriel.github.io/asic/) by Kjartan van Driel and
Leander Post, their write-up of Jane Street's ASIC reverse-engineering puzzle. The tour's code,
text and data are this project's own.

License: Apache-2.0.
