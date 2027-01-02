# Can byte twelve arrive five clocks earlier?

One [16-byte SPI declaration](frame.json) keeps CS release fixed at or
before clock 557. Change only the deadline for the last rising SCK edge
of byte twelve. The [scheduler](place.py) chooses how much work E0 does
and when E1 switches between local instructions and FIFO reads.

| Byte 12 deadline | Byte 12 edge | CS release | E0 / E1 instruction words | FIFO peak |
|---:|---:|---:|---:|---:|
| 416 | 416 | 557 | 0 / 58 | 0 |
| 411 | 411 | 553 | 17 / 30 | 4 |
| 410 | refused | — | — | — |

At 416 E1 sends the whole frame. At 411 E1 sends bytes 1–2 locally,
pulls bytes 3–12 from E0 in five pairs, then finishes bytes 13–16
locally. E0 starts feeding immediately and stalls on the full FIFO.
A streamed pair costs 68 clocks and an inline pair costs 69. Starting
locally hides the first FIFO wait. The burst has one setup clock and
its last sample precedes the loop backedge. Together these account for
five clocks saved at the checkpoint and four at release.

The objective minimizes FIFO transfers, breaking ties by earliest burst
start. Zero transfers leaves E0 free. Restricting the burst to a suffix
would require seven transfers to reach 411. The [binary checker](verify.py)
enumerates all 37 alternatives, including the local program, reconstructs
raw opcodes independently and uses the [instruction checker](../tools/placement/check.py)
to derive each pin trace and the earliest feasible edge. **410 is infeasible
within this grammar.** Other instruction sequences could do better.

Both accepted images matched the cycle model on SRAM RTL and functional
M6 gates for all 1,300 samples of SCK, CS and MOSI per image, with zero
management frames during service. No SDF or board measurements. Timings
are inclusive deadlines in 50 MHz clocks from G8 rising, unity dividers,
empty FIFO, E1 ownership of G14–G16, SPI mode zero, MSB first with
variable gaps. This experiment covers one fixed frame per launch.

## Replay

From the repository root with the test dependencies installed, choose
fresh output directories. Pass an optional second argument for another
JSON file with 1–8 pairs, an even byte checkpoint and positive deadlines.

```sh
PYTHONPATH=tools/placement:sw:sw/tests python3 allocate/test_schedule.py
MODEL_ONLY=1 bash allocate/replay.sh /tmp/pex-alloc-model
bash allocate/replay.sh /tmp/pex-alloc-sim
```

The last command includes SRAM RTL. To include M6 gates export
`M6_NETLIST`, `IHP_UDP` and `IHP_CELLS` as in the
[placement runner](../tools/placement/README.md) before running it.
The script checks all three input hashes. The output includes assembly,
images, model traces, decisions and simulator captures. The tests compare
all supported length and checkpoint schedules on one pattern per length
and require rejection of a changed literal and a false refusal bound.

The compiler and checker independently validate the four declaration
fields. Both reject duplicate JSON keys. Verification requires exact
JSON types and values for every decision, binary, model record (including
all observed FIFO levels) and capture. The checker verifies the inventory
of generated source filenames, without reassembling their text. A refusal
must have no matching assembly, model record or capture. The checker reads
existing `rtl/` and `gate/` directories automatically. To audit a previous
run without invoking the compiler or simulator, use
`PYTHONPATH=tools/placement python3 allocate/verify.py allocate/frame.json /tmp/pex-alloc-sim`.
