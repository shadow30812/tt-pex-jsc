# Three transactions after hardening

The [second draw](diverse-draw.md) uses different wire protocols and has its own rules, round and score.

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

## Results

GitHub [recorded the rules](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52071374970)
at 06:51:57 UTC, 243 seconds before the round. The [saved record](../tools/blind/round.json)
gave digest `3140f4d7b332ce388850b3aab61042d7355dbc0ce21030cccf149611001f71a2`.
The bytes 31, 40 and f4 in hex chose odd, even and even. The chain-specific
endpoint returned the same result after the second API host returned HTTP 502.

**Local score 3/3.** The pin tests and stock sigrok decoders passed on SRAM
RTL and the matching 50 MHz functional netlist. Each program ran on engine 0
with divider 10. G0 carries data, G1 clocks it and G8 supplies simulated replies.

| Program | Words | G2 | TX FIFO words in hex | Evidence and limits |
| --- | ---: | --- | --- | --- |
| [rgb_led_spi](../sw/firmware/rgb_led_spi.pex) | 8 | Unused | 1234 56AB CDEF | Two RGB triples across a word boundary. No LED latch or optical test. |
| [avr_isp](../sw/firmware/avr_isp.pex) | 10 | RESET_N | AC53 0000 | Programming enable, RX words 00AC 5300. RESET stays low. No power-up sequence or flash programming. |
| [cc1101](../sw/firmware/cc1101.pex) | 9 | CS_N | 0D21 | Wait for SO low, write FREQ2 with 21. No RF transmission. |

The [pin monitor](../sw/bench/blind_capture.py) checks the data and reply.
The [decoder check](../sw/bench/blind_check.py) compares the observed samples
with the selected transactions. The unselected ADNS5020 candidate named
Minimum_Pixel, a measurement register. That proposed write would not establish
a useful setting. The published table stays intact for audit.

## Three further cases outside the draw

These use the same divider and pins. Only TDM adds a protocol family.

| Program | Words | G2 | TX FIFO words in hex | Checks |
| --- | ---: | --- | --- | --- |
| [tdm_audio](../sw/firmware/tdm_audio.pex) | 9 | Frame sync | 8001 7FFE 5555 AAAA | One sync bit then four 16-bit slots. All 64 data clocks are 800 ns apart. No continuous playback. |
| [tlc5620](../sw/firmware/tlc5620.pex) | 7 | LOAD | 4B40 | Eleven falling edges, DAC B, gain 1, code 90. LDAC tied low. The decoder calculates voltage, no analog measurement. |
| [nrf24l01](../sw/firmware/nrf24l01.pex) | 12 | CSN | 252A | Write RF_CH 42, read STATUS 0E with CE held low. No over-the-air test. |

All three passed the [pin checks](../sw/bench/followup_capture.py) and
[external decoders](../sw/bench/followup_check.py) locally on RTL and gates.

## Reproduce

Use the [draw workflow](../.github/workflows/draw.yaml) for both modes.
With the test dependencies and Ubuntu 24.04 sigrok-cli installed, run the
following from the repository root for RTL. For gates, use the workflow's
verified netlist and PDK and replace `SRAM=yes CODEC1=yes` with `GATES=yes`
in a separate build directory.

```sh
python3 tools/blind/draw.py tools/blind/round.json
export PYTHONPATH="$PWD/sw" PEX_CAPTURES="$PWD/draw-captures"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.blind_capture,bench.followup_capture
python3 sw/bench/blind_check.py "$PEX_CAPTURES"
python3 sw/bench/followup_check.py "$PEX_CAPTURES"
```
