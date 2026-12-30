# How long can the host stay idle?

The [M6 captures](m6-autonomy.md) show how long the host can stay idle during a complete CAN exchange, two consecutive USB control writes and a sequence of variable-length Ethernet requests.

[Three firmware examples](autonomous-transactions.md) keep management SPI idle while handling CAN retries, a complete fixed USB descriptor read and Ethernet payload echo. All use simulated peers.

The [transaction compiler](partition.md) generated both programs for a physical [I²C to SPI gateway](../fpga/gateway/README.md). A Pi on Sycamore read flash ID 01 02 19. PEX handled each request after boot without management SPI. [M3](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577875166) and [the archived layout](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577527567) each matched five RTL records on functional gates.

[Replay the board evidence](five-minutes.md) with Python. On [Sycamore](../fpga/i2c/random/README.md), the Pi served the I²C target over UART and checked 32 address rejections followed by 32 valid transfers. A second load repeated the same cases.

[The v1.9 firmware](wire-recovery.md) handles USB retries through status OUT and answers two ARP senders without reloading after a rejected frame.

[The v1.8 replay](after-v17.md) tests three IN responses to a short descriptor read at 48 MHz and three fixed Ethernet replies per image at 40 MHz. SPI stays idle during those sequences. Setup and recovery still need host support.

In the [external flash test](../fpga/spi/README.md), the loader stopped using management SPI after boot. The Pi sent each request over UART and the engines handled the flash transaction. The FPGA wrapper serialized the reply.

The [physical I²C target](../fpga/i2c/README.md) held SCL low while the internal SPI service delayed its reply. The Pi observed 12 holds. This test requires the service to provide the response byte.

The two engines can keep forwarding UART bytes without management SPI
traffic when the output keeps up. When it falls behind, the chip can
return the right number of bytes and still corrupt the data. USB control
reads behave differently. The device can send NAKs while the management
host prepares a response.

[Run 52227356981](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52227356981)
passed eight tests per mode. The three bridge reports, display log,
three USB service reports and HDQ log matched byte for byte between
SRAM RTL and functional gates. Both [deadline proofs](formal.md#uart-display-deadlines)
passed, and the solver found counterexamples to both shifted deadlines.

These tests use the [archived 50 MHz chip](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52041031270).
The bench watches the management chip select after setup. The UART
source, USB bus host, HDQ target and JTAG TAP are simulated peers.
The [workflow](../.github/workflows/autonomy.yaml) checks the gate
netlist digest before loading any firmware. These are functional tests
without SDF delays.

## UART to SPI at 50 MHz

[The bridge test](../sw/bench/rtl_autonomy.py) connects the existing
UART receiver on G8 to the mode 0 SPI controller on G14 and G15.
The host holds G16 low throughout. UART 8N1 at 1.25 Mbaud supplies a
byte every 400 clocks. Each SPI byte takes 32 divider ticks. The
receiver checks every bit, the SCK period within each byte and a fresh
5A hex probe after each idle interval.

| SPI divider | Clocks per byte | Observed behavior |
| ---: | ---: | --- |
| 12 | 384 | All 1, 16 and 256 bytes arrived in order. The largest burst lasted 2.048 ms. |
| 13 | 416 | 96 bytes passed. Of 128 bytes, the first 105 matched and 127 came out. |
| 25 | 800 | Eight bytes passed. An 11-byte burst produced ten bytes, with eight or ten correct at the start depending on phase. |

At divider 13 the delay grows 16 clocks per byte while the queue
remains occupied. Four queue slots buy about 104 byte times at that
rate difference. The receiver stalls before sampling its last data
bit if it cannot push. The source keeps sending. Gaps let the next
probe through but cannot restore lost data. The measured prefixes
depend on the payload and phase. They are not guaranteed burst limits.

[The first run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52161295139)
changed the UART input on the active clock edge. Display latch timestamps
sometimes differed by one clock between RTL and gates.
[The next run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52162223115)
drove UART on falling edges. All 257 values matched but display latch
times differed by up to seven clocks. The exact comparison failed.
The revised setup issues one CTRL divider restart with management
clock edges away from the sampling edge before the idle window begins.
Five 11-byte bursts advance
the start phase by five clocks at a time. For one 9-byte input, the ninth
output was EB instead of 6B. Checking only the count would have missed it.

## UART to a display without host framing

Engine 0 runs [uart_checked](../sw/firmware/uart_checked.pex). It waits
for the stop bit before pushing a byte through the chain. A low stop
clears the partial word, raises IRQ 0 and waits for idle. Engine 1 runs
[uart_display](../sw/firmware/uart_display.pex). It generates register 1,
the data byte and LOAD for an already initialized MAX7219 on G0, G1 and G2.
Both images use 11 words. Set the engine dividers to 5 and 4.

Eight groups of 32 bytes cover all 256 values. Each group ends with
one malformed frame. The final 5A probe checks recovery. The receiver
requires 257 correct writes and no extra latches. With aligned dividers,
SRAM RTL and gate simulations matched all
257 writes and timestamps. LOAD followed the UART start by 663 to 667
clocks (13.26 to 13.34 µs). The input is an ideal
digital source. This test does not determine baud tolerance or initialize
a display.

## Full-speed USB at 48 MHz

[The service test](../sw/bench/rtl_service.py) pauses SPI after a
GET_DESCRIPTOR request for four bytes. The USB host still polls EP0.

| IN polls | Clocks without management SPI | Duration at 20.832 ns per clock |
| ---: | ---: | ---: |
| 1 | 1,440 | 30.0 µs |
| 8 | 11,520 | 240.0 µs |
| 32 | 46,080 | 959.94 µs |

Every poll must return NAK. SPI then reads the original eight SETUP
bytes and queues DATA1. The bench checks the descriptor bytes, CRC,
ACK and status stage. The longest interval is a tested point. It gives
no upper bound on delay and does not demonstrate hostless enumeration.
See [USB constraints](usb_full_speed.md).

## HDQ8 turnaround and recovery

The [32-word reader](../sw/firmware/hdq_read.pex) uses a 5 µs tick on
engine 0 and drives G0 low or releases it. Supply a seven-bit address
with bit 7 clear. It sends a 220 µs break, releases for 55 µs, then
sends eight LSB-first command bits at 200 µs per bit. A one holds low
for 40 µs and a zero for 120 µs. The [gauge model](../sw/bench/rtl_hdq.py)
responds from the last command falling edge, following
[TI's timing definitions](https://www.ti.com/lit/an/slua408a/slua408a.pdf).

Three successful reads cover 190, 230 and 320 µs turnaround. Interleaved
tests with silence, three reply bits and a final stuck-low pulse return
FFFF. The same loaded program accepts the next request. A valid FF byte
returns FF00. The gauge supplies all reply bits. This covers a single
register read, without writes or coherent multi-register sampling.

## OpenOCD with a simulated JTAG target

[Run 52161377849](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52161377849)
used stock OpenOCD 0.12.0. A [local adapter](../sw/bench/rtl_openocd.py)
maps remote_bitbang requests to the PEX SPI host. The existing JTAG
program uses one pair per FIFO word so a scan can end on any bit.
The simulated TAP gets its clock, TMS and TDI from PEX. TDO comes back
through G8 and the receive FIFO.

OpenOCD identified 4BA00477, wrote A53C to the model's USER register,
read A53C while writing 397E, and left 397E in the register. All 761
TMS/TDI pairs on rising TCK edges matched between RTL and gates.
This test uses an active host. It covers scans, without a physical
debug target or a processor debug session.

## Reproduction

Use the [autonomy](../.github/workflows/autonomy.yaml) and
[OpenOCD](../.github/workflows/openocd.yaml) workflows. For local SRAM
RTL with the repository test dependencies, Icarus and OpenOCD installed,
run these commands from the repository root.

```sh
export PYTHONPATH="$PWD/sw:$PWD/sw/tests:$PYTHONPATH"
export PEX_CAPTURES="$(mktemp -d)"
for suite in autonomy service hdq openocd; do
  period=20
  if [ "$suite" = service ]; then period=20.832; fi
  make -C test SRAM=yes CODEC1=yes PEX_CLK_NS="$period" COCOTB_TEST_MODULES="bench.rtl_$suite" COCOTB_PLUSARGS=-none
  python -m cocotb_tools.check_results test/results.xml
done
```
