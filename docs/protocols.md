# Protocols and verification evidence

[Version 1.8](after-v17.md) covers 51 dedicated families on the existing 50 MHz layout. Its [26-case replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52335236672) passed on RTL and functional gates.

[Four single-word programs](after-v17.md) add Apple Desktop Bus and move DALI, RC5 and Sony SIRC into dedicated firmware. [Five programs on one Acorn image](../fpga/live/README.md) include an independent AI implementation and a separate challenge written after synthesis.

[Physical I²C target](../fpga/i2c/README.md) passed 13 cases on the Acorn with a Raspberry Pi controller. Both wires crossed the connector. The FPGA wrapper serviced PEX over internal SPI. The Pi observed 12 clock stretches and both wrong-address probes received NACK.

[Physical serial captures](../fpga/serial/README.md) on the Acorn FPGA matched eight LIN frames and eight short DMX512 packets. The Pi received logic-level bytes directly from PEX. The test excludes LIN and RS-485 transceivers.

[Follow-up tests](recovery.md) cover queued USB replies during reset and a full-frame Ethernet CRC-32 check on the same layout.

[Bus recovery and two transmitters](bus-recovery.md) covers I²C bus clear, DCC packets at 50 MHz and an S/PDIF stereo pair at 49.150 MHz.

[Six pin tests](line-codes.md) cover MIL-STD-1553 command words and MFM write pulses. MFM counts separately as a line code.

The [register reader](register-reads.md) covers seven I²C devices and SMBus Read Word with host PEC checking.

The [field tests](field-interfaces.md) add six wire formats, two motion
interfaces, two converter reads and an optional I²C line check at 50 MHz.
[Ethernet packet replay](packet-replay.md) sends up to 54 payload bytes at
40 MHz and includes 13 host-built packet examples. These examples share one
transmitter and have a separate count from protocol families.

**51 protocol families, 11 host-framed streams (three overlap), 18 device transactions and two motion interfaces.** The first 23 families are tabulated below. APA102, Microwire, the NES controller, HX711 and four-slot TDM audio each have dedicated firmware. The eleven additional formats share a single timed output program. USB counts once across both speeds. SPI modes, transmit and receive roles, the UART-to-SPI bridge and the logic analyzer do not add families. The [Acorn prototype](../fpga/acorn/README.md) has physical UART results. Its SPI receiver is internal. ASIC silicon remains untested.

The first 47 families comprise the original 23, five additional clocked interfaces,
six field formats, SMBus Read Word, a MIL-STD-1553 command, DCC, S/PDIF, and the [six non-SPI tests](diverse-draw.md).
The final three in v1.7 are [HDQ8](host-independence.md#hdq8-turnaround-and-recovery), [Joybus and SHT1x](frozen-challenges.md#peripheral-setup).
The UART display bridge and OpenOCD scans reuse existing families.
The 44-family snapshot predates these three additions. The 47-family
release uses the same GDS. [Frozen replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52236195914)
matched all 12 trace pairs. The [Linux host test](frozen-challenges.md#linux-as-usb-host)
runs on SRAM RTL.

| Operation | Pins and chip clock | Firmware and evidence |
| --- | --- | --- |
| HDQ8 read | G0 at 50 MHz | [hdq_read](host-independence.md#hdq8-turnaround-and-recovery), RTL and gates |
| Joybus status poll | G0 at 50 MHz | [joy_poll](frozen-challenges.md#peripheral-setup), RTL and gates |
| SHT1x status | G0 and G1 at 50 MHz | [sht_status](frozen-challenges.md#peripheral-setup), RTL and gates |
| Fixed ARP and echo replies | G3 in, G0 out at 40 MHz | [CRC-32 station](recovery.md), RTL and gates |

The six cover USB Power Delivery GoodCRC on CC, EM4100 tag modulation,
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

## How to read the evidence

- **Model** links to Python tests of the firmware or the named subset. The slowest examples use shorter dividers in the model. The model does not establish physical timing.
- **RTL** names a pin-level simulation on the Verilog design with SRAM and the line codec. The last eight rows use the same [SPI loading and pin capture bench](../sw/bench/rtl_examples.py). Their names are the test parameters.
- **Gates** identifies the passing suite on the routed netlist. A pass covers the stated operation and clock. The numbered suites use functional cell models. A separate [delayed replay](../tools/sdf/README.md) covers 24 cases per corner.
- **GDS** is the shared physical layout. Extracted static timing, DRC, LVS and precheck apply to that layout. There is no separate GDS for each protocol.

## Protocol matrix

The clock column is the chip clock in MHz. Wire speeds appear in the operation column. These are tested operating points, not maximum frequencies. D denotes the
[30-case 50 MHz gate run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52060174204).
The original A, B and C suites are listed below. At 50 MHz the SPI baseline
covers mode 0. The full mode sweep ran at 48 MHz.

USB low speed passed at 50 MHz. [Full-speed enumeration](usb_full_speed.md)
uses a 20.832 ns clock so four clocks span one 12 Mbit/s bit. Both tests use
the same 50 MHz layout. See [remaining limitations](protocol-limits.md).

| Family | Operation demonstrated | Clock | Model | RTL test | Gates | Limits |
|---|---|---:|---|---|---|---|
| UART | 8N1 send and receive, ±3% baud offset | 48, 50 | [TX/RX](../sw/tests/test_e2e.py) | [test_project, test_uart_rx](../test/test.py) | A, D | [Physical RX at 115200 baud](../fpga/acorn/README.md) on FPGA. The wrapper drives the return UART. |
| SPI | Controller and peripheral in modes 0 to 3 | 48 all modes, 50 mode 0 | [Loopback and peripheral](../sw/tests/test_e2e.py) | [All eight role/mode pairs](../test/test_spi_modes.py) | A, D | 8-bit MSB-first examples |
| I²C | Controller write and [register read](register-reads.md), target read/write, stretching, repeated START, arbitration | 48, 50 | [Bus model](../sw/tests/test_e2e.py) | [Controller and target](../test/test.py), [arbitration](../test/test_pairs.py) | A, D | [Physical target](../fpga/i2c/README.md) at 50 MHz. Base writer has no busy check. [Optional guard](field-interfaces.md#optional-i²c-check-before-start) samples both lines. Keep G2 through G7 quiet in target mode |
| USB low speed | 1.5 Mbit/s line coding, CRC, ACK/NAK/DATA turnaround | 48, 50 | [Device](../sw/tests/test_usb_dev.py) | [test_usb_ls, test_usb_dev](../test/test.py) | A, D | The [adjacent timer settings](../test/test_usb_target.py) ran on RTL only. No enumeration at this speed |
| USB full speed | 12 Mbit/s descriptor reads, retries, address and configuration, [status and STALL recovery](usb_full_speed.md) | 48.003 | [Codec only](../sw/tests/test_codec.py) | [control_read, enumeration](../test/test_usb_fs_device.py) | A plus [extended requests](../sw/bench/rtl_ep0.py) | [Scheduled host and SPI service](usb_full_speed.md). No real PC, bus-reset recovery or general endpoints |
| NEC infrared | 38 kHz carrier, TX/RX and repeat codes | 48, 50 | [NEC](../sw/tests/test_nec.py) | [test_nec_ir](../test/test.py) | A, D | [Firmware-only addition](case_study.md). No optical link |
| WS2812 | 800 kbit/s LED pulses | 48, 50 | [Receiver](../sw/tests/test_ws2812.py) | [test_ws2812](../test/test.py) | A, D | Continuous strings depend on FIFO refill |
| DHT22 / AM2302 | Sensor response and pulse-width decoding | 48, 50 | [Sensor](../sw/tests/test_dht22.py) | [test_dht22](../test/test.py) | A, D | Simulated sensor |
| TM1637 | Display commands and byte acknowledgements | 48, 50 | [Display](../sw/tests/test_tm1637.py) | [test_tm1637](../test/test.py) | A, D | Display drive only |
| HD44780 | LCD initialization and transfers over four data pins | 48, 50 | [LCD](../sw/tests/test_hd44780.py) | [test_hd44780](../test/test.py) | A, D | Uses delays for busy time |
| SDI-12 | Half-duplex recorder, 1200 baud 7E1 | 48, 50 | [Sensors](../sw/tests/test_sdi12.py) | [test_sdi12](../test/test.py) | A, D | Recorder role |
| Wiegand | Send and receive DATA0/DATA1 pulses | 48, 50 | [Cards](../sw/tests/test_wiegand.py) | [test_wiegand](../test/test.py) | A, D | Includes 26-bit H10301 examples |
| JTAG | TAP control and IDCODE scans | 48 | [Chains](../sw/tests/test_jtag.py) | [jtag_idcode](../sw/bench/rtl_extra_pins.py) | A | Host supplies TAP sequence. Longer chains tested in model |
| PS/2 | Keyboard receive and recovery after a truncated frame | 48 | [Keyboard](../sw/tests/test_ps2.py) | [keyboard](../sw/bench/rtl_extra_pins.py) | A | Receive only |
| CAN 2.0A | 1 Mbit/s TX/RX data frames, CRC-15 and stuffing | 48, 50 | [Frames](../sw/tests/test_can.py) | [test_can](../test/test.py) | A, D | No arbitration or ACK check |
| Ethernet | 10 Mbit/s Manchester, fixed broadcast TX/RX, 16 phases, corrupt frames and [variable TX](packet-replay.md) | 40 | [Manchester only](../sw/tests/test_codec.py) | [transmit, receive](../sw/bench/rtl_ethernet.py) | B for fixed frames, [packet tests](../sw/bench/rtl_packet.py) for TX | Host supplies expected FCS. No Ethernet PHY or network stack |
| 1-Wire | Reset, presence, Skip ROM and Convert T | 48 | [Presence and absence](../sw/tests/test_eight_examples.py) | onewire | C | Single externally powered device. No temperature readback |
| SWD | Switch to SWD and read DPIDR with ACK and parity | 48 | [ID and error checks](../sw/tests/test_eight_examples.py) | swd | C | No WAIT retry, fault recovery or memory access |
| MDIO | Clause 22 register write at 2 MHz MDC | 48 | [Write](../sw/tests/test_eight_examples.py) | mdio | C | No reads or Clause 45 |
| I²S | Two 16-bit stereo pairs with a 1.5 MHz bit clock | 48 | [Stereo](../sw/tests/test_eight_examples.py) | i2s | C | Burst only |
| DShot600 | Throttle word and checksum | 48 | [Frame](../sw/tests/test_eight_examples.py) | dshot | C | Transmit only, no telemetry |
| LIN | 19,200 baud publisher frame with protected ID, two data bytes and enhanced checksum | 48 | [Frame](../sw/tests/test_eight_examples.py) | lin | C | [50 MHz FPGA](../fpga/serial/README.md) 8/8. No subscriber or scheduling |
| DMX512 | Break, mark, null start and two lighting channels at 250 kbaud | 48 | [Packet](../sw/tests/test_eight_examples.py) | dmx512 | C | [50 MHz FPGA](../fpga/serial/README.md) 8/8 short packets, no RDM |
| HDMI-CEC | Logical address poll with a simulated follower | 48 | [ACK and NACK](../sw/tests/test_eight_examples.py) | cec | C | Idle bus, no arbitration or HDMI video |

## 50 MHz layout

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
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_usb_fs_line,test_usb_fs_device,test_spi_modes,test_uart_spi_bridge,bench.rtl_extra_pins,test_usb_target
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=25 COCOTB_TEST_MODULES=test_manchester_10m,bench.rtl_ethernet
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=bench.rtl_examples
```
