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
