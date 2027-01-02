# Lean 4 checks for PEX RTL

Run these commands from the repository root with Lean 4.19.0, Yosys and Python 3 on PATH. The [workflow](../../.github/workflows/lean.yaml) pins the Lean download by SHA-256 and saves the generated sources, circuit JSON and logs. Each run prints the installed tool versions.

```sh
work=$(mktemp -d)
bash formal/lean/check.sh "$work/proof"
bash formal/lean/negative.sh "$work/controls"
```

## What Lean checks

The suite checks 22 theorems. Eight cover the divider and FIFO, four cover
CRC arithmetic and its queue, two cover pad drivers, four cover SYNC, one covers stream arithmetic and three cover wire scheduling. The [wire lemmas](Wire.lean) check the retry marker, XOR comparison and the arithmetic for zero or one retry. The timing lemma assumes the decoded costs. It does not verify the Python decoder or the peer.
For example, if both engines request mask 3 and only E0 has arrived, the
release vector must be zero. As soon as E1 arrives, both release bits rise.
A halted engine that is not stepping cannot advertise an arrival.

[Properties.lean](Properties.lean) defines a specification for each block. The runner appends it to the generated Lean definitions in Proof.lean. Opening the generated file gives the entire proof input. The runner also appends [Placement.lean](Placement.lean). Both files need the extracted definitions.

| Theorem | Claim |
|---|---|
| handoff | With valid occupancy, no host or flush and both endpoints requesting service, at least one pointer advances. |
| retry_data | On an empty FIFO, a simultaneous chain push and read followed by a read returns the pushed word and empties the FIFO. |
| stream_step | Complementing a decrementing 16-bit counter yields an incrementing word modulo 65,536. |
| divider_matches | For every counter, accumulator, enable, reset, restart and divisor, the current tick and both next registers equal the specification. The current tick is combinational even on a reset edge. |
| exact_interval | On an enabled reload with no reset or restart, the new count plus one equals the effective integer divisor plus fractional carry. A 17-bit result represents 65,536. Disabled cycles pause the counter. |
| fifo_matches | For valid occupancy, all flags, the current head, both next pointers and all four next words match the two-writer rule. The chain checks space before pop. The host checks after pop and chain acceptance. |
| fifo_reset | From arbitrary pointer values a reset edge clears both pointers. Memory contents need no reset. |
| fifo_preserves_capacity | One edge from any valid pointer pair preserves occupancy at most four, including wraparound and simultaneous requests. |
| capacity_forever | Induction over all finite sequences from zero pointers establishes that bound without a time limit. The proof permits arbitrary memory contents at each edge. |
| crc_matches | For all widths 1 through 32, arbitrary polynomials and register contents, one edge produces the specified CRC register. The proof checks reset, initialisation, idle and one serial bit, plus current residue equality, room and busy. |
| queue_matches | Given a valid count, zero bits above the queued data and a feed length within the advertised room, one edge consumes the oldest bit if present and appends the selected low bits. |
| queue_reset | A reset edge clears the CRC queue and count from arbitrary state. |
| queue_preserves | Under the queue preconditions, the next count is at most 16 and unused bits stay zero. |
| pins_match | For every owner code, direction, inversion and open-drain setting, the next eight bidirectional data and enable bits and six output-only bits match the selected source. |
| open_drain_low | Every pin configured for open drain has a zero data bit after the edge, including on reset. |
| barrier_matches | Each engine needs its own arrival and every requested peer. A mask naming an absent engine blocks release. |
| mutual_wait | If both masks equal 3, the release vector is 3 exactly when both arrive, and zero otherwise. |
| sync0_matches, sync1_matches | For each engine configuration, the current arrival output and the next arrival and release latches match the control rules for one edge. |

The FIFO uses the default depth four and 16-bit words. The unbounded theorem concerns occupancy. The separate one-step comparison covers the data path. See the [existing formal checks](../../docs/formal.md) for the tracked-word ordering property and other depths.

## From Verilog to Lean

Yosys lowers [the divider](../../src/pex_clkdiv.v) and [FIFO](../../src/pex_fifo.v) into single-bit gates and rising-edge registers. The [extractor](extract.py) starts at output bits and register D inputs. It follows wires back to inputs and register Q bits. For these two blocks it checks every register. Each encountered undefined input gets an independent symbolic bit. Lean compares the resulting Boolean circuit with a separately written word-level model using `bv_decide`.

From low to high, the divider result packs tick, next count and next accumulator. The FIFO packs level, full, empty, current head, next write pointer, next read pointer and next memory words 0 through 3. The input assumptions are two-state synchronous logic and one rising clock edge. The FIFO model includes writes to storage on reset or flush even though the pointers clear.

### Where the other proofs stop

The [CRC circuit](../../src/pex_crc.v) uses the current configuration as
input. The spec builds a 33-bit power of two before subtracting one so a
width of 32 retains all bits. The queue spec uses addition to append data
where the RTL uses OR. The feed length must fit the free space before the
edge, even on an idle feed. The checks exclude preset decoding, reflected
output formatting and equivalence of a complete message to polynomial
division. The [bounded CRC check](../../docs/formal.md) addresses that
last question for specific message lengths.

For [pad outputs](../../src/pex_pins.v), the extractor reads the D inputs
of the registers connected to the actual output ports. Owner 1 selects
host GPIO, 2 selects E0 and 3 selects E1. Other codes disable bidirectional
drive and force output-only data low. Open drain uses the inverted logical
value as the enable and ignores direction. The proof excludes input filters
and electrical rise times.

The [top-level barrier](../../src/tt_um_shadow30812_pex.v) takes the two
arrivals and eight mask bits as independent inputs. The extractor checks
how each engine instance connects to all three barrier buses. It separately
lowers [the engine](../../src/pex_engine.v) with SRAM, CRC on E0 and the
codec on E1. Execution, blocking, SYNC decode and retirement are independent
inputs at that boundary. The proof covers release retention until SYNC
retires, subject to reset and restart. It makes no claim that a peer
eventually arrives or that the instruction decoder is correct.

These extra checks trace only the logic feeding the listed results. An
unrecognised dependency in that logic stops extraction. Other registers
and child modules outside those paths are out of scope.

The trusted translation includes Yosys and the Python extractor. Lean 4.19 uses compiled certificate checking through `Lean.ofReduceBool`. The log prints each theorem's axioms and the runner rejects admitted proofs. This scope excludes other RTL blocks, SRAM internals, physical timing and the routed netlist.

## Fault checks

The [negative runner](negative.sh) changes temporary copies of the RTL. It
inverts the divider carry, substitutes the chain word for a simultaneous
host write, flips the CRC input bit and corrupts the first queued bit.
It also swaps the engine owner codes, lets the barrier accept either
condition alone and makes either running or arrival sufficient to
advertise arrival. That last fault affects both engine configurations.
The runner requires eight specific theorem counterexamples for these
seven faults. An unrelated compiler error fails the check.
