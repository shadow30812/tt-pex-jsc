# Three different signals on a frozen chip

The [first draw](blind-challenge.md) tested three synchronous serial peripherals.
This second draw uses no SPI on the protocol pins. The host still loads the
programs through the chip's normal SPI port.

## Rules published before selection

Use [drand quicknet round 35197012](https://api.drand.sh/v2/beacons/quicknet/rounds/35197012)
on 27 December 2026 at 18:00:00 UTC. Hash its 48 signature bytes with
SHA-256. For rows 0, 1 and 2 use the low bit of digest bytes 0, 1 and 2,
respectively. Zero selects the left choice. One selects the right.
If the service is unavailable, wait for that round. No substitutions,
redraws or changes to these selections. Report all failures.

| Row | Zero | One |
| --- | --- | --- |
| 0. Power signaling | USB PD SOP GoodCRC control packet, message ID 0, valid CRC32, 300 kbit/s, decoder usb_power_delivery | Qi signal strength packet, header 01, value 55 hex, XOR 54 hex, 2 kbit/s, decoder qi |
| 1. Identification or remote control | EM4100 Manchester tag 123456789A hex at 64 cycles per bit and 125 kHz carrier equivalent, decoder em4100 | RC6 mode 0 infrared envelope, toggle 1, address 05, command 11 hex, decoder ir_rc6 |
| 2. Peripheral control | Native SD CMD0 with zero argument and CRC end byte 95 hex, decoder sdcard_sd | SWIM system reset command with correct parity and simulated ACK, decoder swim |

One point per row, maximum three. After the round, write a new PEX program
for each selection. No precomputed waveform file may drive the pads.
Host framing and packing into FIFO words are allowed. Each engine has
64 instruction words. Use the 50 MHz clock and unchanged SRAM RTL plus
the archived functional gates from [run 52041031270](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52041031270).
Require netlist SHA-256 `a9d249cb5790de1627e06834f977f7d91934c819e6bb67f1d5dd308089dcf9dd`.
PEX must generate the selected transaction. Any simulated peer may only
supply response bits. Check payload and timing independently at the pads.
Require the named stock sigrok decoder to identify the transaction or its
payload in both traces. Publish raw captures, annotations and test results.
An undecodable example earns zero even if the pin test passes. Analog
interfaces, complete stacks and physical devices are outside this test.
Any later implementation of an unselected option earns no draw points.

Reproduce the selection with `python3 tools/blind/diverse.py round.json`.
The script checks round identity and digest consistency. It does not
authenticate the beacon signature.

## Result

**3/3** in [run 52149837664](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52149837664).
Every selection passed its pin receiver and stock decoder on SRAM RTL
and the archived functional gates. The three raw captures and all three
decoder reports matched byte for byte between modes.

[Run 52150518885](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52150518885)
passed five unscored cases per mode. All five traces and both decoder
reports also matched byte for byte. Neither run used SDF delays.

## Selection and test fixtures

[GitHub recorded the rules](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52148600603)
at 17:57:06 UTC, 174 seconds before the round. The
[saved response](../tools/blind/diverse-round.json) gives digest
`42021c29ee982123aed9b6a1449eb34d10e97e78559f4c30b14f2e2fe014e54c`.
The first three bytes are even, so all three selections came from the left.

| Selection | Engine 0 program | What the receiver checks |
| --- | --- | --- |
| USB Power Delivery | [pd_crc](../sw/firmware/pd_crc.pex), 24 words | G0 biphase mark timing, alternating preamble, SOP, sink GoodCRC header 0041, CRC a8bb6cbb and EOP |
| EM4100 | [em4100](../sw/firmware/em4100.pex), 16 words | G0 Manchester halves of 256 µs, header, tag 123456789A, ten row and four column parity bits, stop |
| Native SD | [sd_native](../sw/firmware/sd_native.pex), 13 words | G0 CMD on G1 rising edges at 250 kHz, 80 idle clocks, 48 CMD0 bits including CRC7 and end bit, eight trailing clocks |

The [host](../sw/bench/rtl_diverse.py) supplies PD symbols, tag data with
parity and the SD command. PEX generates transitions. These examples stop
at the digital interface. They exercise no PD negotiation, RFID coil,
SD card response or data transfer. Native SD and the earlier SPI-mode
SD transaction count as one family in the catalogue.

Run the [diverse workflow](../.github/workflows/diverse.yaml) to collect
one byte per 50 MHz sample, G0 in bit 0 and G1 in bit 1 for SD. Each
artifact includes the raw files, sigrok annotations and cocotb results.
To repeat the [receiver checks](../sw/bench/diverse_check.py) with
sigrok-cli installed, run `PYTHONPATH=sw python3 sw/bench/diverse_check.py captures/rtl`
and repeat with `captures/gate`.

The first RTL pass decoded PD and SD. The tag passed the independent
Manchester and parity checks, but sigrok's default polarity produced no
tag. Selecting the stock decoder's `polarity=active-low` option decoded
the same unmodified samples. The firmware and selection stayed fixed.

## Unscored follow-up

The other three choices have separate [program tests](../sw/bench/rtl_more.py),
[receivers](../sw/bench/more_check.py) and a [workflow](../.github/workflows/signals.yaml).
Each uses engine 0 and G0 at a 50 MHz chip clock. None earns a draw point.

| Program | Host input | Pin check and limits |
| --- | --- | --- |
| [qi_strength](../sw/firmware/qi_strength.pex), 25 words | Three FIFO words, 15 preamble ones then 01 55 54 hex with start, odd parity and stop | 2 kbit/s signal strength 85 and XOR checksum. Digital modulation envelope only. |
| [rc6](../sw/firmware/rc6.pex), 27 words | One word 0511 hex | Mode 0 leader, double-width toggle 1, address 05, command 11 hex. A half-bit lasts 22,220 clocks. An external transmitter must supply the IR carrier. |
| [swim_srst](../sw/firmware/swim_srst.pex), 11 words | No FIFO input. The host reads two reply samples. | On an already active bus, send start, SRST 000 and even parity. Release G0 for a simulated ACK, NACK or silence. No device entry or memory operations. |

For [low-speed SWIM](https://www.st.com/resource/en/user_manual/cd00173911-stm8-swim-communication-protocol-and-debug-module-stmicroelectronics.pdf),
a zero drives low for 20 ticks then releases for two. A one reverses those
durations. At 4 MHz that gives 250 and 25 chip clocks. PEX samples the reply
at ticks 1 and 11. The installed sigrok SWIM decoder failed on startup
with a missing `samplerate` attribute. Only the pin receiver and returned
samples count for SWIM. Run `PYTHONPATH=sw python3 sw/bench/more_check.py captures/rtl`
on the follow-up artifact and repeat for gates.

For RC6, sigrok printed the mode, toggle and all 16 payload bits but
omitted the final address and command summaries. The checker requires
the complete bit sequence, including the leading zeros in 05 and 11.
