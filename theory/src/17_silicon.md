# From GDS to silicon
<!-- summary: What happens after tape-out: assembly of the shuttle die, mask making, wafer fabrication, dicing, packaging and the demo board; then bring-up, the step-by-step method for testing a new chip, with PEX's plan from the first SPI read to real LEDs and remote controls. -->

Chapter 7 ended with a GDS that passes every check. This chapter follows it to a working part on
your desk, and explains how to test a chip nobody has ever powered before.

## After the submission

For Tiny Tapeout the sequence is:

1. **Submission**: the project's GitHub repository and green `gds` run are registered for a shuttle.
2. **Assembly**: TT combines all projects' GDS files with the shared mux, controller and pad ring
   into one die layout, and runs full-chip checks (DRC, LVS) on the whole thing.
3. **Tape-out**: the combined GDS goes to the foundry (IHP), together with other customers' designs on
   the same multi-project wafer (chapter 2).
4. **Mask making**: one mask per lithography layer, written from the GDS.
5. **Fabrication**: the wafer goes through hundreds of process steps (chapter 1: implants,
   gate oxide, polysilicon, contacts, metals, passivation). This takes months.
6. **Dicing**: the wafer is cut into individual dies.
7. **Packaging**: each die is attached to a package, and fine wires (**wire bonds**) connect its pads to
   the package pins; the package is sealed.
8. **Board assembly**: TT solders the packaged chip onto a carrier board that plugs into the demo board
   (chapter 2).

> **In PEX** The competition plans to tape out about four winning designs on the March 2027
> CMOS5L shuttle, so a PEX chip, if selected, would arrive months after that. Physically the
> project is about 1.7 × 0.7 mm of a shared die; the whole thing on its demo board fits in a hand.

## What can go wrong in silicon that was not caught before

Even a fully verified design can surprise. The usual categories:

| Problem | Example | How you would see it |
|---|---|---|
| **Manufacturing defects** | A particle shorts two wires on one die | One chip fails, others work |
| **Process variation** | This wafer's transistors are on the slow side | Lower maximum clock than typical; still within the slow corner if signoff was right |
| **Environment** | Supply noise from the board, long jumper wires ringing | Glitches on inputs, especially open-drain lines |
| **Interfaces** | Wrong pin assignment between board and chip | Nothing responds |
| **Design bugs** | A corner case no test hit | A specific operation misbehaves |

**Production testing** of commercial chips (scan chains, built-in self-test, automatic test pattern
generation) catches manufacturing defects in the factory. PEX has no scan chain or production test of
its own, so bring-up has to tell a defect from a design bug.

## Bring-up

**Bring-up** is the process of getting a new chip working for the first time. The method is to test
**one thing per step, from the simplest to the most complex**, so a failure points to a single cause:

1. Power and clock: does the chip draw sensible current, does the clock reach it?
2. The simplest possible communication: read an ID register.
3. Registers: write and read back.
4. Pins one at a time, both directions, with nothing else running.
5. Memories: load and read back.
6. Internal self-tests that need no external wiring.
7. Speed: find the real maximum clock.
8. Real external devices, one protocol at a time.

At every step, compare with the **simulation of the same thing**: a logic analyser capture of the chip
next to the simulated waveform of the same test shows exactly where they diverge.

> **In PEX** `docs/bringup.md` follows this order on the demo board:
>
> | Step | Check |
> |---|---|
> | 1–2 | The demo board's RP2350 selects PEX, clocks it, and reads ID `0x5045` and the status byte over SPI |
> | 3 | Registers stick; the timestamp counter moves |
> | 4 | Every pad, driven by the host as plain GPIO (no engine involved) |
> | 5 | Program load and single-stepping against the assembler listing |
> | 6 | UART loopback between the two engines through `CTRL.loopback`, no wiring |
> | 7 | Clock sweep from 10 to 45 MHz; 37 MHz is the signed-off speed |
> | 8 | Real parts: USB-UART adapter, SPI flash (JEDEC ID), I2C EEPROM, IR LED and TSOP38238 receiver with a TV remote, USB low speed, WS2812 LEDs through a 74AHCT125 level shifter |
>
> The host software (`sw/host/pex_host.py`, `sw/host/board_tt.py`) has been tested only against the
> golden model so far, so step 1 starts by checking the board SDK's names.

## Why the design helps bring-up

Several PEX features exist partly to make this stage safe and debuggable:

- **No pad driven until the host assigns it** (F-RST-1): a mistake cannot fight an external part.
- **Halt, single-step, breakpoints and traps** (chapter 9): a misbehaving program can be inspected.
- **Loopback**: engines can be tested with no wiring at all.
- **Host GPIO ownership**: every pad can be tested without any engine.
- **A golden model**: any surprising behaviour can be reproduced in `pexsim` with the same program and
  compared cycle by cycle.

## Summary

- After tape-out come shuttle assembly, masks, months of fabrication, dicing, packaging and a board.
- Silicon can still fail through defects, variation, environment, interfaces or design bugs.
- Bring-up tests one thing per step, simplest first, and compares every result with simulation.
- PEX's bring-up plan goes from an ID read to real LEDs and remote controls, and its reset-safe pins,
  debug unit, loopback and golden model are there to make that path short.

Next: [Reading the reports](18_reports.md).
