# Silicon bring-up plan

[SPI precautions](submission-audit.md#reading-registers-over-spi) cover chip select timing and reads that consume an RX word.

For the [autonomous gateway](../fpga/gateway/README.md), isolate the peripheral, confirm logic levels and pull-ups, and use an authorized read-only ID command. Its G9, G14, G15 and G17 mapping is separate from G0 and G1. The Acorn wrapper maps its own configuration clock through STARTUPE2. A fabricated ASIC uses ordinary pads.

[Replay the board evidence](five-minutes.md) with Python. On [Sycamore](../fpga/i2c/random/README.md), the Pi served the I²C target over UART and checked 32 address rejections followed by 32 valid transfers. A second load repeated the same cases.

The [physical FPGA results](../fpga/live/README.md) cover logic-level exchanges with a Pi. The original UART bridge used an internal SPI receiver. A [separate FPGA image](../fpga/spi/README.md) read an external SPI flash and exported two signals to the Pi. For an external bridge test, record the UART input and the peripheral chip select, clock and data pins on the same time base. Check the response against a known flash or sensor value and repeat after an interrupted request.

Use a logic analyzer to check G0 at 40 MHz for the Ethernet demo.
Do not wire GPIO directly to a twisted pair. Use a suitable line interface.
For USB full speed use G2 (D+) and G3 (D−) with a suitable USB transceiver
and D+ pull-up. Check polarity, drive release and turnaround on a scope.
The simulation does not establish that a PC will enumerate the device.

What to do when the chip arrives on a Tiny Tapeout demo board (RP2350 host, MicroPython).
Each step checks one thing, so a failure points at one cause. Nothing here has run on silicon
yet; the host driver has been tested only against the golden model
(`sw/tests/test_host_driver.py`).

## Files to copy to the board

`sw/host/pex_host.py` (driver), `sw/host/board_tt.py` (demo-board glue and demos), and the
generated `sw/firmware/*_config.py` of the programs you want (each holds `WORDS` and
`CONFIG` from pexasm).

## Steps

| # | Step | How | Pass when | If it fails |
|---|---|---|---|---|
| 1 | Board and SDK | Check `board_tt.py` against the SDK version on the board (`DemoBoard`, `shuttle.<project>.enable()`, `clock_project_PWM`, `reset_project`, `ui_in[i]`, `uo_out[i]`, `RPMode.ASIC_RP_CONTROL`) | it imports | adapt the 10 lines in `connect()` |
| 2 | Talk to the chip | `pex = board_tt.connect(fclk=10_000_000)` | prints `PEX version 1` (ID 0x5045, status byte 0b1010xxxx) | status byte not 0b1010: MISO, CS_N or the project select; try a slower clock |
| 3 | Registers | write and read back `IRQ_EN`, `GPIO_OUT_LO`, an engine's `CLKDIV_INT`; read `TSTAMP` twice | values stick; TSTAMP moves | bridge or clock |
| 4 | Static pads | own each uio/uo pin by the host (`set_owner(p, 1)`), `pex.gpio(p, 0/1)`, read it back on the RP2350 or a meter; drive uio inputs from a Pmod and read `pex.gpio(p)` | every pad both ways | that pad only (engines not involved yet) |
| 5 | Program load | `load()` a program to each engine, then read `PC`/`X` after single steps (`DBG.step`) | steps follow the listing | IMEM (SRAM macro): try a different program; the flip-flop build is not on this chip |
| 6 | Self-test, no wiring | `board_tt.demo_uart_loopback(pex)`: uart_tx (engine 0) into uart_rx (engine 1) through `CTRL.loopback` | message comes back | engines, FIFOs or divider: compare with `pexsim` on the same program |
| 7 | Clock sweep | repeat step 6 at 10, 20, 30, 40, 45, 47, 48 and 50 MHz | record the highest passing clock | measure the clock and supply before diagnosing a failure |
| 8 | Protocols on real parts | UART to a USB-UART adapter; SPI flash (read JEDEC ID); I2C EEPROM with 4.7 kOhm pull-ups (open drain); NEC: `demo_nec_tx` into an IR LED, `demo_nec_rx` from a TSOP38238 on uio[0] and a TV remote; USB low speed on engine 1 (G0/G1 with 1.5 kOhm D- pull-up, 3.3 V); WS2812: `demo_ws2812` at a project clock of 24 or 32 MHz (2 LEDs with the bit-banged host) | each works | capture with a logic analyzer and compare with the simulated waveform of the same test |

## External parts

All demo-board I/O is 3.3 V.

| Protocol | Parts |
|---|---|
| I2C | 4.7 kOhm pull-ups to 3.3 V on SDA and SCL |
| UART | a 3.3 V USB-UART adapter |
| NEC infrared | IR LED with an NPN transistor and series resistor on uo[3]; TSOP38238 (3.3 V) on uio[0] |
| USB low speed | 1.5 kOhm pull-up from D- to 3.3 V; series resistors on D+/D- |
| SPI | a 3.3 V SPI device or an external controller configured for the firmware's mode |
| WS2812 LEDs | a 3.3 V to 5 V buffer (74AHCT125) on uo[3] for 5 V strips; 300-500 Ohm series resistor |

## SPI on the protocol pins

The host connection stays in mode 0. Load a controller or peripheral image from
[the SPI firmware table](../sw/README.md#spi-modes) and set the external device to the
same mode. Start with a slow clock and exchange a known byte in both directions. Check
SCK idle level, the edge used to sample data, and CS on the analyzer. When the RP2350
controls the project, route external SPI input signals to bidirectional pins and set the
firmware pin mapping to match. Give MISO only one driver when using the peripheral
example.

## Notes

- In `ASIC_RP_CONTROL` mode the RP2350 drives `ui_in`, including the chip's SPI pins, so
  external signals must use the bidirectional pins (uio, G0-G7) unless they are routed
  through the RP2350.
- The driver bit-bangs SPI from MicroPython: slow (tens of kHz) but far below the chip's limit
  of fclk/8, so any clock works. A PIO-based SPI on the RP2350 would make FIFO streaming
  faster; it only needs to provide the same `xfer(bytes) -> bytes` function.
- Every engine resets halted, and no pad is driven until the host writes a `PIN_OWNER`
  register (formally proven, F-RST-1), so a wrong program cannot drive a pin by accident
  before you hand it over.
