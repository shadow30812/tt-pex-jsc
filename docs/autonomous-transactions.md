# What PEX can finish after the host leaves

These 83 cases form the baseline for the [99-case M6 replay](m6-autonomy.md). The follow-up uses different images for two-way CAN, USB control writes and the Ethernet diagnostic.

These tests load the chip once, then watch management SPI chip select.
Any new selection fails the test. External peers still provide wire
traffic. These programs use the 50 MHz M6 layout at the
clocks shown below. They add capabilities within the existing 51 families.

| Transaction | Chip clock | What the peer controls | What PEX does |
|---|---:|---|---|
| CAN contender | 50 MHz | Competing identifier, ACK, idle and faults | Withdraws, checks the tail and retries |
| CAN receiver | 50 MHz | Identifier, data, faults and bit period | Checks CRC and drives the ACK slot |
| USB descriptor | 48 MHz | SETUP, IN, retries, OUT and damaged packets | Recognizes a configured request and completes the transfer |
| Ethernet echo | 40 MHz | Two, four or six bytes unknown at loading time | Checks the request and builds a reply with a new FCS |

[Run 52708819141](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52708819141)
at `4223584` passed all 83 cases on SRAM RTL and on M6 functional gates.
The 83 pairs of JSON records matched byte for byte. Each case records
selected observations. The Ethernet records distinguish an undriven pad
from driven high and low. No SDF or physical transceiver participates.

| Cases | Clock | What changed |
|---:|---:|---|
| 44 CAN | 50 MHz | 23 contender cases, 19 receiver checks and two tests with two PEX instances |
| 16 runtime CRC | 50 MHz | SPI and UART with one through eight live bytes |
| 12 fixed USB | 48 MHz | Four descriptor sizes at three preconfigured addresses |
| 2 scheduled USB | 48 MHz | Host installs the response after SETUP |
| 3 Ethernet | 40 MHz | Two, four or six live bytes with rejection and recovery |
| 4 gateways | 50 MHz | ID, register, memory and banked memory peers |
| 2 serial | 50 MHz | Fixed SPI frame and held-out UART frame |

[M3 replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52707696716) covered 81 cases. The [two-node run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52708358106) supplied two more. All 83 records matched M6 byte for byte.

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

The [paired compiler](../sw/partition/examples/can.json) accepts all
standard identifiers and zero through eight data bytes. E0 drives the
arbitration field from a local word. E1 queues the rest of the stuffed
frame in 16-bit chunks. Losing arbitration leaves those chunks untouched.
After a missing ACK, E0 has consumed a complete body. Its next explicit
pull discards the final padding and starts the next copy. E1 can block
on a full FIFO after success. Reset both engines and queues before reuse.

The compiler counts clocks from the winning start bit through the end
of a correctly acknowledged frame. Waiting for the bus and retries are
unbounded. The eight-byte example needs 5,750 clocks. A different
eight-byte payload can take longer because of bit stuffing.

The [bus test](../sw/bench/rtl_contender.py) checks every output clock,
decodes the winning frame and checks the IRQ bits separately. Eight cases
cover early and late losses, a loss after stuffing, a win, missed ACK,
a bad CRC delimiter, a dominant EOF bit and an initially busy bus.
Twelve more cases cover all nine payload lengths, an eight-byte retry after a missing ACK and an eight-byte arbitration loss and a peer starting during the idle check. The earlier idle loop missed a peer starting 610 clocks into the wait. E0 now samples every 26 clocks, waits through a longer idle interval and checks the bus again before SOF. The scheduled peer uses the same nominal bit period. Synchronizer latency still limits near-simultaneous starts. There is no physical
transceiver, transmitter drift test, fault
confinement or bus-off recovery. An unresponsive peer can cause continued
retries.

The [cycle-model regression](../tools/check_can_retries.py) withholds ACK
twice, then accepts the third attempt. It covers all 16 possible final
word alignments and 780 late peer starts. Run it with
`PYTHONPATH=sw:sw/tests python3 tools/check_can_retries.py`. A separate
[encoding check](../tools/check_can_stream.py) compares 55,296 generated
bit strings with the reference encoder. That count includes repeated
payloads at length zero. Neither sweep is a gate-test count.

## CAN receiver acknowledgement

The [line program](../sw/firmware/can_ack_line.pex) uses 50 E1 words.
It samples G3 through the NRZ codec and forwards the header, length,
payload and transmitted CRC to the [32-word E0 checker](../sw/firmware/can_ack_crc.pex).
E0 computes CRC-15 and puts the verdict on virtual pin G19. E1 also
checks the delimiter and codec error flag. It drives G0 low for 50
clocks only when the checks pass. IRQ0 records an ACK and IRQ1 records
a rejection. IRQ4 and IRQ5 synchronize the two engines.

In the [digital bus test](../sw/bench/rtl_can_ack.py), each of 19 cases
ends with another valid frame and no management SPI in between. Tests
cover zero through eight bytes, 49.5 and 50.5 clocks per bit on a
selected eight-byte frame, and a stuff bit after the last CRC bit.
The negative cases corrupt CRC, stuffing or delimiter, set RTR or IDE
in a standard-shaped test frame, or encode DLC 9. The first receiver
restarted inside the rejected payload on two cases. It now waits for
400 consecutive recessive clocks after rejection. The bench allows
three clocks of ACK start error and checks the entire low interval.

This is a separate receiver image. It does not run alongside the
contender, deliver payloads to a host, implement error confinement or
qualify a physical transceiver. An ACK precedes EOF and cannot certify
the rest of the frame.

## USB from SETUP through status

Load the [fixed responder](../sw/host/pex_usb_fixed.py) before the first
SETUP. Choose a two-, four-, six- or eight-byte device descriptor prefix
and an address from 0 through 127 at compile time. E0 uses 57, 60, 61 or 64
words. E1 uses 63 at address zero and 64 otherwise. Each image handles
one GET_DESCRIPTOR request shape at its configured address. It compares the
SETUP bytes and CRC, then supplies DATA1 on IN. A repeated IN gets the
same bytes. An empty status DATA1 after OUT gets an ACK, including on a
repeated status transaction.

The [USB peer](../sw/bench/rtl_fixed.py) runs two transfers without
resetting the engines. It tests a wrong address, a different length,
a wrong endpoint, short or overlong data and damaged token, SETUP and status CRCs. The first driven K
arrived 11 clocks after SETUP data, 20 after IN and 13 after status data,
measured from the end of SE0 at address zero. At addresses 7 and 127
the IN response took 21 clocks. Clearing the address byte before loading
the PID costs one extra instruction. The assembler tests compare all
128 address words with the peer encoder. The pin tests use three addresses.
A new SETUP followed by DATA1 used to leave the old reply armed. E1 now sends a cancellation marker to E0. The peer checks silence on the next IN and recovery on a valid SETUP.

The general enumeration path still needs SPI service. This responder
does not track the host's ACK as a separate state or implement
SET_ADDRESS, reset handling or arbitrary requests.

## Ethernet with data chosen at runtime

The [echo image](../sw/host/pex_eth_echo.py) accepts a 64-byte frame
from 06:00:06:00:06:00 to 02:00:02:00:02:00 with EtherType 88B5.
Choose two, four or six payload bytes per image. The remaining 44, 42 or 40 bytes must be zero. The reply
swaps the addresses, uses 88B6 and echoes the selected bytes. E0 checks the
header, padding and CRC residue. E1 waits for the verdict before sending.
With six bytes, the reply needs five words including the FCS. E1 pulls
the first word into its input shift register before waiting for E0. This
frees the fourth FIFO slot for the last FCS word. Rejection discards the
prefetched data and drains the remaining queue.

For these equal-length frames the header change is constant. Its CRC-32
difference is also constant. E0 applies that difference to the two FCS
words it received. The [Scapy peer](../sw/bench/rtl_echo.py) recomputes
each reply FCS separately and checks all 2,304 Manchester samples.
For each size, 14 responses followed gaps of 434 or 435 clocks. Eleven
requests produced no response. Seven had a bad address, type, padding,
body, FCS or extra data. Four ended after the preamble, inside the
header, inside the data or one byte before the end of the FCS. A valid
request follows every rejection. The program keeps a fixed 32-word
exchange with E0 even when the codec runs out of data. E1 marks that
request invalid and consumes the queued reply before listening again.
This test uses fixed MAC addresses and frame length with a digital peer.
It does not exercise a PHY or arbitrary traffic.

## Reproduce

Use the [partition workflow](../.github/workflows/partition.yaml) to
compare functional gates and SRAM RTL. For local RTL, install the test
dependencies and Scapy 2.6.1, then run from the repository root.

```sh
export PYTHONPATH="$PWD/sw:$PWD/sw/tests:$PYTHONPATH"
export PEX_CAPTURES="$(mktemp -d)"
for item in contender:20 can_ack:20 fixed:20.832 echo:25; do
    make -C test SRAM=yes CODEC1=yes PEX_CLK_NS="${item#*:}" COCOTB_TEST_MODULES="bench.rtl_${item%:*}" COCOTB_PLUSARGS=-none || exit 1
    python3 -m cocotb_tools.check_results test/results.xml || exit 1
done
python3 tools/check_can_pair.py
VERILOG_SOURCES="$PWD/sw/bench/can_pair.v" make -C test SRAM=yes CODEC1=yes TOPLEVEL=can_pair SIM_BUILD=sim_build/can_pair PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.rtl_can_pair COCOTB_PLUSARGS=-none
python3 -m cocotb_tools.check_results test/results.xml
```

A test case can contain multiple transactions. The expanded benches run
42 single-chip CAN cases, two dual-chip CAN cases, twelve USB images and three Ethernet sequences. They exercise
three existing families. The [earlier 20-record replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52623649517) used the
original eight CAN cases, two USB images and one Ethernet sequence.
