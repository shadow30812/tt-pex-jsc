# Five minutes with PEX

For [v1.14](v1.14.md), open [the trace lab](https://shadow30812.github.io/tt-pex-jsc/pebble/) and follow request AF. Run `make echo-challenge` in a clean checkout. The separate [physical translator](../fpga/translate/README.md) includes all four sessions and the missed timings.

[v1.13](v1.13.md) adds a wire compiler, standalone binary certificates, three Lean lemmas and a public draw. Run `make wire-challenge` for the quick replay.

[The v1.12 sensor challenge](v1.12.md) compares a specialized single engine with handwritten and generated gateways on M6.

[Replay the two physical sessions](six-experiments.md) to check 117 in-range flash bytes on Sycamore and 32 Ethernet replies on the Arty. The [learning](unknown-signals.md) and [delayed-edge](wire-stress.md) experiments use simulated peers.

Can a new program change what the same hardware does on a wire? Start with [the current source](https://github.com/shadow30812/tt-pex-jsc/tree/main). Download the source ZIP, extract it and open a terminal at the checkout root. The replay needs Python 3.10 or newer. It uses recorded signals and runs offline.

## Minute 1. Replay the board records

```sh
python3 tools/replay_board.py
```

Look for five firmware loads followed by 27 passing cases. The next checks use separate FPGA experiments. Expect three matching external flash IDs and two rejected commands, then 13 original I²C transactions. Two [seeded I²C sessions](../fpga/i2c/random/README.md) each show eight loads, 32 address rejections and 32 successful follow-ups. The Pi supplies the application reply over UART while the target stretches SCL. The script checks saved data and does not program a board.

The [I²C to SPI gateway](../fpga/gateway/README.md) adds 23 live ID reads and nine invalid or missing selectors. Inspect [the compiler output](partition.md) to see how E0 requests a byte from E1.

## Minute 2. Follow one firmware change

Open [the loader log](../fpga/live/evidence/trial2/results.jsonl). The Pi first loads a 19-word Wiegand receiver over UART, then replaces it with PS/2, NEC and two new programs. One FPGA image stays in place. The UART wrapper converts length-prefixed commands to management SPI.

Try the [30-word pulse program](../fpga/live/pulse_count.pex). It was written after the [bitstream hash](../fpga/live/evidence/frozen.sha256) was recorded. Find the last row in the log. The input value five calls for six pulses. The Pi records twelve edges. A broken complement or short message should get silence, then a valid command should work again.

## Minute 3. Inspect the wires

In the [external flash log](../fpga/spi/evidence/results.jsonl), the first command is 159, or 0x9F. A real flash returned 01 02 19. The Pi decoded two FPGA-mirrored signals and compared them with the UART reply. It did not probe all four package pins. The [first UART build](../fpga/acorn/README.md) lost two bytes in a burst. Its follow-up used a buffer in the FPGA adapter.

## Minute 4. Check how long the host can leave

The [29-case replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52396838166) checks RTL and the same functional gate netlist. For [USB and ARP](wire-recovery.md), look at status-8.json and arp-pair.json in each artifact. The USB peer withheld two ACKs. Firmware handled retries and status at 48 MHz after host setup. At 40 MHz Ethernet answered two known MACs and resumed after bad frames. Neither test uses a physical USB or Ethernet transceiver.

## Minute 5. Check what was proved and laid out

- [Lean 4](../formal/lean/README.md) checks 16 properties across the divider, FIFO, CRC, pins and synchronization logic. [The earlier six-theorem run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52455210913) includes counterexamples for two deliberately changed RTL copies.
- [The 50 MHz layout](hardening.md) passed ten prechecks. Extracted margins were +1.1551 ns setup and +0.1139 ns hold. Electrical warnings remain. The FPGA uses different memories and routing.
- [Selected delay tests](verification.md) use cell timing and explicit delay approximations. Functional gate replay checks logic. No fabricated ASIC measurement is claimed.

For the exact operations behind the 51 families, use the [protocol matrix](protocols.md).
