# Interrupted USB transfers and Ethernet frame integrity

[The v1.8 replay](after-v17.md) tests three IN responses to a short descriptor read at 48 MHz and three fixed Ethernet replies per image at 40 MHz. SPI stays idle during those sequences. Setup and recovery still need host support.

The original 19-case recovery run used the 47-family release on layout c6dc64e. The [current catalogue](protocols.md) covers 51 families on the same layout. [Run 52271397326](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52271397326) matched all 19 RTL and gate captures, including the three interruptions and twelve Ethernet cases.

## When a reset interrupts USB

At 48 MHz a bus reset can arrive while a descriptor fragment is queued.
A PEX engine restart preserves its FIFOs. Restoring address zero alone
can therefore send stale data on the next IN token.

The [SPI service](../sw/host/pex_usb_ep0.py) now halts both engines and
reads each FIFO level. The host can pop RX directly. To empty TX it
temporarily replaces the first two instructions with a blocking pull
and a jump to zero. It restores the original words, checks for empty
queues, restores address zero and the NAK fallback, clears IRQ 4 and
restarts both engines. No chip reset or layout change is required.

| Interruption | TX words at halt, E0 / E1 | Reset stimulus |
| --- | --- | --- |
| Pending SET_ADDRESS 9, before status acknowledgement | 0 / 2 | Direct service call |
| Device descriptor at address 7, first packet queued | 1 / 4 | 10 ms SE0, sampled twice via SPI |
| Unsupported qualifier after STALL | 0 / 0 | Direct service call |

After each interruption the device ignored addresses 7 and 9, answered
an empty IN at zero with NAK and completed a fresh four-byte descriptor
read with DATA1 and status ACK. SRAM RTL and functional gates agreed.
The caller must detect reset and keep the bus quiet during recovery.
The test covers transaction boundaries. It does not interrupt an active
transmit symbol or prove service at arbitrary host pacing.

## Ethernet CRC-32 on E0

The [47-family filters](frozen-challenges.md#two-ethernet-filters) compared
a few fields and the received FCS to constants. A changed payload could
pass with its old FCS. The [new compiler](../sw/host/pex_station.py)
uses 64 words on E0 and 62 on E1. At 40 MHz, E1 receives Manchester on G3
and forwards 32 words, starting at the destination MAC and including the
FCS. E0 feeds them least significant bit first into its existing CRC unit.

| Register | Value |
| --- | --- |
| CRC_CFG | 0x00FF |
| CRC_POLY_HI / LO | 0x04C1 / 0x1DB7 |
| CRC_RESID_HI / LO | 0xC704 / 0xDD7B |

E0 checks the full 32-bit raw residue and raises IRQ 2 on success.
E1 also requires the request's expected FCS. Only then does the chain
reverse direction to supply the response. The first driven frame begins
433 clocks after the request, or 10.825 µs. The minimum is 384 clocks.
The response FCS is still computed before loading the firmware.

Both the ARP and echo tests returned the expected Scapy frame without
management traffic. Both rejected a changed target with a new FCS,
a flipped FCS bit and three stale-FCS changes in the source, payload
and padding. All 12 traces agreed between SRAM RTL and functional gates.
CRC is an error check. Different frames can share a CRC. This remains
a fixed, one-shot responder for 64-byte frames. Reload before the next
exchange. A truncated input can leave an engine waiting for more data.

## Reproduce

Use the [frozen workflow](../.github/workflows/frozen.yaml) for the
pinned netlist and byte comparisons. The v1.9 workflow runs 29 cases per mode. It compares 25 JSON records byte for byte. For ADB, SIRC, DALI and RC5 it allows a first-edge offset of at most one clock and checks every subsequent edge relative to that start.
To repeat the two affected suites locally, follow the
[RTL setup](frozen-challenges.md#reproduce) and run the following.

```sh
for item in station:25 abort:20.832; do
  make -C test SRAM=yes CODEC1=yes PEX_CLK_NS="${item#*:}" COCOTB_TEST_MODULES="bench.rtl_${item%:*}" COCOTB_PLUSARGS=-none
  python -m cocotb_tools.check_results test/results.xml || exit 1
done
```
