# Peripheral transactions on the frozen layout

The [public draw and follow-up](blind-challenge.md) add six SPI-loaded programs at 50 MHz. The tests check four-slot TDM audio and five device transactions on RTL and the archived netlist, with independent sigrok decoding.

The [device workflow](../.github/workflows/devices.yaml) uses the same
50 MHz netlist as the [stream replay](stream-replay.md). Six programs
were added after routing. A seventh test repeats Microwire with an
independent decoder. Each program fits in one engine and loads over SPI.

| Firmware | G0, G1, G2 outputs | Clock divider | Scope of the transaction | External decoder |
|---|---|---:|---|---|
| [nes_pad](../sw/firmware/nes_pad.pex) | Latch, clock, unused | 50 | Latch for 12 µs, read eight active-low buttons on G8, check A, Start, Down and Left | nes_gamepad |
| [hx711](../sw/firmware/hx711.pex) | PD_SCK only | 25 | Wait for ready on G8, read AB0197, issue pulse 25 for channel A gain 128 | Pin test only |
| [flash_id](../sw/firmware/flash_id.pex) | MOSI, clock, CS_N | 10 | JEDEC 9F request, read EF 40 14 on G8 | spiflash, raw ID bytes |
| [sd_idle](../sw/firmware/sd_idle.pex) | MOSI, clock, CS_N | 40 | 80 startup clocks, CMD0 with CRC7, read FF 01 on G8, release CS and clock eight more times | sdcard_spi |
| [max7219](../sw/firmware/max7219.pex) | DIN, clock, LOAD | 16 | Write intensity register 0A with value 07 | max7219 |
| [tlc5947](../sw/firmware/tlc5947.pex) | SIN, clock, XLAT | 16 | Shift 24 twelve-bit grayscale values, channel 23 first, then latch | Pin test only |
| [microwire](../sw/firmware/microwire.pex) | DI, clock, CS | 16 | Read EEPROM address 25 hex, simulated reply A35C | microwire and eeprom93xx |

Use engine 0, set the output owners to 2 and leave G8 as an input. The
[pin tests](../sw/bench/rtl_peripherals.py) provide FIFO words and simulate
the external devices. They check data returned through the SPI bridge.
The SD test covers entry to idle with a fixed reply latency. It does not
initialize a filesystem or transfer sectors. The flash test reads an ID
only. No physical sensors, displays or storage devices were attached.

The [capture bench](../sw/bench/device_capture.py) records G0, G1, G2 and
G8 in bits 0 through 3. The [checker](../sw/bench/device_check.py) asks
stock sigrok decoders to read the five supported exchanges at 50 MS/s.
Treat these as device examples. The flash, SD and display commands do
not each increase the protocol-family count.

```sh
export PYTHONPATH="$PWD/sw:$PYTHONPATH"
export PEX_CAPTURES="$(mktemp -d)"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.device_capture
python sw/bench/device_check.py "$PEX_CAPTURES"
```
