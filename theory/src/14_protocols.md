# Serial protocols
<!-- summary: Every pin-level protocol PEX speaks, from first principles: synchronous and asynchronous links, push-pull and open drain, UART, SPI (modes, controller and peripheral, PEX's own host link), I2C (START/STOP, ACK, clock stretching), NEC infrared with its carrier, and WS2812 LEDs, each with the PEX firmware and its waveform. -->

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

> **In PEX** `i2c_write.pex` is a controller: START, address byte, data byte, STOP, with ACK
> checks (a NACK raises IRQ flag 0 and sends STOP) and clock stretching (`wait 1 pin 1` after
> every release of SCL, waiting for SCL to really be high). `i2c_target.pex` is a target with a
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
| I2C | SCL, SDA | Synchronous, stretchable | Open drain + pull-ups | MSB first, ACK per byte | `i2c_write`, `i2c_target` |
| NEC IR | 1 (light) | Pulse distance, unit 562.5 µs | 38 kHz carrier | LSB first, 32 bits | `nec_tx`, `nec_rx` |
| WS2812 | 1 | Pulse width, 1.25 µs bits | Push-pull | GRB, MSB first | `ws2812` |

Next: [Line coding, CRC and USB](15_usb_crc.md).
