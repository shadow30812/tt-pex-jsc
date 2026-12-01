# 10 Line codec (stretch 2)

| File | Block |
|---|---|
| `src/pex_codec.v` | One engine's line codec: bit timing, NRZ / NRZI / Manchester, bit stuffing, sync hunt, end of packet |
| `src/pex_engine.v` | `HAS_CODEC` parameter: instantiates `pex_codec`, adds `in codec`, `out codec`, `codec …`, WAIT events 3–8 |
| `sw/pexsim/codec.py` | The model of the same thing (the golden reference for the RTL) |
| `sw/tests/test_codec.py` | Model tests against USB low-speed, Manchester (IEEE 802.3) and CAN-style references |

Spec: `docs/isa.md` section 13 (decision D16), registers `CDC_*` in `docs/regs.yaml`.

**Not in the hardened chip.** `HAS_CODEC` defaults to 0, and `pex_codec.v` is not in
`info.yaml`, so the core and SRAM builds are unchanged, bit for bit. Define `PEX_CODEC` (or
pass `HAS_CODEC = 1`) to build it. Whether it goes on the chip is decided once the SRAM
build's area is known (cost below).

---

## Theory

### Why a codec at all

The engines move bits in and out of pins exactly on time, which is enough for protocols
where a clock wire says when a bit is valid (SPI, I2C) or where bits are slow and the frame is
short (UART: resynchronise on the start bit, then count). Faster serial links have no clock
wire, long frames and a line code, and the receiver must **recover the clock from the data**.
Doing that in an engine program costs several instructions per bit. At 40 MHz and 1.5 Mb/s
(USB low speed) a bit lasts 26.7 cycles, which is not enough for the program to sample,
track the edge, destuff and assemble bytes. The codec does those per-bit jobs in hardware and
gives the program whole groups of bits.

### Line codes

| Code | A bit is | Used by |
|---|---|---|
| NRZ | the level itself | UART, CAN |
| NRZI | 0 = change the level, 1 = keep it (USB's convention) | USB |
| Manchester | a transition in the middle of every bit: 1 = low→high, 0 = high→low (IEEE 802.3) | 10BASE-T, DALI, many RF links |

NRZ and NRZI can go a long time without an edge (a run of equal bits, or of 1s in NRZI), and
then the receiver's clock drifts away from the sender's. **Bit stuffing** caps the run: after
N equal bits (CAN, N = 5) or N ones (USB, N = 6) the sender inserts one opposite bit, and the
receiver removes it. If the receiver sees no stuff bit where one must be, the frame is
corrupt. Manchester never needs stuffing, because every bit has an edge.

### Clock recovery: hard resync

The receiver runs a phase accumulator. Each cycle it adds 16, and it wraps at
`CDC_BITP` = bit period × 16, which gives 1/16-cycle resolution (12.4 fixed point). With
NRZ/NRZI it samples when the accumulator crosses half a bit. On **every edge** it resets the
accumulator to 0, so it re-centres on the sender's timing at least once per stuffed run. This
is the simplest clock recovery that works (a "hard" resync, as in UART receivers and CAN's
hard sync). Error budget at USB low speed: 7 bits without an edge (6 ones + the stuff bit) at
±1.5 % clock error drift by 0.1 bit, against a half-bit window. The model tests run at
±1.5 %.

With Manchester the receiver takes an edge that comes at least ¾ of a bit after the last
counted edge as the mid-bit edge, and ignores edges between bits. No edge for 1½ bits means
the frame has ended.

### Frames

- **Start**: the receiver waits for an edge away from the idle level. Then either the frame
  starts at once (`CDC_SMASK` = 0), or it **hunts** for a sync pattern: incoming bits shift
  into a 16-bit history, and the frame starts when `hist & SMASK == SYNC & SMASK`. USB's SYNC
  byte is 0x80 sent LSB first, so `SYNC = 0x8000, SMASK = 0xFF00`.
- **End**: USB ends a packet with SE0, SE0, J (both wires low for two bit times, then idle).
  Differential mode sends and detects that; single-ended mode ends with one idle-level bit
  (Manchester: no edge for 1½ bits).
- **Underrun**: if the transmitter runs out of bits mid-frame, it ends the frame with an end
  of packet and sets `underrun` in `CDC_STAT`, rather than sending garbage.

### Ethernet and USB: what is in reach

| Link | Rate | Cycles per bit at 40 MHz | Verdict |
|---|---|---|---|
| USB low speed | 1.5 Mb/s | 26.7 | **Built and tested** (TX and RX, this page). A device needs firmware (below) |
| USB full speed | 12 Mb/s | 3.3 | No. ±1 cycle of synchronizer jitter is 30 % of a bit, and 12 Mb/s is more than the host SPI can carry |
| 10BASE-T Ethernet | 10 Mb/s Manchester | 4 (2 per half bit) | No. See below |
| CAN classic, DALI, DMX512, Manchester RF | ≤ 1 Mb/s | ≥ 40 | The codec covers them (NRZ + equal stuffing, Manchester); CAN arbitration and ACK need firmware |

**10BASE-T is not feasible on this chip**, for three independent reasons:

1. *Sampling.* A half bit is 50 ns, 2 cycles at 40 MHz. The ¾-bit Manchester window needs
   several samples per half bit, and pad input goes through a 2-flop synchronizer with ±1 cycle
   of uncertainty, which is half a half-bit.
2. *Throughput and buffering.* Ethernet frames are 64–1518 bytes at 1.25 MB/s. The only path
   to the outside is the host SPI (SCK ≤ fclk/8 = 5 MHz, about 0.55 MB/s of FIFO payload
   after framing), and each FIFO holds 4 words. A frame cannot be buffered on the chip or
   streamed through it.
3. *Analog.* 10BASE-T needs ±2.5 V differential drivers through an isolation transformer,
   plus normal link pulses every 16 ms. Tiny Tapeout pads are 3.3 V / 1.2 V digital CMOS.

**USB low speed is feasible**, and the codec does the line layer. What a device still needs
is the packet layer: the USB host (the PC) expects the device's answer within a few bit
times of the end of its token (USB 2.0 section 7.1.18's turnaround limit, about 4–5 µs at low
speed, under 200 cycles). That is far too fast for the SPI host to
decide anything, so the engine has to answer on its own: NAK an IN token until the SPI host
has loaded the data packet into the TX FIFO, ACK a DATA packet whose CRC-16 checks (preset 1,
CRC-16/USB; tokens use preset 0, CRC-5/USB). Enumeration (the descriptors and their logic)
stays in the SPI host. The electrical side is a 1.5 kΩ pull-up from D- to 3.3 V and two
series resistors.

### Can PEX run any protocol now?

Any protocol whose bit-level timing fits the engine **and** whose data rate fits the host
link. In practice:

- **Yes**: synchronous serial with a clock wire (SPI any mode, I2C controller and target,
  I2S-style, shift registers, JTAG-style), asynchronous serial (UART at any baud the divider
  reaches, with parity via the CRC unit), pulse protocols (WS2812-style, IR remote codes, PWM
  and capture through the timer), and with the codec built, USB low-speed line level, CAN
  line level, Manchester links.
- **Limits**: 2 engines (4 if area allows), 64 instructions each, 4-word FIFOs, the host SPI's
  ~0.55–0.6 MB/s, a 40 MHz clock (anything needing more than about 4 samples per bit above
  ~10 Mb/s is out), digital pads only, and no processor on chip. Anything that needs a reply
  computed from received data faster than the SPI host can turn it round must be answerable by
  the engine program itself.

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
like every other side effect, page 03).

Pins: the engine's own pin registers are now called `po`/`pd`. `pin_out`/`pin_dir` are wires:
`po`/`pd` with pin p (and p+1 when differential) replaced by the codec while `CDC_CTRL.en` is
set (isa.md 13.2). With `HAS_CODEC = 0` they are `po`/`pd` unchanged, every codec instruction
and WAIT event 3–8 traps as before, and the `CDC_*` registers read 0.

### Design choices

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| One codec per engine, behind a parameter | Shared codec; always built | An engine owns a link end to end; the core chip is unchanged until area is known | ~2,500 cells per engine when built |
| Hard resync on every edge | PLL / proportional phase tracking | Simple, exact to model, enough for ±1.5 % over 7 bits | Not for long runs without edges (stuffing is required for NRZ/NRZI) |
| 12.4 fixed-point bit period | Integer cycles | USB LS at 40 MHz is 26.67 cycles per bit; integers would drift 0.33 cycle per bit | 18-bit accumulators |
| Engine sees start-of-cycle state only | Same-cycle forwarding | The model and RTL agree by construction; no combinational path from the codec into decode | One cycle of latency on `in/out codec` |
| Sync hunt on a masked 16-bit history | Fixed SYNC per protocol | One mechanism for USB SYNC, CAN SOF (mask 0), Manchester preambles | 32 flops (SYNC, SMASK) per engine |
| Underrun ends the frame with EOP | Send idle / stall | The far end sees a clean short frame, and `underrun` says why | Firmware must keep the FIFO fed (or pre-load short packets) |
| `put_bits` used only when `put_n != 0` | Engine zeroes it | The engine computes OUT data even when the OUT blocks; the codec must ignore it (lockstep found this, below) | none |

### Size

Generic Yosys synthesis (no PDK cells), one engine with FF IMEM and CRC: 10,140 cells without
the codec, 12,600 with it (+24 %). The codec alone is about 2,000 cells, 192 of them
flip-flops. For 2 engines that is about 5,000 cells on a chip of about 25,000.

---

## Tests

| Test | What it shows |
|---|---|
| `sw/tests/test_codec.py` (19, model) | USB LS transmit equals the USB 2.0 reference symbol by symbol at 24, 26.69 and 32 cycles per bit; receive from the reference at ±1.5 % clock error; stuff error; loopback; underrun; Manchester against IEEE 802.3; CAN-style NRZ with equal-bit stuffing; traps with and without the codec. Each check mutation-tested |
| `test/lockstep` with `PEX_CODEC=1` | RTL against the model every cycle, **including all 27 codec state registers**: random programs use `in/out codec`, `codec …` and events 3–8 with random `CDC_*`; 70 % of seeds also set up a link, engine 0 sending frames over a virtual pin to engine 1, which hunts, receives and pushes (different bit periods on each side). Logs `CODEC COVERAGE` |
| `test/test.py::test_usb_ls` (codec build) | On the chip, over the real SPI bridge: engine 0 sends SYNC, DATA0, 0xFF, 0x7E on G0/G1 at 40 MHz (`CDC_BITP` 0x01AB), and the **reference USB decoder** reads it back from the pads, EOP included; engine 1 receives the reference waveform on G2/G3 and its RX FIFO holds the three bytes after SYNC, with no error bits. On the default build it detects that `CDC_CTRL` reads 0 and passes as skipped |

What codec lockstep found:

| Found | Kind | Fix |
|---|---|---|
| A blocked `out codec` (TX FIFO empty) still ORed its (undefined) data into the transmit buffer | RTL bug, invisible to the model (it never computes data for a blocked instruction) | The codec uses `put_bits` only when `put_n != 0` |
| Bench: recovery counted stalls from reset, so it halted engine 0 before its first retire | bench | In link seeds, count from the start of traffic (regression seeds unchanged) |

### Reproduce

```bash
. ./env.sh
cd test && make CODEC=yes                          # chip tests on the codec build, incl. test_usb_ls
cd test/lockstep && PEX_CODEC=1 SEEDS=4 CYCLES=20000 python -m pytest -q -k random
PEX_CODEC=1 SEED=4 CYCLES=30000 python -m pytest -q -s -k one   # replay, prints CODEC COVERAGE
cd sw && python -m pytest -q tests/test_codec.py
```

## Next

1. ~~USB low-speed device firmware~~ done 2026-12-01: `sw/firmware/usb_dev.pex` (codec
   engine) + `usb_crc.pex` (CRC engine); ACK after a good CRC-16, NAK until the host CPU has
   queued an answer, DATA0/1 toggle and token CRC-5 on the host CPU. Model test
   `sw/tests/test_usb_dev.py` against a reference USB host, chip test `test_usb_dev`.
2. Decide whether `HAS_CODEC = 1` goes on the chip. **Tried on 2026-12-01 and it does not fit
   as is.** Branches `sram-codec` and `sram-codec-d50` put the codec in both engines on top of
   the green SRAM build (macros in the corners, `pex_codec.v` in `info.yaml`, define
   `PEX_CODEC`). Yosys went from 18,959 to 24,587 cells (+30 %) and utilisation to 41.7 %:

   | Branch | Density | gds run | Result |
   |---|---|---|---|
   | `sram-codec` | 45 | 46534493592 | Failed: global-routing Metal3 overflow 11,452, 44 DRC after detailed routing (timing met) |
   | `sram-codec-d50` | 50 | 46534501119 | Failed: 24 routing DRC |

   Same cause as the SRAM runs 2-4 (guide 08): Metal3 is the only horizontal layer, and the
   extra cells overflow it. To get the codec on the chip something else must shrink, for
   example the codec in one engine only (about half the cells), no CRC unit in the engine
   that has the codec, or a smaller TX/RX FIFO. Each is a feature trade-off.

   **Chosen next (2026-12-01): build variant `PEX_CODEC1`.** The codec goes in engine 1 only,
   and engine 1 loses its CRC unit. Engine 0 keeps the CRC and has no codec. See "One-engine
   codec build" below. **Both gds runs passed:**

   | Branch | Layout | gds run | Setup (slow) | Hold | Antenna |
   |---|---|---|---|---|---|
   | `sram-codec1-corner` (**on `main`**) | macros in the corners, density 35 | 46576076682 | +1.43 ns | +0.109 ns | 0 |
   | `sram-codec1` (backup) | main's placement, density 30 | 46576077474 | +0.32 ns | +0.103 ns | 1 net |

   Utilisation 33.5 % (no codec: 32.4 %). Snapshots: `green-codec1-corner-2026-12-01` and
   `green-codec1-2026-12-01`.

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
  the reference waveform on G2/G3. Run it with `make SRAM=yes CODEC1=yes`.
- Lockstep `PEX_CODEC1=1`: each engine's random programs use only what that engine has.
  There are no engine-to-engine link seeds, because only one engine has a codec.

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| Codec in engine 1 | Engine 0 | Engine 0 keeps the CRC, and the existing firmware and examples use engine 0 first | Codec programs must be loaded into engine 1 |
| Drop the CRC from the codec engine | Keep both units in one engine | It saves area in the same place the codec adds it | USB firmware must get CRC-5/CRC-16 another way: chain the bytes to engine 0's CRC (`push chain`), or have the host check them |
| Trap without the CRC | Silent no-op | A wrong CRC with no warning is worse than a halted engine | none |

Reproduce:

```bash
cd test && make SRAM=yes CODEC1=yes          # 14 chip tests, test_usb_ls on engine 1
cd test/lockstep && PEX_CODEC1=1 PEX_SRAM=1 SEEDS=12 CYCLES=20000 python -m pytest -q -k random
cd sw && python -m pytest -q tests/test_codec.py -k codec1
```
