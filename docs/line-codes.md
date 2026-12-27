# Command sync and disk write pulses at 50 MHz

The [six pin tests](../sw/bench/rtl_codes.py) passed in [CI](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52108747223) on SRAM RTL and the frozen functional gate netlist. They use engine 0 alone. The host supplies words over SPI, and firmware generates the transitions.

## MIL-STD-1553 command word

Load [mil1553](../sw/firmware/mil1553.pex) with divider 5. Queue the 16-bit command followed by its odd parity bit in bit 15 of the second word. G0 and G1 represent the positive and negative drives before an external transceiver. Both go low after the word.

The receiver checks the two 1.5 µs sync halves, samples both halves of each Manchester bit at 1 Mbit/s, reconstructs commands 0x1C21 and 0x1421 and checks odd parity. Each word lasts 20 µs. The capture includes at least 4 µs of idle. These tests cover a command word only. A terminal response, data exchange and analog bus coupling remain outside the example.

## Modified frequency modulation

Load [mfm](../sw/firmware/mfm.pex) with divider 10 and queue one 16-bit word, MSB first. Each 4 µs cell carries a 200 ns active-low write pulse on G0 halfway through a one. A zero carries a pulse at the start only when the preceding bit was also zero. The program assumes a preceding zero.

The receiver checks all pulse positions and widths for 0x0000, 0xFFFF, 0x2395 and 0x514D. MFM counts as a line code. The example has no sector formatter, drive control or magnetic read channel.

## Reproduce

Run from the project root with the simulation environment active.

```sh
export PYTHONPATH="$PWD/sw"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 SIM_BUILD=sim_codes COCOTB_TEST_MODULES=bench.rtl_codes
```

The [registers workflow](../.github/workflows/registers.yaml) repeats the six cases in both modes and saves each result as `codes.xml`.
