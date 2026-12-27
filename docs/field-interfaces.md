# More interfaces on the 50 MHz layout

The [field workflow](../.github/workflows/field.yaml) loads programs over SPI.
It runs on SRAM RTL and the SHA-256 checked netlist
from [the 50 MHz run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52041031270).
The [pin tests](../sw/bench/rtl_field.py) use 20 ns clocks. The tests cover
digital signals at the pads. They do not model transceiver voltages, optical
power, motors or sensor accuracy.

## Six wire formats

Each row uses engine 0. Set the indicated integer divider and assign the
listed output pins to owner 2. FIFO values are hexadecimal, in push order.

| Firmware and words | Divider | Pins and input | What the receiver checks |
| --- | ---: | --- | --- |
| [ARINC 429](../sw/firmware/arinc429.pex), 13 | 50 | G0 positive, G1 negative. Queue 56A5 1234 | One 32-bit word at 100 kbit/s. Each pulse lasts 5 µs, followed by 5 µs at null. Check odd parity and at least four bit periods of idle. The host packs the label and parity. |
| [SENT](../sw/firmware/sent.pex), 16 | 150 | G0. Queue 0123 4562 | A 56-tick sync, status 0, data 1 through 6, CRC 2 and the next falling edge. The host supplies CRC. The test recomputes it with seed 5 and zero padding. No slow channel. |
| [SSI encoder](../sw/firmware/ssi_encoder.pex), 8 | 25 | G0 clock, G8 data | A 12-bit MSB-first reading of A56 at 500 kHz. No Gray code conversion. |
| [BiSS-C](../sw/firmware/biss_c.pex), 11 | 25 | G0 MA, G8 SLO | A fixed one-clock ACK, start and CDS, 24 position bits, two flags and inverted CRC6. The host checks the captured words. Bad CRC and header examples must fail validation. No adaptive latency or register channel. |
| [IrDA SIR](../sw/firmware/irda_sir.pex), 12 | 27 | G0 optical envelope. Queue 034C | A6 with start and stop, 81 clocks of light per zero in a 432-clock bit, about 115.74 kbit/s. No IrLAP. |
| [J1850 VPW](../sw/firmware/j1850_vpw.pex), 19 | 400 | G0 active high. Queue 686A F101 0C8B | A 200 µs start, alternating 64 and 128 µs symbols according to the data, CRC and idle. The host supplies CRC. No arbitration or in-frame response. |

Timing references include the [ARINC tutorial](https://www.aim-online.com/wp-content/uploads/2019/07/aim-tutorial-oview429-190712-u.pdf),
[Microchip SENT manual](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ProductDocuments/ReferenceManuals/70005145b.pdf),
[TI SSI guide](https://www.ti.com/lit/ug/tiduan5a/tiduan5a.pdf),
[BiSS-C specification](https://biss-interface.com/wp-content/uploads/2024/07/BiSS_C_protocol_D2en.pdf),
[Microchip IrDA timing](https://onlinedocs.microchip.com/oxy/GUID-527A0A5A-0B8A-4DBE-8749-5C9AF0D6E363-en-US-4/GUID-089D25FC-4C2C-4D1E-AF95-9C2ECF1992FC.html)
and [NXP VPW symbols](https://www.nxp.com/docs/en/data-sheet/HC705V8GRS.pdf).

## Motion signals and device reads

These four programs have separate counts from the wire formats.

| Program and words | Operation |
| --- | --- |
| [STEP/DIR](../sw/firmware/step_dir.pex), 12 | Divider 50. G0 steps five times with G1 high and three with it low. Check 4 µs highs and the direction change. |
| [Quadrature](../sw/firmware/quadrature.pex), 15 | Divider 50. G0/G1 encode four cycles forward and two back. Check all 24 transitions and their spacing. |
| [MCP3008](../sw/firmware/mcp3008.pex), 15 | Divider 25. Queue D800 on G0 for single-ended channel 3. Check clock G1 and select G2, then read 2A5 on G8. |
| [MAX6675](../sw/firmware/max6675.pex), 7 | Divider 25. Clock G1, select G2 and sample G8. Decode a 100.25 °C fixture and reject the open-thermocouple flag. |

## Optional I²C check before START

[guarded_writer](../sw/host/i2c_guard.py) builds a 57-word variant of
the controller. It samples both lines twice after pulling the address.
A low sample sets IRQ 2 and halts without asserting START. The host must
clear the flag and queued data before restarting. Tests hold SDA low,
hold SCL low and complete an acknowledged write to a free bus. A busy bus
can still have both lines high at the sampling instants. This check cannot
substitute for tracking START and STOP throughout another transfer.

## Reproduction

With the [test environment](setup.md) active, run from the repository root.

```sh
export PYTHONPATH="$PWD/sw" PEX_CAPTURES="$PWD/packet-captures"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.rtl_field
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=25 COCOTB_TEST_MODULES=bench.rtl_packet
python3 sw/bench/network_check.py "$PEX_CAPTURES"
```

The second suite covers [Ethernet packet replay](packet-replay.md). It needs
tcpdump for offline decoding. A third suite covers [USB control requests](usb_full_speed.md). The workflow repeats all three suites with GATES=yes
and stores XML results, PCAP files and decoder logs.
