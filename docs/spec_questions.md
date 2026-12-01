# Spec questions (from the golden-model / assembler work)

Raised while writing `sw/pexsim` and `sw/pexasm` from `docs/isa.md` and `docs/regs.yaml` only
(no RTL was read). Each entry gives the quote, what is unclear, the reading the model uses,
and what would change under the other reading. Section numbers refer to `isa.md`.
"Model" means `sw/pexsim`; tests that pin a reading are named where they exist.

## Clocking, run control, debug

**Q1. Does the divider run while the engine is halted?**
§3: "Every cycle while the engine is enabled". §9: "An engine runs when `CTRL.en[e] = 1` and
`DBG.halt = 0`". "Enabled" could mean `CTRL.en` or "running".
*Model:* the divider advances whenever `CTRL.en[e] = 1`, even with `DBG.halt = 1`. Ticks
that fall while halted are dropped. *Otherwise:* if the divider freezes with the engine, the
first tick after a resume or `DBG.step` lands at a different cycle whenever `CLKDIV_INT > 1`.
INT = 1 behaves the same either way.

**Q2. Does the timer count while the engine is halted or disabled?**
§7: "decrements once every `TMR_PRESCALE + 1` cycles ... while `running`".
*Model:* it counts whenever its own `running` bit is set, whatever the engine's run state.
*Otherwise:* a debug halt would also freeze the timeouts.

**Q3. When does host register access happen relative to engine activity?**
This is not in the spec; the testbench contract says the access happens at the clock edge
at the end of the most recent cycle. *Model:* `read_reg` returns the post-edge state, i.e.
the value the register holds during the next cycle (so an engine push in cycle c is readable
right after `step()` for cycle c). A write takes effect from the next cycle. An `IRQ_FLAGS`
w1c that hits the same edge as an engine `irq set` of the same flag loses ("set wins", §5.13).
*Otherwise:* if reads sample the pre-edge state, every host read is one cycle earlier.
*Resolved:* writes as the model has them, w1s included (isa.md 9 now says so). The RTL
had made w1s triggers one cycle late; the generator was changed. Found by lockstep with
host restarts.

**Q4. What does `DBG.step` do in the corner cases?**
§9: "while halted, the engine runs until one instruction retires and its delay has elapsed".
*Model:* (a) while stepping, `STATUS.halted` reads 0. (b) A step requested with
`CTRL.en = 0` stays pending until the engine is enabled. (c) If the engine was halted in the
middle of a delay, the step first runs out the old delay, then one instruction plus its delay.
(d) A write with `halt = 1, step = 1` while the engine is running only halts it.
(e) A blocked instruction keeps the step going until it retires.

**Q5. `sys halt` / `sys bkpt` with a delay.**
§5.16: "retires, then sets DBG.halt". *Model:* the delay D is loaded when the instruction
retires and is kept through the halt, so it runs out after the resume (consistent with "a
delay in progress is kept"). *Otherwise:* the engine halts after the delay, or the delay
is dropped.

**Q6. What does "re-attempted from scratch" reset on halt?**
§9. *Model:* the first-attempt state is cleared, so side-set and the first-attempt flag set of
`irq set-wait` happen again on resume. A SYNC arrival bit and an already latched release are
kept. *Otherwise:* clearing the arrival bit on halt could make a barrier release without the
halted engine.

**Q7. Breakpoints and traps vs side-set.**
§9: a breakpoint halts "before it executes" and a trap "does not execute". *Model:* neither
applies the instruction's side-set (test `test_trap_does_not_side_set`). The breakpoint check
comes before trap decode, and the skip-once flag is cleared when the instruction retires or
traps, or when the host writes PC.

**Q8. Restart: what else is cleared?**
§9 lists ISR, isr_cnt, osr_cnt, delay, timer, divider and barrier arrival. *Model:* it also
clears the timer count and prescaler, the first-attempt state and the latched SYNC release.
`DBG.halt`, STATUS bits, breakpoint settings and PC stay as they are.

**Q9. What counts as "halted" for `rwh` writes and `prog_load`?**
regs.yaml: "takes effect only while the engine is halted" / "refused (err) unless engine e
halted". *Model:* halted = `STATUS.halted` = not running, so `CTRL.en = 0` with
`DBG.halt = 0` also counts, and a step in progress does not.

**Q10. Host writes to ISR / OSR.**
regs.yaml lists ISR and OSR as `rwh` but does not say what happens to `isr_cnt` / `osr_cnt`.
*Model:* the counts are unchanged. *Otherwise:* by analogy with `mov isr` / `mov osr`, a write
could set isr_cnt = 0 and osr_cnt = 0 (full). Firmware that preloads OSR from the host would
then behave differently under autopull.

**Q11. Absent engines in CTRL / STATUS.**
With N_ENGINES = 2 the 4-bit fields have two unused bits. *Model:* `CTRL.en[3:2]` are stored
and read back; `STATUS.halted[3:2]` read 1 (never running); `bkpt` / `trap` read 0; restart
bits for absent engines are ignored; PIN_OWNER codes 4 and 5 mean nobody.

## Instruction semantics

**Q12. Which unused operand bits trap?**
§5.1: "Every encoding not defined below traps, including non-zero bits in fields marked 0."
*Model:* only literal zero fields (PUSH/PULL `0000`, IRQ `00`), the ranges stated explicitly
(WAIT idx, SET dst 5–7, CRC op 4–7, feed k = 0 or > 16, SYS op 5–7, ALU ops 2–5 with
arg != 0, PULL chain = 1, IN/OUT codec selectors, JMP target bits above log2(IMEM_DEPTH)) and
opcode E trap. Operand bits an operation does not use are ignored: CRC init/check `arg`,
preset `arg[4:3]`, TMR `imm` for ops 0, 1 and 3, the SYS `arg` of nop/halt/bkpt/snap, and SYNC
`arg[4]`. *Otherwise:* these encodings trap in the RTL.

**Q13. WAIT src 1 (IN window) idx 24–31.**
The table gives "0–23" for src 1 without "(24–31 trap)", but the window wraps modulo 24, so
24–31 could be legal. *Model:* traps, like src 0.

**Q14. `EXECCTRL.jmp_pin`, and window counts beyond their limits.**
`jmp_pin` is 5 bits (0–31) with no rule for 24–31. *Model:* taken modulo 24. `ss_count`
values 5–7 act as 4, `OUT_COUNT` above 16 acts as 16, `SET_COUNT` above 5 acts as 5.
*Otherwise:* trap, or literal behaviour.

**Q15. Should `wait 1 event timer` time out when the timer expires?**
§5.4/§7: the expire pulse comes in the cycle where the count goes 1 -> 0, and `expired`
becomes 1 from the next cycle. In the pulse cycle the condition (`expired`) still reads 0
while the timeout fires. *Model:* that WAIT retires with FLAG = 1 (a timeout), never with
FLAG = 0. *Otherwise:* treat expiry as meeting the condition (FLAG = 0), or make the level
visible in the pulse cycle. If the condition is met in the pulse cycle, it wins (FLAG = 0).

**Q16. Does a TMR start with 0 raise the expire pulse?**
§5.14: "a start with 0 sets `expired = 1` immediately". *Model:* no pulse, so a WAIT does not
time out from it. A TMR start in a cycle where the old timer pulses takes over the timer
from the next cycle, but the pulse still happens in that cycle.

**Q17. `irq set-wait` on its first attempt.**
§5.13: "first attempt sets the flag; retires once it reads 0". The set lands at the edge, so
in the first-attempt cycle the flag may still read 0. *Model:* the first attempt always
blocks; later attempts retire when the flag reads 0.

**Q18. Two engines `irq take` the same flag in the same cycle.**
*Model:* both read 1 and both retire (no arbitration). *Otherwise:* lowest index wins and the
other keeps waiting. Firmware using take as a mutex needs to know which.

**Q19. ALU `arg` encoding.**
§1: "`n` fields encode 1–16 with 0 meaning 16". The ALU field is called `arg`, not `n`.
*Model:* a literal 0–15 (add 0 is legal, shift by 0 is a no-op). *Otherwise:* add/sub/shift
by 16 for arg = 0.

**Q20. TSTAMP value.**
§2: "free-running 16-bit cycle counter". *Model:* in cycle c (counting from 0 after reset),
`in tstamp` and a read of the `TSTAMP` register return c mod 2^16; the register read after
`step()` for cycle c shows c + 1.

**Q21. MOV/IN from pins: how wide is the window, and what do output pins read?**
*Model:* the full 16-bit window `G[(IN_BASE + i) mod 24]`. Output pins (G13–G23) read back
their output register through the 2-flop synchronizer (§10.2), so an engine sees its own
G13 write 4 cycles later (2 to the pad, 2 back).

## FIFOs, barrier

**Q22. Same-cycle FIFO interactions.**
*Model:* engines decide full/empty from the level at the start of the cycle. Engine pushes
reach the FIFO at the edge (another engine can pop them from the next cycle), and an engine
pop frees room immediately for a host push at the same edge. A chain push into a full TX FIFO
that its owner pops in the same cycle still blocks, because the decision uses the
start-of-cycle level.
*RTL fixed 2026-11-30 to match (lockstep seeds 2974239515, 1115662597):* a TX FIFO written by
the host in the same cycle as a chained push takes both words, the chained one first; the
host's is dropped only if there is no room once that edge's pop and push are counted.

**Q23. Barrier masks that differ, are empty or exclude the engine.**
§8 requires the same mask in every engine of a barrier but does not say what happens
otherwise. *Model (first reading):* for each arrived engine, if every engine in its mask had
arrived, all of them plus that engine were released. *Decided 2026-11-30 (isa.md 8, after
lockstep seed 700996577 found the RTL releasing per engine):* each arrived engine is released
only when every engine in **its own** mask has arrived; being named in another mask releases
nobody. Mask 0 releases right away. An engine outside its own mask waits for the named ones.
Mask bits naming engines >= N_ENGINES never release.
*Decided 2026-12-01 (isa.md 8, lockstep seeds 4271486750, 4166433136):* an engine that is
not running has not arrived; its arrival bit clears while it is halted or disabled. Before
this, both sides kept the bit through a halt, but the RTL took the mask from the current
instruction, so a host IMEM write to a halted engine sitting at `sync` changed its mask and
released it; the model had latched the mask. Clearing the bit makes the mask irrelevant
while halted. A release already granted is kept.

**Q24. Barrier timing.**
*Model:* the arrival bit is set by the attempt in cycle c and seen from cycle c + 1. The
release is evaluated from those bits, and an engine that ticks in the release cycle retires
in it. So with INT = 1 the last engine to arrive retires one cycle after its first attempt
(test `test_sync_unequal_dividers`).

## CRC

**Q25. One CRC unit per engine?**
§11 says "a serial unit", but all the CRC registers sit in the per-engine block. *Model:*
each engine has its own unit, fed only by its own `in/out ... crc` and `crc feed`.

**Q26. CRC preset and the host registers; presets 6/7.**
"crc preset overwrites" CRC_CFG. *Model:* presets 0–5 also overwrite CRC_POLY and
CRC_RESID, which the host can read back. Presets 6 and 7 ("custom: from CRC_CFG / CRC_POLY")
change nothing. *Otherwise:* if the active configuration is a hidden copy, host read-back
differs, and the 6/7 slots could be stored custom configurations.

**Q27. CRC register reset, POLY width, check width.**
*Model:* R resets to 0 (not to INIT); POLY is masked to W bits; `crc check` compares R with
RESID masked to W. The unit keeps consuming bits whether or not the engine runs.

**Q28. Queue room and emptiness timing.**
*Model:* "lacks room" and "not empty" use the queue length at the start of the cycle, so the
bit consumed in that cycle does not make room in time. Bits queued in cycle c are consumed
from c + 1, one per cycle. `mov x, crc` therefore retires in the cycle after the last bit is
consumed: `crc feed 8` retiring in cycle c lets the MOV retire in c + 9.

## Pins

**Q29. IRQ pin and MISO bit.**
The testbench contract asks for `uo_out[1]` = IRQ pin. *Model:* `|(IRQ_FLAGS & IRQ_EN)`,
registered like the other outputs: a flag an engine sets in cycle c reaches the pad in
cycle c + 2. A host write to IRQ_EN or IRQ_FLAGS reaches the pad one cycle after the edge.
`uo_out[0]` (MISO) is 0; the SPI bridge is not modelled.

**Q30. Host GPIO output latency.**
*Model:* a GPIO_OUT/OE or PIN_* write at an edge reaches the pad one cycle later (one
register stage). An engine write takes two cycles because the attempt cycle comes first.

**Q31. Filter definition.**
§10.2: "changes only after the synchronized value has been stable for L consecutive cycles".
*Model:* if the synchronized value differs from the filter output for L consecutive cycles,
the output takes the new value in the next cycle. Total latency for a clean edge is 2 + L,
and a glitch shorter than L cycles is rejected. GPIO_IN shows the same post-filter value the
engines read.

**Q32. Owner nobody and inversion; uio direction under open drain.**
*Model:* owner "nobody" gives output 0 and oe 0 whatever PIN_INV says. With PIN_OD the
owner's direction is ignored (oe = ~val). Owners on input-only pins G8–G12 have no effect.

**Q33. Loopback source and the reset glitch.**
*Model:* with loopback, G0–G7 use the registered pad output (out if oe, else 1) and G8–G12 use
the registered `uo_out[3..7]`. Engine `pin_out` resets to 0, so a pin handed to an engine
drives 0 until the program sets it, and an open-drain pin pulls the bus low. The
synchronizers also read 0 for the first 2 cycles, so firmware waiting for a falling edge
(uart_rx) must first wait for the idle level. The firmware comments document this. Worth a
line in the spec?

**Q34. IMEM contents at reset.**
"undefined". *Model:* 0x0000 (= `jmp 0`, a harmless spin).
*Resolved:* stays undefined; isa.md 2 now says the host must load every reachable word. The model's 0 is one allowed value; the lockstep bench loads all 64 words.

## Assembler

**Q35. The timing-checker rules are not in isa.md.**
The task says isa.md has them. It only defines 1 + D occupancy and blocking. pexasm's rules
are in `sw/README.md`: timing points are `.boundary` marks plus instructions that block by
construction (`wait`, blocking `push/pull`, `irq wait/take`, `sync`), or the wrap target if
there are none. Every path between consecutive timing points must take exactly `.period`
ticks, and every loop with no timing point must take `.period` ticks per iteration. `in/out`
under autopush/autopull, and the CRC ops, are assumed not to stall. Should isa.md adopt this?

**Q36. `.side_set n` counts value bits.**
*Model:* PIO convention: `.side_set 1 opt` gives `EXECCTRL.ss_count = 2` (D4 includes the
enable bit) and leaves 2 delay bits. Without `opt`, every instruction must carry `side`.

**Q37. Data alignment for left shifts.**
Not ambiguous, but easy to get wrong: with `out_shift=left`, an 8-bit frame is taken from
OSR[15:8], so the host writes `byte << 8`. With `in_shift=right` and autopush at 8, the byte
lands in ISR[15:8]. The firmware comments spell this out.

**Q38. regs.yaml access legend.**
TXFIFO uses `access: wo`, which the legend does not define (modelled as write-only, reads 0).
STATUS is `ro` with `w1c` fields (modelled as w1c on those fields).

**Q39. An engine without a CRC unit (`HAS_CRC = 0`).**
Decided 2026-12-01 for the `PEX_CODEC1` build (codec in engine 1, which drops its CRC unit to
save area). Every instruction that would use the unit traps: `crc init|feed|check|preset`,
`in`/`out` with `crc` = 1, and `mov ..., crc`. A trap, not a silent no-op, because firmware
that expects a CRC would otherwise compute a wrong result without any sign. The CRC_*
registers read 0 and ignore writes, so the host can tell which engines have a unit (write
CRC_CFG, read it back), the same way CDC_CTRL reads 0 without a codec. The RTL already
behaved this way (`HAS_CRC` in `pex_engine.v`); the model gained `has_crc` to match.
