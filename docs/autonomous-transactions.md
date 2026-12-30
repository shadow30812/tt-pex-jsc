# What PEX can finish after the host leaves

These tests load the chip once, then watch management SPI chip select.
Any new selection fails the test. External peers still provide wire
traffic. All three examples use the existing 50 MHz M3 design at the
clocks shown below. They add capabilities within the existing 51 families.

| Transaction | Chip clock | What the peer controls | What PEX does |
|---|---:|---|---|
| CAN contender | 50 MHz | Competing identifier, ACK, idle and faults | Withdraws, checks the tail and retries |
| USB descriptor | 48 MHz | SETUP, IN, retries, OUT and damaged packets | Recognizes a configured request and completes the transfer |
| Ethernet echo | 40 MHz | Two, four or six bytes unknown at loading time | Checks the request and builds a reply with a new FCS |

[Run 52685734390](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52685734390)
at `0e8d3f5` passed all 53 cases on SRAM RTL and on M3 functional gates.
The 53 pairs of JSON records matched byte for byte. Each case records
selected observations. The Ethernet records distinguish an undriven pad
from driven high and low. No SDF or physical transceiver participates.

| Cases | Clock | What changed |
|---:|---:|---|
| 20 CAN | 50 MHz | Eight original faults and arbitration scenarios plus twelve paired-engine cases |
| 16 runtime CRC | 50 MHz | SPI and UART with one through eight live bytes |
| 6 fixed USB | 48 MHz | Two descriptor sizes at three preconfigured addresses |
| 2 scheduled USB | 48 MHz | Host installs the response after SETUP |
| 3 Ethernet | 40 MHz | Two, four or six live bytes with rejection and recovery |
| 4 gateways | 50 MHz | ID, register, memory and banked memory peers |
| 2 serial | 50 MHz | Fixed SPI frame and held-out UART frame |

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
transceiver, oscillator drift test, receiver ACK generation, fault
confinement or bus-off recovery. An unresponsive peer can cause continued
retries.

The [cycle-model regression](../tools/check_can_retries.py) withholds ACK
twice, then accepts the third attempt. It covers all 16 possible final
word alignments and 780 late peer starts. Run it with
`PYTHONPATH=sw:sw/tests python3 tools/check_can_retries.py`. A separate
[encoding check](../tools/check_can_stream.py) compares 55,296 generated
bit strings with the reference encoder. That count includes repeated
payloads at length zero. Neither sweep is a gate-test count.

## USB from SETUP through status

Load the [fixed responder](../sw/host/pex_usb_fixed.py) before the first
SETUP. Choose either the four-byte or eight-byte device descriptor prefix
and an address from 0 through 127 at compile time. E0 uses 60 or 64
words. E1 uses 63 at address zero and 64 otherwise. Each image handles
one GET_DESCRIPTOR request shape at its configured address. It compares the
SETUP bytes and CRC, then supplies DATA1 on IN. A repeated IN gets the
same bytes. An empty status DATA1 after OUT gets an ACK, including on a
repeated status transaction.

The [USB peer](../sw/bench/rtl_fixed.py) runs two transfers without
resetting the engines. It tests a wrong address, a different length,
a wrong endpoint, short data and damaged token, SETUP and status CRCs. The first driven K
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
For each size, ten responses followed gaps of 434 or 435 clocks. Seven frames with bad
addresses, type, padding, body, FCS or trailing bytes produced no response. The receiver now checks for a further Manchester bit after the 64th byte. Earlier firmware replied even when two extra bytes followed a valid FCS. This is a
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

A test case can contain multiple transactions. The expanded benches run
20 CAN cases, six USB images and three Ethernet sequences. They exercise
three existing families. The [earlier 20-record replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52623649517) used the
original eight CAN cases, two USB images and one Ethernet sequence.
