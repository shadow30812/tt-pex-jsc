# Two board sessions and four checks on unchanged PEX

Start at the checkout root with `python3 tools/replay_board.py`. It reads
saved records without connecting to a board. Both bitstreams use the ASIC
sources at f9d1f80 with FPGA memory adapters. The sessions used volatile
JTAG and restored the lab images. Neither result is a measurement of fabricated silicon.

| Question | Result | What to inspect |
|---|---|---|
| Where should a received byte be aligned? | Two placements fit. A tighter deadline changes the choice from 62/32 to 63/29 words. | [Assembly costs and bounds](../fpga/cfi/evidence/placements.json) |
| Can a controller choose the starting byte and read length? | Sycamore returned 117 in-range bytes and seven error bytes in 30 reads of the 32-byte window. | [Pi samples and ID-CFI contract](../fpga/cfi/README.md) |
| Can a peer teach PEX a command? | 256 model trials passed. SRAM RTL accepted 13 learned commands, rejected their near misses and refused ambiguous training. | [Known encoding, unseen timing and keys](unknown-signals.md) |
| What happens when the rising edge arrives late? | UART improved from 30 to 50 clean results out of 50 digital profiles after two training pulses. | [UART, I²C and PS/2 records](wire-stress.md) |
| Will Linux accept replies over a cable? | The Arty returned 32 diagnostic replies through its PHY. Four wrong addresses and four wrong types stayed silent. | [Requests, responses and adapter](../fpga/arty/README.md) |
| What did Lean check? | 16 theorems passed. Seven deliberate RTL faults produced eight counterexamples. | [Specifications and assumptions](../formal/lean/README.md) |

## What counts as a case?

The 117 bytes include repeated offsets. The 13 learned examples overlap
the model sweep. A trained UART profile includes several bytes and an
error check. None of these counts increases the 51 protocol families or
the [99-case M6 replay](m6-autonomy.md). The later [gateway gate test](../fpga/cfi/evidence/gates.log)
checked eight SPI transactions on the verified M6 netlist with functional
cell models. The Arty adapter has its own FPGA simulation.

## Reproduce the checks

```sh
python3 tools/replay_board.py
PYTHONPATH=sw python3 tools/check_cfi.py
PYTHONPATH=sw:sw/tests:tools python3 tools/check_unknown.py --audit docs/evidence/unknown
python3 tools/check_wire_stress.py
bash fpga/arty/simulate.sh
bash fpga/cfi/simulate.sh
```

The first four commands work from saved records or assembled programs.
The last two require Icarus Verilog. Use the linked reports to rerun the
RTL benches, check the bitstreams or repeat the Lean proofs.
