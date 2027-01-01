# PEX software: golden model, assembler, firmware

For v1.11 use the [fixed SPI search](../docs/partition.md#opt-in-resource-search) or [replay the new experiments](../docs/independent.md#reproduce-locally). The original transaction compiler defaults are unchanged.

[Five M6 examples](../docs/m6-autonomy.md) include a field compiler, a gateway with a two-byte selector, and dedicated CAN, USB and Ethernet programs.

[Compile and test autonomous transactions](../docs/autonomous-transactions.md) for CAN, USB and Ethernet. The SPI register peers in the [compiler guide](../docs/partition.md) are simulation fixtures.

[Your first output pin](../docs/first-pin.md) shows how to select a pin, set its level and read a shared wire.

Run `PYTHONPATH=sw python3 -m partition sw/partition/examples/frame.json /tmp/pex-frame` from the repository root with a fresh output path. The [compiler guide](../docs/partition.md) explains the two programs, placement report, clock assumptions and rejection messages.

The [Acorn flash reader](../fpga/spi/rdid.pex) uses the FPGA adapter’s pin map. It accepts only 0x9F. See the [board test](../fpga/spi/README.md) for the UART input and SPI traces.

[Single-word firmware](../docs/after-v17.md) covers an ADB command, DALI forward frame and RC5 and Sony SIRC envelopes on G0. The three overlapping stream examples retain their original results.

[Frozen examples](../docs/frozen-challenges.md) include Joybus and SHT1x, a pulse learner, an Ethernet filter compiler and a timing calculator for counted loops.

[Host-independent operation](../docs/host-independence.md) covers UART framing checks, display writes, HDQ8 and management pauses. The OpenOCD adapter uses the existing JTAG firmware.

The [six non-SPI programs](../docs/diverse-draw.md) use engine 0. See [the draw bench](bench/rtl_diverse.py) for host framing and [the follow-up bench](bench/rtl_more.py) for reply sampling.

[Bus recovery and two transmitters](../docs/bus-recovery.md) covers I²C bus clear, DCC packets at 50 MHz and an S/PDIF stereo pair at 49.150 MHz.

[Six pin tests](../docs/line-codes.md) cover MIL-STD-1553 command words and MFM write pulses. MFM counts separately as a line code.

The [register reader](../docs/register-reads.md) covers seven I²C devices and SMBus Read Word with host PEC checking.

The [field tests](../docs/field-interfaces.md) add six wire formats, two motion
interfaces, two converter reads and an optional I²C line check at 50 MHz.
[Ethernet packet replay](../docs/packet-replay.md) sends up to 54 payload bytes at
40 MHz and includes 13 host-built packet examples. These examples share one
transmitter and have a separate count from protocol families.

The [public draw and follow-up](../docs/blind-challenge.md) add six SPI-loaded programs at 50 MHz. The tests check four-slot TDM audio and five device transactions on RTL and the archived netlist, with independent sigrok decoding.

## New pin tests at 50 MHz

[APA102 and Microwire](../docs/clocked-pins.md) run dedicated firmware.
[Eleven further examples](../docs/stream-replay.md) share a timed output program.
The host prepares their frames. The same routed netlist supports the
40 MHz Ethernet and 48 MHz USB tests by changing the input clock.

The [peripheral tests](../docs/device-pins.md) exercise an NES controller,
an HX711 ADC, a flash ID read, SD card entry to idle and two display
interfaces. None required changes to the layout.

| Path | What |
| --- | --- |
| `pexsim/` | Cycle-accurate golden model of the chip (Python, stdlib only) |
| `pexasm/` | Two-pass assembler with a static timing checker |
| `firmware/` | Protocol programs (`.pex`), plus `.hex` and `_config.py` built from them |
| `tests/` | pytest suite for both packages |
| `host/` | Host-side Python: the SPI driver (`pex_host.py`), board helpers, the JTAG operation builder (`pex_jtag.py`) |

Both packages were written from `docs/isa.md` and `docs/regs.yaml` alone, without reading the
RTL, so the model is an independent check on it. Every place where the spec left a choice
is listed in `docs/spec_questions.md`.

## Loading the eight 50 MHz examples

[Host settings](host/pex_examples.py) give each program's clock divider,
pin count and FIFO words. [The examples](../docs/firmware_examples.md)
cover 1-Wire, SWD, MDIO, I²S, DShot600, LIN, DMX512 and HDMI-CEC.
Run one program at a time on engine 0. Set PIN_OD before handing G0 to
1-Wire or CEC. Both programs release the line before the blocking pull.

## Running

```sh
cd sw
../pex/bin/python -m pytest -q tests                       # whole suite, about 2 s
../pex/bin/python -m pexasm firmware/uart_tx.pex -o firmware/uart_tx.hex --timing --fclk 37e6
```

Both packages import from `sw/` (run from there, or put `sw` on `PYTHONPATH`).

## pexsim API

```python
import pexsim
from pexsim import regs as R

chip = pexsim.Chip(n_engines=2, imem_depth=64, fifo_depth=4)
chip.load(0, words, start=0)          # IMEM write; returns False unless engine 0 is halted
chip.write_reg(R.eng(0, "CLKDIV_INT"), 4)
chip.write_reg(R.GLOBAL["CTRL"], 0x1) # en[0]
chip.write_reg(R.eng(0, "DBG"), 0)    # DBG.halt resets to 1: clear it to run
out = chip.step(ui_in, uio_in)        # one clock cycle
# out = {"uo_out": ..., "uio_out": ..., "uio_oe": ...}
```

- `step(ui_in, uio_in)` runs one cycle. The pad inputs are the values during that cycle, and
  the returned outputs are the pad outputs during that cycle (the output register before
  this cycle's edge). `uo_out[1]` is the IRQ pin, `|(IRQ_FLAGS & IRQ_EN)`, registered like
  the other outputs. `uo_out[0]` (MISO) is 0 because the SPI bridge is not modelled.
- `write_reg(addr, value)` / `read_reg(addr)` access a register by its 8-bit word address. The
  access happens at the edge at the end of the last `step()`: a write is visible from the
  next step, and a read returns the post-edge value. Reading RXFIFO pops it (0 when empty);
  writing TXFIFO pushes (dropped when full). The ro, w1s, w1c and rwh access types are
  honoured.
- `chip.cycle` is the number of cycles stepped so far. `chip.retired` is a list with one dict
  per retired instruction: `engine, cycle, pc, insn, x, y, isr, osr, isr_cnt, osr_cnt, flag,
  next_pc`, all values after the instruction.
- `chip.engines[e]` exposes `pc, x, y, isr, isr_cnt, osr, osr_cnt, flag, delay, pin_out,
  pin_dir, snap, halted, trapped, txfifo, rxfifo` (lists, head first) and `crc` (`.R`,
  `.queue`, `.result()`).
- `pexsim.regs` holds the address map and field builders: `R.GLOBAL[name]`,
  `R.eng(e, name)`, `R.shiftctrl(...)`, `R.execctrl(...)`, `R.pinctrl0/1(...)`,
  `R.wrap(top, bottom)`, `R.dbg(...)`. `chip.reg(name, e=None)` and
  `chip.set(name, value, e=None)` are name-based shortcuts.

Model structure: `chip.py` (cycle loop, host registers, barrier), `engine.py` (state,
divider, timer, decode/traps, opcode semantics, debug), `pins.py` (synchronizers, filters,
owners, output register), `crc.py` (serial CRC and presets).

### Order of events in one cycle

1. Pad outputs for this cycle = the output register.
2. Compute the raw value of every pin (pad input, or loopback, or output read-back) and the
   next output-register value from the engines' `pin_out`/`pin_dir` as they stand at the
   start of the cycle.
3. Snapshot the FIFO levels, CRC queue lengths and IRQ_FLAGS. Engines decide blocking from
   these snapshots.
4. Release SYNC barriers from the arrival bits.
5. For each engine: the timer advances (which may raise this cycle's expire pulse), the divider
   advances if `CTRL.en`, and if this is a tick and the engine is running, one tick of
   isa.md section 4 runs.
6. Edge: FIFO pushes land, each CRC unit consumes one queued bit, IRQ_FLAGS take
   `(flags & ~clear) | set`, and the synchronizers, filters and output register clock.

## pexasm

```sh
python -m pexasm file.pex -o out.hex [-p program] [--timing] [--fclk 37e6] [-D NAME=VALUE]
```

This writes `out.hex` (one 16-bit word per line, hex) and `out_config.py` (`CONFIG`,
`LABELS`, `WORDS`, `PERIOD`). If the file holds several programs and no `-p` is given, each
program gets `<stem>_<name>.hex`. Errors go to stderr with line numbers, and the exit code
is 1.

Python API:

```python
import pexasm
p = pexasm.assemble(text)            # first program; assemble(text, "name") picks one
p.words, p.config, p.timing_report, p.labels, p.period, p.warnings, p.hex()
progs = pexasm.assemble_all(text)    # {name: Program}
# raises pexasm.AsmError; .errors is a list of "line N: message"
```

`p.config` maps register names to values: always `WRAP`, `EXECCTRL` and `SHIFTCTRL`; also
`PINCTRL0`, `PINCTRL1`, `CLKDIV_INT`/`CLKDIV_FRAC` and `TMR_*` when the source sets any of
their fields. To install a program:

```python
chip.load(e, p.words)
for name, v in p.config.items():
    chip.write_reg(R.eng(e, name), v)
```

### Syntax

One instruction per line: `[label:] mnemonic operands [side v] [[delay]]`. Comments start
with `;`, `//` or `#`. Operands are separated by commas or spaces. Numbers can be decimal,
`0x..` or `0b..`. Expressions (`+ - * // % << >> | & ^ ~`, `.define` names, labels) must
not contain spaces. Mnemonics and keywords are case-insensitive; labels and defines are
case-sensitive. Programs assemble for load address 0.

| Instruction | Encoding (isa.md 5) |
| --- | --- |
| `jmp [cond,] target` | cond: none, `!x`, `x--`, `y--` (JMP); `!y`, `x!=y`, `pin`, `flag` give JMPF |
| `jmpf cond, target` | cond: `!y`, `x!=y`, `pin`, `flag` |
| `wait pol src idx` | src: `gpio` (absolute pin), `pin` (IN window), `irq`, `event` (`timer`, `txempty`, `change` or 0–2) |
| `in src, n [, crc]` | src: `pins x y null tstamp isr osr`; n = 1–16 |
| `out dst, n [, crc]` | dst: `pins x y null pindirs pc isr` |
| `push [iffull] [block\|noblock] [chain]` | default `block` |
| `pull [ifempty] [block\|noblock]` | default `block` |
| `mov dst, [op]src` | dst: `pins x y flag pc isr osr pindirs`; src: `pins x y null status crc isr osr`; op prefix: `!`/`~` invert, `::` bit-reverse, `><` byte-swap |
| `set dst, v` | dst: `pins x y pindirs flag`; v = 0–31 |
| `ldx imm8`, `ldy imm8` | two in a row load a 16-bit constant, high byte first |
| `add/sub r, imm4`, `shl/shr r, imm4` | r = `x` or `y` |
| `add/sub/xor/and r, other` | e.g. `add x, y`, `and y, x` |
| `crc init`, `crc feed k`, `crc check`, `crc preset p` | p = 0–7 or `usb5 usb16 ccitt can15 smbus parity custom6 custom7` |
| `irq [set\|raise\|clear\|wait\|take] n [rel]` | `irq n` = `irq set n`; `wait` is set-wait |
| `tmr reload0`, `tmr reload1`, `tmr start imm6`, `tmr stop` | |
| `nop`, `halt`, `bkpt`, `snap`, `sync mask`, `sys op, arg` | |

### Directives

| Directive | Effect |
| --- | --- |
| `.program name` | starts a program (several per file are allowed) |
| `.side_set n [opt] [pindirs]` | n value bits; `opt` adds the enable bit, so `EXECCTRL.ss_count` = n + opt (D4). The delay field gets the remaining 4 − ss_count bits. Without `opt`, every instruction needs `side`. |
| `.wrap_target` / `.wrap` | WRAP.bottom = the next instruction / WRAP.top = the previous one. Defaults: bottom 0, top = the last instruction. |
| `.define NAME expr` | constant; before the first `.program` it applies to every program |
| `.config key=value ...` | register fields, see below |
| `.period N` | turns the timing checker on for this program |
| `.boundary` | marks the next instruction as a timing point |
| `.word expr` | a raw 16-bit word, e.g. to test traps |

`.config` keys: `push_thresh`, `pull_thresh` (1–16), `autopush`, `autopull`,
`in_shift=left|right`, `out_shift=left|right`, `chain_out` (SHIFTCTRL); `jmp_pin`
(EXECCTRL); `in_base`, `out_base`, `out_count` (PINCTRL0); `set_base`, `set_count`,
`ss_base` (PINCTRL1); `clkdiv=<float>` or `clkdiv_int`/`clkdiv_frac` (CLKDIV);
`tmr_reload0`, `tmr_reload1`, `tmr_prescale`.

### Timing checker

Each instruction takes 1 + D ticks (isa.md 4). With `.period N`:

- Timing points are the instructions marked `.boundary`, plus every instruction that blocks
  by construction: `wait`, `push`/`pull` without `noblock`, `irq wait`, `irq take` and
  `sync`. If a program has none, the wrap target is the only timing point.
- Every path from a timing point to the next one must take exactly N ticks. The end point's
  own ticks are not counted, and conditional jumps follow both ways.
- A loop that contains no timing point must take N ticks per iteration. Its first
  instruction then becomes a timing point, which checks a bit loop and the paths into and out
  of it separately.
- `halt`/`bkpt` end a path. `out pc`, `mov pc` and `.word` cannot be followed, so they are
  errors when a period is set.
- `in`/`out` with autopush/autopull, and the CRC ops, are assumed not to stall.

Errors name the first line of the path, its end, the tick count and the lines it went
through. `--timing` prints the per-instruction ticks (`B` marks a timing point) and every
checked path. With `--fclk`, it also prints the tick and period in ns and Hz for the
program's clkdiv.

## Firmware

| Program | Pins and setup (details in the file header) |
| --- | --- |
| `uart_tx.pex` | TX = side-set + OUT pin. 4 ticks per bit, so CLKDIV = fclk / (4 · baud). One byte per TX word. |
| `uart_rx.pex` | RX = IN pin + jmp_pin (G8 in `.config`). 8 ticks per bit, so CLKDIV = fclk / (8 · baud). Each RX word holds a byte in bits [15:8]. A framing error raises IRQ 0. |
| `spi_ctrl_m{0,1,2,3}.pex` | Controller. SCK = side-set, MOSI = OUT, MISO = IN. MSB first, 8 bits. TX word = byte << 8, RX byte in bits [7:0]. Host drives CS. |
| `spi_periph_m{0,1,2,3}.pex` | Peripheral. MOSI = G8, SCK = G9, CS_N = G10, MISO = G13. CLKDIV 1. Reply words = byte << 8 (0x00 if none is queued); RX byte in bits [7:0]. Any number of whole bytes per frame. |
| `i2c_target.pex` | I2C target: SDA = G0, SCL = G1, open drain. First TX word = own 7-bit address. Writes go to RX ([7:0]), reads come from TX (byte << 8); repeated START; holds SCL low while a FIFO is full/empty. CLKDIV 1; SCL phases >= 8 cycles. Watches the 8-pin `IN` window (`G0–G7`) for STOP/repeated-START, so `G2–G7` must stay quiet while active. 61 words. |
| `i2c_write.pex` | SDA = G0, SCL = G1, both open-drain. START, address, any number of data bytes, STOP; clock stretching via `wait 1 pin 1`; ACK check via `jmpf pin`; arbitration (SDA read back after every bit). A NACK raises IRQ 0, lost arbitration IRQ 1. Does not detect an already-busy bus; after arbitration loss, the host must not queue a retry until the winning controller finishes. TX words = byte << 8 \| last << 7. |
| `logic_analyzer.pex` | Watches the IN window (8 pins from `in_base`); CLKDIV 1. Each change gives two RX words: TSTAMP, then the levels in [7:0]; the first record is the starting levels. TSTAMP is 4 cycles after the pad change. 5 words. |
| `ps2_rx.pex` | PS/2 receiver (keyboard or mouse to host): CLK = G8, DATA = G9 (`in_base`). CLKDIV 1: the program waits for CLK edges, so any tick rate works. Each RX word holds one 11-bit frame in [15:5]: byte = (word >> 6) & 0xFF, start bit 5, parity bit 14 (odd), stop bit 15; the host checks them. 4 words. |
| `eth_tx.pex`, `eth_rx.pex` | 35 and 63 instructions. Generate or check a broadcast, including preamble and expected FCS. |
| `usb_fs_dev.pex`, `usb_fs_crc.pex` | Engine 1 handles the wire. Engine 0 checks received CRC-16 and length and relays long replies. The SPI service is `host/pex_usb_ep0.py`. |
| `ps2_rx_resync.pex` | `ps2_rx` plus a clock timeout: a CLK phase longer than TMR_RELOAD0 · (TMR_PRESCALE + 1) cycles (1 ms at 37 MHz in `.config`) drops the partial frame and raises IRQ 0; no timeout between frames. Same RX words. 17 words. |
| `jtag.pex` | JTAG controller: TMS = G13, TDI = G14, TCK = G15 (side-set), TDO = G8. One TCK per (TMS, TDI) pair, TDO read back every TCK; TCK = fclk / (14 · CLKDIV). TX word = 8 pairs, pair k in bits [2k+1:2k]; RX word = their 8 TDO bits in [15:8]. TAP states, IR lengths and chains are host software: `host/pex_jtag.py`. 3 words. |
| `can_crc.pex` | CRC-15/CAN of a bit string (engine with the CRC unit). TX FIFO: bit count − 1, then the bits MSB first, 16 per word; RX FIFO: the CRC. Over a whole frame up to its CRC it returns 0 when the frame is intact. 8 words. |
| `can_tx.pex` | CAN 2.0A transmitter (engine with the codec): same TX FIFO format, SOF to the end of the CRC. The codec stuffs and times the bits (CDC_CTRL 0x0731: NRZ, stuff after 5 equal, recessive idle driven); `codec eop` leaves the line recessive for the delimiters and EOF; IRQ 0 at the end. No arbitration or ACK check. 7 words. |
| `can_rx.pex` | CAN 2.0A receiver: TX FIFO = bit count − 1; the destuffed bits come back MSB first, 16 per word, the rest in the last word's low bits; IRQ 1 at the end, CDC_STAT.stuff_err on a stuff violation. CDC_SMASK 0: it starts at SOF's falling edge. 8 words. |

### SPI modes

Select the same mode at both ends of the SPI bus. All four modes use active-low
chip select. The leading edge is the first edge away from idle.

| SPI mode | Idle SCK (CPOL) | Data sampled on | Controller ticks per bit |
|---|---|---|---:|
| 0 | Low | Leading (rising) | 4 |
| 1 | Low | Trailing (falling) | 6 |
| 2 | High | Leading (falling) | 4 |
| 3 | High | Trailing (rising) | 6 |

Set the controller divider to `fclk / (ticks_per_bit * f_sck)`. Use at least
four core cycles per tick for pad and input synchronizer latency, and keep CS
high until SCK is idle. Modes 1 and 3 pause SCK at idle between bytes while
loading the next byte. For a common speed across all four peripheral variants,
allow at least 16 core cycles per SCK half-period (1.5625 MHz at 50 MHz).
The mode 0 peripheral also has coverage at higher rates. Queue each reply byte
before its first clock and drain the RX FIFO. G13 drives MISO continuously, so
use a single peripheral on that wire or buffer it externally. Restart the
peripheral at PC 0 after an aborted partial byte.

From the repo root, run `make -C test COCOTB_TEST_MODULES=test_spi_modes` for
all eight controller/peripheral cases against independent bus models. The host
SPI bridge still uses mode 0.

### I2C setup

For I2C, connect pull-ups to SDA (G0) and SCL (G1). With the engine pins
unowned and non-inverted, use the open-drain installer from the host driver:

```python
import i2c_target_config as target

pex.install_open_drain(1, target.WORDS, target.CONFIG, pins=(0, 1))
pex.send(1, [0x42])  # target's 7-bit address
```

Keep G2–G7 steady while the target is receiving. Its pin-change wait watches
all of G0–G7, so an unrelated transition while SCL is high can be mistaken for
STOP or repeated START. With `run=False`, the installer leaves the pins
unowned and the engine halted. Use the helper with `run=True` when ready
to join the bus.

The nominal clock is 50 MHz (20 ns). Use divider 6 + 64/256 for
8 MHz WS2812 ticks and PS/2 timeout prescale 49 with reload 1000 for 1 ms.
At 48 MHz use CDC_BITP 512 for low-speed USB. Recalculate from the actual board clock.

For Ethernet at 40 MHz, load either engine 1 program and preload the four words
from `host/pex_eth.py` before starting. See [pin setup and host data](../tools/timing/protocol-clocks.md).
For USB at 48 MHz, see [enumeration setup](../docs/usb_full_speed.md).


`tests/test_e2e.py` runs UART TX (decoded from the pin waveform at the right baud, including
a fractional divider), UART TX into RX through `CTRL.loopback`, SPI through loopback and
back-to-back peripheral transfers in modes 0–3, and I2C
against a bus-level target model, with ACK, NACK and clock stretching.

## In the browser

`playground/` runs `pexsim` and `pexasm` unchanged under Pyodide (they need only the standard
library). The standalone SPI scene uses the mode 0 controller. The UART-to-SPI scenes use
`uart_rx` and the selected mode's controller, with `chain_out` and no host accesses during
the transfer. The USB deadline scene measures each ACK, NAK or DATA1 from the end of the host
packet at the 20.832 ns period. Enter a timer value or edit `tmr_reload0` to see
the measured margin change. Its reference host lives in `bench/usb.py`.
The PS/2 fault scene runs both receivers against the same cut-off frame. The UART waveform
scene links TX edges to the editor; the PS/2 and USB traces identify who drives the wire.
`sh playground/build.sh` copies this directory's packages and firmware into `playground/_site`,
and the `pages` workflow publishes
it at <https://shadow30812.github.io/tt-pex-jsc/playground/> (the 3D layout viewer stays at
the root, the die tour is at `/tour/`).
Local check without a browser: `python3 playground/driver.py` from the repo root.

## Adding a protocol program

1. Write `firmware/<name>.pex`. In the header, give the pins it expects, the PIN_OWNER, PIN_OD
   and PIN_FILT settings, the CLKDIV formula and the host data format. Put the
   program-specific fields in `.config` so that `p.config` carries them.
2. If the protocol has a fixed bit time, add `.period` (and `.boundary` where the program
   legitimately waits) and assemble with `--timing` until every path reads `ok`.
3. Remember the latencies. A pin write reaches the pad 2 cycles after its tick. A pad change
   reaches the engine 2 cycles later (plus L with a filter). An engine therefore sees its own
   output 4 cycles after writing it, which matters when it samples a line it just released
   (I2C) or a loopback. Engine `pin_out` is 0 at reset, so release open-drain lines in the
   first instruction and hand the pins over (PIN_OWNER) after enabling the engine.
4. Add a test to `tests/test_e2e.py`: build the chip with `helpers.install(chip, e,
   firmware(name), ...)`, drive the pads with `chip.step(ui_in, uio_in)` (model the external
   device in Python if one is needed), and check the waveform or the FIFO data.
5. Build the image: `python -m pexasm firmware/<name>.pex -o firmware/<name>.hex`.
6. Update the protocol docs wherever the firmware is listed or explained. Include the setup,
   the test command, what the tests cover, and any limits users need to know.
