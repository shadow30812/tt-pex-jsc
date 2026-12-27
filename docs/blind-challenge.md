# Three transactions after hardening

This draw measures whether new firmware can drive three previously untested
peripherals on the released PEX layout. Each pair uses related interfaces.
A success demonstrates a transaction, not a complete device driver.

## Rules fixed before the draw

Use [drand quicknet round 35183732](https://api.drand.sh/v2/beacons/quicknet/rounds/35183732),
scheduled for 27 December 2026 at 06:56 UTC. If the endpoint is down, wait for
the same round. Hash the 48 signature bytes with SHA-256. For each of the first
three digest bytes in order, choose the even or odd column by its low bit.
Run `python3 tools/blind/draw.py round.json` to reproduce the selection.
The script checks the record format and derives the randomness. It does not
authenticate the beacon signature.

| Byte | Even | Odd |
| --- | --- | --- |
| 0 | TLC5620 DAC channel B, gain 1, code 0x5A, with LOAD | SPI RGB LED, two colours 0x123456 and 0xABCDEF |
| 1 | AVR ISP programming enable with the 0x53 echo | ADNS5020 write register 0x0A with 0x5A |
| 2 | CC1101 write register 0x0D with 0x21 | nRF24L01 write RF_CH with channel 42 |

No redraws or substitutions. Publish all results, including failures. Add the
programs only after the round. Load each through the SPI host into at most 64
words per engine. Use 50 MHz, the existing SRAM RTL and the archived gate
netlist from [run 52041031270](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52041031270)
with SHA-256 `a9d249cb5790de1627e06834f977f7d91934c819e6bb67f1d5dd308089dcf9dd`.
Keep the RTL, netlist, assembler and physical design unchanged.

A pass requires a pin monitor to check the transaction against the table on
RTL and gates, plus matching annotations from the corresponding stock sigrok
decoder on both captures. A target model may drive the reply. Save the raw
samples, decoder output and simulation results. Score one point per passing
row out of three. Report partial evidence separately.
