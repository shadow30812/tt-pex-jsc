# Setup

[Replay the FPGA trial and compiler decisions](v1.15.md) with `make judge`.
PEX covers 51 dedicated protocol families, 22 Lean 4 theorems and eight
public exhibits. At 50 MHz M6 reports +1.1551 ns setup and +0.1139 ns
hold. Read the [electrical and protocol limitations](submission-audit.md).

For the earlier Pebble trials, `make echo-challenge` requires Python 3.11+, Make and sha256sum. For fresh physical-design simulations install the [CI dependencies](../.github/workflows/echo.yaml) and run `make echo-gates`. The script verifies the frozen v1.13 M6 netlist and cell hashes.

With the simulation environment below, follow the [v1.11 reproduction steps](independent.md#reproduce-locally). The model-only path uses `MODEL_ONLY=1 EXTENDED=1 bash tools/placement/run.sh /tmp/pex-new-results` with a fresh output directory.

The [transaction compiler](partition.md) uses Python and the existing assembler. Replay the [external gateway](../fpga/gateway/README.md) with Python alone. Vivado is needed only to rebuild its bitstream.

[Replay the board evidence](five-minutes.md) with Python. On [Sycamore](../fpga/i2c/random/README.md), the Pi served the I²C target over UART and checked 32 address rejections followed by 32 valid transfers. A second load repeated the same cases.

The [external SPI demonstration](../fpga/spi/README.md) uses the Acorn configuration flash. H5 and J5 carry mirrored signals into the Pi. Keep both Pi pins as inputs. Only 0x9F is accepted.

For the [live loader](../fpga/live/README.md), use the UART at 115200 baud for management. H5 and J5 carry protocol signals. The serial transmitter and I²C tests below use different images. For the [four single-word transmitters](after-v17.md), load E0 at 50 MHz. On ADB leave G0 unassigned until the engine has set its output high and stalled on PULL.

The [Acorn I²C target](../fpga/i2c/README.md) uses H5 to Pi GPIO4 for SDA and J5 to GPIO3 for SCL. Both lines use open-drain signaling. Verify the idle state, pin ownership and pull-ups first.

For [physical LIN and DMX512](../fpga/serial/README.md), the Acorn routes G0 to K2. The Pi receives 19200 baud 8N1 or 250000 baud 8N2. Keep the 3.3 V pins isolated from automotive LIN and RS-485 bus voltages.

See [peripheral setup](frozen-challenges.md#peripheral-setup) for Joybus on G0 and SHT1x on G0/G1. Both use the 50 MHz clock.

[Host independence](host-independence.md) gives the 50 MHz bridge and HDQ wiring, the separate USB clock and the OpenOCD simulation commands.

For the [non-SPI examples](diverse-draw.md), clock PEX at 50 MHz. Connect G0 to the appropriate external interface and use G1 as CLK for native SD. Treat the PD, RFID, Qi and IR outputs as digital envelopes.

[Bus recovery and two transmitters](bus-recovery.md) covers I²C bus clear, DCC packets at 50 MHz and an S/PDIF stereo pair at 49.150 MHz.

[Six pin tests](line-codes.md) cover MIL-STD-1553 command words and MFM write pulses. MFM counts separately as a line code.

The [register reader](register-reads.md) covers seven I²C devices and SMBus Read Word with host PEC checking.

The [field tests](field-interfaces.md) add six wire formats, two motion
interfaces, two converter reads and an optional I²C line check at 50 MHz.
[Ethernet packet replay](packet-replay.md) sends up to 54 payload bytes at
40 MHz and includes 13 host-built packet examples. These examples share one
transmitter and have a separate count from protocol families.

The [public draw and follow-up](blind-challenge.md) add six SPI-loaded programs at 50 MHz. The tests check four-slot TDM audio and five device transactions on RTL and the archived netlist, with independent sigrok decoding.

## New pin tests at 50 MHz

[APA102 and Microwire](clocked-pins.md) run dedicated firmware.
[Eleven further examples](stream-replay.md) share a timed output program.
The host prepares their frames. The same routed netlist supports the
40 MHz Ethernet and 48 MHz USB tests by changing the input clock.

The [peripheral tests](device-pins.md) exercise an NES controller,
an HX711 ADC, a flash ID read, SD card entry to idle and two display
interfaces. None required changes to the layout.

Use the pinned LibreLane 3.1.0.dev4 workflow for physical builds. Keep
`librelane_plugin_drive.py`, `size_long_nor.tcl` and `pad_readback.tcl` in the checkout.
To inspect an extracted GDS_logs artifact, run `bash tools/timing/report.sh /path/to/GDS_logs`.
See [die tour exports](../tour/README.md) for the geometry dependencies.

## Running the additional firmware examples

After completing the setup below, follow [the eight examples](firmware_examples.md).
They use the standard SRAM and CODEC1 build at 20 ns. No extra packages
or layout run are needed for RTL simulation.

## What you need

| Tool | Version used | Why | Where it comes from |
|---|---|---|---|
| Icarus Verilog | 13.0 | Simulator for cocotb tests (same as the template CI) | distro package (`dnf`/`apt install iverilog`) |
| Verilator | 5.030 | Lint, and the lockstep runs | distro package |
| Yosys | 0.68 (OSS CAD Suite) | Lint read, quick synthesis, formal front end | YosysHQ OSS CAD Suite, unpacked in `~/eda/oss-cad-suite` |
| Python | 3.12 | cocotb, the model, the assembler, generators | system |
| uv | 0.12 | Creates the pinned Python env | <https://docs.astral.sh/uv/> |
| cocotb | 2.1.0 | Testbench framework (the template pinned 2.0.1; updated 2026-12-01, all suites re-run) | PyPI via `test/requirements-lock.txt` |
| cocotbext-uart / -spi / -i2c | 0.1.4 / 0.6.2 / 0.1.2 | Third-party protocol models for the protocol tests | PyPI |
| gh | 2.97 | Read CI results from the terminal | <https://cli.github.com/> |
| PyYAML | 6.0.3 | Register generation and `sw/regs/gen.py --check` | PyPI via `sw/requirements.txt` |

Hardening (LibreLane + IHP PDK) runs in GitHub Actions, so nothing for it is installed locally.

## From scratch

1. Clone PEX and create the Python env inside it (the env folder `pex/` is git-ignored):

```bash
git clone https://github.com/shadow30812/tt-pex-jsc.git pex && cd pex
uv venv pex --python 3.12
UV_LINK_MODE=copy uv pip install --python pex -r sw/requirements.txt
```

   `UV_LINK_MODE=copy` avoids a warning when the repo is on a different filesystem from
   uv's cache. A venv records absolute paths: if you move the repo, delete `pex/` and rerun
   the two `uv` lines.

2. Every session: `. ./env.sh` from the repo root.
3. From the repository root, run `python -m pytest -q sw/tests` for the model and
   `make -C test` for the default RTL. The four codec cases are reported as skipped
   on the default build.

   For all four SPI modes in both roles, run `make -C test COCOTB_TEST_MODULES=test_spi_modes`
   from the repo root. Add `SRAM=yes CODEC1=yes` to use the submitted RTL configuration.

## Browser exhibits

Open `Signal Detective.html` or `Two Engines, One Bridge.html` directly from the repository root. For After the Freeze, open `after-the-freeze/index.html` with its assets alongside it. To serve all three together, run `python3 -m http.server 8000` from the root and open the exhibit folder in your browser. After editing shared CSS, scripts or captures, run `python3 tapeout-assets/build_offline.py` to refresh the two single-file editions. The [site index](../README.md#explore-pex) links to the hosted versions.

## CI

| Workflow | When | What it does |
|---|---|---|
| `pex` | every push | generated registers, lint, unit and model tests, lockstep, and the 13 additional SPI, bridge and USB demonstrations on submitted RTL; job `formal` runs six block checks |
| `test` (template) | every push | the cocotb chip tests on RTL with Icarus |
| `docs` (template) | every push | Tiny Tapeout's datasheet check of `docs/info.md` |
| `gds` (template) | chip inputs change | LibreLane hardening, Tiny Tapeout precheck, gate-level test, layout viewer |
| `pages` | site, model, firmware or linked evidence changes on `main`, and after each green `gds` there | the playground, die tour, three exhibits and 3D layout viewer on GitHub Pages |

Read results from the terminal:

```bash
gh run list --repo shadow30812/tt-pex-jsc --limit 5
gh run view <run-id> --repo shadow30812/tt-pex-jsc --log-failed
gh run download <run-id> --repo shadow30812/tt-pex-jsc -n unit-results
```
