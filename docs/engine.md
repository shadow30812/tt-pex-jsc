# The engine

| File | Block |
|---|---|
| `src/pex_engine.v` | One engine: decode, issue/stall/delay, ALU, shift registers, timer, IRQ, barrier, debug; contains its IMEM, FIFOs and CRC unit |
| `src/pex_imem.v` | Instruction memory wrapper, registered read (`IMPL = "SRAM"` on the chip, `"FF"` in simulation builds; [sram.md](sram.md)) |
| `src/pex_crc.v` | Serial programmable CRC unit |
| `src/pex_codec.v` | Line codec, built only with `HAS_CODEC = 1` ([codec.md](codec.md)) |
| `src/tt_um_shadow30812_pex.v` | Top level: SPI bridge, registers, engines, IRQ flags, barrier, timestamp, pins |

Spec: `docs/isa.md` sections 2–9 and 11.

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
area and timing come from the hardening run ([hardening.md](hardening.md)).

---

## First chip tests

| Test | What it shows |
|---|---|
| `test/test.py::test_project` (chip level, also run at gate level) | Over the real SPI bridge: ID register, status byte, no pad driven before PIN_OWNER is written; loads a hand-assembled UART TX program into engine 0, configures it, sends `PEX!\x00\xff\x55` through the TX FIFO with flow control; an independent UART receiver (`cocotbext-uart`) decodes exactly those bytes at 1 Mbaud |
| `test/test.py::test_spi_controller` | Engine 1 runs the SPI controller firmware against `cocotbext-spi`'s loopback target ([tests](tests.md#l4-spi-controller-against-an-independent-target)) |
| `test/test.py::test_i2c_write` | Engine 0 runs the I2C write firmware on an open-drain bus against `cocotbext-i2c`: ACK and NACK ([tests](tests.md#l4-i2c-write-against-an-independent-target)) |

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
make -C test SRAM=yes CODEC1=yes   # all baseline chip tests; the log shows "UART received b'PEX!\x00\xffU'", "SPI sent ..."
```
