# How much does a late rising edge cost?

At 50 MHz, the stock UART receiver delivered the right byte without a
framing error on 30 of 50 digital wire profiles. Matching just the bit
period raised that to 40. After measuring two training pulses on the
chip and shifting the firmware sample point, all 50 profiles passed.

The [pin bench](../sw/bench/rtl_wire_stress.py) ran on SRAM RTL with the
engine 1 codec enabled. An independent Python peer drives protocol pins.
The host loads programs over SPI, reads FIFOs and clears interrupt flags.
All timings below use 20 ns clocks. A delayed rise means that the input
stays at logic zero longer. This test cannot measure analog rise times,
electrical margins, metastability or board throughput. It used no SDF.

## UART at three sampling settings

Each row uses the same 8N1 byte `55` and the same 50 profiles. The bit period
ranges from 38 through 42 clocks. Rising transitions arrive 0, 4, 10, 18 or
28 clocks late. Bit widths either stay constant or alternate between two
clocks short and two clocks long, starting short. Each trial starts on a
falling chip clock edge. The fixed divider runs freely, so its sample phase
depends on earlier traffic. The grid includes deliberately severe errors.

| Receiver | Clean | Framing IRQ | Wrong byte without IRQ |
|---|---:|---:|---:|
| [Stock, 40 clocks per bit](evidence/wire-stress/stress-uart.json) | 30 | 13 | 7 |
| [Known period, midpoint sample](evidence/wire-stress/stress-rate.json) | 40 | 10 | 0 |
| [Measured period and rise delay](evidence/wire-stress/stress-retimed.json) | 50 | 0 | 0 |

Count any frame with an IRQ in the middle column, even if the data bits
were correct. The stock receiver recovered on every nominal `96` probe.
The midpoint receiver missed every 28-clock rise profile. At a 40-clock
period its sample falls at clock 20, eight clocks before a delayed one
becomes visible. The trained receiver samples at clock 34.

The peer first holds the line low for one bit and then two bits, with
idle time for the host to read the four-word FIFO after each pulse.
[Engine 1](../sw/firmware/logic_analyzer.pex) records both edge timestamps
for each pulse. The host subtracts modulo 65,536. If the two widths are
`a = period + lag` and `b = 2 × period + lag`, the period is `b − a` and
the lag is `2a − b`. These training pulses have no jitter.

The host generates a 15- or 16-word receiver for engine 0, with a divider
of one. It samples each data bit at `floor((period + lag) / 2)` clocks
into the bit. The same program handles both jitter settings for that pair
of measurements. This relies on a cooperative sender and stable delay.
The test spaces frames apart for SPI readout. It does not establish a
continuous stream rate or recover an arbitrary unknown encoding.

The trained receiver also decoded `AA`, `00` and `FF` in each profile,
for 200 valid bytes including `55`. A bad stop bit on `A5` raised IRQ 0
all 50 times. The byte had already entered the FIFO. The host must check
the flag before trusting the data. Each subsequent `96` arrived cleanly.

## I²C and PS/2 recovery

The [I²C peer](evidence/wire-stress/stress-i2c.json) delays release until
both open-drain drivers have stopped pulling low. The [target](../sw/firmware/i2c_target.pex)
uses input filtering on SDA and SCL. Nominal low/high phases of 75/50 and
85/40 clocks model 400 kHz. A 240/260 profile models 100 kHz. The added
release delays range from 0 to 15 clocks at 400 kHz and reach 40 clocks
at 100 kHz. These are controller settings before line delays.

Across five profiles, the target ignored five wrong addresses, discarded
15 partial writes and delivered 20 complete bytes. Each truncated payload
ended in STOP after a prefix of one, three or six bits. The next transfer
succeeded without reloading firmware. This checks partial data after a
complete address. It does not cover a controller disappearing mid-clock.

The [PS/2 peer](evidence/wire-stress/stress-ps2.json) sent `5A` at three
clock duty settings with rise delays up to 300 clocks. It then sent a bad
parity bit. The [receiver](../sw/firmware/ps2_rx_resync.pex) returns raw
frame bits, so the host can detect bad parity but no parity IRQ fires.
After clock cutoffs at one, five and ten bits, each 1.1 ms pause raised
the 1 ms timeout interrupt. No partial word escaped and the next `1C`
passed in each case.

## Reproduce

Use the [test environment](setup.md) and run from the project root.
The checker accepts the archived JSON files by default.

```sh
python3 tools/check_wire_stress.py
work=$(mktemp -d)
export PEX_CAPTURES="$work/results"
export PYTHONPATH="$PWD/sw:$PWD/sw/tests"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 SIM_BUILD="$work/build" \
  COCOTB_RESULTS_FILE="$work/run.xml" COCOTB_PLUSARGS=-none \
  COCOTB_TEST_MODULES=bench.rtl_wire_stress
python3 tools/check_wire_stress.py "$PEX_CAPTURES"
```

The [test report](evidence/wire-stress/run.xml) counts five cocotb tests.
Those tests include the failing control profiles, which the bench records
to show where a fixed sample point breaks down.
