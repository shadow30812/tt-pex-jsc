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

The transaction compiler splits fixed frames across the two 64-word memories. In the physical Acorn gateway, engine 0 stretches I²C while engine 1 reads a flash ID over SPI. The management loader stops after boot. The FPGA test covers digital behavior, not ASIC pad timing.

Full specification: `docs/isa.md` and `docs/regs.md` in the repository.

## How to test

Start in the [browser model](https://shadow30812.github.io/tt-pex-jsc/playground/?demo=usb_deadline).
Try 231 and 232 timer ticks in the USB scene to see one 20.832 ns tick move the reply past
the 5 µs deadline. The [RTL verification results](https://github.com/shadow30812/tt-pex-jsc/blob/main/docs/tests.md#one-timer-tick-across-the-usb-deadline)
show the corresponding experiment through the host SPI link.

For physical bring-up after fabrication:

1. Start at 10 MHz and reset. The nominal clock is 50 MHz. At the 20 ns constraint,
   setup slack is +1.1551 ns and hold slack is +0.1139 ns. Use 40 MHz for Ethernet.
   Calculate protocol dividers from the actual clock.
2. Over SPI (SCK at most fclk/8): read register 0x00, which returns 0x5045.
3. Load the UART transmitter example into engine 0, configure it, set G13's owner to engine 0
   and write bytes to engine 0's TX FIFO: they appear as 8N1 serial data on `uo[2]`.

RTL and gate tests default to the 20 ns constraint. From the repository
root with the test environment active, run `make -C test SRAM=yes CODEC1=yes` for the 30 default
chip tests with the submitted SRAM and codec configuration, or
`make -C test COCOTB_TEST_MODULES=test_pairs` for the eight paired-protocol tests.
To check both SPI roles in all four modes, run `make -C test COCOTB_TEST_MODULES=test_spi_modes`.
Set `PEX_CLK_NS=20` for 50 MHz RTL and `PEX_CLK_NS=20.832` for USB full speed.
The 50 MHz examples include an APA102 pixel pair, a Microwire EEPROM read
and eleven host-framed outputs loaded over SPI. Further tests read an NES
controller and HX711 ADC and exercise four storage and display commands.
After routing, the same netlist ran ARINC 429, SENT, SSI, BiSS-C, IrDA SIR,
J1850 VPW and a MIL-STD-1553 command word. The register reader covered
seven I2C devices and SMBus Read Word with host checksum validation.
The separate bus-clear program clocks SDA free on an exclusive bus or
reports a stuck line. DCC sends two model railway packet examples at
50 MHz. S/PDIF sends one stereo frame at a 49.150 MHz chip clock.

The second public draw selected USB Power Delivery GoodCRC, an EM4100
tag and native SD CMD0. Each passed independent pin checks and sigrok
decoding on RTL and functional gates at 50 MHz. The three other choices
were tested separately. Qi and RC6 passed sigrok decoding. SWIM reset
used pin checks for ACK, NACK and silence from a simulated target.

The 51 dedicated families include HDQ8, a Joybus controller poll and an SHT1x
status read. All three recovered from a missing peer at 50 MHz on
SRAM RTL and archived gates. The 45 sigrok cases include
peer replies and error cases. Delayed simulations on the archived layout
passed 24 CI cases and three local challenge cases per corner. Static timing covers setup and hold.
See docs/protocols.md for the pin assignments, test clocks and limits.

The submitted-clock checks include fractional UART timing, SPI controller and peripheral
timing, I2C open-drain signaling, and USB low-speed replies within 7.5 bit times.
WS2812 uses an 8 MHz engine tick (divider 6 at 48 MHz). The test checks all four
pulse-width classes against the WS2812B datasheet windows. For a board demo with an
integer divider, use a 24, 32 or 48 MHz core clock.

At 48 MHz the two engines handle a 12 Mbit/s USB enumeration sequence
with scheduled SPI service. Linux configured the simulated device through
USB/IP. The host can drain queued replies and restore address zero after
a bus reset. At 40 MHz the engines send and check 10 Mbit/s Manchester
frames. The fixed ARP and ICMP responders check CRC-32 over all 64 bytes
and start one preloaded reply after 433 clocks without SPI service.
USB and Ethernet results come from simulation.

An Acorn FPGA running the engines at 50 MHz returned 3,343 correct bytes
to a Raspberry Pi over physical UART, including probes after three breaks.
The FPGA used block RAM for instructions and sampled SPI internally.
In a second build the Pi received eight LIN frames and eight short
DMX512 packets directly from the engine at 3.3 V logic levels.
The setup excluded automotive LIN and RS-485 transceivers.
On two open-drain wires, the Pi also tested PEX as an I2C target.
All 13 cases passed, including repeated START, wrong-address rejection
and clock stretching. An internal SPI controller supplied the replies.

## Protocol scope

- UART supports 8N1 transmit and receive. The SPI firmware covers modes 0–3 in both controller and
  peripheral roles (MSB first, 8-bit words). Select the same mode at both ends.
  The host SPI bridge uses mode 0; the mode selection is for the engine firmware.
- The I2C controller example writes and supports clock stretching and arbitration, but
  does not detect an already-busy bus. After arbitration loss, wait for the winning
  controller to finish before queuing a retry. The target example reads and writes
  on G0/G1. Keep G2–G7 steady while it receives because its pin-change wait watches G0–G7.
- The separate single-controller I2C reader transfers one to eight bytes.
  It waits for SCL without a timeout. The optional writer guard checks for
  held-low lines and cannot detect all traffic from another controller.
- USB low-speed packet and device behavior is tested against a reference host model.
  Real-PC enumeration has not been demonstrated.
- CAN 2.0A data frame examples cover transmit and receive, CRC, and bit stuffing.
  They do not implement arbitration or ACK checking.
- JTAG IDCODE and PS/2 receive and recovery passed RTL and gate tests.

## External hardware

A host with SPI (the demo board's RP2350 or any microcontroller). Protocol-specific parts go
on Pmods, including I2C pull-ups and a USB-UART adapter for UART tests.
Use appropriate external line interfaces for USB and Ethernet. Never connect GPIO directly to a twisted pair.

## Single-word programs and recovery in v1.8

Four engine 0 programs take one FIFO word each at 50 MHz.
ADB sends an open-drain command on G0. Run the program to its blocking
pull before assigning the pin. DALI emits a forward frame. Sony SIRC
and RC5 emit active-low envelopes that need external infrared hardware.
These three formats also have older host-framed examples. Count each once.

At 48 MHz an optional EP0 program caches a four-byte descriptor fragment
across retries. The host still installs it and restores the endpoint.
At 40 MHz two fixed Ethernet responders can answer consecutive requests.
Each image recognizes one fixture. A bad frame can require a restart.
The physical FPGA trials use a separate UART loader and FPGA memories.

The v1.8 replay passed 26 cases each on RTL and functional gates.
The ADB frame started one clock earlier on gates with identical pulse
widths. The other three single-word programs matched from the first edge.
On a physical Acorn the Pi exchanged signals with five programs loaded
into one FPGA image. These include a fresh AI implementation and a
separate pulse-count program written after synthesis.


## New programs on unchanged hardware

Two isolated AI programmers wrote firmware for unfamiliar digital
interfaces. Pebble Echo 8 uses 47 words to exchange a byte with a
complement check and one retry. A separate four-word loop answers pulses
during the exchange. Reedlink uses 42 words for a grant decision and
byte escaping. Model, SRAM RTL and functional M6 gates were checked.
The separate FPGA experiment translates pulse widths to pulse spacing.
Linux sender timing varied. See docs/v1.14.md for recordings and limits.

Tally Four ran on an unchanged FPGA with 16 correct replies and eight
silent rejections. A separate SPI compiler comparison ran on simulated
RTL and gates. See docs/v1.15.md. The project covers 51 dedicated protocol
families, 22 Lean 4 theorems and eight public exhibits. M6 reports
+1.1551 ns setup and +0.1139 ns hold at 50 MHz. See docs/submission-audit.md
for SRAM characterization limits, SPI prefetch and USB peer assumptions.
