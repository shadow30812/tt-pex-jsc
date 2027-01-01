# Two bytes per handoff

At 50 MHz, a fixed two-engine split sent 32 bytes in 1,096 clocks with
50 producer and nine transmitter words. The released compiler refused
that frame. Its SPI template puts one useful byte in each 16-bit FIFO
word. Packing both bytes cuts the number of handoffs in half. For the
two-byte case a single engine is faster still.

[Contract and selection](contract.md) · [Raw summary](results.json) ·
[Manual templates](compare.py) · [Checker](check.py) · [Pin test](pins.py)

| Bytes | Budget | A inline | B packed | C released |
|---:|---:|---:|---:|---:|
| 2 | 90 | 74 | 76 | 80 |
| 8 | 300 | 281 | 280 | 295 |
| 16 | 600 | 557 | 552 | 586 |
| 18 | 660 | 65 words | 620 | 658 |
| 22 | 805 | 79 words | 756 | bound too high |
| 24 | 900 | 86 words | 824 | size |
| 32 | 1,200 | 114 words | 1,096 | size |
| 8 | 240 | 281 late | 280 late | bound too high |

Values are clocks from trigger through select release. A, B and C met
3/8, 7/8 and 4/8 contracts respectively. Eight of 24 attempts did not
generate a runnable image. These are results for specific templates.
Refusal does not establish a lower bound or a measured miss. The last
case repeats the eight-byte payload with a tighter deadline.

All 16 runnable attempts produced identical 1,300-cycle SCK, CS and MOSI
records in the cycle model, SRAM RTL and M6 functional gates. No runtime
management frames occurred. Chip sources, compiler and netlist are from
4fa0331, GDS run 52999328461. No SDF. All payloads are known at assembly
time. The input-dependent identification read is a separate experiment.

## CFI boundary at 50 MHz

The I²C controller supplied a selector after boot. The simulated flash
responded to 9F using synthetic bytes. Both images read DE at offset 31,
returned FF without selecting flash at 32 and then read 63 at zero.
There were no management frames. Both [boundary runs](../../sw/bench/rtl_cfi_boundary.py)
matched byte for byte between SRAM RTL and M6 functional gates.

| Alignment | Words | Bound through SCL release | SCL low at 31 | At 32 | At 0 |
|---|---|---:|---:|---:|---:|
| Target | 63/29 | 121,050 | 117,103 | 2,000 | 8,600 |
| Reader | 62/32 | 121,300 | 117,353 | 2,000 | 8,900 |

The target saves 250 clocks at offset 31. Both measured runs finished
inside 121,050 clocks. Only the target qualifies under that conservative
budget. No measured miss by the reader is claimed. The bound ends at
clock release and excludes the remaining controller data clocks. These
records establish no additional physical SPI observation.

## Reproduce

From the repository root with the test dependencies installed, use
`MODEL_ONLY=1 bash tools/placement/run.sh /tmp/pex-model` for the fast
comparison, or `bash tools/placement/run.sh /tmp/pex-rtl` to include RTL
and both CFI boundary cases. Use a new directory each time. For gate
simulation set M6_NETLIST to the routed .v file, IHP_UDP to sg13cmos5l_udp.v
and IHP_CELLS to sg13cmos5l_stdcell.v from IHP-Open-PDK revision
89d42ee6d2fd9b50b86a1aada6fee6673c3e6008. The runner verifies all three
digests before use. Each invocation retains sources, raw words, traces,
refusals and comparison logs.

The checker reads machine words independently of the compiler and cycle
model. It recognizes only the two counted loop formats, validates pin
configuration, predicts every sample from WAIT with fixed pad latency,
and tracks four-entry FIFO occupancy before each edge. Assumptions include
reset state, declared pin ownership, no prefill, unity dividers, and no
host access after launch. It does not prove arbitrary programs, verify
refusals or model physical delays. Six controls exercise a shortened
deadline, conflicting ownership, a changed literal, a lost FIFO handoff,
a missing word and a corrupted loop target.
