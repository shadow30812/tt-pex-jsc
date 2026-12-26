# Line codec

| File | Block |
|---|---|
| `src/pex_codec.v` | One engine's line codec: bit timing, NRZ / NRZI / Manchester, bit stuffing, sync hunt, end of packet |
| `src/pex_engine.v` | `HAS_CODEC` parameter: instantiates `pex_codec`, adds `in codec`, `out codec`, `codec …`, WAIT events 3–8 |
| `sw/pexsim/codec.py` | The model of the same thing (the golden reference for the RTL) |
| `sw/tests/test_codec.py` | Model tests against USB low-speed, Manchester (IEEE 802.3) and CAN-style references |

Spec: `docs/isa.md` section 13 (decision D16), registers `CDC_*` in `docs/regs.yaml`.

**On the chip in engine 1.** The submitted build (`src/config.json`, `VERILOG_DEFINES`
`PEX_SRAM` and `PEX_CODEC1`) has the codec in engine 1 and the CRC unit in engine 0;
`pex_codec.v` is listed in `info.yaml`. The codec in both engines (`PEX_CODEC`) failed routing
twice, so it was cut to one engine ([One-engine codec build](#one-engine-codec-build-pex_codec1),
below; layout runs in [hardening.md](hardening.md)). Without either define the RTL builds with
no codec, which the tests also cover.

---

## How the RTL implements it

`pex_codec.v` is a direct transcription of `sw/pexsim/codec.py`, with the same names. One
`always @(*)` block computes the whole next state from the state at the start of the cycle,
in the pseudo-code's order: transmitter, then receiver, then the engine's action (bits
appended, bits taken, a `codec` command). Every register updates at the edge.

The engine's view is the **start-of-cycle state** (`txn`, `rxn`, `rxb`, `rstate`,
`eop_req`, the six WAIT events). That is what makes the model easy to match: an instruction
sees registers, never values being computed in the same cycle. The engine passes its action
only when the instruction **retires** (`cdc_put`, `cdc_take`, `cdc_cmd` gated by `retire`,
like every other side effect, [engine.md](engine.md)).

Pins: the engine's own pin registers are now called `po`/`pd`. `pin_out`/`pin_dir` are wires:
`po`/`pd` with pin p (and p+1 when differential) replaced by the codec while `CDC_CTRL.en` is
set (isa.md 13.2). With `HAS_CODEC = 0` they are `po`/`pd` unchanged, every codec instruction
and WAIT event 3–8 traps as before, and the `CDC_*` registers read 0.

### Design choices

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| One codec per engine, behind a parameter | Shared codec; always built | An engine owns a link end to end, and the parameter let the area be measured before deciding (it went into engine 1 only) | ~2,000 cells per engine that has it |
| Hard resync on every edge | PLL / proportional phase tracking | Simple, exact to model, enough for ±1.5 % over 7 bits | Not for long runs without edges (stuffing is required for NRZ/NRZI) |
| 12.4 fixed-point bit period | Integer cycles | USB LS at 40 MHz is 26.67 cycles per bit; integers would drift 0.33 cycle per bit | 18-bit accumulators |
| Engine sees start-of-cycle state only | Same-cycle forwarding | The model and RTL agree by construction; no combinational path from the codec into decode | One cycle of latency on `in/out codec` |
| Sync hunt on a masked 16-bit history | Fixed SYNC per protocol | One mechanism for USB SYNC, CAN SOF (mask 0), Manchester preambles | 32 flops (SYNC, SMASK) per engine |
| Underrun ends the frame with EOP | Send idle / stall | The far end sees a clean short frame, and `underrun` says why | Firmware must keep the FIFO fed (or pre-load short packets) |
| `put_bits` used only when `put_n != 0` | Engine zeroes it | The engine computes OUT data even when the OUT blocks; the codec must ignore it (lockstep found this, below) | none |

### Fastest bit rate

The codec needs at least four clocks per bit. Its digital ceiling at 48 MHz is 12 Mbit/s.

| Link | Bit rate | Clocks per bit | Tested mode |
|---|---|---|---|
| USB low speed | 1.5 Mbit/s | 32 | CDC_BITP 512 at 48 MHz |
| CAN | 1 Mbit/s | 48 | Classic data frames at 48 MHz |
| USB full speed | 12 Mbit/s | 4 | [Scheduled enumeration](usb_full_speed.md) at 48 MHz |
| Ethernet | 10 Mbit/s | 4 | [Known broadcast](../tools/timing/protocol-clocks.md) at 40 MHz |

At 40 MHz each Manchester half-bit lasts 50 ns. The nearest 48 MHz divider
gives 9.974 Mbit/s, and five clocks per bit at 50 MHz gives unequal halves.
Use 40 MHz for this demo. A four-word FIFO cannot hold an Ethernet frame.
Firmware generates the payload and the host supplies the expected FCS.

### Size

Generic Yosys synthesis (no PDK cells), one engine with FF IMEM and CRC: 10,140 cells without
the codec, 12,600 with it (+24 %). The codec alone is about 2,000 cells, 192 of them
flip-flops. For 2 engines that is about 5,000 cells on a chip of about 25,000.

---

## Tests

| Test | What it shows |
|---|---|
| `sw/tests/test_codec.py` (21, model) | USB LS transmit equals the USB 2.0 reference symbol by symbol at 24, 26.69 and 32 cycles per bit; receive from the reference at ±1.5 % clock error; stuff error; loopback; underrun; Manchester against IEEE 802.3; CAN-style NRZ with equal-bit stuffing; traps with and without the codec. Each check mutation-tested |
| `test/lockstep` with `PEX_CODEC=1` | RTL against the model every cycle, **including all 27 codec state registers**: random programs use `in/out codec`, `codec …` and events 3–8 with random `CDC_*`; 70 % of seeds also set up a link, engine 0 sending frames over a virtual pin to engine 1, which hunts, receives and pushes (different bit periods on each side). Logs `CODEC COVERAGE` |
| `sw/tests/test_can.py` (33, model) | CAN 2.0A on the two-engine chip with the codec in engine 1: engine 0's CRC-15 equals the reference and is 0 over an intact frame; frames from `can_tx.pex` equal the reference encoder's bus levels, stuff bits included, at 1 Mbit/s and 500 kbit/s; `can_rx.pex` receives reference frames 1 % fast and 1 % slow; a stuff violation sets `stuff_err`; 20 random frames round trip. The reference (`can_ref.py`, Bosch CAN 2.0 part A) reproduces the published CRC-15 check value 0x059E |
| `test/test.py::test_can` (codec build) | The same on the chip over the SPI bridge, 1 Mbit/s (37 cycles per bit at 27 ns): two frames out of the TXD pad decoded by the reference, two received on RXD 1 % fast, CRC remainder 0 from engine 0 |
| `test/test.py::test_manchester` (codec build) | Manchester on the chip: 64 bits on the pad equal the IEEE 802.3 reference cycle for cycle; four words received from the reference waveform 5 % slow |
| `test/test.py::test_usb_ls` (codec build) | The reference decoder checks SYNC, DATA0, 0xFF, 0x7E and EOP on G0/G1. The receiver reads a reference waveform on G2/G3. At 27 ns, `CDC_BITP` is 0x018B. Engine 1 does both jobs in turn on the submitted build. With two codecs, engine 0 transmits and engine 1 receives. |
| `test/test.py::test_usb_dev` (codec build) | A reference host exercises the two-engine USB device and checks its replies. The [chip-test guide](tests.md#uart-to-spi-bridge-and-usb-deadline) gives the separate RTL deadline sweep. |

What codec lockstep found:

| Found | Kind | Fix |
|---|---|---|
| A blocked `out codec` (TX FIFO empty) still ORed its (undefined) data into the transmit buffer | RTL bug, invisible to the model (it never computes data for a blocked instruction) | The codec uses `put_bits` only when `put_n != 0` |
| Bench: recovery counted stalls from reset, so it halted engine 0 before its first retire | bench | In link seeds, count from the start of traffic (regression seeds unchanged) |
| Seed 709858222: engine 1 missed a receive edge as it started driving the differential pair | model bug | The receiver uses the drive state at the start of the cycle, before the transmitter advances. CI replays the seed on the dual-codec build. |

### Reproduce

```bash
. ./env.sh
make -C test CODEC=yes                          # chip tests on the codec build, incl. test_usb_ls
PEX_CODEC=1 SEEDS=4 CYCLES=20000 python -m pytest -q test/lockstep -k random
PEX_CODEC=1 SEED=4 CYCLES=30000 python -m pytest -q test/lockstep -s -k one   # replay, prints CODEC COVERAGE
PEX_CODEC=1 SEED=709858222 CYCLES=20000 python -m pytest -q test/lockstep/test_lockstep.py::test_one
python -m pytest -q sw/tests/test_codec.py
```

### One-engine codec build (`PEX_CODEC1`)

Generic Yosys cell counts (same script for each, SRAM IMEM):

| Build | Cells | vs green |
|---|---|---|
| Green build (no codec) | 18,870 | |
| `PEX_CODEC1`: codec in engine 1, no CRC in engine 1 | 20,193 | +7 % |
| `PEX_CODEC`: codec in both engines (failed routing twice) | 24,587 | +30 % |

What changed:

- `src/tt_um_shadow30812_pex.v`: `CODEC_MASK` and `CRC_MASK` parameters (one bit per engine)
  replace the single `HAS_CODEC`. The defines `PEX_CODEC` (both engines) and `PEX_CODEC1`
  set them. Without either, the build is the green one, gate for gate.
- `pex_engine.v` already handled `HAS_CRC = 0`. Spec: isa.md build parameters and
  spec_questions Q39. CRC instructions trap, and CRC_* registers read 0.
- Model: `pexsim.Chip(has_codec=[False, True], has_crc=[True, False])`. Two new model tests
  in `sw/tests/test_codec.py`: per-engine traps and registers, and USB transmit + receive on
  engine 1.
- Chip test `test_usb_ls` finds which engines have the codec. With only engine 1, engine 1
  sends a packet on G0/G1 (checked by the reference decoder), then is reloaded and receives
  the reference waveform on G2/G3. Run it with `make -C test SRAM=yes CODEC1=yes`.
- Lockstep `PEX_CODEC1=1`: each engine's random programs use only what that engine has.
  There are no engine-to-engine link seeds, because only one engine has a codec.

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| Codec in engine 1 | Engine 0 | Engine 0 keeps the CRC, and the existing firmware and examples use engine 0 first | Codec programs must be loaded into engine 1 |
| Drop the CRC from the codec engine | Keep both units in one engine | It saves area in the same place the codec adds it | USB firmware must get CRC-5/CRC-16 another way: chain the bytes to engine 0's CRC (`push chain`), or have the host check them |
| Trap without the CRC | Silent no-op | A wrong CRC with no warning is worse than a halted engine | none |

Reproduce:

```bash
make -C test SRAM=yes CODEC1=yes          # 30 chip tests, test_usb_ls on engine 1
PEX_CODEC1=1 PEX_SRAM=1 SEEDS=12 CYCLES=20000 python -m pytest -q test/lockstep -k random
python -m pytest -q sw/tests/test_codec.py -k codec1
```
