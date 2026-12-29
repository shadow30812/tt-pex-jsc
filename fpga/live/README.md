# Five firmware loads on one physical FPGA image

The [Sycamore trial](../i2c/random/README.md) reused this exact bitstream for eight I²C addresses. The five programs below ran together in an earlier session.

A Raspberry Pi on Welland's Acorn exercised two actual wires. The Pi sent firmware over J2/K2 at 115200 baud. The wrapper converts each length-prefixed transaction to internal SPI and returns one MISO byte per MOSI byte. Wait for each byte before sending the next. A zero length resets PEX. There is no protocol ROM in the image.

H5 connects to GPIO4 and J5 to GPIO3. The wrapper maps H5 to G0/G9 and J5 to G1/G8/G10. Only G0 and G1 can pull a wire low. The other aliases only sample. The Pi used Linux GPIO as a software peer. Its samples establish logic exchanges, with no calibrated electrical or jitter measurements.

| Program loaded over UART | Trial 1 | Trial 2 | What crossed the connector |
|---|---:|---:|---|
| Wiegand H10301 | 3 | 3 | 26-bit input on two lines |
| PS/2 | 4 | 4 | Clock and data, including truncation and recovery |
| NEC | 3 | 3 | Demodulated envelope, without optical hardware |
| [Independent AI firmware](../../tools/fresh/README.md) | 7 | 7 | Commands and pulse replies, rejection and recovery |
| [Pulse count](pulse_count.pex) | Not run | 10 | Six bits plus complement on G1, count plus one pulses on G0, invalid and partial requests |

All 17 and 27 cases passed. Trial 2 repeats the first 17. The invented tasks do not count as standards. The fresh Codex agent wrote the first challenge before FPGA synthesis. For the second, commit 6611f76 recorded the [bitstream hash](evidence/frozen.sha256) before 6a2b953 introduced the 30-word program. All five programs ran in one volatile JTAG load in trial 2. The second program also passed 64 input values in accelerated RTL simulation.

## Recheck the record

Use the repository root. Trial 1 used the probe at 04fd4dc. The trial 2 checker reads both logs.

```sh
python3 fpga/live/check.py fpga/live/evidence/trial1/results.jsonl
python3 fpga/live/check.py fpga/live/evidence/trial2/results.jsonl
PYTHONPATH=sw python3 fpga/live/generate.py
bash fpga/live/simulate.sh
```

For a fresh build use e40974e and run Vivado 2026.1 in an empty output directory with `vivado -mode batch -source /absolute/path/to/fpga/live/build.tcl`. The XC7A200T-FBG484-3 [timing report](evidence/timing.rpt) gives +5.504 ns setup and +0.117 ns hold at 50 MHz. See [routing](evidence/route.rpt), [DRC](evidence/drc.rpt) and [resources](evidence/resources.rpt). The original bitstream is archived separately. FPGA timing and inferred RAM apply only to this prototype.

Both sessions ended with GPIOs released and the lab image restored. The first SSH connection dropped at the end of restoration. A separate check confirmed the ready image and PCIe device 10ee:7021. Neither session wrote flash.
