# Protocol clock tests

## New pin tests at 50 MHz

[APA102 and Microwire](../../docs/clocked-pins.md) run dedicated firmware.
[Eleven further examples](../../docs/stream-replay.md) share a timed output program.
The host prepares their frames. The same routed netlist supports the
40 MHz Ethernet and 48 MHz USB tests by changing the input clock.

The [peripheral tests](../../docs/device-pins.md) exercise an NES controller,
an HX711 ADC, a flash ID read, SD card entry to idle and two display
interfaces. None required changes to the layout.

## Firmware added after hardening

[Run 51949373707](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51949373707)
passed all eight gate tests at firmware commit `75c1e9a`. All eight also
passed RTL simulation at 20.832 ns. The software suite passed 577 tests.
The gate job checked the commit, process revision and SHA-256 digest of the
netlist from [run 51924651173](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51924651173).
It loaded the new programs over SPI without rerunning synthesis or layout.
These tests supplement the original 47 gate cases at 48 MHz and 25 at 40 MHz.

See [the eight operations and limits](../../docs/firmware_examples.md).

## Clock selection

Use 40 MHz for Ethernet and 48 MHz for full-speed USB. The updated
[enumeration test](../../docs/usb_full_speed.md) adds a 49th RTL case.
The phase sweep below compares clock choices. The historical tables name
the particular firmware and physical runs that they cover.

| Clock | Manchester TX divider | Nominal RX source | Correct 64-bit receives |
|---|---|---|---|
| 40 MHz | 64/16 | 10 Mbit/s | 16/16 |
| 48 MHz target, 20.832 ns | 77/16 | 10 Mbit/s | 0/16 with matching divider, 16/16 with RX set to 64/16 |
| 50 MHz | 80/16 | 10 Mbit/s | 16/16 |

Each test preloads four words, checks the TX levels against the programmed divider and then receives an independent 100 ns bit stream. The 16 start phases span one chip clock. At 50 MHz the bit lasts 100 ns. The middle transition falls on the third clock, giving 60 ns and 40 ns halves. At 40 MHz each half lasts 50 ns. At exactly 48 MHz the nearest divider gives about 9.974 Mbit/s. Its TX pattern passed the divider check, but its average rate differs from 10 Mbit/s.

The Manchester receiver qualifies edges using the previous accumulator value. Four clocks after the preceding accepted edge that value is 48. A divider of 77 sets the threshold to 57, so a four-clock interval is missed. Setting the receive divider to 64 sets the threshold to 48. This experiment reconfigures the codec between TX and RX. It does not validate a live direction change.

In the initial USB experiment the 20.832 ns RTL test transmitted 80 C3 FF 7E with EOP and received C3 FF 7E after SYNC. This exercises polarity, stuffing and line coding. That experiment did not test transactions. The USB low-speed device tests exercise different firmware timing.

Run from this evidence worktree. The second command reproduces the receive failure.

```sh
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=test_manchester_phase
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_manchester_phase
PEX_MANCHESTER_RX_DIV=64 make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_manchester_phase
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=25 COCOTB_TEST_MODULES=test_manchester_phase
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20.832 COCOTB_TEST_MODULES=test_usb_fs_line
```

## Full frames and protocol regression, 24 December 2026

[7966728](https://github.com/shadow30812/tt-pex-jsc/commit/79667287076843b3809d414473be9752558153a0)
adds two engine 1 programs and pin tests. Neither the RTL nor the layout
changed. The table counts simulation cases, including deliberate error
injection. A passing negative case means the expected fault was detected.

| Chip period | RTL result | Checks |
|---|---:|---|
| 25 ns | 25/25 | Manchester burst, two Ethernet transmissions, 16 receive phases, ±100 ppm at one phase each, four corruptions |
| 21.276 ns | 46/46 | 30 standard tests, eight SPI mode cases, three bridge modes, two low-speed USB deadline cases, JTAG IDCODE and two PS/2 receivers |
| 20.832 ns | 48/48 | Same 46 cases plus full-speed USB line coding and a short control read |

The 47 and 48 MHz suites covered UART, SPI, I²C, USB low speed, NEC IR,
WS2812, DHT22, TM1637, HD44780, SDI-12, Wiegand, JTAG, PS/2 and CAN.
The project counts low-speed USB line coding and the USB device separately.
The standard suite also exercises the logic analyzer and Manchester mode.
The low-speed USB deadline passed at 235 and 240 cycles respectively.
The test confirmed that adding one cycle exceeds 5 µs at either clock.

### Ethernet demo at 40 MHz

Run either program with engine 1 at divider 1 and CDC_BITP 64. For TX,
load eth_tx, set CDC_CTRL to 0x205, CDC_PINS to 0, and give G0 to engine 1.
For RX, load eth_rx, set CDC_CTRL to 5 and CDC_PINS to 96 for G3.
Preload the four words from sw/host/pex_eth.py frame_words() before starting.
These supply the source suffix, EtherType and two expected CRC-32 words.

The 35-instruction transmitter generates a broadcast with a 46-byte countdown
payload. Its first test vector sends 55 seven times, D5, a 60-byte body and
FCS bytes 1B 67 1B 02. The bench checks every 25 ns sample over 57.6 µs,
then checks at least 9.6 µs of idle. It checks for a FIFO underrun separately.
The 63-instruction receiver raises IRQ 0 for a matching frame and IRQ 1 for
a mismatched delimiter, type, payload or FCS. It compares a known frame with
a host-computed FCS. It cannot compute a fresh CRC-32 for arbitrary traffic.
Reset or reinitialize between frames, including after incomplete input.

This is single-ended digital emulation. It omits link pulses, analog line
drivers, magnetics, collision handling and a general Ethernet MAC.

From the Ethernet worktree with the project environment active, run

```sh
export PYTHONPATH="$PWD/sw:${PYTHONPATH:-}"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=25 COCOTB_TEST_MODULES=test_manchester_10m,bench.rtl_ethernet
for period in 21.276 20.832; do
    make -C test SRAM=yes CODEC1=yes PEX_CLK_NS="$period" COCOTB_TEST_MODULES=bench.rtl_extra_pins,test_spi_modes,test_uart_spi_bridge
done
```

Use the 47 MHz worktree at 6e8109b for its original standard suite and
test_usb_target. The 48 MHz worktree at 886e1f6 includes the full-speed
test modules. Its timing fixture omits the 47 MHz timer case.

### First USB full-speed demo at 48 MHz

The first short-gap SETUP test missed DATA0. Rearming before token decoding
fixed reception at an eight-clock gap. The test now sees ACK after 28 clocks
and NAK or DATA1 after 14. It checks a four-byte descriptor read at address
zero, endpoint zero. A short rejected SETUP can leave partial words in the
host FIFO, which the host must drain. This first demo did not cover enumeration or retries. The later
[endpoint-zero test](../../docs/usb_full_speed.md) covers both with a scheduled host.
Electrical operation remains unverified.

The [USB gate run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51586496688)
passed both full-speed cases and the 30 standard tests with no skips. ACK
and IN response times matched RTL. That older layout missed the setup goal by 14.54 ps. The FIFO buffer fixed it in 77b32f4.

## Archived netlist tests

The [three jobs](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51588657595)
verified netlist SHA-256 and PDK revision before simulation. Run 50882392677
passed 25/25 at 40 MHz. Runs 51557133249 and 51557603708 passed 14/14 each
at 47 and 48 MHz. Those 14 are eight SPI tests, three bridge tests, JTAG
and two PS/2 cases. Each netlist had already passed the 30 standard cases.
The two low-speed deadline boundary tests at each clock ran on RTL.

## Scheduled enumeration on the integrated 48 MHz build

Engine 0 forwards the last two words of an eight-byte reply to engine 1.
The host service accepts a new address only after the ACK. The test exercises
descriptor reads, a lost ACK, a corrupted SET_ADDRESS, a change to address 7
and configuration readback. The RTL simulation measured 28 clocks for ACK
and 15 for IN replies. The first service test imported the wrong register
map. Switching to the generated host registers allowed the service to read
the CRC verdict on G19. See [the test and its limits](../../docs/usb_full_speed.md).
