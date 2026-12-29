# PEX chip tests, lockstep, and mutation testing

See [compiled transaction tests](../docs/partition.md) for the SPI, UART, USB and physical gateway inputs. Run `bench.rtl_partition` at 20 ns and `bench.rtl_status` at 20.832 ns. Set PEX_CAPTURES to a writable directory and include sw and sw/tests in PYTHONPATH.

## v1.8 replay

See [the replay instructions](https://github.com/shadow30812/tt-pex-jsc/blob/f36bc9a/docs/after-v17.md) for the fixed Ethernet
responders, USB retry cache and four single-word programs. The tests use
the same three clock periods as the submitted layout. The FPGA peer checks
run independently on saved wire records.

## New pin tests at 50 MHz

[APA102 and Microwire](../docs/clocked-pins.md) run dedicated firmware.
[Eleven further examples](../docs/stream-replay.md) share a timed output program.
The host prepares their frames. The same routed netlist supports the
40 MHz Ethernet and 48 MHz USB tests by changing the input clock.

The [peripheral tests](../docs/device-pins.md) exercise an NES controller,
an HX711 ADC, a flash ID read, SD card entry to idle and two display
interfaces. None required changes to the layout.

## Clock-specific protocol tests

From the repository root with the project environment active, run

```sh
export PYTHONPATH="$PWD/sw:${PYTHONPATH:-}"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20
python -m cocotb_tools.check_results test/results.xml
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_usb_fs_line,test_usb_fs_device,test_usb_target
python -m cocotb_tools.check_results test/results.xml
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=test_spi_modes,test_uart_spi_bridge,test_usb_target,bench.rtl_extra_pins
python -m cocotb_tools.check_results test/results.xml
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=25 COCOTB_TEST_MODULES=test_manchester_10m,bench.rtl_ethernet
python -m cocotb_tools.check_results test/results.xml
```

Use an even number of picoseconds for the period. RTL and gate simulation read
CLOCK_PERIOD from src/config.json (20 ns). The commands run 30 baseline
cases at 50 MHz, three full-speed and two low-speed USB cases at 48 MHz and 16 additional
cases at 50 MHz, including PS/2 timeout recovery and JTAG IDCODE. At 25 ns the Ethernet and Manchester tests run 25 cases.
See the [gate and RTL results](../tools/timing/protocol-clocks.md).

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
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=27 COCOTB_TEST_MODULES=test_spi_modes,test_uart_spi_bridge,test_usb_turnaround
python -m cocotb_tools.check_results test/results.xml

# Gate-level simulation (requires gate_level_netlist.v from a hardened build)
make -C test GATES=yes
```

The SPI mode suite clocks the chip at 20 ns by default. It checks the protocol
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
