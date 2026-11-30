# 03 Engine and top level

| File | Block |
|---|---|
| `src/pex_engine.v` | One engine: decode, issue/stall/delay, ALU, shift registers, timer, IRQ, barrier, debug; contains its IMEM, FIFOs and CRC unit |
| `src/pex_imem.v` | Instruction memory wrapper, registered read (`IMPL = "FF"` now, SRAM in phase 8) |
| `src/pex_crc.v` | Serial programmable CRC unit |
| `src/pex_codec.v` | Line codec, built only with `HAS_CODEC = 1` (page [10](10_codec.md)) |
| `src/tt_um_shadow30812_pex.v` | Top level: SPI bridge, registers, engines, IRQ flags, barrier, timestamp, pins |

Spec: `docs/isa.md` sections 2–9 and 11.

---

## Theory

### What a protocol emulator engine is

A UART, SPI or I2C controller is, underneath, a sequence of "set this pin, wait this long,
sample that pin". A CPU can do this by *bit-banging*, but an ordinary CPU's timing depends on
caches, interrupts and pipelines, so the waveform jitters. A protocol engine is a tiny
processor built so that timing is exact and known in advance. The two well-known examples
are the RP2040's PIO state machines (very small, no ALU) and TI's PRU cores (full 32-bit RISC
cores with direct pin access). PEX sits between them: PIO-like engines with a 16-bit ALU, a
timer and a CRC unit (plan section 3.2).

### Ticks, delays and determinism

Each engine has a clock divider producing *ticks* (02, fractional divider). On a tick the
engine either counts down a delay or attempts its current instruction. An instruction that
does not block takes exactly **1 + D ticks**, where D is a 0–15 delay encoded in the
instruction. There is no pipeline, cache or interrupt to disturb this, so the number of ticks
between any two instructions can be added up by the assembler. That is what makes the static
timing checker possible (isa.md 7.6).

### Blocking

Some instructions wait for something: `wait` for a pin or flag, `pull` for data from the host,
`push` for space in the RX FIFO. While blocked, the engine retries on every tick and the PC
holds. It completes on the first tick its condition is true, so a program's timing is exact
*relative to the event it waited for*. That is how a receiver locks onto a start bit.

### Side-set

Most protocols change a clock pin and a data pin together: SPI drops SCK while it sets MOSI.
*Side-set* (from PIO) puts a few pin bits in every instruction's D/S field, applied when the
instruction issues, alongside whatever the instruction itself does. A clock can then be
generated with no instructions of its own. `.side_set 1 opt` reserves one value bit plus an
enable bit, leaving two bits of delay.

### Shift registers, autopush and autopull

Data moves between the host and the pins through two 16-bit shift registers. OUT shifts bits
from the OSR to pins; IN shifts bits from pins into the ISR. PULL refills the OSR from the TX
FIFO and PUSH empties the ISR into the RX FIFO. With *autopull* / *autopush*, the refill and
empty happen automatically when a bit count crosses a threshold, so a tight loop needs no PULL
or PUSH instructions at all. The SPI controller program in isa.md 7.5 is three instructions
for this reason.

### Wrap

When the PC reaches `wrap_top` it goes to `wrap_bottom` for free, so a loop body needs no
jump instruction. Combined with side-set and autopull, a full SPI bit is three instructions
and four ticks.

### Timer, IRQ flags, barrier

- The **timer** counts down in real time (cycles with a prescaler, isa.md D11). A `wait`
  that is still blocked when the timer expires gives up with FLAG = 1: that is a timeout.
- **IRQ flags** are 8 shared bits. Engines set, clear, wait on and "take" them to hand off
  work, and the host sees all 8 (IRQ_EN selects which drive the interrupt pin).
- **SYNC barrier**: `sync m` blocks until every engine in mask m has reached its own `sync`,
  then they all continue. A capture engine and a stimulus engine can start on the same cycle.

### CRC as polynomial division

A CRC treats the message as a polynomial over GF(2) (bits are coefficients, addition is XOR)
and computes the remainder after dividing by a generator polynomial. In hardware this is a
shift register with XOR feedback (an LFSR): for each message bit, shift left and, if the bit
shifted out XOR the incoming bit is 1, XOR in the polynomial. Parameters differ per protocol:
width W, polynomial, initial value, whether the result is bit-reversed (*refout*) and a final
XOR. If you run the receiver's LFSR over the data *and* the transmitted CRC, it always ends
in the same constant, the **residue**, whatever the data. That is how `crc check` verifies a
packet in one instruction. Parity is just W = 1 with polynomial x + 1. The presets' check
values and residues were confirmed by script against the published catalogue values (isa.md
11).

### Traps and debug

Reserved encodings (and codec instructions when the codec is not built, `HAS_CODEC = 0`) *trap*: the engine halts with its
PC on the bad instruction and sets a STATUS bit, rather than doing something undefined.
Halt, single-step and a PC breakpoint are in the DBG register. After fabrication these are
the only way to see what an engine is doing.

---

## How the RTL implements it

Every cycle, combinationally:

```
attempt = tick & running & (delay == 0)
bp_hit  = attempt & breakpoint at PC & not just resumed from it & first attempt
trap    = attempt & !bp_hit & illegal(IR)
exec    = attempt & !bp_hit & !illegal(IR)
retire  = exec & !blocked(IR)
```

One big `always @(*)` block computes, for the instruction in IR, every next-state value *as if
it retires* plus its blocking condition. Effects are then applied at the clock edge only when
`retire` is true. Side effects outside the engine (FIFO pops and pushes, CRC feeds, IRQ set and
clear) are gated by `retire` too, so a blocked OUT never pops the FIFO. The one exception is
`irq` set-wait, which sets its flag on its first, failing attempt (isa.md 5.13). Side-set is
applied on the first attempt (`exec & !stalled`) and overrides the instruction's own pin write
to the same pin.

The IMEM has a registered read addressed with the *next* PC, so the memory output is always
IMEM[PC] and a jump costs nothing. The same timing works for flip-flops and for an SRAM macro.

### Design choices

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| Single-cycle "attempt" with all effects at the edge | Multi-cycle FSM per instruction | 1 + D timing falls out directly; easy to compare with the model | One long combinational path (decode → condition → next PC → IMEM address), checked in hardening |
| IMEM read addressed by next PC | Fetch stage | Jumps and wraps are free (isa.md 4) | That long path ends at the memory address input |
| FIFOs and CRC inside the engine | Shared blocks | Each engine is self-contained; N_ENGINES is a parameter | Area per engine |
| Gating side effects by `retire` in one place | Gating in each opcode | Hard to forget a case | Signals computed then discarded |
| Window writes via 24-bit rotates | Per-pin loops | Small and regular | Rotators cost some muxes |
| Chain push has priority over host TX writes to the same FIFO | Arbitration with back-pressure | Simple; documented limitation: don't host-write a TX FIFO that is fed by a chain | Host write lost if it collides |

### Size

Generic Yosys synthesis (no PDK cells): 24,839 cells for the core build (2 engines, 64-word
flip-flop IMEMs, CRC), of which about 2,300 are flip-flops, mostly the two IMEMs. The real IHP
area and timing come from the hardening run (page 06).

---

## Tests so far

| Test | What it shows |
|---|---|
| `test/test.py::test_project` (chip level, also run at gate level) | Over the real SPI bridge: ID register, status byte, no pad driven before PIN_OWNER is written; loads the plan's UART TX program into engine 0, configures it, sends `PEX!\x00\xff\x55` through the TX FIFO with flow control; an independent UART receiver (`cocotbext-uart`) decodes exactly those bytes at 1 Mbaud |
| `test/test.py::test_spi_controller` | Engine 1 runs the SPI controller firmware against `cocotbext-spi`'s loopback target ([05](05_verification.md#l4-spi-controller-against-an-independent-target)) |
| `test/test.py::test_i2c_write` | Engine 0 runs the I2C write firmware on an open-drain bus against `cocotbext-i2c`: ACK and NACK ([05](05_verification.md#l4-i2c-write-against-an-independent-target)) |

The UART program, hand-assembled (isa.md 5):

| Addr | Word | Assembly |
|---|---|---|
| 0 | 0x5CA0 | `pull block side 1` |
| 1 | 0x7B27 | `set x, 7 side 0 [3]` (start bit, 4 ticks) |
| 2 | 0x4201 | `out pins, 1 [2]` |
| 3 | 0x0082 | `jmp x--, 2` (3 + 1 = 4 ticks per bit) |
| 4 | 0xFF00 | `nop side 1 [3]` (stop bit) |

Engine registers: WRAP 4 → 0, EXECCTRL 0x000A (2 side-set bits incl. enable, optional),
SHIFTCTRL out_right + pull_thresh 8, PINCTRL0 OUT window G13 × 1, PINCTRL1 side-set base G13,
CLKDIV = f_clk / (4 × baud).

The two bugs this test found were both in the test, not the RTL: `cocotbext-uart`'s
`read(n)` returns as soon as one byte is queued, and pushing more words than the 4-deep
FIFO can hold drops them (the status byte's err bit says so). The host driver now has a
flow-controlled `send()`.

### Reproduce

```bash
. ./env.sh
cd test && make            # TESTS=3 PASS=3, "UART received b'PEX!\x00\xffU'", "SPI sent ..."
```

## Next

- Directed per-instruction tests and random lockstep against the independent golden model
  (`sw/pexsim`, being written from the spec alone), then SPI and I2C against their
  third-party models (page 05).
- First hardening run in CI (page 06).
