# What PEX can finish after the host leaves

These tests load the chip once, then watch management SPI chip select.
Any new selection fails the test. External peers still provide wire
traffic. All three examples use the existing 50 MHz M3 design at the
clocks shown below. They add capabilities within the existing 51 families.

| Transaction | Chip clock | What the peer controls | What PEX does |
|---|---:|---|---|
| CAN contender | 50 MHz | Competing identifier, ACK, idle and faults | Withdraws, checks the tail and retries |
| USB descriptor | 48 MHz | SETUP, IN, retries, OUT and damaged packets | Recognizes a configured request and completes the transfer |
| Ethernet echo | 40 MHz | Four bytes unknown at loading time | Checks the request and builds a reply with a new FCS |

[Run 52623649517](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52623649517)
at `125d43b` passed 20 SRAM RTL and 20 M3 functional gate cases. All
20 JSON records matched byte for byte. The eleven cases above share
that run with two runtime CRC frames, two scheduled USB reads, two
constant frames and three gateway tests. The comparator checks the
records for each pair. No SDF or physical transceiver participates.

## CAN arbitration and retry

The original codec transmitter queues bits ahead of the bus. It cannot
cancel those bits immediately after losing arbitration. The separate
[contender](../sw/host/pex_can_contender.py) uses GPIO. Its compiler
calculates stuffing and CRC-15 before loading the frame. At 50 MHz,
25 engine ticks with divider two give 50 clocks per bit, or 1 Mbit/s.

G0 drives a simulated transceiver input. G3 returns the resolved bus.
A zero from either sender wins. When PEX offers one during arbitration
and reads zero, it stays recessive, records IRQ 1 and waits for a quiet
bus before retrying. Missing ACK sets IRQ 2 and produces a six-bit
dominant error flag. A bad delimiter or EOF sets IRQ 3. IRQ 0 marks a
successful end.

The [bus test](../sw/bench/rtl_contender.py) checks every output clock,
decodes the winning frame and checks the IRQ bits separately. Eight cases
cover early and late losses, a loss after stuffing, a win, missed ACK,
a bad CRC delimiter, a dominant EOF bit and an initially busy bus.
The scheduled peer uses the same nominal bit period. There is no physical
transceiver, oscillator drift test, receiver ACK generation, fault
confinement or bus-off recovery. An unresponsive peer can cause continued
retries.

## USB from SETUP through status

Load the [fixed responder](../sw/host/pex_usb_fixed.py) before the first
SETUP. Choose either the four-byte or eight-byte device descriptor prefix
at compile time. E0 uses 60 or 64 words. E1 uses 62. The program handles
one address-zero GET_DESCRIPTOR request shape per image. It compares the
SETUP bytes and CRC, then supplies DATA1 on IN. A repeated IN gets the
same bytes. An empty status DATA1 after OUT gets an ACK, including on a
repeated status transaction.

The [USB peer](../sw/bench/rtl_fixed.py) runs two transfers without
resetting the engines. It tests a wrong address, a different length,
short data, a bad SETUP CRC and a bad status CRC. The first driven K
arrived 13 clocks after SETUP data, 20 after IN and 13 after status data,
measured from the end of SE0. These are measurements on the test packets.
The general enumeration path still needs SPI service. This responder
does not track the host's ACK as a separate state or implement
SET_ADDRESS, reset handling or arbitrary requests.

## Ethernet with data chosen at runtime

The [echo image](../sw/host/pex_eth_echo.py) accepts a 64-byte frame
from 06:00:06:00:06:00 to 02:00:02:00:02:00 with EtherType 88B5.
Four payload bytes can vary. The remaining 42 must be zero. The reply
swaps the addresses, uses 88B6 and echoes the four bytes. E0 checks the
header, padding and CRC residue. E1 waits for the verdict before sending.
A rejection drains the same four queued words as a successful reply.

For these equal-length frames the header change is constant. Its CRC-32
difference is also constant. E0 applies that difference to the two FCS
words it received. The [Scapy peer](../sw/bench/rtl_echo.py) recomputes
each reply FCS separately and checks all 2,304 Manchester samples.
Ten responses followed gaps of 433 or 434 clocks. Six frames with bad
addresses, type, padding, body or FCS produced no response. This is a
digital test with fixed MACs and frame length. It does not supply a PHY,
an arbitrary network stack or recovery from a truncated frame.

## Reproduce

Use the [partition workflow](../.github/workflows/partition.yaml) to
compare functional gates and SRAM RTL. For local RTL, install the test
dependencies and Scapy 2.6.1, then run from the repository root.

```sh
export PYTHONPATH="$PWD/sw:$PWD/sw/tests:$PYTHONPATH"
export PEX_CAPTURES="$(mktemp -d)"
for item in contender:20 fixed:20.832 echo:25; do
    make -C test SRAM=yes CODEC1=yes PEX_CLK_NS="${item#*:}" COCOTB_TEST_MODULES="bench.rtl_${item%:*}" COCOTB_PLUSARGS=-none || exit 1
    python3 -m cocotb_tools.check_results test/results.xml || exit 1
done
```

A test case can contain multiple wire transactions. Count the eight CAN
cases, two USB images and one Ethernet sequence separately from the
number of frames and from the protocol-family total.
