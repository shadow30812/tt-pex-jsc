# PEX chip tests, lockstep, and mutation testing

This directory holds the cocotb chip-level testbenches (RTL and gate-level), block unit tests,
RTL-vs-model random lockstep, and mutation testing.

Run `. ./env.sh` from the repository root before running any command below.

## Chip-level tests (`test.py` and `test_pairs.py`)

```sh
# Default RTL build (flip-flop IMEM, 30 cases, four require the codec)
make -C test

# Submitted chip configuration (IHP SRAM IMEM + line codec in engine 1)
make -C test SRAM=yes CODEC1=yes

# Single test by name
make -C test COCOTB_TEST_FILTER=test_nec_ir

# Two-engine bus-pair tests (SPI ctrl/periph, I2C ctrl/target, arbitration, UART->SPI bridge)
make -C test COCOTB_TEST_MODULES=test_pairs

# Both SPI roles, modes 0–3 (eight cases, run separately from the default suite)
make -C test COCOTB_TEST_MODULES=test_spi_modes
make -C test SRAM=yes CODEC1=yes COCOTB_TEST_MODULES=test_spi_modes

# Gate-level simulation (requires gate_level_netlist.v from a hardened build)
make -C test GATES=yes
```

The SPI mode suite clocks the chip at 27 ns by default. It checks the protocol
firmware against an independent controller and peripheral. The host bridge used
to load the firmware stays in mode 0.

## Lockstep and mutation testing

- **RTL vs. golden model lockstep (`test/lockstep/`):**
  ```sh
  cd test/lockstep && python -m pytest -q -k regression
  ```
- **Mutation testing (`test/mutation/`):**
  ```sh
  python -u test/mutation/mutate.py --n 40 --seed 1 --jobs 4
  ```

## Waveforms

Simulations write `tb.fst` by default (pass `FST=` to write `tb.vcd` instead). View with
GTKWave or Surfer:

```sh
gtkwave test/tb.fst
surfer test/tb.fst
```