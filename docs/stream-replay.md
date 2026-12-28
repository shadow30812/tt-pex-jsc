# Protocols added after the 50 MHz layout

[Single-word firmware](after-v17.md) covers an ADB command, DALI forward frame and RC5 and Sony SIRC envelopes on G0. The three overlapping stream examples retain their original results.

[Run 52041031270](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52041031270)
produced the routed design at `38378f8`. The [replay workflow](../.github/workflows/replay.yaml)
checks the commit, PDK and SHA-256 of that netlist before loading the later
firmware. It runs the two [clocked peripherals](clocked-pins.md) written
before this layout and the eleven examples below at 50 MHz.

## Where the work happens

The host constructs each frame in [pex_stream.py](../sw/host/pex_stream.py).
It packs sixteen levels per little-endian FIFO word, earliest level first.
One three-instruction [program](../sw/firmware/pin_stream.pex) initializes
G0 high, enables its driver and emits one level every four ticks.
Program engine 0 over SPI. Set the divider to the chip clock divided by
four times the symbol rate. Assign G0 to owner 2 and queue up to four words
before starting. The host refills the FIFO for longer frames.
An empty FIFO stretches the previous level. Pad the last word with idle ones.

These are eleven wire-format demonstrations using one transmitter.
Framing, checksum calculation and bit packing run on the host. The chip
generates timed output. The examples do not implement receive processing,
bus arbitration, physical transceivers or complete device stacks.

| Format | Clock or symbol timing | What the pin test reads |
|---|---|---|
| [Modbus RTU](https://www.modbus.org/file/secure/modbusoverseriallegacy.pdf) | 19,200 baud, 8N2 | Unit 1, read ten holding registers at 0, CRC C5 CD and trailing silence |
| [UBX](https://content.u-blox.com/sites/default/files/documents/u-blox-X20-HPG-2.03_InterfaceDescription_UBXDOC-304424225-20728.pdf) | 115,200 baud | MON-VER poll with checksum 0E 34 |
| [Dynamixel 1.0](https://emanual.robotis.com/docs/en/dxl/protocol1/) | 1 Mbaud | Ping device 1, checksum FB |
| [CRSF](https://github.com/tbs-fpv/tbs-crsf-spec/blob/main/crsf.md) | 416,666 baud | Battery telemetry, 16.8 V, 1.5 A, 1,234 mAh and 76 percent |
| [MAVLink 1](https://mavlink.io/en/services/heartbeat.html) | 57,600 baud | HEARTBEAT from system 1, sequence 42, checksum 11 32 |
| MSP v1 | 115,200 baud | API version request, empty payload, XOR byte 01 |
| [SLIP](https://www.rfc-editor.org/rfc/rfc1055.html) | 115,200 baud | Payload 01 C0 DB 02 with both escape sequences. Framing only |
| [MIDI](https://midi.org/about-midi-part-3midi-messages) | 31,250 baud | Channel 1 volume control, value 64 |
| [DALI](https://onlinedocs.microchip.com/oxy/GUID-0CDBB4BA-5972-4F58-98B2-3F0408F3E10B-en-US-1/GUID-910C4B97-3A38-4F04-A78A-DF74EE1A3612.html) | 1,200 bit/s | Manchester forward frame FE 80 with start and idle stop interval |
| [RC5](https://kernel.org/doc/html/next/userspace-api/media/rc/rc-protos.html) | 889 µs half-bit | Active-low receiver envelope, toggle 1, address 5 and command 17 |
| [Sony SIRC](https://kernel.org/doc/html/next/userspace-api/media/rc/rc-protos.html) | 600 µs unit | One 12-bit receiver envelope, address 1 and command 21 |

Both infrared examples omit the optical carrier and repeat sequence.
The [receiver](../sw/bench/stream_pins.py) reads edge intervals and fixed
payload fixtures independently of the host encoder. Model tests use a
short divider and check that truncated captures fail. RTL and gate
tests use the actual divider and clock. These cases are separate from the
15 sigrok checks.

## External decoding at 50 MHz

Four [sigrok checks](../sw/bench/stream_check.py) read the observed G0 edges.
Modbus RTU must request ten holding registers from address zero on slave 1
with a valid CRC. MIDI must set channel 1 volume to 64. DALI must broadcast
arc power level 128. For RC5 the decoder reports toggle 1, address 5 and
command 17. It has no label for that command on the selected VCR, so the
test checks the number. The capture starts before RUN and ends after the
idle interval. It contains one sample per chip clock.

```sh
export PYTHONPATH="$PWD/sw" PEX_STREAM_CAPTURES="$PWD/stream-captures"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.rtl_stream COCOTB_TEST_FILTER='midi|modbus|dali|rc5'
python3 sw/bench/stream_check.py "$PEX_STREAM_CAPTURES"
```

The [gate job](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52071284643)
uses the same filter on the archived netlist.

## Reproduce locally

```sh
export PYTHONPATH="$PWD/sw:$PYTHONPATH"
python -m pytest -q sw/tests/test_stream.py
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.rtl_clocked,bench.rtl_stream
```
