# Two clocked peripherals

Both programs run on engine 0 using its existing pin and FIFO instructions.
They were written before the engine 1 timing trial. They load over host SPI
and use no additional logic. Neither example assumes code is stored in ROM.

| Program | Pins | Divider | Demonstration |
|---|---|---:|---|
| [APA102](../sw/firmware/apa102.pex) | G0 data, G1 clock | 5 | Two LED frames with separate brightness and BGR values |
| [Microwire](../sw/firmware/microwire.pex) | G0 DI, G1 clock, G2 CS, G8 DO | 16 | One 93LC46 read in 64 × 16 mode |

Load the assembled words and config, set CLKDIV_INT to the divider above,
enable engine 0, then assign each output to owner 2. Leave G8 as an input.
Queue the words below and start the engine. Each clock period within the
data burst takes four ticks.

- For [APA102](https://www.luxalight.eu/sites/default/files/downloads/2020-03/Datasheet_APA102.pdf),
  queue FF12, 3456, E9AB and CDEF in hex. The program surrounds the two pixels
  with 32 zero bits and 32 one bits. The bench reads all 128 rising edges.
- For [Microwire](https://ww1.microchip.com/downloads/en/devicedoc/21712B.pdf),
  queue D280 in hex. The upper nine bits select READ and address 0x25.
  The simulated EEPROM drives a dummy zero, then returns A35C in hex.
  Read one word from the RX FIFO. The test covers neither writes nor
  sequential reads.

Run the [pin tests](../sw/bench/rtl_clocked.py) at both clock periods.

```sh
export PYTHONPATH="$PWD/sw:$PYTHONPATH"
for ns in 20 20.832; do
  make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=$ns COCOTB_TEST_MODULES=bench.rtl_clocked
done
```
