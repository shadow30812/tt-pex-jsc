<!---
This file is used to generate the project datasheet.
-->

## How it works

PEX is a protocol emulator: small programmable I/O engines that toggle and sample pins with
cycle-exact timing, so UART, SPI, I2C and protocols nobody planned for are implemented in
firmware rather than fixed logic. Each engine runs a 16-bit instruction set (shift registers,
a small ALU, a timer, waits on pins and flags, side-set, FIFOs to the host and a serial CRC
unit). Every instruction takes 1 + D ticks, so a program's timing is known when it is
assembled. Each engine's 64-word program memory is an IHP SRAM macro (`RM_IHPSG13_1P_64x16_c2`).
Engine 1 also has a line codec (NRZ/NRZI/Manchester, bit stuffing, sync hunt, clock recovery,
differential pairs): with it, engine 1 sends and receives USB low-speed packets. Engine 0 has a
CRC unit (presets for CRC-5/16 USB, CCITT, CAN, SMBus and custom polynomials) instead.

A host microcontroller talks to the chip over a mode-0 SPI link on `ui[2:0]` / `uo[0]`. It
loads each engine's program, writes the engine and pin configuration, and moves data through
per-engine FIFOs. `uo[1]` is an interrupt line. Each FIFO holds 4 words, so the host must
empty an RX FIFO at least as fast as data arrives, or wait for the interrupt line. The 24 protocol pins G0–G23 are `uio[7:0]`
(bidirectional, open-drain capable), `ui[7:3]` (inputs), `uo[7:2]` (outputs) and five
virtual pins inside the chip. A pin is driven only by the engine (or host GPIO register) that
owns it.

Full specification: `docs/isa.md` and `docs/regs.md` in the repository.

## How to test

1. Clock at 37 MHz or slower (the hardened build meets timing at 37 MHz; protocol dividers are set from the actual clock, see the ISA timing rules), reset.
2. Over SPI (SCK at most fclk/8): read register 0x00, which returns 0x5045.
3. Load the UART transmitter example into engine 0, configure it, set G13's owner to engine 0
   and write bytes to engine 0's TX FIFO: they appear as 8N1 serial data on `uo[2]`.

The cocotb test `test/test.py` does exactly this.

## External hardware

A host with SPI (the demo board's RP2350 or any microcontroller). Protocol-specific parts go
on Pmods: pull-up resistors for I2C, a USB-UART adapter for UART tests.
