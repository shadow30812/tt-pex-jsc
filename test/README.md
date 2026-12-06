# PEX chip tests, lockstep, and mutation testing

This directory holds the cocotb chip-level testbenches (RTL and gate-level), block unit tests,
RTL-vs-model random lockstep, and mutation testing.

Run `. ./env.sh` from the repository root before running any command below.

## Chip-level tests (`test.py` and `test_pairs.py`)

```sh
# Default RTL build (flip-flop IMEM, 26 cases run and four codec cases skipped)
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

# Submitted RTL demonstrations in CI (8 SPI role/mode cases, 3 bridge modes, 2 USB cases)
make -C test SRAM=yes CODEC1=yes COCOTB_TEST_MODULES=test_spi_modes,test_uart_spi_bridge,test_usb_turnaround
python -m cocotb_tools.check_results test/results.xml

# Gate-level simulation (requires gate_level_netlist.v from a hardened build)
make -C test GATES=yes
```

The SPI mode suite clocks the chip at 27 ns by default. It checks the protocol
firmware against an independent controller and peripheral. The host bridge used
to load the firmware stays in mode 0.

The protocol test loads the generated words and register settings from the firmware image.
For example, `sw/firmware/spi_ctrl_m0.pex` assembles to `spi_ctrl_m0_config.py`. The test
loads that image over the host SPI pins and uses an independent peripheral model to
check the protocol-side data and SCK edges. Block tests can use small handwritten words
to check individual instruction encodings independently.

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

Simulations write `tb.fst` by default. With Icarus, `FST=` selects VCD format while
the testbench keeps the same filename. View the default FST trace with
GTKWave or Surfer:

```sh
gtkwave test/tb.fst
surfer test/tb.fst
```
