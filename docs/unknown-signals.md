# Learning an unfamiliar pulse sequence

A simulated peer teaches PEX one command by sending it once on G8.
The peer changes one bit on the next transmission, then sends the
original command again with fresh timing jitter. A correct receiver
stays silent on the near miss and drives G0 low once on the retry.

The host knows the frame boundaries and the encoding rule. One short
low pulse means one, a longer low pulse means zero, and bits arrive
most significant first. It must infer the key and cell period from the
timestamps. If all pulses belong to the same width class, the trace
cannot tell an all-zero command from an all-one command.

## How the peer and learner interact

The [peer generator](../tools/check_unknown.py) uses seed 20261231 plus
the case number. It chooses a key containing both symbols and a cell
period of 6,000 to 7,300 clocks. Short lows last 1,100 to 1,500 clocks
and long lows last 3,450 to 4,150 clocks before jitter. Each low gets an
independent offset of up to 40 clocks in training and 120 on replay.
The falling edges keep a fixed cadence within a case.

The generator does not use the learner's thresholds or predicted
outputs. The [existing host learner](../sw/host/pex_learn.py) sees only
timestamp and level pairs. It groups widths around their largest gap
and builds a 15-word receiver. The stimulus and checks share a test
author. This is a reproducible regression with public seeds.

## Two levels of evidence

The [software sweep](evidence/unknown/model.json) uses 256 keys and
timing combinations. The first low crosses the 16-bit timestamp wrap.
For each valid trace the test compares the inferred key and period
with the peer's choices. It loads the assembled receiver into the chip
model and tests the near miss followed by the original command. For
speed the model uses two clocks per engine tick and scales each interval
by the same ratio, rounded to a whole clock.

Each case also supplies four invalid training traces. One has just one
width class. The others lose a trailing edge, repeat a level or extend
one cell by 2,500 clocks. The learner rejected all 1,024 controls and
the model passed all 256 pairs of requests.

The [pin bench](../sw/bench/rtl_unknown.py) runs the first 13 valid
examples, one per length from 4 to 16 bits, with a 20 ns chip clock
and both instruction SRAM models. E0 timestamps the training edges.
The host drains E0's FIFO over SPI and loads the learned program on E1.
After launch the bench watches management chip select, output enable
and the G0 line. It checks that G0 stays released for the wrong key,
then drives low for exactly eight divider ticks after the last falling
edge of the right key. An additional single-width capture checks refusal
before E1 loads. All 14 cases passed. Seven crossed the timestamp wrap. G0 first went low between
3,948 and 5,454 clocks after the last falling edge. The management
port stayed idle throughout the 13 request pairs. See the [test results](evidence/unknown/rtl.xml) and
[a four-bit capture](evidence/unknown/unknown-00.json).

The RTL sample overlaps the software sweep. This experiment adds no
protocol family. It covers digital simulation with host-assisted
training. It does not establish automatic discovery of framing or
encoding, physical noise tolerance, or M6 gate timing.

## Replay

Use the [project environment](setup.md) from the repository root.
The recorded run used Python 3.12, Icarus 13 and cocotb 2.1.0.

```sh
export PYTHONPATH="$PWD/sw:$PWD/sw/tests:$PWD/tools"
export PEX_CAPTURES="$(mktemp -d)"
python3 tools/check_unknown.py --audit docs/evidence/unknown
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 \
  COCOTB_TEST_MODULES=bench.rtl_unknown COCOTB_PLUSARGS=-none \
  SIM_BUILD="$PEX_CAPTURES/build" COCOTB_RESULTS_FILE="$PEX_CAPTURES/rtl.xml"
python3 tools/check_unknown.py --audit "$PEX_CAPTURES"
```

For portability, the archived XML uses relative source paths and a generic host name.
The audit reconstructs the inputs modulo the initial timestamp offset,
assembles the firmware again, and checks each recorded reply. The pin
bench checks silence during the wrong command in the simulator.
