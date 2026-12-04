# PEX in four pages

This is the short version. The full write-up, with a waveform figure for every protocol and
the reasons behind each choice, is [writeup.md](writeup.md). Every number below comes from
it or from the page it links to, and each has a command that reproduces it.

## What it is

PEX is a Tiny Tapeout chip (IHP SG13CMOS5L, 8x4 tiles, 37 MHz) that speaks other chips'
protocols. It has two small I/O processors, called engines, whose timing is exact to the
clock cycle. A host microcontroller loads their programs over SPI after power-up, so each
protocol is a firmware file of a few instructions, not fixed logic. Fifteen protocols and a
logic analyzer run on it today.

## Three things worth checking

**1. A protocol it was not designed for, on the frozen chip.** With the RTL frozen, a
protocol was picked at random from a list of six, by a rule written down beforehand. It was
NEC infrared. It was written as firmware only in about 20 minutes, including the 38 kHz
carrier, and it passes 12 model tests and a chip test on every build
([case_study.md](case_study.md)). PS/2 and JTAG were added the same way later.

**2. The engines do the work that has a deadline.** PEX starts from the RP2040's PIO and
adds what a PIO hands back to the CPU: a CRC unit, a line codec (NRZI, Manchester, bit
stuffing, SYNC hunt), a timer that any WAIT can time out on, engine-to-engine FIFO chaining,
16-bit constants, an ALU and a cycle counter. The host sits behind a slow SPI link, so this
matters:

- **A USB low-speed device** answers ACK, NAK or DATA in 2.754–3.645 bit times in the 27 ns
  RTL test (USB allows 2 to 7.5), with the CRC-16 checked on chip. Engine 1 uses the codec and engine 0
  the CRC unit (59 + 22 instructions).
- **A UART-to-SPI bridge** runs in modes 0–3 with 0 host frames during transfer: the two
  unchanged programs, chained.
- **A logic analyzer in 5 instructions** records every change on 8 pins with a time stamp
  exact to the cycle.
- **A PS/2 receiver** recovers from a cut-off frame through its timer (17 instructions).

The README compares PEX with a PIO side by side:
[What PEX does that a PIO cannot](../README.md#what-pex-does-that-a-pio-cannot).

**3. The design and its checks were kept apart.** The golden model was written from `docs/`
only, in a session that never saw the RTL. Random lockstep ran the RTL against it over 45.2
million retired instructions. It found 5 RTL bugs and 5 gaps in the spec that one author
writing both sides would have filled the same way and never noticed.

## On the pins

| Protocol | Notes |
|---|---|
| UART TX/RX | 5 instructions to send a frame; +-3 % baud tolerance on receive |
| SPI controller and peripheral | modes 0–3, MSB first, 8-bit words; the controller drives SCK with side-set |
| I2C controller and target | open drain, repeated START, clock stretching, glitch filter, two controllers in arbitration (no busy-bus detection) |
| USB low speed | TX/RX, and a device answering within the turnaround time (no real-PC enumeration) |
| NEC infrared | TX with its own carrier, RX tolerant to -20 % to +25 % timing |
| WS2812, DHT22, TM1637, HD44780, SDI-12, Wiegand | each against a model built from its datasheet's timing windows |
| JTAG, PS/2 | TAP chains of up to three; PS/2 with resynchronisation (model tests) |
| CAN 2.0A | 1 Mbit/s frames: CRC-15 in engine 0, stuffing and bit timing in engine 1's codec (no arbitration or ACK check) |

Each one is checked against a model nobody on the project wrote (cocotbext bus models) or one
written from the standard before the firmware.

## The chip

Each engine has a 64-word program memory (an IHP SRAM macro), 4-word FIFOs each way, X/Y
registers, shift registers with autopush and autopull, a timer, 8 IRQ flags shared by both
engines and the host, a `sync` barrier, and debug (halt, single step, breakpoint, traps).
Every instruction takes 1 + D ticks, so the assembler can print the timing of each one.
No pad is driven until the host gives it an owner, and a formal proof shows it.

| Layout (submitted build) | |
|---|---|
| Area | 8x4 tiles, 1724 x 711 um, 33.5 % utilisation |
| Timing | 37 MHz, setup +1.43 ns at the slow corner, hold +0.109 ns |
| Sign-off | DRC, LVS and antenna clean; precheck passes; gate-level tests 30/30 |

Three problems shaped it. Flip-flop program memories made routing too slow for GitHub's job
limit, so they became SRAM macros. Metal3 is the only free horizontal layer, so the macros
went to the bottom corners, which raised setup slack from +0.32 to +1.43 ns. Four engines did
not fit, and neither did the codec in both engines: it is in engine 1 only.

## Verification

| Method | Result |
|---|---|
| Independent golden model, random lockstep against the RTL | 45.2 M instructions, 8687 seeds, clean; 5 RTL bugs and 5 spec gaps found on the way |
| Formal (SymbiYosys) | 17 k-induction properties (FIFOs, pins, divider, host bridge, issue timing); a BMC checker of every register instruction against the ISA |
| Protocol tests | 30 default chip tests (RTL and gate level), 8 separate SPI mode tests and 3 extra bridge modes (RTL), 564 software tests |
| Coverage (Verilator) | 78.9 % of lines and branches |
| Mutation testing | 28 of the 29 mutants that can fail are caught; the survivors are listed with reasons |

Details: [verification.md](verification.md).

## How AI was used

One person built PEX with an AI assistant (Claude Code). The danger with AI-written hardware
is a design and its tests that agree because one mind wrote both, so the method kept them
apart: the spec was the only channel between the RTL and the model, and protocols were
checked against models nobody on the project wrote. Every claim has a command.
[ai_use.md](ai_use.md) explains the method and the AI's mistakes along with what
caught each one.

## Limits

Two engines at 37 MHz, 64 instructions each. Bit rates go up to a few MHz, so USB full speed
and 10BASE-T are out of reach. The host has to load the programs after every reset. The chip
is not on silicon yet; the bring-up plan is [bringup.md](bringup.md).

## Try it

- **In the browser:** the [playground](https://shadow30812.github.io/tt-pex-jsc/playground/)
  runs the golden model and assembler. Edit a firmware file, run it, and look at the pins.
  The USB scene marks each reply against the deadline. The UART-to-SPI scene lets you
  change the SPI mode while leaving the UART setup alone. Watch PS/2 recover after a cut-off
  frame, or select a UART TX edge to see the instruction that drove it.
- **The layout:** the [die tour](https://shadow30812.github.io/tt-pex-jsc/tour/) scrolls
  through the hardened chip in 3D, from the metal layers down to one transistor, and follows
  the slowest timing path and a CAN frame across the die.
- **Locally:** after the setup in the [README](../README.md#running-the-tests), these run
  the chip tests and the model tests:

```bash
make -C test
cd sw && ../pex/bin/python -m pytest -q tests
```
