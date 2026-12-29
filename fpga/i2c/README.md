# Bidirectional I²C on the Welland Acorn

The [later gateway](../gateway/README.md) replaces the runtime reply service with a second PEX engine connected to a physical flash. The records below describe the earlier host-serviced target.

A [separate Sycamore trial](random/README.md) uses the frozen live loader to vary the target address and test recovery. The original Olive setup below uses a fixed ROM and a different FPGA image.

## Physical result on 28 December 2026

[Olive](https://welland.fpgas.online/fpgas/pi-sw2-p44.html) ran image 5b3b92d. All 13 [recorded cases](evidence/results.jsonl) passed. The controller saw 13 data bytes in each direction. Eleven exchanges addressed PEX. Two probes used another address.

| Sequence | Cases | Observation |
|---|---:|---|
| Wrong address 0x53 | 2 | NACK both times, subsequent valid transfers succeeded |
| One byte and repeated START | 9 | Each returned the written byte XOR 0xA5 |
| STOP, 30 ms pause, START | 1 | 69 returned CC with no observed hold |
| Three bytes and repeated START | 1 | 10 EF 00 returned B5 4A A5 with two controller ACKs and a final NACK |

The Pi observed SCL still low after release on 12 read bytes. Its software waits ranged from 6.676 to 16.178 ms. The separate STOP and pause gave the service time to queue the reply. The downloaded trace matched the [live transcript](evidence/board.log) byte for byte. The stock PCIe image and GPIO modes were restored.

Run `python3 fpga/i2c/check.py fpga/i2c/evidence/results.jsonl` from the repository root to verify the archived records. The checker requires the recorded hold locations. A fresh run can differ with Pi scheduling. Inspect the timing separately if the bytes agree and the observed holds differ.

Vivado 2026.1 reported 5,486 LUTs, 1,853 flip-flops, two RAMB18s, +6.727 ns setup and +0.064 ns hold. The [timing report](evidence/timing.rpt) applies to this FPGA only. Routing and DRC reported zero errors.

This experiment uses the existing [61-word target](../../sw/firmware/i2c_target.pex) on engine 0 of the 50 MHz FPGA port. The Pi acts as the controller. Both wires cross the [Acorn P2 connector](https://docs.fpgas.online/en/latest/boards/acorn/setup/rpi-5/wiring.html).

| Signal | Pi 5 GPIO | Header pin | FPGA pin | PEX |
|---|---|---|---|---|
| SCL | 3 | 5 | J5 | G1 |
| SDA | 4 | 7 | H5 | G0 |

## What drives the bus

The Pi uses libgpiod 1.6.3 with open-drain outputs, initially released. The FPGA can pull each pad low or put it in high impedance. Both peers read the physical pin level. In particular, the Pi waits for SCL to rise after releasing it. Neither peer drives a high level. G2 through G7 stay fixed so unrelated edges cannot trigger the firmware's pin-change event.

The ROM loads the target at address 0x52, sets both open-drain bits and starts the engine before assigning ownership. An internal SPI controller polls FIFO_STAT. For each received byte it pops one RX word, XORs the low byte with 0xA5 and waits one million core clocks before pushing the result into the high byte of a TX word. The target can stretch SCL while waiting. This is a serviced target. PEX firmware handles the bus and the FPGA wrapper supplies the application response.

The 20 ms delay starts after the RX pop. Some of it elapses while the controller sends the read address. Linux scheduling also affects when the Pi samples the line. The logged wait starts when the Pi releases SCL and ends when software sees a high level. It does not measure the exact low pulse or establish a maximum bus frequency.

## Reproduction

From a checkout with the PEX Python environment, Icarus and Vivado 2026.1, use Bash.

```sh
PYTHONPATH=sw:sw/tests python3 fpga/i2c/boot.py | cmp - fpga/i2c/boot.hex
bash fpga/i2c/simulate.sh
root=$PWD
work=$(mktemp -d)
(cd "$work" && vivado -mode batch -source "$root/fpga/i2c/build.tcl")
```

The simulated wait is shortened to 12,000 clocks. The bench checks a wrong address, repeated STARTs, a separate STOP and START, three consecutive reads and the expected holds. The ROM contains 172 boot bytes and 12 service bytes. Check the POLL and LAST indices if the program length changes.

Use a fresh build directory and verify timing, routing and DRC before programming. On an idle Olive, check the pin mapping, stock PCIe ID and ready image. Both spare pins must be unused and in their original pull-up mode. Follow the [board procedure](../acorn/README.md) with this directory's probe and script. The load goes to volatile SRAM only. After the probe, verify the pin modes and the restored PCIe function. Preserve the raw JSONL and compare it with the live transcript.

## Reading the capture

Each group of nine SDA samples contains eight bits MSB first and one acknowledgement. The controller sends A4 for a write and A5 for a read. The target pulls SDA low on the ninth clock to acknowledge. The controller acknowledges intermediate data and releases SDA on the final byte. Address 0x53 should leave SDA high on its acknowledgement clock.

The samples come from the controller at SCL high. They exclude START and STOP edges. A separate analyzer would be needed to measure rise time, setup and hold, or to confirm the exact interval between transitions.
