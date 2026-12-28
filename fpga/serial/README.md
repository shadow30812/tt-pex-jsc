# Physical LIN and DMX512 frame capture

For two-way communication on spare pins H5 and J5, see the [physical I²C target](../i2c/README.md). The two builds use different pin assignments and boot records.

On 28 December 2026 the [Welland Olive](https://welland.fpgas.online/fpgas/pi-sw2-p44.html) Raspberry Pi received eight LIN frames and eight short DMX512 packets from PEX. The image came from 022a90d on top of v1.5. This follow-up uses the existing firmware and unchanged ASIC sources.

## Signal path

The Pi holds J2 low for 4 ms to request LIN or 25 ms to request DMX512. A synchronizer and saturating counter select one SPI boot sequence. The wrapper resets PEX and loads engine 0. The logical G0 output drives K2 directly while enabled. The Pi receives that wire on ttyAMA0. Unlike the [bridge experiment](../acorn/README.md), no wrapper UART formats the returned data.

| Test | Pi settings | Expected bytes | Received |
|---|---|---|---|
| LIN publisher | 19200, 8N1 | 55 92 34 AB 8D | 8/8 |
| DMX512 null start and two slots | 250000, 8N2 | 00 12 E7 | 8/8 |

Linux PARMRK reports FF 00 00 before each payload. This can indicate a break or a framing error on a zero. The [raw records](evidence/results.jsonl) retain those bytes. The receiver confirms payloads over 3.3 V serial wiring. It cannot measure break width or prove the stop interval. There was no LIN transceiver, RS-485 bus, external fixture or independent logic analyzer. Each repetition sent the same payload.

## Reproduce

From the checkout root with the project Python environment and Icarus installed, run the following in Bash.

```sh
PYTHONPATH=sw:sw/tests python3 fpga/serial/boot.py | cmp - fpga/serial/boot.hex
bash fpga/serial/simulate.sh
python3 fpga/serial/check.py fpga/serial/evidence/results.jsonl
root=$PWD
work=$(mktemp -d)
(cd "$work" && vivado -mode batch -source "$root/fpga/serial/build.tcl")
```

The offline checker reconstructs LIN identifier parity and the enhanced checksum. It expects 16 alternating records, no stray data and the exact marker and payload. The simulation samples the data and stop bits. ROM entries 0–79 select LIN and 80–167 select DMX512. Update the address bounds in adapter.v if the SPI record count changes.

Vivado 2026.1 reported +7.159 ns setup and +0.100 ns hold at 50 MHz, 4,936 LUTs, 1,637 flip-flops and two RAMB18s. See [timing](evidence/timing.rpt) and [routing](evidence/route.rpt). These figures apply to this FPGA build only.

Follow the [Acorn safety and recovery steps](../acorn/README.md) with this directory's image, probe and script. Check the console and idle state first. Verify the three input hashes on the Pi. The [board transcript](evidence/board.log) records both volatile loads and the restored PCIe function. The downloaded JSONL matched the live transcript byte for byte.
