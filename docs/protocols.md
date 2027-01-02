# Protocols and verification evidence

[PEX v1.14](v1.14.md) adds two blind AI programming trials, physical pulse
translation and a stronger 57-word single-engine program that also meets all
42 original deadlines. Run `make echo-challenge` for the quick replay.

[v1.13](v1.13.md) adds a wire compiler, standalone binary certificates, three Lean lemmas and a public draw. Run `make wire-challenge` for the quick replay.

[Version 1.11](v1.11.md) extends existing SPI and I²C coverage with two-byte volatile targets and adds handshaked input to SPI. The AI programming tasks are separate tests. The total remains 51 families.

See the [scheduled USB ACK limits](submission-audit.md#usb-status-acks) before trying the USB write scripts.

PEX has **51 dedicated protocol families**. The original catalogue used the v1.9 layout. M6 keeps the same RTL and instruction set. The matrix lists the operation tested, the chip clock and the evidence for each claim. USB speeds, SPI modes and transmit or receive roles count once per family.

## At a Glance

| Area | How to read the results |
|---|---|
| Silicon | [The hardening report](hardening.md) identifies each gate netlist. Clock values are tested operating points. ASIC hardware remains untested. |
| Protocols | [23 baseline families](#protocol-matrix) plus [28 additional families](#additional-families). Three of the [11 host-framed streams](stream-replay.md) overlap. The 18 device transactions and two motion interfaces have separate counts. |
| Physical FPGA | The [Arty](../fpga/arty/README.md) answered Ethernet frames through its PHY. [Variable-length reads](../fpga/cfi/README.md) accessed the identification table on Sycamore. The [autonomous gateway](../fpga/gateway/README.md) reads a flash ID through I²C and SPI. See the Acorn records for [UART](../fpga/acorn/README.md), [I²C at eight addresses](../fpga/i2c/random/README.md), [LIN and DMX512](../fpga/serial/README.md), and [Wiegand, PS/2 and NEC](../fpga/live/README.md). The [external SPI trial](../fpga/spi/README.md) reads a physical flash. The earlier UART bridge used an internal peer. |
| Verification | [Linux USB enumeration](frozen-challenges.md#linux-as-usb-host) used SRAM RTL. [Ethernet and USB retries](after-v17.md) ran on RTL and functional gates. [Sigrok and delayed replay](verification.md) cover selected cases. |
| Interactive Exhibits | [Inspect a frame](https://shadow30812.github.io/tt-pex-jsc/signal-detective/), [trace the bridge](https://shadow30812.github.io/tt-pex-jsc/two-engines-one-bridge/) or [open the eight exhibits](../README.md#explore-pex). These illustrate behavior using models and layout data. |

## Compiled transactions

[The M6 replay](m6-autonomy.md) matched all 99 SRAM RTL records with functional
gate captures. The five extensions cover bit-field placement, 16-bit I²C
selectors, two-way CAN, USB control writes and variable Ethernet frames.
The [earlier 83 cases](autonomous-transactions.md) are included.
[Eight local comparisons](m6-autonomy.md#local-follow-up-on-the-same-netlist)
updated five CAN cases and added three cases. The protocol count remains 51.

The [transaction compiler](partition.md) generated both programs for a physical [I²C to SPI gateway](../fpga/gateway/README.md). A Pi on Sycamore read flash ID 01 02 19. PEX handled each request after boot without management SPI. [M3](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577875166) and [the archived layout](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577527567) each matched five RTL records on functional gates. These are additional uses of existing protocols. They add no families.

## Protocol matrix

The clock column gives chip frequencies in MHz. USB has two rows and counts once. [Suites A, B and C](#archived-48-mhz-gate-runs-and-physical-evidence) used the 48 MHz layout. [Suite D](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52060174204) covers the 50 MHz baseline. [Suite E](#50-mhz-layout) repeats the pin tests with the current dividers. See [evidence definitions](#how-to-read-the-evidence) and [remaining limits](protocol-limits.md).

| Family | Operation demonstrated | Clock | Model | RTL test | Gates | Limits |
|---|---|---:|---|---|---|---|
| UART | 8N1 send and receive, ±3% baud offset | 48, 50 | [TX/RX](../sw/tests/test_e2e.py) | [test_project, test_uart_rx](../test/test.py) | A, D | [Physical RX at 115200 baud](../fpga/acorn/README.md) on FPGA. The wrapper drives the return UART. |
| SPI | Controller and peripheral in modes 0 to 3 | 48, 50 | [Loopback and peripheral](../sw/tests/test_e2e.py) | [All eight role/mode pairs](../test/test_spi_modes.py) | A, D, E | 8-bit MSB-first examples. [Acorn RDID](../fpga/spi/README.md) uses a dedicated mode 0 program at 50 MHz. |
| I²C | Controller write and [register read](register-reads.md), target read/write, stretching, repeated START, arbitration | 48, 50 | [Bus model](../sw/tests/test_e2e.py) | [Controller and target](../test/test.py), [arbitration](../test/test_pairs.py) | A, D | [Physical target](../fpga/i2c/README.md) at 50 MHz. [Wide selector](m6-autonomy.md#wide-reads) tested on M6 gates. Base writer has no busy check. [Optional guard](field-interfaces.md#optional-i²c-check-before-start) samples both lines. Keep G2 through G7 quiet in target mode |
| USB low speed | 1.5 Mbit/s line coding, CRC, ACK/NAK/DATA turnaround | 48, 50 | [Device](../sw/tests/test_usb_dev.py) | [test_usb_ls, test_usb_dev](../test/test.py) | A, D | The [adjacent timer settings](../test/test_usb_target.py) ran on RTL only. No enumeration at this speed |
| USB full speed | 12 Mbit/s descriptor reads, retries, address and configuration, [status and STALL recovery](usb_full_speed.md) | 48.003 | [Codec only](../sw/tests/test_codec.py) | [control_read, enumeration](../test/test_usb_fs_device.py) | A plus [extended requests](../sw/bench/rtl_ep0.py) | [Scheduled host and SPI service](usb_full_speed.md). [Scheduled status OUT](wire-recovery.md). [Fixed GET_DESCRIPTOR without SPI](autonomous-transactions.md#usb-from-setup-through-status). [Autonomous control writes](m6-autonomy.md#usb-control-writes) use a separate image. [Three-request script](m6-autonomy.md#three-requests-in-one-load) uses address 30. No physical PC, bus-reset recovery or general endpoints |
| NEC infrared | 38 kHz carrier, TX/RX and repeat codes | 48, 50 | [NEC](../sw/tests/test_nec.py) | [test_nec_ir](../test/test.py) | A, D | [Firmware-only addition](case_study.md). No optical link |
| WS2812 | 800 kbit/s LED pulses | 48, 50 | [Receiver](../sw/tests/test_ws2812.py) | [test_ws2812](../test/test.py) | A, D | Continuous strings depend on FIFO refill |
| DHT22 / AM2302 | Sensor response and pulse-width decoding | 48, 50 | [Sensor](../sw/tests/test_dht22.py) | [test_dht22](../test/test.py) | A, D | Simulated sensor |
| TM1637 | Display commands and byte acknowledgements | 48, 50 | [Display](../sw/tests/test_tm1637.py) | [test_tm1637](../test/test.py) | A, D | Display drive only |
| HD44780 | LCD initialization and transfers over four data pins | 48, 50 | [LCD](../sw/tests/test_hd44780.py) | [test_hd44780](../test/test.py) | A, D | Uses delays for busy time |
| SDI-12 | Half-duplex recorder, 1200 baud 7E1 | 48, 50 | [Sensors](../sw/tests/test_sdi12.py) | [test_sdi12](../test/test.py) | A, D | Recorder role |
| Wiegand | Send and receive DATA0/DATA1 pulses | 48, 50 | [Cards](../sw/tests/test_wiegand.py) | [test_wiegand](../test/test.py) | A, D | Includes 26-bit H10301 examples |
| JTAG | TAP control and IDCODE scans | 48, 50 | [Chains](../sw/tests/test_jtag.py) | [jtag_idcode](../sw/bench/rtl_extra_pins.py) | A, E | Host supplies TAP sequence. Longer chains tested in model |
| PS/2 | Keyboard receive and recovery after a truncated frame | 48, 50 | [Keyboard](../sw/tests/test_ps2.py) | [keyboard](../sw/bench/rtl_extra_pins.py) | A, E | Receive only |
| CAN 2.0A | 1 Mbit/s TX/RX data frames, CRC-15 and stuffing | 48, 50 | [Frames](../sw/tests/test_can.py) | [test_can](../test/test.py) | A, D | [DLC 0–8 GPIO arbitration, ACK and retry](autonomous-transactions.md#can-arbitration-and-retry) at 50 MHz. [Scheduled exchange](m6-autonomy.md#can-exchange) includes passive suspension and [bus-off recovery](m6-autonomy.md#delivery-and-re-entry) |
| Ethernet | 10 Mbit/s Manchester, fixed broadcast TX/RX, 16 phases, corrupt frames and [variable TX](packet-replay.md) | 40 | [Manchester only](../sw/tests/test_codec.py) | [transmit, receive](../sw/bench/rtl_ethernet.py) | B for fixed frames, [packet tests](../sw/bench/rtl_packet.py) for TX | [Two-, four- or six-byte runtime echo](autonomous-transactions.md#ethernet-with-data-chosen-at-runtime) adjusts the FCS on chip. [Diagnostic replies](m6-autonomy.md#ethernet-diagnostic) support changing senders and 64 to 1,518 bytes. [Arty cable test](../fpga/arty/README.md) used an external PHY and a private EtherType. No IP stack |
| 1-Wire | Reset, presence, Skip ROM and Convert T | 48, 50 | [Presence and absence](../sw/tests/test_eight_examples.py) | onewire | C, E | Single externally powered device. No temperature readback |
| SWD | Switch to SWD and read DPIDR with ACK and parity | 48, 50 | [ID and error checks](../sw/tests/test_eight_examples.py) | swd | C, E | No WAIT retry, fault recovery or memory access |
| MDIO | Clause 22 register write at 2 or 2.083 MHz MDC | 48, 50 | [Write](../sw/tests/test_eight_examples.py) | mdio | C, E | No reads or Clause 45 |
| I²S | Two 16-bit stereo pairs with a 1.5 or 1.5625 MHz bit clock | 48, 50 | [Stereo](../sw/tests/test_eight_examples.py) | i2s | C, E | Burst only |
| DShot600 | Throttle word and checksum | 48, 50 | [Frame](../sw/tests/test_eight_examples.py) | dshot | C, E | Transmit only, no telemetry |
| LIN | Nominal 19,200 baud publisher frame with protected ID, two data bytes and enhanced checksum | 48, 50 | [Frame](../sw/tests/test_eight_examples.py) | lin | C, E | [50 MHz FPGA](../fpga/serial/README.md) 8/8. No subscriber or scheduling |
| DMX512 | Break, mark, null start and two lighting channels at 250 kbaud | 48, 50 | [Packet](../sw/tests/test_eight_examples.py) | dmx512 | C, E | [50 MHz FPGA](../fpga/serial/README.md) 8/8 short packets, no RDM |
| HDMI-CEC | Logical address poll with a simulated follower | 48, 50 | [ACK and NACK](../sw/tests/test_eight_examples.py) | cec | C, E | Idle bus, no arbitration or HDMI video |

## Additional families

| Families | Count | Operations and evidence |
|---|---:|---|
| APA102, Microwire, NES controller, HX711, four-slot TDM | 5 | [Clocked outputs and reads](clocked-pins.md), [controller and ADC](device-pins.md), [TDM draw](blind-challenge.md) |
| ARINC 429, SENT, SSI encoder, BiSS-C, IrDA SIR, J1850 VPW | 6 | [Field formats and pin timing](field-interfaces.md) |
| SMBus, MIL-STD-1553, DCC, S/PDIF | 4 | [Read Word](register-reads.md), [command word](line-codes.md), [rail packets and stereo output](bus-recovery.md). MFM is a separate line code. |
| USB PD, EM4100, native SD, Qi, RC6, SWIM | 6 | [Non-SPI draw and follow-up](diverse-draw.md) |
| HDQ8, Joybus, SHT1x | 3 | [Timed read](host-independence.md#hdq8-turnaround-and-recovery) and [polling with recovery](frozen-challenges.md#peripheral-setup) |
| Apple Desktop Bus, DALI, RC5, Sony SIRC | 4 | [Single-word transmitters](after-v17.md) at 50 MHz. The last three also have host-framed examples. |

| Operation | Pins and chip clock | Firmware and evidence |
| --- | --- | --- |
| HDQ8 read | G0 at 50 MHz | [hdq_read](host-independence.md#hdq8-turnaround-and-recovery), RTL and gates |
| Joybus status poll | G0 at 50 MHz | [joy_poll](frozen-challenges.md#peripheral-setup), RTL and gates |
| SHT1x status | G0 and G1 at 50 MHz | [sht_status](frozen-challenges.md#peripheral-setup), RTL and gates |
| Fixed ARP and echo replies | G3 in, G0 out at 40 MHz | [CRC-32 station](recovery.md), RTL and gates |

The [two-peer ARP image](wire-recovery.md) recovers after rejected frames. The [repeat responders](after-v17.md) handle three fixed ARP or echo requests without a host refill. The [packet transmitter](packet-replay.md) also accepts 13 host-built examples with up to 54 payload bytes. All of these count under Ethernet.

## How to read the evidence

- **Model** links to Python tests of the firmware or the named subset. The slowest examples use shorter dividers in the model. The model does not establish physical timing.
- **RTL** names a pin-level simulation on the Verilog design with SRAM and the line codec. The last eight baseline rows use the same [SPI loading and pin capture bench](../sw/bench/rtl_examples.py). Their names are the test parameters.
- **Gates** identifies the passing suite on the routed netlist. A pass covers the stated operation and clock. The numbered suites use functional cell models. A separate [delayed replay](../tools/sdf/README.md) covers 24 cases per corner.
- **GDS** is the shared physical layout. Extracted static timing, DRC, LVS and precheck apply to that layout. There is no separate GDS for each protocol.

## 50 MHz layout

[The M6 replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52686138154) passed all 85 functional gate cases on the new route. The 80 cases at 50 MHz include 15 overlapping sigrok checks. Five USB cases ran at 48 MHz. Ethernet runs separately at 40 MHz. This replay covers a subset of the 51 families.

**Suite E (v1.9 layout).** [Run 52553628636](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52553628636) passed all 85 functional gate cases at revision 3abd4f3. At 50 MHz it ran 44 release cases (including all SPI modes), 13 clocked cases, [eight firmware examples](firmware_examples.md) and 15 overlapping sigrok checks. At 48 MHz it ran three full-speed USB cases and two low-speed deadline tests. Ethernet runs separately at 40 MHz. These are repeat measurements on the same routed netlist. The family count stays at 51.

### Earlier measurements

[Run 52041031270](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52041031270) passed 30 baseline cases
at 50 MHz and 25 Manchester and Ethernet cases at 40 MHz. The
[replay job](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52048872089) checks that same netlist by SHA-256.

| Suite | Clock | Gate cases | Operations |
|---|---:|---:|---|
| clocked | 50 MHz | 13 | [APA102 and Microwire](clocked-pins.md) plus [11 host-framed formats](stream-replay.md) |
| release | 48 MHz | 47 | Suite A below, including scheduled USB full-speed enumeration |
| examples | 48 MHz | 8 | Suite C below |
| sigrok | 48 MHz | 15 | [External decoding](verification.md#independent-pin-decoding) of existing cases |

The [peripheral run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52050595150) passed seven gate tests.
It covers [six new operations](device-pins.md) and repeats Microwire.
Five exchanges also passed independent sigrok checks on both RTL and gates.
NES and HX711 use separate interfaces. The flash, SD and two display
commands are reported separately to avoid counting every device as a family.

The [RTL clocked tests](../sw/bench/rtl_clocked.py) check pixel bytes and
EEPROM data. The [stream tests](../sw/bench/rtl_stream.py) check levels
and intervals against [independent fixtures](../sw/bench/stream_pins.py).
The [model tests](../sw/tests/test_stream.py) include truncation checks.
Suite A overlaps the baseline, and sigrok reuses traffic. Do not add
all four rows to the baseline as independent coverage.

## Further checks on the 50 MHz layout

The [six non-SPI tests](diverse-draw.md) cover USB Power Delivery GoodCRC on CC, EM4100 tag modulation,
native SD CMD0, Qi signal strength, RC6 mode 0 and SWIM reset. The earlier
SPI-mode SD command remains a device example. USB PD has separate signaling
from USB data. These are specific transactions, all at 50 MHz on functional
models. None of the six has delayed simulation coverage. All eight new pin traces
matched byte for byte between SRAM RTL and functional gates.

[Run 52127388497](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52127388497)
passed 27 cases on each of RTL and gates. Eleven were new and 16 repeated
the register and line-code checks. The added cases use functional models.
The [expanded delayed replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52127388310)
passed 24 cases per corner. It covers register reads and line codes.
DCC, S/PDIF and bus clear have functional gate evidence only.

The [field run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52084914985)
passed 16 field cases, 17 packet cases and three USB cases per mode.
The [register and line-code run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52108747223)
passed ten register and six line-code cases per mode. Both used SRAM RTL
and the archived 50 MHz gate netlist. See [decoder coverage](verification.md#independent-pin-decoding)
for the separate count of 45 sigrok cases.

The [blind draw and follow-up](blind-challenge.md) cover TDM and five device commands on RTL and gates. Four [host-framed streams](stream-replay.md#external-decoding-at-50-mhz) also have external decoder checks.

| Run | Result |
| --- | --- |
| [Delay replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52071485970) | Eight cases per corner, including full-speed USB at 20.832 ns and Ethernet at 25 ns |
| [Host streams](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52071284643) | Four additional sigrok decodes on functional gates |
| [Draw and follow-up](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52072417529) | Six transactions checked on RTL and gates with stock decoders |

The 30 externally decoded cases include 15 original captures, five peripheral
cases, four streams and six further transactions. They overlap the pin suites.

## Archived 48 MHz gate runs and physical evidence

| Suite | Netlist and clock | Passing cases | Evidence |
|---|---|---:|---|
| A | 85429ac at 20.832 ns | 47/47 | [Release run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51924651173), gatelevel_test_results |
| B | Same netlist at 25 ns | 25/25 | [Release run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51924651173), ethernet_gate_results |
| C | Same netlist at 20.832 ns, later firmware at 75c1e9a | 8/8 | [Post-hardening run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51949373707), firmware-eight-gates |

The archived 48 MHz suites total **80 passing gate cases**. Some check reset, error handling or two protocols together. Suite C verified the netlist digest before loading the eight new programs over SPI. [Firmware settings and scope](firmware_examples.md) give each program's pin assignments, divider and instruction count.

The [48 MHz release](hardening.md) measured +0.7745 ns worst setup and +0.1136 ns worst hold. All 10 hosted prechecks passed. Slow-corner fanout, slew and capacitance violations remain at 222, 88 and 5. The [timing campaign](../tools/timing/campaign.md) separates experimental frequencies from this verified layout.

## Reproduce

Follow [setup](setup.md). Use [the test instructions](tests.md) for RTL, [clock-specific results](../tools/timing/protocol-clocks.md) for historical comparisons and [the gate workflow](../.github/workflows/examples.yaml) for the archived netlist. From the repository root with the environment active, run

```sh
(cd sw && python -m pytest -q tests)
export PYTHONPATH="$PWD/sw:$PYTHONPATH"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_usb_fs_line,test_usb_fs_device,test_usb_target
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=test_spi_modes,test_uart_spi_bridge,bench.rtl_extra_pins,test_usb_target
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=25 COCOTB_TEST_MODULES=test_manchester_10m,bench.rtl_ethernet
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.rtl_examples
```

## Sequential register gateway tests

The [register examples](partition.md#reading-a-range-of-registers) use
I²C to select a starting address and SPI to read a simulated peripheral.
The controller sets the length through ACK and NACK. These tests add
coverage to two existing families. The physical flash demonstration
remains limited to JEDEC identification.
