# PEX write-up

[PEX v1.14](v1.14.md) adds two blind AI programming trials, physical pulse
translation and a stronger 57-word single-engine program that also meets all
42 original deadlines. Run `make echo-challenge` for the quick replay.

[v1.13](v1.13.md) adds a wire compiler, standalone binary certificates, three Lean lemmas and a public draw. Run `make wire-challenge` for the quick replay.

[The v1.12 sensor challenge](v1.12.md) compares a specialized single engine with handwritten and generated gateways on M6.

[Version 1.11](v1.11.md) extends the software and verification on the same chip. The [experiment report](independent.md) separates simulations, AI trials, proof assumptions and board evidence.

[Replay the two physical sessions](six-experiments.md) to check 117 in-range flash bytes on Sycamore and 32 Ethernet replies on the Arty. The [learning](unknown-signals.md) and [delayed-edge](wire-stress.md) experiments use simulated peers.

[Five firmware experiments](m6-autonomy.md) extend the same M6 chip. In one test 33 simulated Ethernet peers changed addresses and frame sizes without a reload. Another test reads across an SPI page boundary through I²C.

[Three transactions](autonomous-transactions.md) show how PEX reacts to information it receives after loading. A competing CAN identifier changes when it transmits, a repeated USB request changes what it resends, and an Ethernet packet supplies up to six bytes of the reply.

The [transaction compiler](partition.md) generated both programs for a physical [I²C to SPI gateway](../fpga/gateway/README.md). A Pi on Sycamore read flash ID 01 02 19. PEX handled each request after boot without management SPI. [M3](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577875166) and [the archived layout](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577527567) each matched five RTL records on functional gates.

[Replay the board evidence](five-minutes.md) with Python. On [Sycamore](../fpga/i2c/random/README.md), the Pi served the I²C target over UART and checked 32 address rejections followed by 32 valid transfers. A second load repeated the same cases.

In the [external SPI experiment](../fpga/spi/README.md), E0 validates a UART frame, E1 sends its byte to an SPI flash and returns 24 bits. A Pi separately reconstructs the transaction on two GPIOs. All three IDs matched, including the two reads after rejected commands.

[Version 1.8](after-v17.md) covers 51 dedicated families on the existing 50 MHz layout. Its [26-case replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52335236672) passed on RTL and functional gates.

[Five programs on the Acorn](../fpga/live/README.md) include three physical receivers and two challenge programs. The [follow-up tests](after-v17.md) cover consecutive Ethernet replies, a USB retry cache, four single-word programs and the remaining 441 firmware mutations.

[Physical I²C target](../fpga/i2c/README.md) passed 13 cases on the Acorn with a Raspberry Pi controller. Both wires crossed the connector. The FPGA wrapper serviced PEX over internal SPI. The Pi observed 12 clock stretches and both wrong-address probes received NACK.

In a [second Acorn experiment](../fpga/serial/README.md), PEX firmware drove the physical transmit pin. The Pi received eight LIN publisher frames and eight two-channel DMX512 packets. Its UART reports a break or framing marker and the following payload. Measuring the break width independently would require edge capture.

On a [physical Acorn FPGA](../fpga/acorn/README.md), the Pi sent bytes over UART. E0 checked framing and E1 shifted the bytes over SPI. An internal receiver transformed each byte and returned it over UART. After buffering that return path, all 3,343 bytes matched. Separately, [RTL and gate tests](recovery.md) checked USB reset recovery and Ethernet CRC-32.

[The frozen challenges](frozen-challenges.md) distinguish three roles for the host. It services USB transfers, compiles a response from measured edges and stays silent during Ethernet replies.

The [autonomous display](host-independence.md) uses one engine to reject malformed UART frames before the other drives LOAD. The same study measures overload in the original bridge.

The [second draw](diverse-draw.md) selected USB PD, EM4100 and native SD after the rules were public. Qi, RC6 and SWIM were added separately. Each program fits in 27 words or fewer.

[Bus recovery and two transmitters](bus-recovery.md) covers I²C bus clear, DCC packets at 50 MHz and an S/PDIF stereo pair at 49.150 MHz.

[Six pin tests](line-codes.md) cover MIL-STD-1553 command words and MFM write pulses. MFM counts separately as a line code.

The [register reader](register-reads.md) covers seven I²C devices and SMBus Read Word with host PEC checking.

The [field tests](field-interfaces.md) add six wire formats, two motion
interfaces, two converter reads and an optional I²C line check at 50 MHz.
[Ethernet packet replay](packet-replay.md) sends up to 54 payload bytes at
40 MHz and includes 13 host-built packet examples. These examples share one
transmitter and have a separate count from protocol families.

The [public draw and follow-up](blind-challenge.md) add six SPI-loaded programs at 50 MHz. The tests check four-slot TDM audio and five device transactions on RTL and the archived netlist, with independent sigrok decoding.

## New pin tests at 50 MHz

[APA102 and Microwire](clocked-pins.md) run dedicated firmware.
[Eleven further examples](stream-replay.md) share a timed output program.
The host prepares their frames. The same routed netlist supports the
40 MHz Ethernet and 48 MHz USB tests by changing the input clock.

The [peripheral tests](device-pins.md) exercise an NES controller,
an HX711 ADC, a flash ID read, SD card entry to idle and two display
interfaces. None required changes to the layout.

A four-page version is [summary.md](summary.md). To try the firmware without installing
anything, the [playground](https://shadow30812.github.io/tt-pex-jsc/playground/) runs the golden
model and assembler in the browser; the [die tour](https://shadow30812.github.io/tt-pex-jsc/tour/)
walks through the hardened layout in 3D. The [exhibit guide](../README.md#explore-pex) also covers the waveform puzzles, the NEC timing experiment and the UART-to-SPI replay.

This is the design story of PEX in one place: the problem, the choices and what they cost, what
the chip does on its pins, how it was checked and where it falls short. The detail lives in the
documents it links to; every number here comes from one of them, with the command that
reproduces it.

1. [The problem](#1-the-problem)
2. [Architecture, and why](#2-architecture-and-why)
3. [Instruction set and toolchain](#3-instruction-set-and-toolchain)
4. [Protocols on the pins](#4-protocols-on-the-pins)
5. [Physical design](#5-physical-design)
6. [Verification](#6-verification)
7. [Flexibility after the freeze](#7-flexibility-after-the-freeze)
8. [How AI was used](#8-how-ai-was-used)
9. [Limits and next steps](#9-limits-and-next-steps)

## 1. The problem

A protocol emulator has to talk to devices whose protocols were not known when the chip was
made. Fixed protocol blocks (a UART, an SPI master) are small and fast but can only do what
they were built for. A CPU can do anything in software, but bit-banging from a CPU has timing
jitter from interrupts, branches and memory, and on a Tiny Tapeout tile there is no room for a
CPU fast enough to hide it.

The target, then: **timing that is exact to the clock cycle, like hardware, with behaviour
that is loaded after power-up, like software**, in 8x4 Tiny Tapeout tiles of a 130 nm process.

## 2. Architecture, and why

![Layout](figures/layout.png)

*The 50 MHz layout measures 1724 x 711 µm. The green blocks in the bottom corners are the two SRAM
program memories.*

PEX is two **engines**: small processors whose only job is to move bits between pins and
FIFOs on time. A host microcontroller loads their programs and moves data over an SPI link. A
pin subsystem decides who drives each of the 19 external protocol pins and five internal signals.

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| Programmable I/O engines in the style of the RP2040's PIO | Fixed protocol blocks; a small CPU | Exact timing and field-loadable behaviour at once; the PIO model is proven and familiar to firmware writers | Each protocol needs firmware; per-bit work (CRC, NRZI) needs hardware helpers |
| Every instruction takes 1 + D ticks, no stalls except explicit waits | Pipelined core with hazards | Timing is known when the program is assembled; the assembler prints it | No instruction-level parallelism |
| Fractional clock divider (16.8 bits) per engine | Integer divider | Standard baud rates from any board clock (48 MHz / 115200 is not an integer) | Up to one cycle of jitter per tick, bounded and tested |
| Host loads programs over SPI | Programs in ROM | New protocols after tape-out, which is the point of the competition | The chip does nothing without a host |
| Pin ownership: no pad is driven until the host assigns an owner | Engines drive their configured pins directly | A wrong program cannot short a pin before it is handed over; formally proven (F-RST-1) | One register write per pin at setup |
| Two engines | One; four | Two protocols at once, or both ends of a link; four did not fit (section 5) | Two links at a time |
| CRC unit in engine 0, line codec in engine 1 | Both units in both engines | Both engines with both units did not route on 8x4 (section 5) | USB firmware gets its CRC from engine 0 or the host |

Each engine has X and Y registers, input and output shift registers with automatic push and
pull, 4-word FIFOs each way, a timer with prescaler, 8 IRQ flags shared by both engines and
the host, a barrier to start engines together, and debug (halt, single step, breakpoint,
trap on reserved encodings). The blocks are walked through in
[blocks.md](blocks.md) and [engine.md](engine.md).

Two helpers do per-bit work that firmware cannot do fast enough:

- **CRC unit** (engine 0): serial CRC fed by IN/OUT as bits pass, with presets for CRC-5 and
  CRC-16 USB, CCITT, CAN and SMBus, or a custom polynomial.
- **Line codec** (engine 1): NRZ, NRZI and Manchester coding, bit stuffing, sync-pattern hunt,
  clock recovery and differential pairs. With it, engine 1 sends and receives USB low-speed
  packets; [codec.md](codec.md) covers its design.

## 3. Instruction set and toolchain

The ISA ([isa.md](isa.md)) has 16 opcodes in 16-bit words. JMP and JMPF branch on X/Y,
pins, flags and X != Y; WAIT blocks on a pin level, a pin change, an IRQ flag, the timer or a
FIFO; IN/OUT/PUSH/PULL/MOV/SET move data; LDX/LDY load 16-bit constants in two halves; ALU,
CRC, IRQ, TMR, CODEC and SYS cover the rest. A delay field and an optional **side-set**
(drive a pin in the same tick as the instruction) are in every word, which is how a 5
instruction loop produces a UART frame with every edge on time.

Sixteen decisions changed or tightened the original plan (D1-D16 in isa.md), each with a
reason. Examples:

- **D7, autopull on demand.** OUT refills the shift register only when it runs dry, so a
  program never reads the FIFO behind the author's back.
- **D11, the timer counts cycles, not ticks.** Protocol timeouts are in real time, whatever
  the engine's divider.
- **D14, host SPI clock at most fclk/8.** The plan said fclk/4, but a 2-flop synchroniser,
  edge detection and an output register need about four cycles per half period.

The software around the chip:

| Tool | What it is |
|---|---|
| `pexasm` | Assembler: `.pex` source to program words, register settings and a timing listing |
| `pexsim` | Golden model, cycle exact, written from the spec only |
| `sw/firmware/*.pex` | Protocol demonstrations and the logic analyzer (the table in the [README](../README.md#highlights)) |
| `sw/host/pex_host.py` | Host driver for the RP2350 (MicroPython) and CPython, tested against `pexsim` |

## 4. Protocols on the pins

The [eight additional firmware programs](firmware_examples.md) each run
on one engine. The shortest uses six words to shift an MDIO write. The
longest uses 43 to switch to SWD, reverse the data pin direction and
read a debug port ID. Both fit in the same instruction memory.
[All eight passed on the archived netlist](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51949373707).

Each figure is the pin waveform of the real firmware running on the golden model, made by
`sw/tools/figures.py` from the same setup as a test in `sw/tests`. The same firmware passes
the chip tests on the RTL and on the gate-level netlist. The time axis is in clock cycles
unless marked.

**UART.** `uart_tx` is five instructions: idle high, start bit, eight data bits LSB first,
stop bit. Here the engine divides the clock by 3, and a bit is four ticks.

![UART TX waveform](figures/uart_tx.svg)

**SPI controller and peripheral, modes 0–3.** The mode 0 controller in the figure uses
three instructions: drive MOSI with SCK low, raise SCK, then sample MISO one tick later
while SCK is still high. Side-set drives SCK. Mode 2 reverses the clock levels and keeps
the same four ticks per bit. Modes 1 and 3 shift data on the leading edge and sample it
on the trailing edge. They take six ticks per bit and can pause at idle between bytes.
The peripheral variants wait for the corresponding edges and use the FIFOs for replies
and received bytes. All eight programs passed independent bus-model tests at
48 MHz on the SRAM build. The original 27 ns regression covers both RTL builds. See [SPI setup](../sw/README.md#spi-modes) for the
pin setup, dividers, and limits. The host SPI bridge still uses mode 0.

![Mode 0 SPI controller waveform](figures/spi_ctrl.svg)

**I2C.** Open drain: the engine only pulls low or lets go, and the target model pulls SDA low
for each ACK (the low SDA at the ninth SCL pulse of each byte). START is SDA falling while SCL
is high; STOP is SDA rising while SCL is high. The controller reads SDA back after every bit, so two
PEX controllers on one bus settle who goes first by I2C arbitration (`test_pairs.i2c_arbitration`).

**Bridges without the host.** `SHIFTCTRL.chain_out` sends one engine's received words straight
to the next engine's TX FIFO. With it, the unchanged `uart_rx` and `spi_ctrl_m0`–`spi_ctrl_m3` programs form a
UART-to-SPI bridge: bytes from G8 leave on G14/G15 with no host access at all
(`test_pairs.bridge_uart_spi` and `test_uart_spi_bridge`, 32 bytes and 0 host frames per mode).
The playground decodes the SPI bytes from the chosen mode's sample edge.

![I2C waveform](figures/i2c_write.svg)

**USB low speed.** The firmware only feeds bytes; the codec does NRZI, bit stuffing and the
end of packet (both lines low for two bits, then J), and lets go of the bus after it. The
alternating start is the SYNC field.

![USB low-speed waveform](figures/usb_ls_tx.svg)

**USB low-speed device.** A device must answer within 7.5 bit times (5 us) of the host's end
of packet, too fast for a host CPU behind SPI. So both engines share the job
(`sw/firmware/usb_dev.pex`, `usb_crc.pex`): engine 1 (the codec) receives every packet and
chains its bytes to engine 0; engine 0 (the CRC unit) passes them to the host CPU and checks
the CRC-16 of data packets, reporting the verdict on virtual pin G19 and IRQ flag 4. Engine 1
then answers on its own: ACK for a good DATA packet, nothing for a bad one, and for an IN token
the packet the host CPU queued in its TX FIFO, or NAK if there is none. The host CPU handles
descriptors, addresses and the DATA0/1 toggle at its own pace, because a USB host retries an
IN that got NAK. The two programs use 59 and 22 of their 64 words. Against a reference USB host
written from USB 2.0 chapter 8, a control read (SETUP and DATA0, IN, OUT with a zero-length
status) gets every answer within USB's 2–7.5 bit-time window. The 20.832 ns playground measures
2.156 bit times and the original 27 ns chip test (`test_usb_dev`) measures 2.754–3.645 bit times over the
host SPI link. The software tests also use 36 and 40 MHz model clocks and check a USB host
clock offset of 1.5 % (`sw/tests/test_usb_dev.py`). Not done yet: a full enumeration with a real PC.

At 48 MHz the two engines handle a 12 Mbit/s USB enumeration sequence
with a scheduled host. At 40 MHz, engine 1 sends or checks a 64-byte
Ethernet broadcast at 10 Mbit/s, with two clocks per Manchester half-bit.
The host supplies the expected Ethernet FCS. These are digital tests.
Neither protocol has been tested on physical hardware.

**NEC infrared.** The engine makes its own 38 kHz carrier with side-set and sends a 9 ms
leader burst, a 4.5 ms space, 32 bits coded by space length and a stop burst. The lower
trace is what an IR receiver module outputs (active low).

![NEC frame](figures/nec_frame.svg)

![NEC carrier](figures/nec_carrier.svg)

**WS2812 LEDs.** Four instructions. Each bit is a high pulse whose length is the value
(375 ns for 0, 875 ns for 1, in a 1.25 us bit), checked against the datasheet windows of
+-150 ns at 25, 37 and 50 MHz. When the FIFO runs dry the line stays low, which is what
latches the LEDs.

![WS2812 waveform](figures/ws2812.svg)

**Wiegand.** The interface of access-control card readers: two lines, idle high, and each bit
is a short low pulse on DATA0 (a 0) or DATA1 (a 1). `wiegand_tx` (15 words) sends any length
with 60 us pulses every 1.04 ms. `wiegand_rx` (19 words) waits for the IN-window change event,
and at the start of a pulse DATA0's level *is* the bit, so one `in pins, 1` decodes it; the
timer's WAIT timeout ends the frame when the pulses stop. The receiver takes reader waveforms
with random pulse widths (20-100 us) and spaces (0.2-2 ms) in frames of 26 (H10301 cards, parity
checked by the host), 32, 34 and 37 bits (`sw/tests/test_wiegand.py`, chip test
`test_wiegand`).

![Wiegand waveform](figures/wiegand.svg)

**DHT22 sensor.** One open-drain line: the engine pulls it low for 1 ms, lets go, and the
sensor answers with 40 bits whose value is the length of each high pulse (26-28 us for a 0,
70 us for a 1). `dht22` (28 words) samples 46 us after each rising edge, times out with 0xFFFF
if no sensor answers, and leaves humidity, temperature and checksum in three words. It reads a
sensor model with every datasheet duration at its minimum, at its maximum and random, including
the datasheet's own example (65.2 %RH, 35.1 degC, checksum 0xEE) and temperatures below zero
(`sw/tests/test_dht22.py`, chip test `test_dht22`). The chip test found a bug the first model
bench missed: at one tick per cycle the engine read its own start pulse through the 2-cycle
input synchroniser; it now waits for the line to go high before looking for the answer, and the
model bench passes the line back one cycle late, as a board does.

![DHT22 waveform](figures/dht22.svg)

**TM1637 display driver.** The chip on most cheap 4-digit LED modules: two open-drain wires
like I2C, but bytes go LSB first and there is no address. `tm1637` (25 words) puts CLK on
side-set, so each clock edge is free, and takes one FIFO word per byte with START and STOP
flags in bits 8 and 9; at each STOP it returns that transaction's ACK bits. DIO changes only
while CLK is low, so a data edge can never look like a START or STOP. Against a TM1637 model
written from the datasheet (start/stop detection, ACK from the eighth clock's falling edge to
the ninth's, data, address and display-control commands), it writes "1234" at full
brightness, uses fixed-address mode, and reports a missing display as NACKs
(`sw/tests/test_tm1637.py`, chip test `test_tm1637`).

![TM1637 waveform](figures/tm1637.svg)

**HD44780 character LCD.** The controller behind almost every 16x2 text display, on its 4-bit
write-only bus (D4-D7, RS, E; R/W tied low). `hd44780` (17 words) takes one FIFO word per
instruction or character: both nibbles with their RS bit, a single-nibble flag for the
initialisation steps, and a long-wait flag. E is on side-set, the LCD latches on E falling,
and data stays put for two ticks before and after. Instead of reading the busy flag (which
needs R/W and an input on a 5 V part), the engine waits 40 us after each write, or 4.2 ms
when the word says so (clear, home, the first initialisation step). Against an HD44780 model
written from the datasheet (8-bit mode at power on, 4-bit after the function set, figure 24's
initialisation by instruction, E pulse width, setup and hold, and every busy time), it runs
the full initialisation and writes both lines; the model reports a clear sent without the long
wait, and a host that skips the 15 ms after power on (`sw/tests/test_hd44780.py`, chip test
`test_hd44780`).

![HD44780 waveform](figures/hd44780.svg)

**SDI-12 environmental sensors.** The bus of most field data loggers: one half-duplex line at
1200 baud, 7E1, in negative logic (idle and 1 are the low voltage), where the recorder wakes
the sensors with a break of at least 12 ms, gives them 8.33 ms of marking, sends a command
ending in '!', then lets go of the line so the addressed sensor can answer within 15 ms.
`sdi12` (33 words) is the recorder: one FIFO word per character with break and last flags
(the host adds the parity bit), PIN_INV for the negative logic on transmit and `mov isr, !isr`
on receive, the pin's direction switched by `set pindirs`, and a timer timeout that ends the
answer with a 0x0000 word and IRQ 5. Against a sensor model written from the SDI-12
specification (break and marking lengths, parity and framing, the 8.33 to 15 ms answer
window with pauses between characters, standby for unaddressed sensors, and a recorder that
still drives when the sensor answers), it runs acknowledge, identification, measurement and
data commands, an address query, two sensors on one line, a missing sensor and a sensor 2 %
off in bit rate (`sw/tests/test_sdi12.py`, chip test `test_sdi12`).

![SDI-12 waveform](figures/sdi12.svg)

**JTAG controller.** `jtag` is three instructions: the host sends eight (TMS, TDI) pairs per
FIFO word, the engine clocks one TCK per pair with TCK on side-set, and returns the eight TDO
bits it sampled. TMS and TDI change on the falling edge and TDO is read at the end of the low
phase, so the target always sees stable inputs at its rising edge. The TAP state machine, IR
lengths and chains live in host software (`sw/host/pex_jtag.py`), so the same three words drive
any JTAG target. Against an IEEE 1149.1 TAP model, it runs TAP reset, IR and DR scans and
chains of up to three TAPs (`sw/tests/test_jtag.py`).

**PS/2 keyboard receiver.** Here the device drives the clock: the engine waits for each falling
edge of CLK and reads DATA, so it does not depend on the tick rate at all. `ps2_rx` (4 words)
leaves the 11-bit frame in one word, and the host checks start, odd parity and stop.
`ps2_rx_resync` (17 words) adds a 1 ms timer timeout on each CLK phase: a frame cut off half way
is dropped with IRQ 0 and the next one is received normally, which a PIO-style engine with no
timer cannot do on its own. Both read a keyboard model written from the PS/2 interface (scan
code set 2, 10 to 16.7 kHz clock) (`sw/tests/test_ps2.py`).

**CAN 2.0A.** The one protocol here that needs both hardware helpers. Engine 1's codec does the
bit timing at 1 Mbit/s, resynchronises on every edge, and inserts and removes the stuff bit
after five equal bits; engine 0's CRC unit computes the CRC-15. So the firmware is small:
`can_crc` (8 words) returns the CRC of the bits it is given (0 over a whole intact frame),
`can_tx` (7 words) queues the frame's bits and ends it with a recessive bit, and `can_rx`
(8 words) collects the bits and flags a stuff error. The host builds the frame fields and
checks the CRC by passing the received bits back through `can_crc`. Against a frame encoder and
decoder written from the Bosch CAN 2.0 specification (part A), standard frames from 0 to 8
bytes go out and come back with the bus clock 1 % off (`sw/tests/test_can.py`, chip test
`test_can`). Arbitration and the ACK slot are not handled.

Every protocol is checked against a model the firmware author did not write: third-party
cocotb bus models for UART, SPI and I2C, and reference encoders and decoders written from the
USB 2.0, NEC and Wiegand descriptions, the WS2812, DHT22, TM1637 and HD44780 datasheets, the
SDI-12 specification, IEEE 1149.1, the PS/2 interface and the Bosch CAN 2.0 specification
(README, protocol table).

## 5. Physical design

The chip is hardened with LibreLane on GitHub Actions for IHP SG13CMOS5L
([hardening.md](hardening.md)).

| | 50 MHz build (codec in engine 1, SRAM program memories) |
|---|---|
| Size | 8x4 tiles, 1724 x 711 um |
| Clock | 50 MHz (20 ns), setup slack +1.1551 ns at the slow corner |
| Hold slack | +0.1139 ns |
| Utilisation | 34.36 % |
| Power | 7.002 mW estimated |
| DRC, LVS, antenna | clean |

The slowest path runs from engine 0 instruction bit 12 to the capture flip-flop `_46756_`.
Targeted buffering and shorter connections reduced the delay without changing the ISA.
M6 added a diode to protect a Metal3 input after the preceding trial failed the final antenna check. The [run ledger](../tools/timing/campaign.md)
includes failed changes and electrical violations.

Three hardening problems shaped the chip:

1. **Program memory as flip-flops was too big.** About 2000 of the first build's 3800 flops
   were the two 64-word program memories. Routing took 3 to 4.5 hours and the build ran past
   GitHub's 6-hour job limit. IHP's 64x16 SRAM macro holds the same bits as one block with a
   few dozen pins ([sram.md](sram.md)). The flip-flop build is kept and
   tested as a fallback.
2. **Metal3 is the only horizontal routing layer** above the cells in this process, so
   horizontal wires run out first. Placing the macros in the bottom corners, away from the
   cell rows, left the middle of the chip free and raised setup slack from +0.32 ns to
   +1.43 ns in the original 27 ns experiment (same netlist).
3. **Four engines, or the codec in both engines, did not fit.** Four engines are 35,669 cells
   in generic Yosys (+89 %), 29,607 even without CRC units. The codec in both engines (+30 %)
   failed global routing twice. The codec in engine 1 only, with engine 1's CRC unit removed,
   is +7 % and routes cleanly ([codec.md](codec.md)).

When a layout passed, that exact commit was saved on its own branch and tag with its
artifacts before anything else changed, so a later failure could never lose a green chip.

## 6. Verification

The full report is [verification.md](verification.md). In short:

- **An independent golden model.** `pexsim` was written from `docs/` by a session that
  never saw the RTL. When RTL and model disagreed, the spec settled it. That is how 5 RTL bugs
  and 5 spec gaps were found.
- **Random lockstep.** Random legal programs run on the RTL and the model at once, compared
  every cycle: 45.2 million retired instructions over 8687 seeds, clean.
- **Formal.** 16 k-induction properties over the FIFOs, pins, divider, reset, host bridge and issue
  timing (SymbiYosys).
- **Protocol tests** against third-party bus models and reference models written from the
  standards: 30 default chip tests, with archived gate-level results, and 834 software tests in v1.14.
  The separate SPI suite covers both roles in all four modes on the flip-flop and SRAM RTL builds.
- **A second simulator.** The chip tests and lockstep also pass under Verilator, which
  measured code coverage: 78.9 % of lines and branches and 58.3 % of toggles over the chip
  tests and lockstep together (FIFOs 100 %, host bridge 95 %, engine 77 %).
- **Mutation testing.** 40 deliberately broken copies of the RTL. The first run killed 21 of
  37 live mutants and named ten gaps (single step, the host error bit, the timer flag, IRQ
  clear, a trap encoding, CRC details); after tests for them, the rerun of the same 40 kills
  28. The 9 survivors are 5 equivalent mutants, 3 in hardware the tested build does not
  contain, and 1 covered by a formal proof: 28 of the 29 that can fail are caught
  ([verification.md](verification.md#coverage-and-mutation)).

## 7. Flexibility after the freeze

The competition asks whether the chip can do protocols it was not designed for. With the
hardware frozen, the short layout commit hash selected **NEC infrared** from six candidates. Its reference model was written from the
protocol description first, then the firmware: a transmitter that makes its own 38 kHz
carrier, with repeat codes and the 108 ms frame period, and a receiver tolerant to -20 % to
+25 % timing error. The first RTL test passed eight minutes after the choice, followed by
two minutes of timing refinement before running the full suites. The firmware passes 12
model tests and a chip test on every build. The log, the obstacles and where the architecture got in
the way are in [case_study.md](case_study.md).

The same instruction set also turned the chip into an instrument. `logic_analyzer.pex` is five
instructions: wait for any of 8 pins to change (the pin-change event), take the new levels as
the reference (`snap`), push the 16-bit time stamp, push the levels. Every record is 4 cycles
after the pad change, so differences between records are exact to the cycle, and a change can
be recorded twice in a race but never lost or wrong; a host that falls behind sees gaps, not
errors. On the model it records an I2C write made by the other engine on the same chip and
decodes the bytes from the record (`sw/tests/test_logic_analyzer.py`, chip test
`test_logic_analyzer`).

## 8. How AI was used

Claude Code was used to accelerate implementation and testbench work under a spec-driven flow designed to prevent circular verification. `docs/isa.md` and `docs/regs.yaml` served as the sole boundary between the RTL and an isolated golden-model session, backed by third-party bus models, formal proofs, and mutation testing; [ai_use.md](ai_use.md) documents the workflow and the failure modes it caught.

## 9. Limits and next steps

- **Two engines, 64 instructions each, 4-word FIFOs.** Enough for every protocol here; a
  USB low-speed device needs both engines (59 + 22 words).
- The [Ethernet and USB limits](codec.md#fastest-bit-rate) depend on the selected clock and FIFO service.
- **One codec and one CRC unit**, in different engines.
- **The host must be present** to load programs after every reset.
- **Not on silicon yet.** The bring-up plan, from the first SPI read to real parts, is
  [bringup.md](bringup.md); the host driver is tested only against the model.

Next: enumeration with a real PC for the USB device, an SWD demo, and silicon bring-up when
the chips arrive.

## Protocol operating points and limits

Low-speed USB passed at 50 MHz. Full-speed enumeration uses 48.003 MHz and
10 Mbit/s Ethernet uses 40 MHz on the same layout. See the [test matrix](protocols.md)
and [proposed extensions](protocol-limits.md).
