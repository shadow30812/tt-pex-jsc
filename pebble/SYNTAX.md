### Syntax

One instruction per line: `[label:] mnemonic operands [side v] [[delay]]`. Comments start
with `;`, `//` or `#`. Operands are separated by commas or spaces. Numbers can be decimal,
`0x..` or `0b..`. Expressions (`+ - * // % << >> | & ^ ~`, `.define` names, labels) must
not contain spaces. Mnemonics and keywords are case-insensitive; labels and defines are
case-sensitive. Programs assemble for load address 0.

| Instruction | Encoding (isa.md 5) |
| --- | --- |
| `jmp [cond,] target` | cond: none, `!x`, `x--`, `y--` (JMP); `!y`, `x!=y`, `pin`, `flag` give JMPF |
| `jmpf cond, target` | cond: `!y`, `x!=y`, `pin`, `flag` |
| `wait pol src idx` | src: `gpio` (absolute pin), `pin` (IN window), `irq`, `event` (`timer`, `txempty`, `change` or 0–2) |
| `in src, n [, crc]` | src: `pins x y null tstamp isr osr`; n = 1–16 |
| `out dst, n [, crc]` | dst: `pins x y null pindirs pc isr` |
| `push [iffull] [block\|noblock] [chain]` | default `block` |
| `pull [ifempty] [block\|noblock]` | default `block` |
| `mov dst, [op]src` | dst: `pins x y flag pc isr osr pindirs`; src: `pins x y null status crc isr osr`; op prefix: `!`/`~` invert, `::` bit-reverse, `><` byte-swap |
| `set dst, v` | dst: `pins x y pindirs flag`; v = 0–31 |
| `ldx imm8`, `ldy imm8` | two in a row load a 16-bit constant, high byte first |
| `add/sub r, imm4`, `shl/shr r, imm4` | r = `x` or `y` |
| `add/sub/xor/and r, other` | e.g. `add x, y`, `and y, x` |
| `crc init`, `crc feed k`, `crc check`, `crc preset p` | p = 0–7 or `usb5 usb16 ccitt can15 smbus parity custom6 custom7` |
| `irq [set\|raise\|clear\|wait\|take] n [rel]` | `irq n` = `irq set n`; `wait` is set-wait |
| `tmr reload0`, `tmr reload1`, `tmr start imm6`, `tmr stop` | |
| `nop`, `halt`, `bkpt`, `snap`, `sync mask`, `sys op, arg` | |

### Directives

| Directive | Effect |
| --- | --- |
| `.program name` | starts a program (several per file are allowed) |
| `.side_set n [opt] [pindirs]` | n value bits; `opt` adds the enable bit, so `EXECCTRL.ss_count` = n + opt (D4). The delay field gets the remaining 4 − ss_count bits. Without `opt`, every instruction needs `side`. |
| `.wrap_target` / `.wrap` | WRAP.bottom = the next instruction / WRAP.top = the previous one. Defaults: bottom 0, top = the last instruction. |
| `.define NAME expr` | constant; before the first `.program` it applies to every program |
| `.config key=value ...` | register fields, see below |
| `.period N` | turns the timing checker on for this program |
| `.boundary` | marks the next instruction as a timing point |
| `.word expr` | a raw 16-bit word, e.g. to test traps |

`.config` keys: `push_thresh`, `pull_thresh` (1–16), `autopush`, `autopull`,
`in_shift=left|right`, `out_shift=left|right`, `chain_out` (SHIFTCTRL); `jmp_pin`
(EXECCTRL); `in_base`, `out_base`, `out_count` (PINCTRL0); `set_base`, `set_count`,
`ss_base` (PINCTRL1); `clkdiv=<float>` or `clkdiv_int`/`clkdiv_frac` (CLKDIV);
`tmr_reload0`, `tmr_reload1`, `tmr_prescale`.
