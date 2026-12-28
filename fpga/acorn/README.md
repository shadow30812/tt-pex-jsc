# PEX on a Welland Acorn CLE-215+

For direct engine output on K2, see the [LIN and DMX512 experiment](../serial/README.md). Use separate build directories because both scripts produce `pex47.bit`.

The starting point is [release v1.4](https://github.com/shadow30812/tt-pex-jsc/tree/v1.4-submission).
The build reads the original engine and top-level sources directly.
It omits the IHP black-box declaration. An FPGA memory adapter holds
the output during a write and registers each read in one cycle.
Both engines use their 64-word memories. This is an FPGA implementation
of the RTL with a fixed test harness. Synthesis can trim unused logic.

## What crosses a wire

The Pi sends 115200 8N1 on its physical UART to J2. Engine 0 runs
`uart_checked`, rejects an invalid stop bit and forwards each valid byte
through the chain FIFO. Engine 1 runs `spi_ctrl_m0` on G14 and G15.
The wrapper samples MOSI on eight rising SCK edges, XORs the reconstructed
byte with A5 hex and sends it back to the Pi on K2. There is no return
path directly from UART RX to UART TX. The transmitter uses 432 clocks
per bit, about 115741 baud, to allow a small margin for consecutive bytes.

The management SPI loader and the SPI receiver are inside the FPGA.
Only UART crosses the board connector. This setup cannot show an
external SPI device responding or measure pad timing independently. A [later build](../spi/README.md) reads a physical flash and sends mirrored clock and data signals to the Pi.
The supplied [board documentation](https://docs.fpgas.online/en/latest/user/boards/acorn/load.html)
describes the serial port, PCIe removal and volatile programming.
The [LiteX platform](https://github.com/litex-hub/litex-boards/blob/master/litex_boards/platforms/sqrl_acorn.py)
gives the 200 MHz differential clock and serial pin assignments.

## Reproduction

Run from the checkout root with Icarus Verilog and Vivado on PATH.
Use a separate empty directory for Vivado output.

```sh
PYTHONPATH=sw:sw/tests python3 fpga/acorn/boot.py | cmp - fpga/acorn/boot.hex
bash fpga/acorn/simulate.sh
root="$PWD"
mkdir -p /tmp/pex-acorn-build
cd /tmp/pex-acorn-build
vivado -mode batch -source "$root/fpga/acorn/build.tcl"
```

The second build sets CFGBVS and CONFIG_VOLTAGE before implementation.
For the first run, use c264bef with the two-step flow. Run build.tcl,
then finish.tcl in the same output directory to apply those settings
to the checkpoint. Only the resulting pex47-welland.bit was uploaded
as pex47.bit. The initial bitstream with a missing-voltage warning
was never used on a board.

The clock manager produces 50 MHz. Check setup, hold and routing before
using the image. The asynchronous UART input and the return pin have
no synchronous external timing constraint. A simulation checks four
returns, a malformed stop and 32 internal SPI clock edges.

Use an idle board with the default image, the documented GPIO mapping
and an unused UART. Keep a local copy of the evidence. The Pi's storage
is shared and temporary. Put only the bitstream, probe and board script
in a new directory. Generate `inputs.sha256` with
`sha256sum pex47.bit probe.py run-board.sh`. Verify the checksums on
the Pi before running `bash run-board.sh`. The script detaches PCIe,
uses volatile JTAG programming, releases the JTAG pins and reloads the
lab image on exit. Check both loader logs for DONE and confirm that
PCIe device 10ee:7021 returns. Never write flash.

## Physical record

The remote board was [Olive](https://welland.fpgas.online/fpgas/pi-sw2-p44.html),
an Acorn CLE-215+ with XC7A200T-FBG484-3. Vivado 2026.1 used the
ASIC sources at 50b9c5b. No persistent flash programming was used.
The Pi records include UTC timestamps, hex input, actual return data
and the expected XOR result. Their elapsed times include software and
serial buffering. They do not measure a hardware reaction deadline.

### First load

At revision c264bef the 6-byte pattern and all 256 distinct byte values
passed. A 512-byte burst yielded 510 bytes. The first mismatch was at
zero-based offset 508. The Pi then asserted breaks of 2, 20 and 50 ms.
Each produced silence and the following three-byte probe passed.
[Raw data](evidence/run1/results.jsonl) and [board log](evidence/run1/board.log)
retain the failed summary.

The original monitor discarded an SPI completion if its return UART
was busy. A separate [simulation](burst.v) deliberately uses 8.640 µs
input bits. Both versions clocked all 32 SPI transfers, but the original
returned only 20 bytes. An eight-byte queue returned all 32. The simulation
demonstrates a loss mechanism. The board had no independent capture of
the internal SPI signals to identify exactly where the two bytes were lost.

### Buffered load

Revision 559f885 added an eight-byte return queue. The queue sits
after the FPGA's internal SPI receiver. It does not change either
PEX FIFO. On 28 December 2026 at 10:25 UTC the Pi received all 3,343
expected bytes. The pattern, every byte value, four 512-byte bursts
and a 1,024-byte burst passed. Each break produced silence and the
three subsequent probes returned nine correct bytes in total.
[Raw records](evidence/run2/results.jsonl) include the full bursts.
[Programming log](evidence/run2/board.log) records the lab image restoration.

| FPGA build | LUTs | FFs | RAMB18 | Setup slack | Hold slack |
| --- | ---: | ---: | ---: | ---: | ---: |
| First | 4,953 | 1,648 | 2 | +7.452 ns | +0.115 ns |
| Buffered | 4,941 | 1,656 | 2 | +7.134 ns | +0.084 ns |

These are Vivado numbers for the Acorn wrapper. Use the separate
[ASIC report](../../docs/hardening.md) for tapeout timing.
Run the offline check from the checkout root. It expects the first
run's recorded failure and independently compares every returned byte.

```sh
python3 fpga/acorn/check.py fpga/acorn/evidence/run{1,2}/results.jsonl
```
