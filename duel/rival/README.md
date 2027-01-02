# One engine with side-set

Run the cycle model from the repository root. Additional capture paths
in the same JSON format can follow the saved model trace.

```sh
PYTHONPATH=sw:sw/tests:draw/concurrency python3 duel/rival/check.py duel/rival/model.json
```

On the [original sweep](../../draw/concurrency/README.md), 51 words on
E0 give 37 initial starts at five clocks, three at six and two at seven.
Both late responses are on A (G2 to G13), at offsets −3 and −5.
Every one of the 84 pulses has width six, including all 42 recovery
responses at latency five. The model checks every output sample with
fresh starts and a continuous run. It also shifts the first A request to
clocks 16, 23 and 29 across offsets −12 through +12.

Side-set drives both outputs during branches. On A first, six successive
branches test B (G3 to G14), each selecting the required remaining overlap
and B-only duration. On B first, inverted dispatch samples A two ticks
after detection. A full-window comparison samples again at tick four,
then the idle dispatch resumes at tick seven if A is still absent.
Sampling and scheduling the response take an extra clock on the
comparison path. No timestamp, host help or second engine is used.

The full-window test assumes unrelated G0–G12 inputs and G22–G23 are
low and G13 has no residual high readback at that sample. G14 is outside
the window. This imposes more idle-pin restrictions than the 15-word
dispatcher. The design assumes seven-clock requests and space between
pairs. It does not establish a bound on one-engine throughput, cover
arbitrary traffic or provide physical timing evidence.
