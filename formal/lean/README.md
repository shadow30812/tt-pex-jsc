# Lean 4 checks for two PEX blocks

Run these commands from the repository root with Lean 4.19.0, Yosys and Python 3 on PATH. The [workflow](../../.github/workflows/lean.yaml) pins the Lean download by SHA-256 and saves the generated sources, circuit JSON and logs. Each run prints the installed tool versions.

```sh
work=$(mktemp -d)
bash formal/lean/check.sh "$work/proof"
bash formal/lean/negative.sh "$work/controls"
```

## What Lean checks

[Properties.lean](Properties.lean) defines a specification for each block. The runner appends it to the generated Lean definitions in Proof.lean. Opening the generated file gives the entire proof input. The specification file alone needs those definitions.

| Theorem | Claim |
|---|---|
| divider_matches | For every counter, accumulator, enable, reset, restart and divisor, the current tick and both next registers equal the specification. The current tick is combinational even on a reset edge. |
| exact_interval | On an enabled reload with no reset or restart, the new count plus one equals the effective integer divisor plus fractional carry. A 17-bit result represents 65,536. Disabled cycles pause the counter. |
| fifo_matches | For valid occupancy, all flags, the current head, both next pointers and all four next words match the two-writer rule. The chain checks space before pop. The host checks after pop and chain acceptance. |
| fifo_reset | From arbitrary pointer values a reset edge clears both pointers. Memory contents need no reset. |
| fifo_preserves_capacity | One edge from any valid pointer pair preserves occupancy at most four, including wraparound and simultaneous requests. |
| capacity_forever | Induction over all finite sequences from zero pointers establishes that bound without a time limit. The proof permits arbitrary memory contents at each edge. |

The FIFO uses the default depth four and 16-bit words. The unbounded theorem concerns occupancy. The separate one-step comparison covers the data path. See the [existing formal checks](../../docs/formal.md) for the tracked-word ordering property and other depths.

## From Verilog to Lean

Yosys lowers [the divider](../../src/pex_clkdiv.v) and [FIFO](../../src/pex_fifo.v) into single-bit gates and rising-edge registers. The [extractor](extract.py) starts at output bits and register D inputs. It follows wires back to inputs and register Q bits, rejects unsupported cells and checks that every register is accounted for. Each encountered undefined input gets an independent symbolic bit. Lean compares the resulting Boolean circuit with a separately written word-level model using `bv_decide`.

From low to high, the divider result packs tick, next count and next accumulator. The FIFO packs level, full, empty, current head, next write pointer, next read pointer and next memory words 0 through 3. The input assumptions are two-state synchronous logic and one rising clock edge. The FIFO model includes writes to storage on reset or flush even though the pointers clear.

The trusted translation includes Yosys and the Python extractor. Lean 4.19 uses compiled certificate checking through `Lean.ofReduceBool`. The log prints each theorem's axioms and the runner rejects admitted proofs. This scope excludes other RTL blocks, SRAM internals, physical timing and the routed netlist.

## Fault checks

The negative runner inverts the divider carry and substitutes the chain word for the host word on a simultaneous accepted write outside reset and flush. It changes only temporary copies. It requires a counterexample at each matching theorem. An unrelated compiler error fails the check.
