# The baseline that caught up

At 50 MHz, two wires each need a six-clock output within six clocks of a
seven-clock request. Their start times differ by −10 through +10 clocks.
Two fresh AI programmers challenged the original 15-word dispatcher. Both
were free to inspect the [original test](../draw/concurrency/README.md).
Neither program reads the test offset. A third agent built a simpler ISA.

| Program | Words loaded | On time / 42 | Expected advantage |
|---|---:|---:|---|
| Original shared PEX | 15 | 28 | Short polling loop |
| [First challenger](rival/README.md) | 51 | 40 | Two misses, each one clock late |
| [Second challenger](bound/README.md) | 57 | 42 | Leaves E1 free |
| Dedicated PEX | 4 + 4 | 42 | Constant five-clock latency |
| [Simple overlapping sequencer](simple/README.md) | 27 | 42 | Single thread, 12-bit words |
| Simple dedicated sequencers | 3 + 3 | 42 | Two threads, fixed latency |

All six pass the 42 recovery events separately. PEX uses 16-bit words.
Counts include jump-table padding and exclude registers. They measure program
footprint, not logic area. The simpler machine assumes single-cycle access
and equivalent I/O delay. Only PEX was tested on RTL and functional gates.
The two new PEX programs match their model on all 21 offsets each.
The shared PEX jumps require other input bits to stay quiet.

The 57-word program samples a second input **during** the first pulse.
For the original workload, the choice is now whether to reserve E1 or
save 49 loaded instructions and remove a clock of worst-case latency.
The [bounded analysis](bound/README.md) limits only a specified serial
polling policy to 32/42. At tighter spacing a concrete schedule breaks
both tested overlapping single-thread implementations. This does not
prove that every single-thread implementation fails.

Run `make echo-challenge` for the traces, bounded check and separate
interpreter. Run `make echo-gates` for fresh RTL and M6 simulations.
