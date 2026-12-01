# Line coding, CRC and USB
<!-- summary: How a link with no clock wire stays in sync: NRZ, NRZI, Manchester, bit stuffing, sync patterns and clock recovery; differential signalling; how CRCs detect errors and how a shift-register LFSR computes them; and USB low speed as the case that needs all of it, with PEX's codec and CRC unit, up to a USB device that answers within the 7.5-bit turnaround. -->

UART (chapter 14) works without a clock wire because frames are short: the receiver resyncs on
every start bit, and 10 bits of clock error are tolerable. Faster links with long packets cannot
do that. They need **line coding**, which puts timing information into the data itself, and a
**CRC** to detect the errors that will occasionally happen. USB is the example the competition
named as a stretch goal, and PEX supports its low-speed mode with two hardware helpers.

## Why long frames lose sync

The receiver's clock and the transmitter's clock are never exactly the same. A receiver that
times bits only from the start of a packet drifts by the frequency difference times the packet
length. With 1 % error, after 50 bits the sampling point has moved half a bit, and the receiver
samples the wrong bit. The fix is to **resynchronise on every transition** of the data. But a
long run of identical bits has no transitions, so the code must guarantee some.

## Line codes

A **line code** maps data bits to levels on the wire.

| Code | Rule | Transitions guaranteed? | Used by |
|---|---|---|---|
| **NRZ** (non-return to zero) | 1 = high, 0 = low | No: a run of equal bits is flat | UART, SPI, CAN |
| **NRZI** (NRZ inverted) | 0 = change level, 1 = keep level (USB's convention) | Only for 0s | USB |
| **Manchester** | A transition in the middle of every bit: 1 = low→high, 0 = high→low (IEEE 802.3; some links use the reverse) | Yes, every bit has one in the middle | 10BASE-T Ethernet, many RF links |

Manchester always has a transition but needs twice the bandwidth. NRZI keeps the bandwidth and
guarantees transitions for 0s; for 1s, it needs **bit stuffing**.

### Bit stuffing

The transmitter counts consecutive 1s. After a fixed number (6 in USB), it **inserts a 0** that is
not data. In NRZI a 0 is a transition, so the line never stays flat for more than 7 bit times.
The receiver counts the same way and **removes** the 0 after six 1s. If it sees seven 1s in a row,
that is a **stuff error**: the packet is corrupt.

Stuffing makes the packet length depend on the data, which is one reason firmware cannot easily
do it bit by bit at speed.

### Sync patterns and packet ends

A receiver also needs to find the **start** of a packet. Packets begin with a **sync pattern**
(USB: `KJKJKJKK`, eight NRZI-coded bits that end in two Ks), which gives the receiver transitions
to lock its sampling phase and a fixed marker for the first data bit. The **end of packet**
(EOP) is a pattern that cannot occur in data; in USB, both data wires low for two bit times.

### Clock recovery

The receiver runs its own bit-time counter at a nominal rate and, on every transition it sees,
**restarts the counter** so that it samples in the middle of the next bit. This is the simplest
**clock recovery**: a hard resync on each edge. Since stuffing guarantees an edge at least every
7 bits, the drift between edges stays small.

## Differential signalling

Instead of one wire against ground, a **differential pair** carries a signal and its inverse on
two wires (D+ and D−). The receiver looks at the *difference*. Noise that hits both wires equally
(**common-mode** noise) cancels out, and the pair radiates less. USB, Ethernet, LVDS and CAN are all
differential.

USB names the two normal states of its pair:

| State | Low speed D+ | Low speed D− |
|---|---|---|
| **J** (idle) | 0 | 1 |
| **K** | 1 | 0 |
| **SE0** (single-ended zero) | 0 | 0 |

A low-speed device has a 1.5 kΩ pull-up on D−, which is how the host knows a low-speed device is
attached and why J is D− high.

## CRC: detecting errors

A **checksum** is extra data computed from a message, sent with it, and recomputed by the receiver.
If they differ, the message was damaged. The best simple checksum for serial links is the **CRC**
(cyclic redundancy check).

### The mathematics, briefly

Treat the message bits as the coefficients of a polynomial over GF(2), arithmetic where addition
is XOR and there are no carries. Choose a **generator polynomial** G of degree W. The CRC is the
**remainder** of dividing the message (shifted left by W bits) by G, using that carry-less
arithmetic. The sender appends the remainder; the receiver divides the whole thing and expects a
fixed remainder (zero, or a known **residue**).

A well-chosen W-bit CRC detects all single-bit errors, all double-bit errors in reasonable
lengths, all odd numbers of errors (if G has the right factor), and every **burst** of errors no
longer than W bits. That is why short CRCs protect even long packets well.

### The hardware: an LFSR

The long division is done one bit at a time by a **linear-feedback shift register** (LFSR): a
W-bit register that shifts left each bit and XORs in the polynomial when the bit shifted out
differs from the incoming message bit:

```
fb = R[W-1] ^ bit         # the bit falling off the top, XOR the incoming bit
R  = (R << 1) & mask(W)
if fb: R = R ^ POLY
```

A few flip-flops and XOR gates, one bit per clock. Real CRC standards add details: an initial
value (often all ones, so leading zeros are not invisible), bit reflection (LSB-first links), and
a final XOR.

| Name | W | Polynomial | Used in |
|---|---|---|---|
| CRC-5/USB | 5 | 0x05 | USB token packets |
| CRC-16/USB | 16 | 0x8005 | USB data packets |
| CRC-16/CCITT | 16 | 0x1021 | XMODEM, HDLC, many radios |
| CRC-15/CAN | 15 | 0x4599 | CAN bus |
| CRC-8/SMBus | 8 | 0x07 | SMBus / PMBus |

> **In PEX** The CRC unit (`src/pex_crc.v`, engine 0 only in the submitted build) is that LFSR,
> 1 to 32 bits wide, with a 16-bit queue so `IN` and `OUT` can feed it bits as they pass to and
> from the pins (the `crc` flag in those instructions). Presets cover the five standards above
> plus parity; custom polynomials are possible. `docs/isa.md` section 11 lists the presets with
> their check values for the string "123456789", and formal property F-CRC-1 proves the unit
> equals a textbook long division (chapter 13).

## USB low speed

**USB** is a host-controlled bus: the host sends every transaction, devices only answer. Low speed
runs at **1.5 Mbit/s** on a differential pair, with a tolerance of ±1.5 % on the bit rate.

A packet on the wire:

```
SYNC (KJKJKJKK) | PID (8 bits) | payload, LSB first | CRC5 or CRC16 | EOP (SE0, SE0, J)
```

- **NRZI** coding with **bit stuffing** after six 1s;
- the **PID** (packet identifier) says what the packet is: a token (`SETUP`, `IN`, `OUT`), data
  (`DATA0`, `DATA1`) or handshake (`ACK`, `NAK`, `STALL`); its upper 4 bits are the lower 4 inverted,
  as a check;
- tokens carry a 7-bit address and 4-bit endpoint protected by **CRC-5**; data packets carry up to
  8 bytes (low speed) protected by **CRC-16**;
- the **EOP** is two bit times of SE0, then J; after it the transmitter lets go of the bus.

![USB low-speed waveform](../../docs/figures/usb_ls_tx.svg)

A device must also answer within a short **turnaround** time and keep track of DATA0/DATA1
toggling, which is protocol logic in firmware.

> **In PEX** The line codec (`src/pex_codec.v`, engine 1 only in the submitted build) does the
> per-bit work at line rate: NRZI or Manchester coding, bit stuffing and unstuffing, sync-pattern
> hunting, hard resync on every edge for clock recovery, SE0 detection and the EOP sequence, on a
> single pin or a differential pair. The engine just moves bytes in and out with `OUT codec` and
> `IN codec`. The codec's bit period is in sixteenths of a cycle: at 37 MHz a USB low-speed bit is
> 24.67 cycles, and the nearest sixteenth is well inside ±1.5 %. `test_usb_ls` sends and receives
> low-speed packets checked by reference encoders and decoders written from the USB 2.0
> specification (`sw/tests/test_codec.py`).

### A USB device: answering in time

A device must answer the host within the **turnaround** window: between 2 and 7.5 bit times after
the host's end of packet, about 5 µs at low speed. A host microcontroller behind an SPI link
needs longer than that just to read one FIFO word, so the time-critical answers must come from
the engines themselves. The protocol work splits by urgency:

| Who | What | How fast |
|---|---|---|
| Engine 1 (line codec) | Receive every packet; send ACK, NAK or the queued data packet | Within 7.5 bit times |
| Engine 0 (CRC unit) | Check the CRC-16 of each data packet, pass the bytes to the host | Before engine 1 must answer |
| Host CPU | Descriptors, addresses, DATA0/DATA1 toggle, what to queue next | Any time: a NAKed IN is retried |

The trick that makes the slow host acceptable is that USB **retries**: if the device has nothing
ready for an IN token it answers NAK, and the host asks again later. So the engines only ever
need to answer *something* correct immediately; the host CPU fills in the content at its own
pace.

> **In PEX** `usb_dev.pex` (engine 1, 59 of 64 words) receives each packet with the codec and
> chains its bytes to engine 0 through the inter-engine FIFO link; `usb_crc.pex` (engine 0, 22
> words) passes them to the host and checks the CRC-16, reporting the verdict on a virtual pin
> that engine 1 reads. Engine 1 then ACKs a good DATA packet, stays silent for a bad one (as USB
> requires), and answers an IN with the host's queued packet or NAK. Against a reference USB
> host written from USB 2.0 chapter 8, a control read (SETUP, DATA0, IN, zero-length OUT status)
> gets every answer 2.5 bit times after the host's end of packet, also with the host's clock
> 1.5 % off (`sw/tests/test_usb_dev.py`, chip test `test_usb_dev`). A full enumeration with a
> real PC is still to be done on silicon.

> **Note** USB full speed (12 Mbit/s) and 10BASE-T Ethernet (10 Mbit/s Manchester) are out of
> reach at a 40 MHz-class clock: a full-speed bit is about 3.3 cycles, so ±1 cycle of
> synchroniser jitter is 30 % of a bit, and a 10BASE-T half bit is 2 cycles; 10BASE-T also needs
> ±2.5 V analog drivers and a transformer (`guide/10_codec.md` has the arithmetic).

## Summary

- Long packets without a clock wire need transitions to resynchronise: NRZI plus bit stuffing,
  or Manchester.
- Sync patterns mark packet starts; special line states mark packet ends.
- Differential pairs reject common-mode noise; USB's J, K and SE0 are pair states.
- A CRC is the remainder of polynomial division over GF(2), computed by an LFSR one bit per clock.
- USB low speed combines all of it; PEX's codec and CRC unit do the per-bit work, firmware does
  the packets.
- A USB device must answer within 7.5 bit times; PEX's two engines answer on their own and leave
  everything that can be retried to the host CPU.

Next: [The engineering workflow](16_workflow.md).
