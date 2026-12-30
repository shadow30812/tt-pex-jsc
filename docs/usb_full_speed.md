# Full-speed USB enumeration at 48 MHz

[Two autonomous control writes](m6-autonomy.md#usb-control-writes) now run on a dedicated firmware pair. The Linux path described below still depends on SPI service.

The [preaddressed EP0 responder](autonomous-transactions.md#usb-from-setup-through-status) starts before SETUP and serves repeated four-byte or eight-byte reads without management traffic. Its address is fixed at compile time. General enumeration still needs service.

[The v1.9 firmware](wire-recovery.md) handles USB retries through status OUT and answers two ARP senders without reloading after a rejected frame.

[The v1.8 replay](after-v17.md) tests three IN responses to a short descriptor read at 48 MHz and three fixed Ethernet replies per image at 40 MHz. SPI stays idle during those sequences. Setup and recovery still need host support.

[Follow-up tests](recovery.md) cover queued USB replies during reset and a full-frame Ethernet CRC-32 check on the same layout.

[Service-delay tests](host-independence.md#full-speed-usb-at-48-mhz) check 1, 8 and 32 consecutive NAKs followed by a successful control transfer.

The [50 MHz layout](protocols.md) runs this demo at 20.832 ns per clock
(48.003 MHz). The firmware uses four clocks per bit. At 50 MHz the same
loop would send 12.5 Mbit/s. At 60 MHz it would need five clocks per bit
and new receive-phase and turnaround tests. Neither change is verified.
Low-speed USB passed at 50 MHz with different firmware.

The endpoint-zero demo exchanges real USB packets on simulated G2 (D+) and
G3 (D−). A reference USB host drives the bus. A separate SPI service reads
the requests the chip received and queues its responses. The host allows
time for that service between transactions. The test checks the device's
response time within each transaction.

## Linux and reset coverage

[Linux configured EP0](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52235436487)
through a USB/IP adapter on SRAM RTL. The adapter returns data sampled
on the simulated pads. It schedules the packets and leaves time for SPI.
A separate [reset case](frozen-challenges.md#linux-as-usb-host) restored
address zero after 10 ms of SE0 while the configured device was idle.
The limits below describe the original packet fixture.

## What the host sees

1. Read the first eight device descriptor bytes at address zero. Drop an
   ACK and check that the repeated IN returns the same bytes and toggle.
2. Set address 7. The address changes only after the status ACK. The old
   address goes silent and an unprepared IN at the new address gets NAK.
3. Read the 18-byte device descriptor in packets of 8, 8 and 2 bytes.
   Read the nine-byte configuration header and then the complete 18-byte
   configuration. Each read ends with a zero-length OUT status packet.
4. Read configuration zero, select configuration one and read it back.
   A separate negative case corrupts SET_ADDRESS and checks that the
   service drains the speculative FIFO words without adopting the address.

## How eight bytes fit

Engine 1 runs `usb_fs_dev` (64 instructions). Set CDC_CTRL to 0x055B,
CDC_BITP to 64, CDC_PINS to 2, CDC_SYNC to 0x8000 and CDC_SMASK to 0xFF00.
Engine 0 runs `usb_fs_crc` (44 instructions). Reserve G19 and IRQ 4 for
the length and CRC verdict. Both engines run at divider 1.

The SPI service in `sw/host/pex_usb_ep0.py` queues the header and three
body words in engine 1. Engine 0 holds the remaining words and forwards
them as engine 1 makes space. The host supplies the transmit CRC. On receive,
engine 0 checks CRC-16. Read G19 before acting on the SETUP words. The
service patches two address comparison instructions over SPI while the
engine is halted, after the host acknowledges SET_ADDRESS.

At 20.832 ns per clock, the RTL test measured 28 clocks for ACK and 15 for
IN replies (7 and 3.75 bit times). The earlier [four-byte demo](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51586496688)
used 14 clocks for IN. The new firmware clears the comparison register
before decoding the PID at a nonzero address.

## Further control requests

The [extended test](../sw/bench/rtl_ep0.py) runs twelve control requests.
It reads device and interface status, reads and selects alternate setting
zero, then returns to the addressed state with SET_CONFIGURATION(0).
GET_INTERFACE before configuration, an unknown interface and an unavailable
string descriptor each produce two STALL replies to IN. The next supported
SETUP restores NAK until the SPI service queues a reply.

The [SPI service](../sw/host/pex_usb_ep0.py) halts engine 1 and changes
the fallback handshake at word 19 while the bus is idle. It checks the
original opcode and refuses to replace a queued reply. This covers the
tested control transfers with an IN stage. It does not implement arbitrary
OUT payloads or asynchronous cancellation of an outstanding transfer.

## Reproduce

From the project root with the simulation environment active, run

```sh
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_usb_fs_line,test_usb_fs_device,bench.rtl_ep0
python -m cocotb_tools.check_results test/results.xml
```

The fixture starts after chip reset and uses synchronous bit timing.
It does not exercise USB attach, bus reset recovery, arbitrary host pacing,
all unsupported requests, general endpoints or electrical compliance.
The descriptor IDs are test placeholders. No real computer or USB PHY was used.
