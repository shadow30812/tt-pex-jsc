# Eight firmware examples at 50 MHz

[Single-word firmware](after-v17.md) covers an ADB command, DALI forward frame and RC5 and Sony SIRC envelopes on G0. The three overlapping stream examples retain their original results.

On the [50 MHz Acorn](../fpga/serial/README.md), LIN uses divider 651 and DMX512 uses 50. The Pi received eight repetitions of each fixed frame on K2. The table below gives the 50 MHz simulation settings.

For later programs on the 50 MHz layout see [Joybus and SHT1x](frozen-challenges.md#peripheral-setup). The original 48 MHz measurements follow below. Set PEX_CLK_NS=20.832 to reproduce those dividers.

Each example runs on engine 0 alone. The longest uses 43 of 64 words. No example changes the RTL, needs an instruction reload during transfer or uses more than the four words available in either FIFO. These examples brought the catalogue to 23 protocol families, counting both USB speeds together. A family here means a demonstrated wire operation. The table defines exactly which operation.

[Run 51949373707](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51949373707)
passed all eight gate tests at firmware commit `75c1e9a`. All eight also
passed RTL simulation at 20.832 ns. The software suite passed 577 tests.
The gate job checked the commit, process revision and SHA-256 digest of the
netlist from [run 51924651173](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51924651173).
It loaded the new programs over SPI without rerunning synthesis or layout.
These tests supplement the original 47 gate cases at 48 MHz and 25 at 40 MHz.

## Signals and test coverage

G0, G1 and G2 are uio[0], uio[1] and uio[2]. Rates below assume a 50 MHz input. Each program halts after its example.

| Firmware | Words | Divider | Pins and operation | Limits |
|---|---:|---:|---|---|
| [1-Wire](../sw/firmware/onewire.pex) | 29 | 250 | G0 open drain. Reset for 500 µs, sample presence, issue Skip ROM and Convert T to a single externally powered DS18B20. | No search, temperature readback or parasite power. The model also tests an absent device. |
| [SWD](../sw/firmware/swd.pex) | 43 | 13 | G0 SWDIO, G1 SWCLK. Select SWD, reset, request DPIDR and release the line. The simulated target returns OK, 0x2BA01477 and parity. | One successful read. The host rejects incorrect ACK and parity. No WAIT retry, fault recovery or memory access. |
| [MDIO](../sw/firmware/mdio.pex) | 6 | 4 | G0 MDIO, G1 MDC at 2.083 MHz. Write 0xA55A to PHY 3, register 5 with a 32-bit preamble and Clause 22 turnaround. | Write only. No PHY connected or Clause 45 test. |
| [I²S](../sw/firmware/i2s.pex) | 15 | 8 | G0 data, G1 bit clock at 1.5625 MHz, G2 word select. Send two stereo pairs at 48.828125 kHz. WS changes one bit before the next MSB. | Four 16-bit samples. Continuous streaming and audio hardware remain untested. |
| [DShot600](../sw/firmware/dshot.pex) | 9 | 5 + 53/256 | G0 sends throttle 1000 with telemetry clear. The receiver checks all 16 bits, 31–32 or 62–63 high clocks per 83–84 clock bit and the checksum. | Transmit only. No ESC, return channel or motor test. |
| [LIN](../sw/firmware/lin.pex) | 15 | 651 | G0 sends a 14-bit break, delimiter, 0x55 sync, protected ID 0x92, data 0x34 0xAB and enhanced checksum 0x8D at about 19,201 baud. | One publisher frame with two payload bytes. No scheduling or subscriber. |
| [DMX512](../sw/firmware/dmx512.pex) | 19 | 50 | G0 sends a 100 µs break, 16 µs mark, null start code and channels 0x12 and 0xE7 at 250 kbaud, 8N2. | A single short packet. No continuous universe, RDM or RS-485 transceiver. |
| [HDMI-CEC](../sw/firmware/cec.pex) | 25 | 5000 | G0 open drain. Poll address 4 with header 0x44, EOM and follower ACK. The receiver checks 3.7 ms start low and 2.4 ms bit periods. | One logical-address poll on an idle bus. The model checks ACK and NACK. No arbitration, HDMI video or physical bus. |

These are digital tests. A board requires appropriate level shifting, pull-ups and physical interfaces. Keep the examples disconnected from live equipment while testing.

## Reproduce the results

Follow [setup](setup.md) and run from the repository root.

```sh
. ./env.sh
(cd sw && python -m pytest -q tests/test_eight_examples.py)
PYTHONPATH="$PWD/sw:$PYTHONPATH" make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.rtl_examples
```

The model shortens long clock dividers to keep tests fast. RTL runs with the actual dividers above. The [gate workflow](../.github/workflows/examples.yaml) checks the archived release SHA, netlist digest and PDK revision before running the same pin tests. Its results are separate from the original 47 gate tests. It requires the release artifact to remain available.

## Change a transaction

Edit [the host examples](../sw/host/pex_examples.py). For example, change the PHY address, register and data in `mdio_write(3, 5, 0xa55a)`. The host creates four words. The engine shifts them out and generates MDC. Change the expected address and data independently in [the receiver](../sw/bench/example_pins.py), then rerun the tests. For a change to wire timing, edit the firmware and inspect the assembly from the sw directory. The assembler defaults to divider 1. The host applies divider 4 for this MDIO example.

```sh
python -m pexasm firmware/mdio.pex -o /tmp/mdio.hex --timing --fclk 50e6
```

[The RTL bench](../sw/bench/rtl_examples.py) shows the SPI loading sequence. Start from reset. Load the words and configuration, set CLKDIV_INT and CLKDIV_FRAC (53 for DShot600, zero otherwise), enable engine 0 and assign the pins. For 1-Wire and CEC, set PIN_OD and run to the blocking pull before assigning G0. This releases the wire before the host queues a transaction. For SWD, drain all four RX words and call swd_idcode to check the response.
