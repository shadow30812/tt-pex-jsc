# Serial protocols
<!-- summary: Every pin-level protocol PEX speaks, from first principles: synchronous and asynchronous links, push-pull and open drain, UART, SPI (modes, controller and peripheral, PEX's own host link), I2C (START/STOP, ACK, clock stretching, arbitration), NEC infrared with its carrier, WS2812 LEDs, Wiegand, the DHT22 one-wire sensor, the TM1637 display bus, the HD44780 parallel LCD bus SDI-12 (half duplex, negative logic, break) bridges between protocols and a logic analyzer, each with the PEX firmware and its waveform. -->

A **protocol** is an agreement about what voltages on which wires mean, and when. This chapter
covers every pin-level protocol PEX implements, in the order a beginner should meet them.
Chapter 15 adds the line coding and checksums that USB needs.

All the waveforms here are produced by the real firmware running on the golden model
(`sw/tools/figures.py`); the same firmware passes the chip tests on the RTL and the gate-level
netlist. Time is in clock cycles unless the axis says otherwise.

## Basic ideas

### Serial and parallel

A **parallel** bus sends a word on many wires at once; a **serial** link sends it one bit at a
time on one wire. Serial links need fewer pins, which is why almost every chip-to-chip protocol
today is serial, and why a chip with 24 protocol pins can still talk to many devices.

### Who keeps time: synchronous and asynchronous

The receiver has to know *when* to sample each bit:

| Kind | How the receiver knows when to sample | Examples |
|---|---|---|
| **Synchronous** | A separate **clock** wire; sample on its edges | SPI, I2C |
| **Asynchronous** | Both sides agree on a bit rate in advance; the receiver times bits from a start edge | UART |
| **Self-clocking** | The clock is recovered from transitions in the data itself | USB, Manchester (chapter 15) |
| **Pulse-width coded** | Each bit is a pulse whose length is the value | WS2812, NEC infrared |

### Controller and peripheral

The side that starts transactions and (in synchronous protocols) drives the clock is the
**controller** (older documents say *master*); the other is the **peripheral** or **target**
(older: *slave*). PEX can be either: it has firmware for both ends of SPI and I2C.

### Push-pull and open drain

A **push-pull** output drives both levels: a pMOS pulls high and an nMOS pulls low (chapter 1).
Two push-pull outputs on one wire that disagree short the supply through each other, so a
push-pull line must have exactly one driver at a time.

An **open-drain** output only ever pulls **low**, or lets go (high impedance). A **pull-up
resistor** pulls the line high when nobody pulls it low. Any number of devices can share the
line safely: if any pulls low, the line is low (a "wired AND"). The cost is speed: the rising
edge is the resistor charging the wire's capacitance, an RC curve (chapter 1), so it is slow.

> **In PEX** `PIN_OD` makes G0–G7 open drain: a pin value of 0 drives low, 1 releases
> (`uio_oe` = 0). Formal property F-PIN-2 proves an open-drain pad never drives high
> (chapter 13). The testbench models the bus as the AND of every driver (`test/tb.v`).

### Bit rate, baud and timing tolerance

The **bit rate** is bits per second; for simple two-level signals **baud** (symbols per second)
is the same number. Every protocol has **tolerances**: how far a real edge may be from its ideal
time. The receiver's design and the protocol's tolerance decide how accurate the transmitter's
clock must be. PEX's fractional divider (chapter 3) exists to hit standard rates closely.

## UART

The **UART** (universal asynchronous receiver-transmitter) sends bytes on one wire per
direction, with no clock. The line **idles high**. Each byte is a **frame**:

| Part | Level | Length |
|---|---|---|
| Start bit | 0 | 1 bit |
| Data | the byte, **LSB first** | 8 bits (5–9 possible) |
| Parity (optional) | even or odd parity of the data | 0 or 1 bit |
| Stop bit | 1 | 1 or 2 bits |

The common setting is written **8N1**: 8 data bits, no parity, 1 stop bit. Standard rates are
9600, 115200 and so on.

The receiver waits for the falling edge of the start bit, then samples each data bit in its
**middle**: 1.5 bit times after the edge for bit 0, then every bit time. Sampling in the middle
leaves half a bit of margin for the two clocks disagreeing, which over 10 bits allows a few
percent of rate error. If the stop bit is not high, the frame is broken: a **framing error**.

![UART TX waveform](../../docs/figures/uart_tx.svg)

> **In PEX** `sw/firmware/uart_tx.pex` is five instructions (chapter 9 decodes it word by
> word): 4 ticks per bit, side-set drives the start and stop bits. `uart_rx.pex` waits for the
> start edge, waits 12 ticks (1.5 bits at 8 ticks per bit), samples 8 bits with `in pins, 1`,
> checks the stop bit with `jmpf pin` and raises IRQ flag 0 on a framing error. At 37 MHz,
> 115200 baud needs a divider of 37e6 / (8 × 115200) = 40.15, which the fractional divider
> delivers with at most one cycle of jitter per tick. The tests use `cocotbext-uart` at both
> ends.

## SPI

**SPI** (serial peripheral interface) is a synchronous, full-duplex bus with four wires:

| Wire | Driven by | Purpose |
|---|---|---|
| **SCK** | controller | Clock |
| **MOSI** (controller out, peripheral in; also COPI or SDO) | controller | Data to the peripheral |
| **MISO** (CIPO, SDI) | peripheral | Data to the controller |
| **CS_N** (chip select, SS) | controller | Active low; selects one peripheral |

Each SCK period moves one bit in each direction at once, usually **MSB first**. There is no
addressing and no acknowledgement; a peripheral simply responds while its CS_N is low. Speeds of
tens of MHz are common because every line is push-pull and point to point.

### Modes

Two settings describe the clock:

| Mode | CPOL (idle level of SCK) | CPHA (which edge samples) |
|---|---|---|
| 0 | 0 | 0: sample on the first (rising) edge, change on the falling edge |
| 1 | 0 | 1: change on the rising edge, sample on the falling edge |
| 2 | 1 | 0 |
| 3 | 1 | 1 |

Mode 0 is the most common. The rule underneath every mode is the same as setup and hold
(chapter 4): data changes on one edge and is sampled on the other, half a period later, so it is
stable when sampled.

![SPI waveform](../../docs/figures/spi_ctrl.svg)

> **In PEX** `spi_ctrl_m0.pex` is the controller in three instructions, one per phase: put the
> next MOSI bit out with SCK low; raise SCK (side-set); sample MISO one tick later while SCK is
> still high. Autopull and autopush with an 8-bit threshold move whole bytes with no extra
> instructions. CS_N is a host GPIO pin. `spi_periph_m0.pex` is the other end, following an
> external SCK; it needs SCK high and low phases of at least 8 cycles each because every input
> goes through the 2-cycle synchroniser (chapter 5).

### PEX's own host link

The host talks to PEX itself over SPI mode 0 (chapter 9): PEX is the peripheral, with SCK at most
fclk/8 because SCK is synchronised rather than used as a clock (chapter 5). Each frame starts
with a command byte; the first byte PEX returns is a status byte.

## I2C

**I2C** (inter-integrated circuit, also written I²C; SMBus is a close relative) connects many
devices on two **open-drain** wires with pull-ups:

- **SCL**: clock, driven by the controller;
- **SDA**: data, driven by whoever is sending.

Because both lines are open drain, any device can hold either low, and a wrong driver can never
cause a short.

### Conditions

The basic rule: **SDA changes only while SCL is low**. A change of SDA while SCL is high is
therefore a special signal:

| Condition | SDA while SCL high | Meaning |
|---|---|---|
| **START** | falls | A transaction begins; all targets listen |
| **STOP** | rises | The transaction ends; the bus is free |
| **Repeated START** | falls again without a STOP | Begin a new transaction without releasing the bus |

### A transaction

1. START.
2. **Address byte**: a 7-bit target address, MSB first, then a **R/W bit** (0 = write).
3. **ACK**: on the ninth clock the controller releases SDA and the addressed target pulls it low.
   If nobody pulls it low, the SDA stays high: a **NACK** (no such device, or busy).
4. Data bytes, each followed by an ACK (from the target when writing, from the controller when
   reading).
5. STOP.

![I2C waveform](../../docs/figures/i2c_write.svg)

### Clock stretching

A target that needs more time can **hold SCL low** after the controller releases it. Since SCL is
open drain, the line stays low, and the controller must wait until it actually rises. A
controller that only drives SCL and never reads it back breaks with a stretching target.

Standard speeds are 100 kHz (standard mode) and 400 kHz (fast mode), slow because of the
pull-up rise time.

### Arbitration: two controllers at once

I2C allows several controllers on one bus. If two start at the same moment, neither knows about
the other. Open drain settles it without any extra wire: a 0 (pulled low) always beats a 1
(released). Each controller **reads SDA back** while SCL is high after every bit it sends. A
controller that released SDA (sent a 1) but sees it low knows that someone else sent a 0: it has
**lost arbitration**, and it must let go of the bus at once and try again after the winner's
STOP. The winner never notices: every bit it sent is on the wire as sent, so the target receives
its transfer intact. Two controllers writing the same bytes to the same address never collide
at all.

> **In PEX** `i2c_write.pex` is a controller: START, the address byte and any number of data
> bytes (one FIFO word each, with a last-byte flag), STOP, with ACK checks (a NACK raises IRQ
> flag 0 and sends STOP), clock stretching (`wait 1 pin 1` after every release of SCL, waiting
> for SCL to really be high) and arbitration: each bit goes to SDA from register Y, and after SCL
> rises a `jmpf pin` and a `jmpf !y` compare the line with the bit sent; a lost bit releases both
> lines, raises IRQ flag 1 and drops the rest of the transfer. The chip test `i2c_arbitration`
> runs two copies of the firmware, one per engine, on one bus. It does not detect a bus that is
> already busy (a START seen from another controller), so the host should retry only after the
> other transfer's STOP. `i2c_target.pex` is a target with a
> 7-bit address, writes and reads, repeated START, and clock stretching while its FIFOs are full
> or empty. It detects STOP and repeated START with the pin-change event (`sys snap` plus a
> `wait` for any change of the snapshot). The tests use `cocotbext-i2c`, and `test_i2c_target`
> checks that PEX holds SCL low while the host is slow.

## NEC infrared

TV remote controls send bits as flashes of infrared light. To stand out from sunlight and lamps,
the light is switched at a **carrier** frequency (38 kHz for NEC); the receiver module filters for
that frequency and outputs a clean **active-low** signal: low during a **burst** of carrier, high
during a **space**.

NEC timing is built from a unit T = 562.5 µs:

| Part | Burst | Space |
|---|---|---|
| Leader | 16 T (9 ms) | 8 T (4.5 ms) |
| Bit 0 | 1 T | 1 T |
| Bit 1 | 1 T | 3 T |
| Stop | 1 T | |

So the value is in the **space length**: pulse-distance coding. A frame carries 32 bits, LSB
first: address, inverted address, command, inverted command. The inverted copies let the
receiver detect corruption. Holding a button sends a short **repeat code** (16 T burst, 4 T
space, stop burst) every 108 ms.

![NEC frame](../../docs/figures/nec_frame.svg)

![NEC carrier](../../docs/figures/nec_carrier.svg)

> **In PEX** NEC was the protocol picked at random for the flexibility case study
> (`docs/case_study.md`): written on the frozen hardware with no RTL change. `nec_tx.pex` makes
> its own carrier with side-set (one tick on, two off, at 3 ticks per carrier period), counts
> bursts and spaces with loops, and spaces frames 108 ms apart with the timer. `nec_rx.pex`
> decodes a receiver module's output, sampling each space in the middle of the window that tells
> 1 T from 3 T, and tolerates −20 % to +25 % timing error. The reference model
> `sw/tests/nec_ref.py` was written from the protocol description before the firmware.

## WS2812 addressable LEDs

**WS2812** ("NeoPixel") LEDs each contain a tiny controller. They are chained: each LED takes the
first 24 bits it receives (8 bits each of **green, red, blue**, MSB first) and passes everything
after them on to the next LED. The data line is one wire, 800 kbit/s, with no clock.

Each bit is a high pulse followed by a low gap, 1.25 µs in total. The **length of the high pulse**
is the value:

| Bit | High | Low | Tolerance |
|---|---|---|---|
| 0 | 400 ns | 850 ns | ±150 ns |
| 1 | 800 ns | 450 ns | ±150 ns |
| Latch (reset) | | ≥ 50 µs low (280 µs on newer parts) | |

When the line stays low long enough, every LED **latches** its 24 bits and shows the colour.

![WS2812 waveform](../../docs/figures/ws2812.svg)

> **In PEX** `sw/firmware/ws2812.pex` is four instructions at 10 ticks per bit (an 8 MHz tick):
> a 0 is 3 ticks high (375 ns) then 7 low, a 1 is 7 high (875 ns) then 3 low. Autopull feeds 12
> bits per FIFO word. When the FIFO runs dry, the blocked OUT holds side-set 0, so the line stays
> low, which is exactly the latch condition. `sw/tests/ws2812_ref.py` is a receiver written from
> the datasheet only; it rejects any pulse outside the windows, and the tests pass at 25, 37 and
> 50 MHz. Real LEDs need 5 V logic, so the bring-up plan uses a 74AHCT125 level shifter.

## Wiegand card readers

Access-control card readers (the box next to an office door) talk to the door controller over
**Wiegand**: two wires, DATA0 and DATA1, both idle high. Each bit is a short **low pulse**
(typically 50 µs) on DATA0 for a 0 or on DATA1 for a 1, with about 1 ms between pulses. There is
no clock and no length field: the frame ends when the pulses stop. The common 26-bit card format
(H10301) is an even-parity bit, an 8-bit facility code, a 16-bit card number and an odd-parity
bit.

![Wiegand waveform](../../docs/figures/wiegand.svg)

> **In PEX** `wiegand_tx.pex` (15 words) sends any number of bits. `wiegand_rx.pex` (19 words)
> waits for the IN-window change event (any of the two lines changing), and at the start of a
> pulse DATA0's level *is* the bit, so one `in pins, 1` decodes it. A WAIT with a timer timeout
> ends the frame when the pulses stop. The tests use reader waveforms with random pulse widths
> (20-100 µs) and gaps (0.2-2 ms) in frames of 26 to 37 bits.

## DHT22: one wire, both directions

Some sensors use **one open-drain line for everything**. The DHT22 (AM2302) temperature and
humidity sensor sleeps until the controller pulls the line low for at least 1 ms. When the
controller lets go, the sensor answers: 80 µs low, 80 µs high, then 40 bits. Every bit starts
with 50 µs low; the **length of the following high pulse** is the value (26-28 µs for 0, 70 µs
for 1). The 40 bits are humidity (16), temperature (16, sign in the top bit) and a checksum
(the low byte of the sum of the other four bytes).

Reading a pulse-width code needs only one decision per bit: wait for the line to rise, wait a
fixed time between the two lengths (here 46 µs), and sample. A high line means a long pulse, a 1.

![DHT22 waveform](../../docs/figures/dht22.svg)

> **In PEX** `dht22.pex` (28 words) makes the start pulse, then waits for the line to go high
> before looking for the answer: at one tick per clock cycle the engine would otherwise see its
> own start pulse still arriving through the 2-cycle input synchroniser (chapter 5); the chip
> test found this, and the model bench now passes the line back one cycle late, as a board does.
> A WAIT timeout returns 0xFFFF if no sensor answers.

## TM1637: an I2C-like display bus

The TM1637 drives the cheap 4-digit 7-segment LED modules. Its two wires, CLK and DIO, are open
drain like I2C, and START and STOP are the same (DIO changing while CLK is high), but there are
**no addresses** (one chip per bus) and bytes go **LSB first**. The chip ACKs each byte by pulling
DIO low during the ninth clock. A display update is three transactions: a data command
(0x40, auto-increment), an address command (0xC0) followed by the segment bytes, and a display
command (0x88 + brightness).

![TM1637 waveform](../../docs/figures/tm1637.svg)

> **In PEX** `tm1637.pex` (25 words) puts CLK on side-set, so each clock edge is free, and takes
> one FIFO word per byte with START and STOP flags. DIO changes only while CLK is low, so a data
> bit can never look like a START or STOP; the ACK bits of a transaction come back to the host at
> its STOP, so a missing display shows up as NACKs.

## HD44780: a parallel bus

Not every bus is serial. The **HD44780** controller behind almost every 16x2 character LCD has
an 8-bit **parallel** data bus plus three control lines: **RS** (0 = instruction, 1 =
character), **R/W** and **E** (enable). The LCD **latches the data on the falling edge of E**, so
the rules are setup and hold times around that edge, and a minimum E pulse width. To save pins
the bus can run in **4-bit mode**: each byte is sent as two nibbles on D4-D7, high nibble first.

The controller is slow: after each instruction it is **busy** for 37 µs (most instructions) or
1.52 ms (clear display, return home), and it ignores anything sent while busy. It can report
this through a busy flag, but reading it needs R/W and an input pin, so many designs simply wait
the datasheet times instead. At power on the controller is in 8-bit mode, and the datasheet's
**initialisation by instruction** (three "function set 8-bit" nibbles with waits of 4.1 ms and
100 µs, then "function set 4-bit") brings it into 4-bit mode from any state.

![HD44780 waveform](../../docs/figures/hd44780.svg)

> **In PEX** `hd44780.pex` (17 words) takes one FIFO word per instruction or character: both
> nibbles with their RS bit, a single-nibble flag for the initialisation steps, and a long-wait
> flag. E is on side-set, data stays put for two ticks before and after E falls, and the engine
> waits 40 µs (or 4.2 ms when the word says so) after each write instead of reading the busy
> flag. The reference model checks every one of those times.

## SDI-12: half duplex, negative logic

**SDI-12** connects environmental sensors (soil moisture, water level, weather) to field data
loggers. It packs several new ideas into one wire:

- **Half duplex**: the data recorder and up to ten sensors share one line, taking turns. Whoever
  is not talking must **let go of the line** (switch its pin to input), or the other side's
  answer is lost.
- **Negative logic**: a 1 (and the idle state, called **marking**) is the *low* voltage, a 0
  the high voltage. It is the UART frame from the start of this chapter (1200 baud, 7 data bits,
  **even parity**, 1 stop bit) with the levels inverted.
- **Parity**: the extra bit makes the number of 1s in the character even, so any single wrong
  bit is detected (two wrong bits are not).
- **Break**: sensors sleep to save battery. The recorder wakes them with a **break**, the line
  held high (spacing) for at least 12 ms, then at least 8.33 ms of marking, then a command such
  as `0M!` ("sensor 0, start a measurement"). The addressed sensor answers 8.33 to 15 ms after
  the command's last character; the others go back to sleep.

![SDI-12 waveform](../../docs/figures/sdi12.svg)

> **In PEX** `sdi12.pex` (33 words) is the recorder. The pin's inversion bit (PIN_INV) makes the
> negative logic on transmit, and `mov isr, !isr` inverts on receive. After the last character
> `set pindirs, 0` releases the line, and a timer timeout ends the answer with a 0x0000 word and
> IRQ 5. The tests run it against a sensor model written from the specification, including two
> sensors on one line, a missing sensor and a sensor 2 % off in bit rate.

## Bridges: one protocol in, another out

A *bridge* (or protocol converter) takes data off one bus and puts it on another, for example a
UART-to-SPI bridge that lets a PC's serial port talk to an SPI flash chip. The data path is just
a queue between a receiver and a transmitter, but two things decide whether it works:

- **Who moves the bytes.** If a CPU must read every received byte and write it to the
  transmitter, the bridge is only as fast and as steady as that CPU's attention. A hardware path
  from receiver to transmitter takes the CPU out of the loop.
- **Rate matching.** The two sides run at different speeds. A queue (FIFO) absorbs bursts, and
  the slower side sets the long-run rate. When the output side is slower, the queue fills and
  the input side must stall or drop data; when it is faster, the transmitter waits for data.

> **In PEX** `SHIFTCTRL.chain_out` sends an engine's pushed words to the next engine's TX FIFO
> instead of its own RX FIFO. With it set on engine 0, the unchanged `uart_rx` and
> `spi_ctrl_m0` programs form a UART-to-SPI bridge: each byte received on G8 is shifted out on
> G14/G15 with no host access at all. Engine 1's autopush is turned off so the bits it reads on
> MISO are dropped instead of filling an RX FIFO nobody empties (a full FIFO would stall it).
> At 250 kbaud in (25 kbyte/s) and 2.5 Mbit/s out the SPI side is ten times faster, so the queue never fills.
> The chip test `test_pairs.bridge_uart_spi` sends 32 random bytes and counts the host's SPI
> frames during the transfer: zero.

## Logic analyzers

A *logic analyzer* records digital signals so a person can look at them later: which pins
changed, to what, and when. Bench instruments sample every pin at a fixed rate and store
everything; a cheaper method, *transition timing*, stores only the changes, each with a time
stamp from a free-running counter. For buses that are idle most of the time this needs far
less memory, and the time resolution is one counter tick however long the capture. Its limit
is the rate of changes: when they come faster than records can be stored, some are merged or
lost. A protocol *decoder* then turns the record back into bytes (for I2C: a START is SDA
falling while SCL is high, a bit is SDA at each SCL rise).

> **In PEX** `logic_analyzer.pex` is five instructions: wait for the pin-change event (any
> of 8 pins differs from the `snap` reference), take the new levels as the reference, push
> TSTAMP, push the levels. Every record is 4 cycles after the pad change, so differences are
> exact to the cycle. If a pin moves between `snap` and the read, the next wait fires at once:
> a change can be recorded twice, never lost. A host that falls behind blocks the engine and
> then sees a gap, not a wrong record. The chip test checks 30 random changes to the cycle;
> on the model the second engine records an I2C write made by the first and the test decodes
> the bytes from the record.

## Choosing pins and checking margins

Every protocol above reaches the pad through PEX's fixed latencies: an output written by an
engine reaches the pad 2 cycles later, and an input reaches the engine 2 cycles after the pad
(plus any glitch filter). Firmware comments state the resulting limits, for example the SPI
peripheral's minimum SCK phase of 8 cycles, and the assembler's `--timing` listing shows the
ticks per instruction so bit times can be checked on paper (chapter 9).

## Summary

| Protocol | Wires | Timing | Drive | Bits | PEX firmware |
|---|---|---|---|---|---|
| UART | 1 per direction | Asynchronous, agreed rate | Push-pull | LSB first, start/stop bits | `uart_tx`, `uart_rx` |
| SPI | SCK, MOSI, MISO, CS_N | Synchronous, controller clock | Push-pull | MSB first, full duplex | `spi_ctrl_m0`, `spi_periph_m0`, host link |
| I2C | SCL, SDA | Synchronous, stretchable, multi-controller | Open drain + pull-ups | MSB first, ACK per byte | `i2c_write`, `i2c_target` |
| NEC IR | 1 (light) | Pulse distance, unit 562.5 µs | 38 kHz carrier | LSB first, 32 bits | `nec_tx`, `nec_rx` |
| WS2812 | 1 | Pulse width, 1.25 µs bits | Push-pull | GRB, MSB first | `ws2812` |
| Wiegand | DATA0, DATA1 | One low pulse per bit, ~1 ms apart | Open collector, pull-ups | 26-37 bits, parity | `wiegand_tx`, `wiegand_rx` |
| DHT22 | 1, both directions | Pulse width, 26 or 70 µs | Open drain | 40 bits, checksum | `dht22` |
| TM1637 | CLK, DIO | Synchronous, ~100 kHz | Open drain | LSB first, ACK per byte | `tm1637` |
| HD44780 | D4-D7, RS, E | Parallel, latched on E falling | Push-pull | Two nibbles per byte | `hd44780` |
| SDI-12 | 1, half duplex | 1200 baud 7E1, break to wake | Negative logic, released to answer | ASCII, even parity | `sdi12` |

A bridge chains a receiver into a transmitter through a FIFO; in PEX, `chain_out` does this
without the host (`uart_rx` into `spi_ctrl_m0`). A logic analyzer stores (time stamp, levels)
per change; `logic_analyzer` does it in five instructions.

Next: [Line coding, CRC and USB](15_usb_crc.md).
