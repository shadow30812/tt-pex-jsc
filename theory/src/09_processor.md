# Processors and the PEX engine
<!-- summary: What a processor is in hardware terms, instruction sets and encodings, why ordinary CPUs cannot bit-bang with exact timing, the PIO idea, and a full tour of a PEX engine: ticks, delays, blocking, side-set, shift registers, FIFOs, the pin subsystem, the host link, the assembler and the golden model. -->

PEX's job is to produce pin waveforms with exact timing, but to be told *which* waveforms
after the chip is made. Fixed logic gives the timing; a processor gives the flexibility. This
chapter builds up the idea of a processor from the state machines of chapter 3, then walks
through the specific processor PEX contains.

## A processor is a state machine that reads its next step

Chapter 3's UART state machine has its behaviour fixed in its next-state logic. A
**processor** moves that behaviour into a memory: each step is an **instruction**, a binary
word that the hardware **decodes** into control signals. The state machine is now generic,
and changing the program changes the behaviour.

The minimal processor:

| Part | Role |
|---|---|
| **Program counter** (PC) | Address of the current instruction |
| **Instruction memory** | Holds the program |
| **Decoder** | Turns the instruction's bits into control signals (combinational, chapter 3) |
| **Registers** | A few words of fast storage for operands and results |
| **Datapath** | ALU, shifters, multiplexers that move and compute data |
| **Next-PC logic** | PC + 1, or a jump target |

Each cycle it **fetches** the instruction at PC, **decodes** it, **executes** it (updates
registers, memory or pins) and chooses the next PC.

## Instruction sets and encodings

An **instruction set architecture** (ISA) is the contract between hardware and software: the
list of instructions, what each does, its binary **encoding**, and the visible state
(registers, flags). Software (an assembler, a compiler, a model) is written against the ISA,
not the RTL.

An encoding divides each instruction word into **fields**:

```
 15    12 11      8 7                 0
+--------+---------+-------------------+
| opcode |  D / S  |      operand      |     the PEX format: every instruction is 16 bits
+--------+---------+-------------------+
```

The **opcode** selects the instruction; the **operand** bits mean different things per opcode
(a register, an address, an immediate value). Fixed-width encodings make decoding simple and
fast, which matters in chapter 4's terms: the decoder is on the critical path.

An **assembler** translates human-readable **assembly language** (`set x, 7`) into those words,
resolving **labels** (named addresses) for jumps. It usually works in **two passes**: the first
assigns an address to every label, the second encodes instructions that refer to them.

## Why ordinary CPUs jitter

A microcontroller can **bit-bang** a protocol: toggle a pin from software, wait, toggle again.
The trouble is timing:

- **interrupts** stop the program at random moments;
- **pipelines** and **branch prediction** make an instruction's cycle count depend on what came
  before;
- **caches** and **flash wait states** make memory access time vary;
- the compiler decides how many instructions a loop takes.

The result is **jitter**: edges that land a few cycles early or late. For a slow UART that may
be fine; for SPI at several MHz, WS2812 LEDs (±150 ns windows) or USB it is not.

## The PIO idea

The RP2040 microcontroller solved this with **PIO** (programmable I/O): several tiny state
machines next to the pins, each with a 32-instruction memory, an instruction set made only of
pin and FIFO operations, and the rule that **every instruction takes exactly one cycle plus an
encoded delay**. No interrupts, no caches, no pipeline. The software writer can count cycles
on paper and be right.

PEX's engines follow the same model and extend it with a 16-bit ALU, a timer, CRC and line
coding helpers, a debug unit, and explicit pin ownership.

## The PEX engine

PEX has two identical **engines**. Each has:

| State | Size | Purpose |
|---|---|---|
| PC | 6 bits | Index into the engine's own 64-word IMEM |
| X, Y | 16 bits each | Scratch registers, loop counters, ALU operands |
| ISR, OSR | 16 bits each | Input and output **shift registers** |
| FLAG | 1 bit | Condition bit: set when an ALU result is zero, or by SET/MOV |
| delay | 4 bits | Remaining delay ticks |
| pin_out, pin_dir | 24 bits each | What this engine drives on each pin, and in which direction |
| timer | 16 bits | Count-down timer with prescaler |
| TX FIFO, RX FIFO | 4 × 16 bits each | Host to engine, engine to host |

Shared between engines: 8 **IRQ flags**, a free-running timestamp, and a barrier for starting
engines together.

### Ticks and the 1 + D rule

Each engine has its own fractional divider (chapter 3), which produces **ticks**. On every
tick the engine does exactly one of two things:

1. if `delay > 0`, count it down and do nothing else;
2. otherwise **attempt** the current instruction. If it completes (**retires**), its effects
   happen and `delay` is loaded with the instruction's D field.

So an instruction that does not wait takes **exactly 1 + D ticks**, D from 0 to 15. Jumps cost
nothing extra. There is no pipeline, no cache and no interrupt. The number of ticks between any
two points of a program can be added up by the assembler.

> **In PEX** The program memory has a registered read (chapter 8). The engine drives the read
> address with its *next* PC, so the instruction register always holds the instruction at PC
> without a wasted cycle (`src/pex_imem.v`). Decision D2 in `docs/isa.md` fixes the divider's
> exact tick pattern.

### Blocking

Some instructions **block**: they wait for something. `WAIT` waits for a pin level, a pin
change, an IRQ flag or the timer; `PULL` waits for data in the TX FIFO; `PUSH` waits for room in
the RX FIFO. While blocked the PC holds and the engine retries every tick. It retires on the
first tick its condition is true. Timing is then exact **relative to the event**: a UART
receiver that waits for the falling start-bit edge knows that the middle of the first data bit
is exactly 1.5 bit times later.

### Side-set

Many protocols change two pins at once, for example SPI lowers SCK while setting MOSI. **Side-set**
reserves some D/S bits in *every* instruction to drive a few pins as the instruction issues,
on top of whatever the instruction does. A clock line then costs no instructions of its own.

The `EXECCTRL` register chooses how many D/S bits are side-set (0 to 4); the rest are delay.
With **optional** side-set, the top bit is an enable, so an instruction without `side` leaves
the pin alone.

### Shift registers, autopull and autopush

Data travels through the 16-bit shift registers:

- `OUT pins, n` shifts n bits out of the OSR onto pins; `PULL` refills the OSR from the TX FIFO;
- `IN pins, n` shifts n pin bits into the ISR; `PUSH` sends the ISR to the RX FIFO.

With **autopull**, OUT refills the OSR by itself when it runs dry (after a threshold number
of bits); with **autopush**, IN pushes the ISR when it is full. A transmit loop then needs no
`PULL` at all, and if the FIFO is empty the OUT simply blocks.

### Wrap

`.wrap_target` and `.wrap` in assembly set the `WRAP` register: when PC reaches `WRAP.top`
the next PC is `WRAP.bottom`, at no cost. A loop needs no jump instruction at its end.

### Instruction set

16 opcodes, one per value of the top 4 bits:

| Op | Mnemonic | Does | Blocks when |
|---|---|---|---|
| 0, 1 | JMP, JMPF | Jump always or on a condition: X/Y zero (with decrement), X != Y, a pin, FLAG | never |
| 2 | WAIT | Wait for a pin, pin change, IRQ flag, timer or FIFO | condition not met |
| 3, 4 | IN, OUT | Shift bits between pins/registers and ISR/OSR | autopush or autopull cannot proceed |
| 5 | PUSH, PULL | Move ISR to RX FIFO, or TX FIFO to OSR | FIFO full / empty (if blocking) |
| 6 | MOV | Copy between pins and registers, with invert, bit-reverse or byte-swap | CRC result not ready |
| 7 | SET | Write a 5-bit immediate to pins, pindirs, X or Y | never |
| 8, 9 | LDX, LDY | Load 8 bits of a 16-bit constant | never |
| A | ALU | Add, subtract, XOR, AND, shift; FLAG = (result is zero) | never |
| B | CRC | Configure or feed the CRC unit | queue full |
| C | IRQ | Set, clear or wait on a shared flag | wait mode |
| D | TMR | Start, stop or load the timer | never |
| E | CODEC | Line codec control (codec builds) | — |
| F | SYS | nop, halt, breakpoint, pin snapshot, barrier | barrier |

Every unused encoding **traps**: the engine halts with the PC on the bad instruction and sets a
status bit, rather than doing something undefined.

### A program, word by word

The UART transmitter from `sw/firmware/uart_tx.pex`, assembled with
`python -m pexasm firmware/uart_tx.pex --timing`:

```
.program uart_tx
.side_set 1 opt                   ; side-set pin = TX
.config pull_thresh=8 out_shift=right
.wrap_target
        pull  block      side 1        ; line idles high until a byte arrives
        set   x, 7       side 0 [3]    ; start bit: 4 ticks low
bit:    out   pins, 1           [2]    ; data bit, LSB first: 3 ticks ...
        jmp   x--, bit                 ; ... + 1 tick = 4 ticks per bit
        nop              side 1 [3]    ; stop bit
.wrap
```

| Addr | Word | Ticks | What happens |
|---|---|---|---|
| 0 | `5CA0` | 1, **blocks** | Wait for a byte; line held high (idle) by side-set |
| 1 | `7B27` | 4 | Start bit: side-set low, X = 7, delay 3 |
| 2 | `4201` | 3 | Shift one bit to TX, delay 2 |
| 3 | `0082` | 1 | If X-- ≠ 0 jump to `bit`: 3 + 1 = 4 ticks per bit |
| 4 | `FF00` | 4 | Stop bit: side-set high, delay 3; wrap to 0 |

Decoding `7B27`: opcode `7` (SET); D/S `B` = `1011`: side-set enable 1, side-set value 0,
delay `11` = 3; operand `27`: destination `001` (X), data `00111` (7). Every bit time is
exactly 4 ticks, so the engine's divider is set to fclk / (4 × baud).

### The pin subsystem

Both engines and the host can drive any of the 24 pins, so something must decide who wins.
PEX gives each pin an **owner**, set by the host in `PIN_OWNER`: nobody, host GPIO, engine 0 or
engine 1. Only the owner's value reaches the pad. After each pin's owner logic come an optional
inversion (`PIN_INV`), **open-drain** mode on the bidirectional pins (`PIN_OD`, drive only 0,
chapter 14), and one output register.

At reset every owner is "nobody", so **no pad is driven until the host assigns it**. A wrong
program cannot fight an external device before the host has handed the pin over. This is
formal property F-RST-1 (chapter 13).

### The host link

The host talks to PEX over SPI (mode 0, SCK ≤ fclk/8, chapter 5). Each transaction is one
frame: CS_N low, a command byte, a payload, CS_N high. The first byte PEX returns on MISO is a
status byte.

| Command | Meaning |
|---|---|
| `0x00` | Read registers from an address (auto-increment) |
| `0x40` | Write registers |
| `0x80 + e·16` | Load engine e's program memory from an address |
| `0xC0 + e·16` | Push words into engine e's TX FIFO |
| `0xC8 + e·16` | Pop words from engine e's RX FIFO |

Registers configure each engine (divider, wrap, side-set, pin bases, shift control) and the
chip (enable, restart, status, IRQs, GPIO, pin owners). A word takes effect only when its 16th
bit arrives, so an aborted frame never half-writes anything.

> **In PEX** `src/pex_host_spi.v` is the bridge; `docs/regs.md` lists every register;
> `sw/host/pex_host.py` is the host driver.

### Debug

The host can **halt** an engine, **single-step** it, set a **breakpoint** address, and read its
state. An engine that hits a reserved encoding **traps** and halts. These turn a silent
misbehaving program into something the host can inspect.

## Hardware helpers

Some per-bit work cannot be done by instructions at protocol speed, so two blocks help:

- the **CRC unit** (engine 0) updates a checksum as bits pass through IN and OUT (chapter 15);
- the **line codec** (engine 1) does NRZI, bit stuffing, Manchester and clock recovery for
  USB-style links (chapter 15).

They are optional per engine (`HAS_CRC`, `HAS_CODEC`, chapter 3) because both in both engines
did not fit (chapter 6).

## The golden model

A **golden model** is a second implementation of the same specification, written in an
ordinary programming language, that is trusted as the reference. For a processor it is an
**instruction-set simulator** (ISS): it executes programs instruction by instruction and
reports the state after each.

> **In PEX** `sw/pexsim` is a cycle-exact Python model of the whole chip: engines, FIFOs, pins,
> host SPI, CRC and codec. It was written from `docs/isa.md` and `docs/regs.yaml` only, by a
> session that never saw the RTL, so that a misunderstanding in the RTL would show up as a
> disagreement instead of being copied. Chapter 10 explains why that matters, and how the
> model is compared with the RTL every cycle.

## Summary

- A processor is a generic state machine whose behaviour comes from instructions in memory;
  the ISA is the contract between hardware and software.
- Ordinary CPUs jitter; PIO-style engines do not, because every instruction takes exactly
  1 + D ticks and only explicit waits block.
- A PEX engine has X, Y, shift registers with autopull/autopush, FIFOs, side-set, wrap, a timer
  and IRQ flags, in 16 opcodes of 16 bits.
- Pins have owners, all "nobody" at reset; the host configures everything over SPI.
- `pexasm` assembles programs and prints their timing; `pexsim` is the independent golden model.

Next: [Verification fundamentals](10_verification.md).
