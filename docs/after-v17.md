# PEX v1.8 at 50 MHz

The [M3 comparison](partition.md) adds a compiler and an [autonomous physical gateway](../fpga/gateway/README.md). The table below describes the earlier v1.9 layout and experiments.

[The v1.9 firmware](wire-recovery.md) handles USB retries through status OUT and answers two ARP senders without reloading after a rejected frame.

The [v1.7 release](https://github.com/shadow30812/tt-pex-jsc/tree/v1.7-submission) contains the physical I²C target and 47 protocol families. Version 1.8 keeps the [50 MHz layout](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52060174204) and brings the dedicated count to 51. The [Acorn tests](../fpga/live/README.md) use FPGA memories. All ASIC gate tests use functional cell models.

## Release evidence and remaining limits

[Run 52335236672](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52335236672) passed 26 cases in each mode at f36bc9a. The 19 earlier cases and seven additions use the archived netlist. The 22 response records matched byte for byte. The four single-word traces matched in level and duration. Only ADB had a first-edge offset, one clock earlier on gates.

| Question | Evidence | Limit |
|---|---|---|
| What ran on external wires? | [UART bridge](../fpga/acorn/README.md), [I²C](../fpga/i2c/README.md), [serial](../fpga/serial/README.md) and [five firmware loads](../fpga/live/README.md) | The original bridge used an internal peer. The [later Acorn test](../fpga/spi/README.md) uses external flash with two mirrored GPIO signals. Direct four-channel probing remains open. |
| Can another programmer use the ISA? | [Fresh AI trial](../tools/fresh/README.md) and [diverse draw](diverse-draw.md) | The [human trial](../tools/human/README.md) has no published independent pass. |
| When does host absence matter? | [Burst limits and NAKs](host-independence.md), plus the retries below | Overload can corrupt data. USB still needs scheduled service. Ethernet accepts fixed requests. |
| What did formal checks establish? | [Deadlines and equivalence](formal.md) at 5,478 boundary bits | The comparison assumes matching state and SRAM reads. It excludes macro internals and electrical timing. |
| What is frozen? | [Hardening report](hardening.md) and [campaign](../tools/timing/campaign.md) | At the slow corner, 222 fanout, 96 slew and four capacitance violations remain. |

## One word per frame

Load engine 0, use G0 and select owner 2. The [pin bench](../sw/bench/rtl_native.py) derives the integer and fractional divider from the tick rates below. The host queues one data word. Firmware generates every transition. The bench checks for management traffic after launch.

| Firmware | Words | Tick rate | FIFO input | What the peer checks |
|---|---:|---:|---|---|
| [Apple Desktop Bus](../sw/firmware/adb_command.pex) | 20 | 200 kHz | 0x2C00 | Attention, sync, Talk to address 2 register 0, stop |
| [DALI](../sw/firmware/dali.pex) | 17 | 12 kHz | 0xFE80 | Forward start, broadcast direct arc power 128, idle |
| [RC5](../sw/firmware/rc5.pex) | 15 | 5,625 Hz | 0xE544 | Two starts, toggle 1, address 5, command 17 |
| [Sony SIRC](../sw/firmware/sirc.pex) | 15 | 10 kHz | 0x0095 | 2.4 ms leader, command 21, address 1 |

For [ADB timing](https://vintageapple.org/inside_o/pdf/Guide_to_Macintosh_Family_Hardware_2nd_Edition_1990.pdf#page=358), the first attempt connected a low reset latch. The bench saw 21 edges instead of 20. Enable open drain, start with an empty FIFO, wait 20 µs for the blocking pull and then assign G0. Check that G0 stays high until the word arrives. The command uses 800 µs attention, 70 µs sync and 35 or 65 µs low in each 100 µs cell. No peripheral response is implemented.

The other three use the [existing edge decoder](../sw/bench/stream_pins.py) with the same payloads as the [host streams](stream-replay.md). These tests cover one forward frame or one active-low infrared envelope each. They exclude bus transceivers, optical carriers, repeats and receiving. The older sigrok results apply to the original streams.

**Counting.** The catalogue grows from 47 to 51 dedicated families. ADB is new. DALI, RC5 and Sony SIRC move from host framing to dedicated firmware. Eleven stream examples still exist, eight exclusive to that group. Across both groups the number of distinct formats grows by one. Neither invented challenge adds a family.

## What runs with SPI idle

At 48 MHz the [EP0 cache](../sw/host/pex_usb_retry.py) takes 63 words of E1. A scheduled host provides time to load it after SETUP and restore the original firmware before status OUT. The [peer](../sw/bench/rtl_retry.py) sends an early ACK, a wrong address and a bad CRC5. Three valid IN tokens each return DATA1 with 12 01 00 02 and CRC16 after 15 clocks (3.75 bit times). The peer withholds two ACKs. After the final ACK the next IN sees silence. There are zero SPI selects in this window. This test covers a four-byte address-zero read only. The general enumeration service still needs the host.

At 40 MHz compile [station](../sw/host/pex_station.py) with `repeat=True`. Sparse MAC addresses free enough space to generate each reply without a FIFO preload. E0 uses 53 words for ARP or 64 for ICMP. E1 uses 62. The [offline Scapy peer](../sw/bench/rtl_repeat.py) sends three identical requests and a damaged fourth frame per image. It checks the complete Manchester replies including FCS, a gap of at least 384 clocks, silence on corruption and no SPI selects. The filter uses an expected FCS and a residue check. It cannot distinguish CRC collisions. Changing peers or payloads requires recompilation. A rejected frame can stop service until restart.

## Reproduce

The [frozen workflow](../.github/workflows/frozen.yaml) pins the netlist SHA-256 to `a9d249cb5790de1627e06834f977f7d91934c819e6bb67f1d5dd308089dcf9dd`. The integrated release and independent run share these netlist bytes. Use Python with the test requirements and Scapy 2.6.1. From the checkout root run

```sh
export PYTHONPATH="$PWD/sw:$PWD/sw/tests:$PYTHONPATH"
export PEX_CAPTURES="$(mktemp -d)"
for item in repeat:25 retry:20.832 native:20; do
    make -C test SRAM=yes CODEC1=yes PEX_CLK_NS="${item#*:}" COCOTB_TEST_MODULES="bench.rtl_${item%:*}" COCOTB_PLUSARGS=-none || exit 1
    python3 -m cocotb_tools.check_results test/results.xml || exit 1
done
```

For gate replay follow the workflow's PDK and archive checks, use a separate capture directory and replace the two RTL flags with `GATES=yes` and a fresh simulation build directory. Compare the three retry and repeat files byte for byte. Run `python3 sw/bench/compare_native.py RTL_DIR GATE_DIR` on the four G0 records. The local ADB first edge appeared at clock 8,364 on RTL and 8,363 on gates. The checker reports the raw offset, allows at most one clock of launch difference and requires every level and interval to match exactly. The original absolute timestamp comparison was cancelled before completion. The USB file summarizes the checked bytes, retries and SPI activity. The other files record sample positions or edges.

## Other evidence

The [independent AI trial](../tools/fresh/README.md) includes the precommitted contract, exact source and 836 RTL cases. Read the [physical log](../fpga/live/README.md) to distinguish the fresh agent's program from the challenge written after FPGA synthesis. The [mutation follow-up](frozen-challenges.md#rechecking-all-507-survivors) finds 66 more detectable changes. All 441 survivors remain in the denominator.
