<!---
This file is used to generate the project datasheet.
-->

## How it works

PEX is a protocol emulator: small programmable I/O engines that toggle and sample pins with
cycle-exact timing, so UART, SPI, I2C and protocols nobody planned for are implemented in
firmware rather than fixed logic. Each engine runs a 16-bit instruction set with shift registers,
a small ALU, a timer, waits on pins and flags, side-set, and FIFOs to the host. An
instruction takes 1 + D ticks when it runs without stalling, so fixed instruction
sequences have predictable timing. Each engine's 64-word program memory is an IHP SRAM
macro (`RM_IHPSG13_1P_64x16_c2`).
Engine 1 also has a line codec (NRZ/NRZI/Manchester, bit stuffing, sync hunt, clock recovery,
differential pairs): with it, engine 1 sends and receives USB low-speed packets. Engine 0 has a
CRC unit (presets for CRC-5/16 USB, CCITT, CAN, SMBus and custom polynomials) instead.

A host microcontroller talks to the chip over a mode-0 SPI link on `ui[2:0]` / `uo[0]`. It
loads each engine's program, writes the engine and pin configuration, and moves data through
per-engine FIFOs. `uo[1]` is an interrupt line. Each FIFO holds 4 words, so the host must
empty an RX FIFO at least as fast as data arrives, or wait for the interrupt line. The 19 external protocol pins are `uio[7:0]`
(bidirectional, open-drain capable), `ui[7:3]` (inputs) and `uo[7:2]` (outputs).
G19–G23 are internal signals. A pin is driven only by the engine (or host GPIO register) that
owns it.

Full specification: `docs/isa.md` and `docs/regs.md` in the repository.

## How to test

Start in the [browser model](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=usb_deadline).
Try 176 and 177 timer ticks in the USB scene to see one 27 ns tick move the reply past
the 5 µs deadline. The [RTL verification results](https://github.com/shadow30812/tt-pex-jsc/blob/main/docs/tests.md#one-timer-tick-across-the-usb-deadline)
show the corresponding experiment through the host SPI link.

For physical bring-up after fabrication:

1. Clock at the nominal board rate of 37 MHz or slower and reset. The hardened design
   closes timing at a 27 ns period (about 37.037 MHz). Exactly 37 MHz is about 27.027 ns.
   Calculate protocol dividers from the actual clock.
2. Over SPI (SCK at most fclk/8): read register 0x00, which returns 0x5045.
3. Load the UART transmitter example into engine 0, configure it, set G13's owner to engine 0
   and write bytes to engine 0's TX FIFO: they appear as 8N1 serial data on `uo[2]`.

The RTL and gate-level cocotb suites use a 27 ns clock by default. From the repository
root with the test environment active, run `make -C test SRAM=yes CODEC1=yes` for the 30 default
chip tests with the submitted SRAM and codec configuration, or
`make -C test COCOTB_TEST_MODULES=test_pairs` for the eight paired-protocol tests.
To check both SPI roles in all four modes, run `make -C test COCOTB_TEST_MODULES=test_spi_modes`.
Set `PEX_CLK_NS` to override the integer-ns period for local experiments.

The submitted-clock checks include fractional UART timing, SPI controller and peripheral
timing, I2C open-drain signaling, and USB low-speed replies within 7.5 bit times.
WS2812 uses an 8 MHz engine tick (divider 4 + 161/256 at 27 ns). The test checks all four
pulse-width classes against the WS2812B datasheet windows. For a board demo with an
integer divider, use a 24 or 32 MHz core clock.

## Protocol scope

- UART supports 8N1 transmit and receive. The SPI firmware covers modes 0–3 in both controller and
  peripheral roles (MSB first, 8-bit words). Select the same mode at both ends.
  The host SPI bridge uses mode 0; the mode selection is for the engine firmware.
- The I2C controller example writes and supports clock stretching and arbitration, but
  does not detect an already-busy bus. After arbitration loss, wait for the winning
  controller to finish before queuing a retry. The target example reads and writes
  on G0/G1. Keep G2–G7 steady while it receives because its pin-change wait watches G0–G7.
- USB low-speed packet and device behavior is tested against a reference host model.
  Real-PC enumeration has not been demonstrated.
- CAN 2.0A data frame examples cover transmit and receive, CRC, and bit stuffing.
  They do not implement arbitration or ACK checking.
- JTAG and PS/2 examples are verified in the software model.

## External hardware

A host with SPI (the demo board's RP2350 or any microcontroller). Protocol-specific parts go
on Pmods: pull-up resistors for I2C, a USB-UART adapter for UART tests.
