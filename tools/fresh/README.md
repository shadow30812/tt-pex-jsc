# Independent AI firmware trial

The [wire contract](contract.md) was committed at 6ac4f06 before the author started. A fresh Codex agent received a separate directory with the contract, the published ISA and the assembler. Its instructions excluded the existing firmware, model, test benches and the previous conversation. This was an independent AI implementation. No human programmer took part. The directory and instructions separated the tasks, without an OS access audit.

The author reported 27 seconds to successful assembly. Its first attempt used a numeric shift setting where the assembler requires a name. See the [original notes](notes.txt) and [41-word program](fresh.pex). The test author used the submitted firmware unchanged. No additional logic recognizes either command.

Run from the checkout root with Verilator 5.030 and a C++ compiler.

```sh
d=$(mktemp -d)
CCACHE_DISABLE=1 bash tools/fresh/build.sh "$d"
PYTHONPATH=sw python3 tools/fresh/run.py "$d" 100
PYTHONPATH=sw python3 tools/fresh/run.py "$d" 1
```

The driver loads engine 0 via SPI, observes the external pad output enables and rejects any active high drive or use of another pad. G0 has open drain and inversion enabled before ownership. The peer changes G0 while G1 is low. During replies the peer releases G0. The driver records every change of drive state, including activity during rejected requests.

The accelerated replay divides both CLKDIV_INT and the stimulus intervals by 100. It checks 256 bytes at each of three spacings plus 14 interrupted prefixes and 14 recovery requests. Durations in the result are normalized to the original time scale. This run retains the cycle latency of synchronizers and pad registers, so exact phase differs. The full-rate replay keeps the 50 MHz clock, divider 5000, both valid commands and two near misses at each spacing, plus all 28 interruption and recovery cases. These are RTL tests with synchronous RAM models. The challenge is an invented operation and does not increase the protocol catalogue.

All [796 accelerated](accelerated.json) and [40 full-rate](full.json) cases passed. At full rate, the first low followed the final falling edge by 2.18364 to 2.18364 ms. The pulses were 2 and 5 ms in the requested order with a 3 ms gap.
