# PEX instruction set and timing (ISA v1)

This file and `regs.yaml` are the only ground truth shared by the RTL (`src/`), the golden
model (`sw/pexsim`) and the assembler (`sw/pexasm`). When they disagree, this file decides;
if this file is ambiguous, fix it first, then the code.

Status: **frozen**; this is the ISA of the submitted chip. Every choice that differs from, or
pins down, the original design plan (a planning document kept outside this repository) is
marked **[Dn]** and listed in section 12, with its reason.

Core build parameters: `N_ENGINES = 2`, `IMEM_DEPTH = 64`, `FIFO_DEPTH = 4`,
`HAS_CODEC = 0`, `HAS_CRC = 1`. `HAS_CODEC` and `HAS_CRC` are set per engine. On an engine
with `HAS_CODEC = 0`, everything marked *(codec)* traps and the CDC_* registers read 0. On an
engine with `HAS_CRC = 0`, the CRC instruction (5.12), `in`/`out` with `crc` = 1 and
`mov ..., crc` trap, and the CRC_* registers read 0 and ignore writes (Q39). Build variant
`PEX_CODEC1`: engine 1 has the codec and no CRC unit, engine 0 has the CRC unit and no codec.

---

## 1. Conventions

- One clock, `clk`. "Cycle" means one `clk` period. "Tick" means a cycle on which an
  engine's clock divider fires (section 3).
- All registers are 16 bits unless stated. Arithmetic wraps modulo 2^16.
- Pin indices G0–G23 wrap modulo 24 when a window runs past G23.
- `n` fields encode 1–16 with 0 meaning 16.
- Bit numbering: bit 0 is the least significant bit.
- "Trap" means: the instruction does not execute, the engine halts with PC still pointing at
  it, and `STATUS.trap[e]` is set (section 9).

## 2. Architectural state (per engine)

| State | Bits | Reset value | Notes |
|---|---|---|---|
| PC | log2(IMEM_DEPTH) | 0 | Index into the engine's private IMEM |
| X, Y | 16 each | 0 | Scratch, loop counters, ALU operands |
| ISR | 16 | 0 | Input shift register |
| isr_cnt | 5 (0–16) | 0 | Bits shifted into ISR since it was last emptied |
| OSR | 16 | 0 | Output shift register |
| osr_cnt | 5 (0–16) | 16 | Bits shifted out of OSR since it was last filled (16 = empty) **[D1]** |
| FLAG | 1 | 0 | Condition bit (section 5) |
| delay | 4 | 0 | Remaining post-instruction delay ticks |
| pin_out, pin_dir | 24 each | 0 | Engine's drive value and direction for every pin |
| snap | 8 | 0 | Snapshot of the IN window, for the pin-change event |
| timer | 16 + running + expired | 0, 0, 0 | Section 7 |
| TX FIFO, RX FIFO | FIFO_DEPTH x 16 each | empty | TX: host to engine. RX: engine to host |
| IMEM | IMEM_DEPTH x 16 | undefined | Written only by the host, only while halted. Words never written stay undefined (X in simulation, random in silicon), so the host must load every word the PC can reach, or the whole IMEM |

Global state: `IRQ_FLAGS[7:0]` (shared by all engines and the host), `TSTAMP` (free-running
16-bit cycle counter), barrier arrival bits (section 8).

## 3. Clock divider and ticks

Each engine has a divider with `CLKDIV_INT` (16 bits, 0 is treated as 1) and `CLKDIV_FRAC`
(8 bits). It holds a down-counter `cnt` and an 8-bit accumulator `acc`. Every cycle while
the engine is enabled:

```
if cnt == 0:
    tick = 1
    {carry, acc} = acc + FRAC          # 9-bit sum
    cnt = INT - 1 + carry
else:
    tick = 0
    cnt = cnt - 1
```

`cnt` and `acc` reset to 0, and are cleared by engine restart and by `CTRL.div_restart`
(which clears every engine's divider in the same cycle, aligning their phases). So the first
tick comes on the first enabled cycle, INT = 1 / FRAC = 0 ticks every cycle, and in general
every tick spacing is INT or INT + 1 cycles with mean INT + FRAC/256. **[D2]**

## 4. Issue, blocking and delay (normative timing)

The instruction register is `IR = IMEM[PC]` (the RTL may implement this with a registered
memory read; architecturally IR always equals IMEM[PC]).

On every tick of a running engine:

1. If `delay > 0`: `delay = delay - 1`. Nothing else happens.
2. Otherwise IR is *attempted*:
   - On the first attempt of this instruction (not on retries after a block), its side-set
     value (section 4.2) is written to `pin_out` / `pin_dir`.
   - If its blocking condition (column "Blocks when" in section 5) holds, the attempt fails:
     PC holds and the engine retries on the next tick.
   - Otherwise the instruction *retires*: its effects happen, `delay = D` (its encoded delay),
     and PC moves to the next PC (section 4.3).

Consequences:
- A non-blocking instruction with delay D occupies exactly 1 + D ticks.
- A blocked instruction retires on the first tick on which its condition is false; its delay
  starts after it retires.
- Jumps and wraps take no extra ticks.

Cycles that are not ticks change nothing in the engine (other than its divider), except that
the FIFOs can be written or read by the host and other engines at any cycle.

### 4.1 When effects become visible

All effects of an attempt in cycle c (side-set, OUT/SET/MOV to pins or pindirs, register
updates) are visible to the engine and to the pin subsystem from cycle c + 1. The pin
subsystem has one output register, so a pin value written in cycle c reaches the pad in
cycle c + 2 (section 10). Side-set and OUT/SET therefore have the **same** latency. **[D3]**

If side-set and the instruction itself write the same pin in one attempt, side-set wins.

### 4.2 Instruction format and side-set

```
 15    12 11      8 7                 0
+--------+---------+-------------------+
| opcode |  D / S  |      operand      |
+--------+---------+-------------------+
```

`EXECCTRL.ss_count` (0–4) is the number of D/S bits used for side-set, *including* the enable
bit when `EXECCTRL.ss_opt` = 1 **[D4]**. The side-set field is the top `ss_count` bits of D/S;
the delay D is the remaining low `4 - ss_count` bits (0 to 15 with no side-set).

- With `ss_opt` = 1, bit 11 is the enable: side-set happens only if it is 1, and the value is
  the next `ss_count - 1` bits. With `ss_opt` = 0 every instruction side-sets `ss_count` bits.
- The value bits drive pins `SS_BASE + i`, bit i of the value onto pin i (LSB at SS_BASE).
- With `EXECCTRL.ss_pindirs` = 1 side-set writes `pin_dir` instead of `pin_out`.

### 4.3 Next PC

In priority order: a taken jump (JMP, JMPF, `OUT pc`, `MOV pc`) sets PC to its target; else
if `PC == WRAP.top` the next PC is `WRAP.bottom`; else PC + 1 modulo IMEM_DEPTH.

## 5. Instructions

### 5.1 Opcode table

| Op | Mnemonic | Operand [7:0] | Blocks when |
|---|---|---|---|
| 0 | JMP | `cc[7:6] addr[5:0]` | never |
| 1 | JMPF | `cc[7:6] addr[5:0]` | never |
| 2 | WAIT | `pol[7] src[6:5] idx[4:0]` | condition != pol (and no timeout) |
| 3 | IN | `src[7:5] crc[4] n[3:0]` | autopush needed and RX FIFO full; CRC queue full |
| 4 | OUT | `dst[7:5] crc[4] n[3:0]` | autopull needed and TX FIFO empty; CRC queue full |
| 5 | PUSH/PULL | `dir[7] ifc[6] blk[5] chain[4] 0000` | blk = 1 and FIFO full (push) / empty (pull) |
| 6 | MOV | `dst[7:5] op[4:3] src[2:0]` | src = CRC and the CRC queue is not empty |
| 7 | SET | `dst[7:5] data[4:0]` | never |
| 8 | LDX | `imm8` | never |
| 9 | LDY | `imm8` | never |
| A | ALU | `op[7:5] r[4] arg[3:0]` | never |
| B | CRC | `op[7:5] arg[4:0]` | see 5.12 |
| C | IRQ | `mode[7:6] rel[5] 00 idx[2:0]` | see 5.13 |
| D | TMR | `op[7:6] imm[5:0]` | never |
| E | CODEC | *(codec)* | traps in the core build |
| F | SYS | `op[7:5] arg[4:0]` | see 5.16 |

Every encoding not defined below traps, including non-zero bits in fields marked 0.

### 5.2 JMP (0)

`cc`: 0 always; 1 if X == 0; 2 if X != 0, and X = X - 1 in every case; 3 if Y != 0, and
Y = Y - 1 in every case. Target `addr` (bits above log2(IMEM_DEPTH) must be 0). The
decrement uses the value *before* the instruction, as in RP2040 PIO **[D5]**: `set x, 7`
followed by a `jmp x--` loop runs the body 8 times.

### 5.3 JMPF (1)

`cc`: 0 if Y == 0; 1 if X != Y; 2 if pin `EXECCTRL.jmp_pin` reads 1 (absolute index, input
latency rules apply); 3 if FLAG = 1. Does not change FLAG.

### 5.4 WAIT (2)

Waits until the selected condition equals `pol`.

| src | Condition | idx |
|---|---|---|
| 0 | absolute pin G[idx] | 0–23 (24–31 trap) |
| 1 | IN-window pin G[IN_BASE + idx] | 0–23 |
| 2 | IRQ_FLAGS[idx] | 0–7 (8–31 trap) |
| 3 | event | 0 timer expired · 1 own TX FIFO empty · 2 IN window[7:0] != snap · 3–8: *(codec)*, section 13.6 · 9–31: trap |

Timeout: if the timer *expires* (section 7) on a tick on which this WAIT attempt fails, the
WAIT retires anyway with FLAG = 1. A WAIT that retires because its condition was met sets
FLAG = 0. **[D6]**

### 5.5 IN (3)

Shifts `n` bits from a source into ISR.

`src`: 0 pins (bit i = G[IN_BASE + i]); 1 X; 2 Y; 3 zeros; 4 *(codec)*, the codec's received
bits (section 13.5); 5 TSTAMP; 6 ISR; 7 OSR. The source bits are `s = src_value[n-1:0]`.

- `SHIFTCTRL.in_right` = 0 (left): `ISR = (ISR << n) | s`.
- `in_right` = 1 (right): `ISR = (ISR >> n) | (s << (16 - n))`.
- `isr_cnt = min(16, isr_cnt + n)`.
- Autopush (`SHIFTCTRL.autopush` = 1): if, after the shift, `isr_cnt >= push_thresh`, then ISR
  is pushed to the RX FIFO (or the next engine's TX FIFO if `SHIFTCTRL.chain_out`), and
  `ISR = 0`, `isr_cnt = 0`. If that FIFO is full, the IN blocks *before* shifting.
- `crc` = 1: the n bits are also queued to the CRC unit, in line order: `s[0]` first when
  shifting right, `s[n-1]` first when shifting left. Blocks if the CRC queue lacks room for n.

### 5.6 OUT (4)

Shifts `n` bits out of OSR into a destination.

- Autopull (`SHIFTCTRL.autopull` = 1): if `osr_cnt >= pull_thresh` at the attempt, OSR is
  first refilled from the TX FIFO (`OSR = pop`, `osr_cnt = 0`), then the shift below happens
  in the same instruction. If the TX FIFO is empty, the OUT blocks. **[D7]**
- `out_right` = 1: `d = OSR[n-1:0]`, `OSR = OSR >> n`. `out_right` = 0: `d = OSR[15:16-n]`,
  `OSR = OSR << n`. In both cases `osr_cnt = min(16, osr_cnt + n)`. `d` is zero-extended.

`dst`: 0 pins (for i < OUT_COUNT: `pin_out[OUT_BASE + i] = d[i]`); 1 X = d; 2 Y = d;
3 discard; 4 *(codec)*, the codec's transmit buffer (section 13.5); 5 pindirs (like pins, into `pin_dir`); 6 PC = d (a jump);
7 ISR = d and `isr_cnt = n`.

`crc` = 1: the n bits of d go to the CRC queue in line order (`d[0]` first when shifting
right, `d[n-1]` first when shifting left).

### 5.7 PUSH / PULL (5)

- `dir` = 0, **PUSH**: if `ifc` = 1 and `isr_cnt < push_thresh`, do nothing. Otherwise push
  ISR to the RX FIFO (or, if `chain` = 1, to the TX FIFO of engine (e + 1) mod N_ENGINES)
  and set ISR = 0, isr_cnt = 0.
- `dir` = 1, **PULL**: if `ifc` = 1 and `osr_cnt < pull_thresh`, do nothing. Otherwise
  `OSR = pop TX FIFO`, `osr_cnt = 0`. `chain` must be 0.
- If the FIFO is full (push) or empty (pull): with `blk` = 1 the instruction blocks; with
  `blk` = 0 it retires with no data moved and sets FLAG = 1. A push or pull that moves data
  sets FLAG = 0; one skipped by `ifc` leaves FLAG unchanged. **[D8]**

### 5.8 MOV (6)

`dst = op(src)`.

`src`: 0 pins (16-bit IN window, bit i = G[IN_BASE + i]); 1 X; 2 Y; 3 zero; 4 STATUS (below);
5 CRC result [15:0]; 6 ISR; 7 OSR.

`op`: 0 copy; 1 bitwise invert; 2 bit-reverse (bit i to bit 15 - i); 3 byte-swap.

`dst`: 0 pins (OUT window, like `OUT pins` with n = 16); 1 X; 2 Y; 3 FLAG = (value != 0);
4 PC (a jump, low bits); 5 ISR (isr_cnt = 0); 6 OSR (osr_cnt = 0, i.e. full); 7 pindirs.

Engine STATUS word: `[2:0]` TX level, `[5:3]` RX level, `[6]` TX empty, `[7]` RX full,
`[8]` FLAG, `[9]` timer running, `[10]` timer expired, `[15:11]` 0. (FIFO levels saturate at 7.)

### 5.9 SET (7)

`dst`: 0 pins (for i < SET_COUNT: `pin_out[SET_BASE + i] = data[i]`); 1 X = data
(zero-extended); 2 Y = data; 3 pindirs (SET window, into `pin_dir`); 4 FLAG = data[0];
5–7 trap.

### 5.10 LDX / LDY (8, 9)

`X = {X[7:0], imm8}` (respectively Y). Two in a row load a 16-bit constant, high byte first.

### 5.11 ALU (A)

`r` = 0 operates on X (other = Y); `r` = 1 on Y (other = X). `R` is the selected register.

| op | Effect |
|---|---|
| 0 | R = R + arg |
| 1 | R = R - arg |
| 2 | R = R + other |
| 3 | R = R - other |
| 4 | R = R ^ other |
| 5 | R = R & other |
| 6 | R = R << arg |
| 7 | R = R >> arg (logical) |

FLAG = (new R == 0). For ops 2–5, `arg` must be 0.

### 5.12 CRC (B)

| op | Effect | Blocks when |
|---|---|---|
| 0 init | CRC register = init value of the active configuration | queue not empty |
| 1 feed | queue `X[k-1:0]`, `k = arg` (1–16; 0 or > 16 traps), X[k-1] first | queue lacks room for k |
| 2 check | FLAG = (CRC register == CRC_RESID) | queue not empty |
| 3 preset | load preset `arg[2:0]` (section 11) into the active configuration | queue not empty |
| 4–7 | trap | |

`feed` sends the MSB first so that a value built up in X goes out in the order it was
written; feed LSB-first data with `in`/`out ... crc` instead. The plan's pause/resume ops are
dropped from v1. **[D9]**

### 5.13 IRQ (C)

`idx' = rel ? ((idx + e) mod 4) | (idx & 4) : idx` (relative indexing within each group of
four, like PIO).

| mode | Effect | Blocks when |
|---|---|---|
| 0 set | IRQ_FLAGS[idx'] = 1 | never |
| 1 clear | IRQ_FLAGS[idx'] = 0 | never |
| 2 set-wait | first attempt sets the flag; retires once it reads 0 | flag = 1 |
| 3 take | retires when the flag reads 1, and clears it in that cycle | flag = 0 |

The host sees and clears all 8 flags (`IRQ_FLAGS`, write 1 to clear); `IRQ_EN` selects which
ones drive the host IRQ pin. The assembler accepts `irq raise n` as an alias for `irq set n`.
**[D10]** If an engine sets and something else clears the same flag in one cycle, set wins.

### 5.14 TMR (D)

| op | Effect |
|---|---|
| 0 | start from TMR_RELOAD0 |
| 1 | start from TMR_RELOAD1 |
| 2 | start from imm6 |
| 3 | stop (running = 0; expired unchanged) |

Start: `count = value`, `expired = 0`, `running = (value != 0)`; a start with 0 sets
`expired = 1` immediately.

### 5.15 CODEC (E)

`op[7:5] arg[4:0]`. Traps when `HAS_CODEC = 0`. Section 13 defines the codec.

| op | Effect | Blocks when |
|---|---|---|
| 0 hunt | receiver: clear its buffer and error bits, wait for a start edge, then for the sync pattern | never |
| 1 rxoff | receiver off (its buffer is kept, so IN can still drain it) | never |
| 2 eop | end the frame: after the queued bits, send the end-of-packet sequence | an earlier eop is still pending |
| 3 line | drive line symbol `arg[1:0]` while the transmitter is idle: 0 release, 1 J, 2 K, 3 SE0 | never |
| 4–7 | trap | |

`arg` must be 0 for ops 0–2, and `arg[4:2]` must be 0 for op 3.

### 5.16 SYS (F)

| op | Effect | Blocks when |
|---|---|---|
| 0 nop | nothing | never |
| 1 halt | retires, then sets DBG.halt (engine stops) | never |
| 2 bkpt | like halt, also sets STATUS.bkpt[e] | never |
| 3 snap | snap = IN window [7:0] | never |
| 4 sync | barrier with engine mask `arg[3:0]` (section 8) | until released |
| 5–7 | trap | |

`nop` is the assembler's name for `sys 0`; a `nop` with side-set and delay is how idle ticks
are spent.

## 6. Pins seen by an engine

- Windows from PINCTRL: IN_BASE; OUT_BASE, OUT_COUNT (0–16); SET_BASE, SET_COUNT (0–5);
  SS_BASE. All bases are absolute pin indices 0–23.
- Every pin read (IN pins, MOV from pins, WAIT pin, JMPF pin, snap) returns the synchronized
  value of section 10.2: the pad as it was **2 cycles earlier**, plus the filter length if the
  pin's filter is on.

## 7. Timer

Each engine's timer decrements once every `TMR_PRESCALE + 1` cycles (cycles, not ticks, so
timeouts are in real time) **[D11]** while `running`. When it decrements from 1 to 0:
`running = 0`, `expired = 1`, and an *expire* pulse is raised for that cycle. The prescaler
counter restarts at every TMR start.

## 8. SYNC barrier

An engine whose attempted instruction is `sync m` sets its arrival bit. An engine is
*released* in the first cycle in which it has arrived and every engine named in **its own**
m has its arrival bit set: its arrival bit clears and it retires its `sync` on its first tick
at or after the release cycle. So when `sync m` retires, every engine in m has arrived. When
all engines of a barrier use the same mask (pexasm warns otherwise) they are released in the
same cycle, and with equal dividers they all retire in the same cycle. Being named in another
engine's mask releases nobody: with different masks, each engine waits for its own. A mask
that names a disabled engine, or one that does not exist, never releases. **[D12]**
An engine that is not running (disabled or halted) has not arrived: in every cycle in which it
is not running its arrival bit is clear, so it neither counts for others nor is released.
When it resumes, its `sync` is re-attempted (section 9) and arrives again. A release already
granted before the halt is kept: the `sync` retires on the first tick after resuming.

## 9. Run control, debug and traps

An engine runs when `CTRL.en[e] = 1` and `DBG.halt = 0`. `STATUS.halted[e]` = not running.

- `DBG.halt` can be set by the host, by `sys halt` / `sys bkpt`, by a breakpoint and by a trap.
  Halting freezes the engine at the end of the current cycle: a delay in progress is kept;
  a blocked instruction is re-attempted from scratch (side-set again) on resume.
- `DBG.step` (write 1): while halted, the engine runs until one instruction retires and its
  delay has elapsed, then halts again.
- Breakpoint: with `DBG.bp_en`, on the first attempt of the instruction at `DBG.bp_addr` the
  engine halts *before* it executes and sets STATUS.bkpt[e]. Resuming (or stepping) executes
  that instruction without stopping again at it.
- Trap: the reserved or unsupported instruction does not execute, the engine halts with PC on
  it, STATUS.trap[e] is set.
- Restart (`CTRL.restart[e]`, write 1): ISR = 0, isr_cnt = 0, osr_cnt = 16, delay = 0, timer
  stopped and not expired, divider phase cleared, barrier arrival cleared. PC, X, Y, OSR
  contents, FLAG and the FIFOs are kept.
- Host writes to PC, X, Y, ISR, OSR and IMEM take effect only while the engine is halted.
- Every effect of a host register write, including w1s triggers such as `CTRL.restart`, happens
  at the clock edge that performs the write; nothing is delayed by an extra cycle.

## 10. Pin subsystem

### 10.1 Pin map

| Index | Pad | Kind |
|---|---|---|
| G0–G7 | uio[0..7] | bidirectional, open-drain capable |
| G8–G12 | ui_in[3..7] | input only |
| G13–G18 | uo_out[2..7] | output only |
| G19–G23 | none | virtual |
| — | ui_in[0] SCK, ui_in[1] CS_N, ui_in[2] MOSI, uo_out[0] MISO, uo_out[1] IRQ | host bridge, fixed |

### 10.2 Inputs

The value fed into a pin's two-flop synchronizer (its "raw" value) is:

- G0–G7: `uio_in[i]`; with `CTRL.loopback`, the pin's own output instead (`out` if `oe`, else 1).
- G8–G12: `ui_in[3+i]`; with loopback, uo_out[3+i] (G14–G18's pad values).
- G13–G18 and G19–G23: the pin's own output-register value (reads back what is driven).

Engines read `sync2(raw)`: the raw value from 2 cycles earlier. If `PIN_FILT` for the pin is
nonzero (length L = 2, 3 or 7), the filtered value changes only after the synchronized value
has been stable for L consecutive cycles, adding L cycles of latency.

### 10.3 Outputs

`PIN_OWNER[p]`: 0 nobody, 1 host GPIO (`GPIO_OUT` / `GPIO_OE`), 2 + e engine e, others nobody.
With owner o, `val = owner_out[p] ^ PIN_INV[p]`, `dir = owner_dir[p]` (engine's pin_dir, or
GPIO_OE). Then, registered once into the pad:

- uio pins: `PIN_OD[p]` ? (`uio_out = 0`, `uio_oe = ~val`) : (`uio_out = val`, `uio_oe = dir`).
- uo pins: `uo_out = val` (direction ignored).
- Owner nobody: output 0 and `uio_oe = 0`.

Reset: all owners nobody, so every uio pad is undriven until the host writes PIN_OWNER.

## 11. CRC unit

A serial unit of width W (1–32) with a 16-bit bit queue, consuming one queued bit per cycle:

```
fb  = R[W-1] ^ bit
R   = (R << 1) & mask(W)
if fb: R = R ^ POLY
```

Bits enter in line order. Result (for `mov ..., crc` and `CRC_RESULT`) is
`(refout ? bitreverse_W(R) : R) ^ XOROUT`, low 16 bits. `crc check` compares the raw R
with CRC_RESID. R is the low W bits of a 32-bit register: changing W (CRC_CFG or a preset)
does not clear it, result and check ignore the bits at or above W, and the next step clears
them (lockstep seed 530883849). Use `crc init` after changing the configuration.

| Preset | W | POLY | INIT | refout | XOROUT | RESID |
|---|---|---|---|---|---|---|
| 0 CRC-5/USB | 5 | 0x05 | 0x1F | 1 | 0x1F | 0x0C |
| 1 CRC-16/USB | 16 | 0x8005 | 0xFFFF | 1 | 0xFFFF | 0x800D |
| 2 CRC-16/CCITT-FALSE | 16 | 0x1021 | 0xFFFF | 0 | 0x0000 | 0x0000 |
| 3 CRC-15/CAN | 15 | 0x4599 | 0 | 0 | 0 | 0 |
| 4 CRC-8/SMBus | 8 | 0x07 | 0 | 0 | 0 | 0 |
| 5 parity | 1 | 1 | 0 | 0 | 0 | 0 |
| 6, 7 custom | from CRC_CFG / CRC_POLY | | | | | |

Checked by script: with data and CRC fed in line order, presets 0–4 reproduce the published
check values for "123456789" (0x19, 0xB4C8, 0x29B1, 0x059E, 0xF4) and the RESID column.
The [Ethernet responder](recovery.md#ethernet-crc-32-on-e0) checks the full 32-bit
residue with custom settings. The result register exposes only the low 16 bits. **[D13]**

## 12. Design decisions

| # | Decision | Why |
|---|---|---|
| D1 | osr_cnt resets to 16 (OSR "empty") | First autopull OUT refills immediately, as in PIO |
| D2 | Divider fires on the first enabled cycle; exact counter algorithm fixed | Model and RTL must agree cycle by cycle |
| D3 | Side-set and OUT/SET reach the pad with the same latency (plan had side-set one cycle earlier) | Simpler to reason about and to model; PIO behaves this way |
| D4 | ss_count includes the optional enable bit | PIO convention |
| D5 | `x--` / `y--` decrement always and test the old value | PIO convention; matches the plan's UART example |
| D6 | WAIT times out only on the expire pulse; FLAG = timeout | A stale expired timer can't make later WAITs fail instantly |
| D7 | Autopull is on demand at OUT (no background refill) | Deterministic; no hidden FIFO reads |
| D8 | Non-blocking push/pull report failure in FLAG | Firmware can detect dropped data without STATUS reads |
| D9 | CRC pause/resume dropped; feed is MSB first | Smaller v1; nothing in core firmware needs them |
| D10 | IRQ modes: set, clear, set-wait, take; "raise" is an alias of set | One flag file serves engines and host; take = PIO's wait-and-clear |
| D11 | Timer counts cycles with a prescaler, not ticks | Protocol timeouts are in real time |
| D12 | Barrier uses latched arrival and per-engine release | Works with unequal dividers without deadlock |
| D13 | CRC presets fixed, results 16 bits, custom CRC-32 checked by residue | The response FCS is prepared by the host |
| D14 | Host SPI max SCK = fclk/8 (plan: below fclk/4); MISO changes after the detected rising edge | 2-flop sync + edge detect + output register needs ~4 cycles inside one half period at fclk/4; see regs.yaml |
| D15 | FIFO join and SHIFTCTRL/EXECCTRL fields not listed here are reserved in v1 | Core scope |
| D16 | Codec (section 13): one profile, hard resync on every edge, RX and TX share one bit period | Smallest codec that still runs USB low-speed, CAN-style NRZ and Manchester; the plan's two profiles, resync window and lock threshold are dropped |

## 13. Line codec *(codec, `HAS_CODEC = 1` only)*

Each engine can have a codec between its IN/OUT instructions and one line. It does the per-bit
work that would cost too many instructions at USB speeds: line coding, bit stuffing, clock
recovery, sync-pattern hunting and end-of-packet. The engine moves *data bits* (unstuffed,
decoded) with `out codec, n` and `in codec, n`; the codec puts them on the line and takes
them off it at its own bit rate. With `HAS_CODEC = 0` none of this exists: the registers
read 0, writes are ignored and every codec encoding traps. **[D16]**

The codec counts `clk` cycles, not engine ticks, so the engine's clock divider does not
change the bit rate.

### 13.1 Registers (engine block offsets 0x13–0x18)

| Offset | Name | Fields |
|---|---|---|
| 0x13 | CDC_CTRL | `[0]` en · `[2:1]` coding: 0 NRZ, 1 NRZI, 2 Manchester, 3 = NRZ · `[3]` diff · `[4]` stuff_en · `[5]` stuff_equal · `[8:6]` stuff_n − 1 · `[9]` idle_drive · `[10]` idle_level · `[11]` inv |
| 0x14 | CDC_BITP | bit period P in cycles, unsigned 12.4 fixed point: `[15:4]` integer, `[3:0]` sixteenths. P must be at least 4.0 |
| 0x15 | CDC_PINS | `[4:0]` tx_pin p · `[9:5]` rx_pin (single-ended only). Indices wrap modulo 24 |
| 0x16 | CDC_SYNC | sync pattern |
| 0x17 | CDC_SMASK | sync mask (bit set = compared) |
| 0x18 | CDC_STAT (ro) | `[4:0]` txn · `[9:5]` rxn · `[10]` tx_busy · `[12:11]` rx state: 0 off, 1 hunt, 2 active, 3 ended · `[13]` stuff_err · `[14]` overrun · `[15]` underrun |

`en` = 0 holds the codec in its reset state every cycle: buffers empty, transmitter idle,
receiver off, no pin override, error bits clear. Codec instructions still decode: an
`out codec` retires and its bits are lost; an `in codec` finds the receiver off (FLAG = 1).

### 13.2 The line

`diff` = 0, single-ended: the codec transmits on pin p = tx_pin and receives on rx_pin.
`diff` = 1, differential: it uses the pair p (call it D+) and p+1 (D−) for both directions;
rx_pin is ignored.

A *level* is one bit on the line. Line symbols, for transmit:

| Symbol | single-ended pin p | differential p, p+1 |
|---|---|---|
| J (idle) | idle_level | idle_level, ¬idle_level |
| K | ¬idle_level | ¬idle_level, idle_level |
| data level v | v | v, ¬v |
| SE0 | 0 | 0, 0 |

On receive, the level is pin rx_pin (single-ended) or pin p (differential), as engines read
it (section 10.2: synchronized, 2 cycles late). In differential mode the line is *SE0*
when pins p and p+1 both read 0.

**Pin override.** While `en` = 1 the codec owns the engine's `pin_out` and `pin_dir` bits
of pin p (and p+1 when `diff`); the engine's own writes to them are ignored. The codec
drives (`pin_dir` = 1) when it is transmitting, when a `line` symbol other than release is
set, or when `idle_drive` = 1; otherwise `pin_dir` = 0. While it is not transmitting it
shows the `line` symbol, or J for release. The value reaches the pad 1 cycle after the
codec's output register changes, like any `pin_out` bit (section 10.3).

For USB low-speed: p = D+, p+1 = D−, `idle_level` = 0 (J is D− high), `diff` = 1,
`idle_drive` = 0 (the device lets go of the bus when not transmitting).

### 13.3 Transmitter

State: `txb[15:0]`, `txn` (0–16), `busy`, `acc` (bit-time phase, in sixteenths of a cycle),
`lvl` (NRZI level), `run`, `last`, `stuff` (a stuff bit is due), `eop_req`, `eop`
(end-sequence step, 0 = none), `md` (Manchester second-half level), `underrun`,
`sym` (from `line`, reset 0), and the output register `{drive, v_p, v_n}`.
`P` = CDC_BITP, `H` = P >> 1, both in sixteenths.

`out codec, n` appends the n data bits to `txb` above the `txn` queued ones, in line order
(`d[0]` first when `out_right`, `d[n-1]` first otherwise). It blocks while `16 - txn < n`.

Every cycle, from the state at the start of the cycle:

```
slot = 0; mid = 0
if busy:
    a = acc + 16
    if a >= P:              slot = 1; a = a - P
    elif acc < H <= a:      mid = 1           # Manchester half-bit point
    acc = a
elif txn > 0 or eop_req:                     # start of frame
    busy = 1; slot = 1; acc = 0
    lvl = idle_level; run = 0; underrun = 0

if slot:
    if eop == L:                             # end sequence done (L = 3 diff, 1 single)
        busy = 0; eop = 0; acc = 0           # output back to the idle state
    elif eop != 0:
        eop = eop + 1; output step eop
    elif stuff:
        bit = stuff_equal ? !last : 0; stuff = 0; send(bit); count(bit)
    elif txn > 0:
        bit = txb[0]; txb >>= 1; txn -= 1; send(bit); count(bit)
        if stuff_en and run == N: stuff = 1
    else:
        if not eop_req: underrun = 1
        eop_req = 0; eop = 1; output step 1
if mid and Manchester and eop == 0: output level md   # second half of a bit
```

`count(bit)` updates the stuffing run: with `stuff_equal` = 0, `run = bit ? run + 1 : 0`;
with `stuff_equal` = 1, `run = (run != 0 and bit == last) ? run + 1 : 1`. Then
`last = bit`. `run + 1` saturates at 15 (a 4-bit counter; after a stuff error the received
run can pass N). N = stuff_n − 1 + 1. A stuff bit counts as a data bit in this sense, so it
restarts the run (`run` becomes 0, or 1 for `stuff_equal`).

`send(bit)` encodes `d = bit ^ inv` and sets the output: NRZ, level d; NRZI, `lvl = d ? lvl
: !lvl`, then level `lvl`; Manchester, level `!d` now, and `md = d` for the `mid` point.

The end sequence has one step per bit slot: differential, steps 1–3 are SE0, SE0, J;
single-ended, step 1 is J. At the slot after the last step the frame is over and the output
goes back to the idle state (the `line` symbol, or release). A stuff bit that is due is sent before the
end sequence starts. If the queue runs dry without an `eop` (an *underrun*), the frame ends
the same way and CDC_STAT.underrun is set (it is cleared by the next frame's start).

`codec eop` sets `eop_req` (and blocks while it is already set). With nothing queued and the
transmitter idle, it sends a bare end sequence.

### 13.4 Receiver

State: `rstate` (off, hunt, active, ended), `seen` (start edge found), `acc`, `pl` (NRZI
previous level), `run`, `last`, `hist[15:0]`, `rxb[15:0]`, `rxn` (0–16), `stuff_err`,
`overrun`, and `lq`, the previous cycle's level (updated every cycle).

In the reset state (`en` = 0) `lq` is 0. `codec hunt`: `rstate` = hunt, `seen` = 0, `rxn` = 0, `hist` = 0xFFFF, `stuff_err` =
`overrun` = 0. `codec rxoff`: `rstate` = off.

The receiver *listens* when `rstate` is hunt or active, except that in differential mode it
does not listen while the codec drives the pair (then `seen` is cleared, so the next frame
needs a new start edge). An *edge* is `level != lq` with the line not SE0.

Every cycle, if listening:

```
if not seen:
    if edge and level != idle_level:                 # start edge
        seen = 1; acc = 0; pl = idle_level; run = 0
        if CDC_SMASK == 0: rstate = active           # no sync pattern: data from here
        if Manchester: bit(level ^ inv)              # the start edge is a mid-bit edge
elif Manchester:
    a = acc + 16
    if edge and acc >= (3 * P) >> 2:  bit(level ^ inv); acc = 0     # mid-bit edge
    elif a >= P + H:                  rstate = ended                 # no edge: frame over
    else:                             acc = a
else:                                                # NRZ / NRZI, hard sync on every edge
    if edge: acc = 0
    else:
        a = acc + 16
        if acc < H <= a:                             # sample point, H after the last edge
            if diff and SE0: rstate = ended          # end of packet
            else:
                d = NRZI ? (level == pl) : level;  pl = level
                bit(d ^ inv)
        acc = (a >= P) ? a - P : a
```

`bit(d)` destuffs and delivers: if `stuff_en` and `run == N`, d is a stuff bit: it is
dropped, `stuff_err` is set if d differs from the expected value (`stuff_equal ? !last : 0`),
and `count(d)` restarts the run as on the transmit side. Otherwise `count(d)` and deliver:
in hunt, `hist = {d, hist[15:1]}` and, if `(hist & CDC_SMASK) == (CDC_SYNC & CDC_SMASK)`
after that shift, `rstate` = active; in active, d goes into `rxb` at position `rxn`
(`rxn` += 1), or sets `overrun` if the buffer is full.

`hist` holds the newest bit in bit 15, so a pattern received LSB first sits in the top bits:
USB's SYNC byte 0x80 is CDC_SYNC = 0x8000, CDC_SMASK = 0xFF00.

### 13.5 Moving bits between engine and codec

- `out codec, n`: section 13.3.
- `in codec, n`: if `rxn >= n`, the n oldest bits are the source `s` (`s[0]` oldest when
  `in_right`, `s[n-1]` oldest otherwise), they leave the buffer, and the IN completes as any
  IN does (autopush, CRC) with FLAG = 0. Else, if `rstate` is off or ended, the IN retires
  with no other effect and FLAG = 1. Else it blocks.
- Both use the CRC line order, so `in codec, 8 crc` and `out codec, 16 crc` feed the CRC
  exactly the unstuffed data bits the protocol defines.
- A bit the engine takes or adds and a bit the codec adds or takes in the same cycle both
  count: room and availability are checked against the state at the start of the cycle.

### 13.6 Events (WAIT src 3)

| idx | Event |
|---|---|
| 3 | transmitter idle: not busy, nothing queued, no eop pending |
| 4 | receiver active (sync found) |
| 5 | receiver ended (end of packet, or Manchester lost its edges) |
| 6 | receive error: stuff_err or overrun |
| 7 | line is SE0 now (differential; 0 in single-ended mode) |
| 8 | 8 or more received bits waiting |

### 13.7 Worked setting: USB low-speed device

At fclk = 36 MHz a USB low-speed bit is exactly 24 cycles (CDC_BITP = 0x0180); at 40 MHz it
is 26.67 cycles and 26 11/16 (0x01AB) is within 0.1 %, well inside USB's ±1.5 %.
At 48 MHz it is 32 cycles (0x0200). The original 27 ns test uses 24 11/16 (0x018B).
CDC_CTRL = en | NRZI | diff | stuff_en | (6 − 1) << 6 = 0x015B, CDC_PINS = D+ pin,
CDC_SYNC = 0x8000, CDC_SMASK = 0xFF00, `in_right` = `out_right` = 1 (USB is LSB first).
A 1.5 kΩ pull-up from D− to 3.3 V is external.
