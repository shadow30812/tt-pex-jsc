# UART to an external SPI flash

The [later gateway](../gateway/README.md) uses the same read-only command and serves an I²C controller directly. The two GPIO lines carry I²C there, so the mirrored trace below belongs only to the UART experiment.

This experiment uses the Acorn CLE-215+ configuration flash as a separate physical SPI peripheral. The only command accepted by the fixed [firmware](rdid.pex) is the JEDEC identification request, 0x9F. The experiment never reads an address, enables writes, erases or programs flash. Loading the FPGA uses volatile JTAG configuration. Only the FPGA adapter, programs and checks change relative to [the 50 MHz submission](https://github.com/shadow30812/tt-pex-jsc/tree/v1.8-final).

## Olive results

At 21:04 UTC on 28 December 2026 the Raspberry Pi on Welland Olive sent five UART bytes. The peer used the image built from 671f155. The Acorn bitstream SHA-256 is `862e3dd47c62a0e1038c970a18e235de54b515d50e42d6d1c1e1be62363d4214`.

| UART input | Pi decoded command and reply | E1 return over UART | Longest poll gap |
|---|---|---|---:|
| 9F | 9F 01 02 19 | 01 02 19 | 136.573 µs |
| 00 | No edges | No bytes | 21.815 µs |
| 9F | 9F 01 02 19 | 01 02 19 | 51.648 µs |
| FF | No edges | No bytes | 24.018 µs |
| 9F | 9F 01 02 19 | 01 02 19 | 51.426 µs |

Each valid request produced 32 clock pulses. The ID agrees with the Infineon S25FL256S family. The read after each invalid byte succeeded without reloading PEX. The [raw records](evidence/results.jsonl) preserve changes relative to each UART request. Open [the first trace](evidence/first.vcd) in GTKWave. Timestamps come from Linux polling. They describe the first observation of each change, with no claim of nanosecond measurement accuracy.

The build used [4,972 LUTs, 1,663 flip-flops and two RAMB18 blocks](evidence/resources.rpt). The FPGA [timing report](evidence/timing.rpt) gives +6.562 ns setup and +0.066 ns hold at 50 MHz. [All 6,590 routable nets](evidence/route.rpt) routed with zero errors. [DRC](evidence/drc.rpt) reported zero checks found. The asynchronous board paths use false paths in the XDC. These results do not establish flash interface timing margins. The [lab transcript](evidence/board.log) records the ready image and PCIe device 10ee:7021 returning. The raw capture and logs are available without lab access.

```sh
(cd fpga/spi/evidence && sha256sum -c outputs.sha256)
python3 fpga/spi/check.py fpga/spi/evidence/results.jsonl
python3 fpga/spi/wave.py fpga/spi/evidence/results.jsonl 0 | cmp - fpga/spi/evidence/first.vcd
```

## Follow a request

1. The Pi sends one 115200 baud 8N1 byte to J2. Engine 0 runs [uart_checked](../../sw/firmware/uart_checked.pex) and forwards bytes with a valid stop bit through the chain FIFO.
2. Engine 1 compares the received word to 0x9F00. The UART byte occupies the upper eight bits. A mismatch goes back to the blocking pull with chip select high. For a match the engine shifts the received command onto MOSI and samples 24 MISO bits in mode 0. A 12,500-clock divider gives 250 µs per tick. Most clock periods take four ticks. The program pauses with SCK low to save the first sixteen bits.
3. With chip select high, E1 shifts its saved bytes to a return strobe. The FPGA wrapper serializes those bits on K2. It cannot route MISO directly to the UART. The loader uses management SPI only during boot.
4. The Pi samples H5 and J5 as GPIO4 and GPIO3 with its own clock. H5 copies the selected SCK signal. J5 copies MOSI for the first eight bits, then MISO from the input pad. An [offline checker](check.py) decodes the rising edges and compares the result with the UART readback and the expected device ID. It also checks rejected commands and the longest sampling gap.

The observer uses a separate processor, time base and decoder. Its two input wires are copies routed by the FPGA. It cannot independently measure chip select, probe the dedicated CCLK pad, detect every glitch or certify electrical timing. The UART return and the sampled data share the physical MISO input. An external four-channel analyzer would be a stronger check.

## Hardware references

The [LiteX Acorn platform](https://github.com/litex-hub/litex-boards/blob/master/litex_boards/platforms/sqrl_acorn.py) assigns T19 to chip select, P22 to MOSI, R22 to MISO, P21 to WP and R21 to HOLD. The latter two stay high. The [AMD configuration guide](https://docs.amd.com/api/khub/documents/FOs3lXmlcWxBhTIFxVKyGA/content#page=89) describes the three startup clocks consumed by STARTUPE2. The wrapper supplies eight before selecting the flash. The [Infineon FL-S datasheet](https://www.infineon.com/assets/row/public/documents/10/49/infineon-s25fl128s-s25fl256s-128-mb-16-mb-256-mb-32-mb-fl-s-flash-spi-multi-io-3-v-datasheet-en.pdf#page=129) lists 01 02 19 for the 256 Mbit part. This ID cannot identify an individual board.

## Reproduce locally

From the checkout root, use Python, Verilator 5.030 and Vivado 2026.1. A local simulation uses two synthetic IDs to detect a constant return path. It checks all 255 other UART bytes and a bad stop bit before two valid requests. The original pin-owner packing treated each owner as two bits. The engine ran but no SPI clocks reached the pads. The corrected boot image uses three bits per owner.

```sh
PYTHONPATH=sw:sw/tests python3 fpga/spi/boot.py | cmp - fpga/spi/boot.hex
bash fpga/spi/simulate.sh
root=$PWD
build=$(mktemp -d)
(cd "$build" && vivado -mode batch -source "$root/fpga/spi/build.tcl")
```

For the [Welland board](https://docs.fpgas.online/en/latest/user/boards/acorn/load.html), first confirm an idle board and exclusive use of the UART and GPIOs. The [board script](run-board.sh) checks the input manifest and lab image, removes the PCIe device before loading, then restores the stock volatile image and rescans PCIe on exit. A successful run needs the raw results, the checker output and the restoration log. Do not apply this wiring to another board without checking its schematic.

## Direct four-channel capture remains open

The [Pi 5 wiring table](https://docs.fpgas.online/en/latest/boards/acorn/setup/rpi-5/wiring.html) shows the UART and two spare GPIO lines on P2. P1 carries JTAG. The Pi column lists SPI alternate functions for GPIO11, GPIO9, GPIO8 and GPIO10, but the Acorn ends of those wires are TCK, TDO, TMS and TDI. Neither header exposes all four flash signals. The archived two-wire trace cannot supply the missing channels. Direct capture needs a lab operator or another board with analyzer probes at the peripheral.

For a new run, record probe locations, voltage threshold, sample rate, board ID, bitstream digest and the method used to align each UART request with the analyzer window. Preserve the original analyzer export. Use passive inputs sharing board ground. Capture CS_N, SCK, MOSI and MISO at the flash during the same five requests, in order 9F, 00, 9F, FF, 9F. Include at least 65 ms per window, starting and ending with CS_N high and clock low. Exclude FPGA configuration.

Export uniformly sampled rows at 100 kSa/s or faster, with integer nanoseconds and header `time_ns,cs_n,sck,mosi,miso`. Save windows 0.csv through 4.csv beside the **same run's** results.jsonl. From the checkout root run `python3 fpga/spi/direct.py CAPTURE_DIRECTORY`. The decoder checks select boundaries, sample gaps, the eight command bits on MOSI and 24 reply bits on MISO. It compares the reply with the UART records. Rejected requests must leave CS_N high. The checker cannot establish probe placement, request alignment or electrical margins.

Run `python3 fpga/spi/test_direct.py` for synthetic positive and negative tests only. No direct hardware capture is included.
