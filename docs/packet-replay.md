# Sending a custom Ethernet frame at 40 MHz

[Follow-up tests](recovery.md) cover queued USB replies during reset and a full-frame Ethernet CRC-32 check on the same layout.

The [host compiler](../sw/host/pex_eth.py) accepts a destination, a unicast
source, an Ethernet II type and 0 to 54 payload bytes. It pads payloads
shorter than 46 bytes and calculates the FCS. Each new frame needs a program
reload. The original fixed-frame receiver remains unchanged.
[Two additional responders](frozen-challenges.md#two-ethernet-filters)
originally waited 412 clocks. The [CRC-32 version](recovery.md) waits 433 clocks.
They use a separate program pair and need no SPI during the exchange.

```python
from host.pex_eth import compile_packet

programs, fifo = compile_packet(bytes.fromhex("020304050607"),
                                bytes.fromhex("02112233abcd"), 0x88B6, b"PEX")
```

Load both programs, set both dividers to 1 and give G0 to engine 1.
Set CDC_BITP to 64, CDC_CTRL to 0x205 and CDC_PINS to 0 on engine 1.
Enable both engines, queue the four FIFO words on engine 1, then run
engine 0 followed by engine 1. The [pin bench](../sw/bench/rtl_packet.py)
shows the full sequence. No host refill is needed once transmission begins.

## Why the payload stops at 54 bytes

Engine 1 starts with four words in its FIFO. Engine 0 uses 63 instructions
to supply another 21 words through chain_out and one to halt. Backpressure
stalls the producer whenever the FIFO fills. Engine 1 uses at most 62
instructions for preamble, FIFO reads, up to eleven more literal words and
termination. Together these hold 72 bytes including the 14-byte header and
four-byte FCS. An odd final byte uses an eight-bit output instruction.

The bench reconstructs every Manchester bit from four pin samples. It checks
the preamble, frame bytes, FCS with a separate bitwise implementation and
9.6 µs of idle. The boundary tests send 0, 46, 47 and 54 payload bytes.
[Compiler tests](../sw/tests/test_packet.py) cover all 55 lengths and reject
oversize payloads, malformed addresses, multicast sources and length fields.

## Thirteen host-built packet examples

The [fixtures](../sw/host/pex_packets.py) exercise the same transmitter.
They demonstrate individual packets, not thirteen autonomous protocol stacks.
The test saves bytes decoded from the pin waveform to PCAP without the
preamble or FCS. The [offline checker](../sw/bench/network_check.py)
uses tcpdump and never opens a network interface.

| Traffic | Evidence from the captured frame |
| --- | --- |
| ARP and 802.1Q | Address request on an untagged link and VLAN 37 |
| LLDP | Interface P0 and 120-second lifetime |
| MAC PAUSE and EAPOL | PAUSE opcode with 32 quanta and EAPOL-Start version 2 |
| PTPv2 | One Sync message with a fixed timestamp, no synchronization loop |
| ICMP and ICMPv6 | Echo requests with identifier 4660 and sequence 1 |
| DNS and TFTP | A query for pex.test and an octet-mode read request for demo.bin |
| Syslog and RIP v2 | A sample log record and a routing table request |
| CoAP | Confirmable GET /pex. tcpdump checks UDP and the checksum. The checker reads the CoAP bytes directly. |

See the [local commands and gate workflow](field-interfaces.md#reproduction).
The tests exercise digital Manchester signals. No physical Ethernet link,
network replies, retransmission or continuous packet service is claimed.
