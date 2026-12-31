"""Two-pass assembler for the PEX ISA (docs/isa.md section 5)."""

import ast
import operator
import re
from dataclasses import dataclass, field

from .timing import check_timing

MAX_WORDS = 64


class AsmError(Exception):
    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("\n".join(self.errors))


@dataclass
class Program:
    name: str
    words: list
    config: dict
    timing_report: str
    labels: dict
    lines: list = field(default_factory=list)       # source line of each word
    source: list = field(default_factory=list)      # source text of each word
    warnings: list = field(default_factory=list)
    period: int = None

    def hex(self):
        return "".join(f"{w:04x}\n" for w in self.words)


# ------------------------------------------------------------------ expressions
_BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.LShift: operator.lshift,
           ast.RShift: operator.rshift, ast.BitOr: operator.or_, ast.BitAnd: operator.and_,
           ast.BitXor: operator.xor}


def _eval(node, names):
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in names:
            return names[node.id]
        raise ValueError(f"undefined symbol '{node.id}'")
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        return _BINOPS[type(node.op)](_eval(node.left, names), _eval(node.right, names))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.Invert, ast.UAdd)):
        v = _eval(node.operand, names)
        return {ast.USub: -v, ast.Invert: ~v, ast.UAdd: v}[type(node.op)]
    raise ValueError("bad expression")


def evaluate(text, names):
    try:
        return _eval(ast.parse(text.strip(), mode="eval").body, names)
    except SyntaxError:
        raise ValueError(f"bad expression '{text}'") from None


# ------------------------------------------------------------------ operand tables
JMP_COND = {"": (0, 0), "!x": (0, 1), "x--": (0, 2), "y--": (0, 3),
            "!y": (1, 0), "x!=y": (1, 1), "pin": (1, 2), "flag": (1, 3)}
WAIT_SRC = {"gpio": 0, "pin": 1, "irq": 2, "event": 3}
WAIT_EVENT = {"timer": 0, "txempty": 1, "change": 2,
              # codec (isa.md 13.6); they trap on a chip built without it
              "txidle": 3, "rxactive": 4, "rxend": 5, "rxerr": 6, "se0": 7, "rxbyte": 8}
IN_SRC = {"pins": 0, "x": 1, "y": 2, "null": 3, "codec": 4, "tstamp": 5, "isr": 6, "osr": 7}
OUT_DST = {"pins": 0, "x": 1, "y": 2, "null": 3, "codec": 4, "pindirs": 5, "pc": 6, "isr": 7}
MOV_DST = {"pins": 0, "x": 1, "y": 2, "flag": 3, "pc": 4, "isr": 5, "osr": 6, "pindirs": 7}
MOV_SRC = {"pins": 0, "x": 1, "y": 2, "null": 3, "status": 4, "crc": 5, "isr": 6, "osr": 7}
SET_DST = {"pins": 0, "x": 1, "y": 2, "pindirs": 3, "flag": 4}
ALU_IMM = {"add": 0, "sub": 1, "shl": 6, "shr": 7}
ALU_REG = {"add": 2, "sub": 3, "xor": 4, "and": 5}
CRC_PRESET = {"usb5": 0, "crc5_usb": 0, "usb16": 1, "crc16_usb": 1, "ccitt": 2,
              "ccitt_false": 2, "can": 3, "can15": 3, "smbus": 4, "crc8": 4, "parity": 5,
              "custom6": 6, "custom7": 7}
IRQ_MODE = {"set": 0, "raise": 0, "clear": 1, "wait": 2, "take": 3}
SYS_OP = {"nop": 0, "halt": 1, "bkpt": 2, "snap": 3}
CODEC_OP = {"hunt": 0, "rxoff": 1, "eop": 2, "line": 3}
CODEC_SYM = {"release": 0, "j": 1, "k": 2, "se0": 3}

SHIFT_KEYS = {"push_thresh", "pull_thresh", "autopush", "autopull", "in_shift", "out_shift",
              "chain_out"}
PIN0_KEYS = {"in_base", "out_base", "out_count"}
PIN1_KEYS = {"set_base", "set_count", "ss_base"}
OTHER_KEYS = {"jmp_pin", "clkdiv", "clkdiv_int", "clkdiv_frac", "tmr_reload0", "tmr_reload1",
              "tmr_prescale"}
CODEC_KEYS = {"cdc_ctrl", "cdc_bitp", "cdc_pins", "cdc_sync", "cdc_smask"}   # raw, isa.md 13.1
CONFIG_KEYS = SHIFT_KEYS | PIN0_KEYS | PIN1_KEYS | OTHER_KEYS | CODEC_KEYS

# Instructions whose blocking is explicit in the source: implicit timing boundaries.
def is_blocking(mn, toks):
    if mn in ("wait", "sync"):
        return True
    if mn in ("push", "pull"):
        return "noblock" not in toks
    if mn == "irq":
        return bool(toks) and toks[0] in ("wait", "take")
    return False


@dataclass
class Insn:
    lineno: int
    text: str
    mnemonic: str
    toks: list
    side: str
    delay: str
    addr: int
    boundary: bool = False


class _Prog:
    def __init__(self, name, lineno):
        self.name = name
        self.lineno = lineno
        self.insns = []
        self.labels = {}
        self.defines = {}
        self.ss_bits = 0
        self.ss_opt = 0
        self.ss_pindirs = 0
        self.wrap_target = None
        self.wrap = None
        self.cfg = {}
        self.period = None
        self.boundary_next = False
        self.raw_words = {}                 # addr -> expression for .word


_LINE_RE = re.compile(r"^(?:(?P<label>[A-Za-z_]\w*)\s*:)?\s*(?P<rest>.*)$")


def _strip_comment(line):
    for mark in (";", "//", "#"):
        i = line.find(mark)
        if i >= 0:
            line = line[:i]
    return line.strip()


def _parse(text, global_defines=None):
    progs, errors = [], []
    cur = None
    defines_global = dict(global_defines or {})

    def need_prog(lineno):
        nonlocal cur
        if cur is None:
            cur = _Prog("main", lineno)
            cur.defines.update(defines_global)
            progs.append(cur)
        return cur

    for lineno, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw)
        if not line:
            continue
        m = _LINE_RE.match(line)
        label, rest = m.group("label"), m.group("rest").strip()
        if label and rest.startswith("="):            # not a label (e.g. "a: = ..." unsupported)
            errors.append(f"line {lineno}: syntax error")
            continue
        if label:
            p = need_prog(lineno)
            if label in p.labels:
                errors.append(f"line {lineno}: duplicate label '{label}'")
            p.labels[label] = len(p.insns)
        if not rest:
            continue
        if rest.startswith("."):
            parts = rest.split()
            d, args = parts[0].lower(), parts[1:]
            try:
                if d == ".program":
                    if not args:
                        raise ValueError(".program needs a name")
                    cur = _Prog(args[0], lineno)
                    cur.defines.update(defines_global)
                    progs.append(cur)
                    continue
                if d == ".define" and cur is None:
                    if len(args) < 2:
                        raise ValueError(".define NAME value")
                    defines_global[args[0]] = evaluate(" ".join(args[1:]), defines_global)
                    continue
                p = need_prog(lineno)
                if d == ".side_set":
                    if not args:
                        raise ValueError(".side_set needs a count")
                    p.ss_bits = evaluate(args[0], p.defines)
                    flags = {a.lower() for a in args[1:]}
                    if flags - {"opt", "pindirs"}:
                        raise ValueError(f"unknown .side_set option {sorted(flags)}")
                    p.ss_opt = int("opt" in flags)
                    p.ss_pindirs = int("pindirs" in flags)
                    if p.ss_bits + p.ss_opt > 4 or p.ss_bits < 0:
                        raise ValueError("side-set uses more than 4 D/S bits")
                    if p.ss_opt and p.ss_bits == 0:
                        raise ValueError(".side_set 0 opt is meaningless")
                elif d == ".wrap_target":
                    p.wrap_target = len(p.insns)
                elif d == ".wrap":
                    if not p.insns:
                        raise ValueError(".wrap before any instruction")
                    p.wrap = len(p.insns) - 1
                elif d == ".define":
                    if len(args) < 2:
                        raise ValueError(".define NAME value")
                    p.defines[args[0]] = evaluate(" ".join(args[1:]), p.defines)
                elif d == ".config":
                    for a in args:
                        if "=" not in a:
                            raise ValueError(f"bad .config item '{a}' (want key=value)")
                        k, v = a.split("=", 1)
                        k = k.lower()
                        if k not in CONFIG_KEYS:
                            raise ValueError(f"unknown .config key '{k}'")
                        p.cfg[k] = (v, lineno)
                elif d == ".period":
                    p.period = evaluate(args[0], p.defines)
                    if p.period <= 0:
                        raise ValueError(".period must be positive")
                elif d == ".boundary":
                    p.boundary_next = True
                elif d == ".word":
                    p.raw_words[len(p.insns)] = " ".join(args)
                    p.insns.append(Insn(lineno, rest, ".word", args, None, None, len(p.insns)))
                else:
                    raise ValueError(f"unknown directive {d}")
            except ValueError as ex:
                errors.append(f"line {lineno}: {ex}")
            continue
        p = need_prog(lineno)
        delay = side = None
        dm = re.search(r"\[([^\]]*)\]\s*$", rest)
        if dm:
            delay = dm.group(1)
            rest = rest[:dm.start()].strip()
        sm = re.search(r"(?:^|\s)side\s+(\S+)\s*$", rest)
        if sm:
            side = sm.group(1)
            rest = rest[:sm.start()].strip()
        parts = rest.split(None, 1)
        mn = parts[0].lower()
        ops = parts[1] if len(parts) > 1 else ""
        toks = [t for chunk in ops.split(",") for t in chunk.split()]
        ins = Insn(lineno, raw.strip(), mn, toks, side, delay, len(p.insns),
                   boundary=p.boundary_next)
        p.boundary_next = False
        p.insns.append(ins)
    return progs, errors


# ------------------------------------------------------------------ encoding
def _encode(p, ins):
    """-> (op, operand, jump_info) ; raises ValueError."""
    mn, t = ins.mnemonic, list(ins.toks)
    names = dict(p.defines)
    names.update(p.labels)

    def val(s, lo, hi, what):
        v = evaluate(s, names)
        if not lo <= v <= hi:
            raise ValueError(f"{what} {v} out of range {lo}..{hi}")
        return v

    def nargs(k):
        if len(t) != k:
            raise ValueError(f"'{mn}' expects {k} operand(s), got {len(t)}")

    def nfield(s):
        return val(s, 1, 16, "bit count") & 15

    if mn in ("jmp", "jmpf"):
        if len(t) == 1:
            cond, target = "", t[0]
        elif len(t) == 2:
            cond, target = t[0].lower(), t[1]
        else:
            raise ValueError(f"'{mn}' expects [cond,] target")
        if cond not in JMP_COND:
            raise ValueError(f"unknown jump condition '{cond}'")
        op, cc = JMP_COND[cond]
        if mn == "jmpf" and op == 0 and cond != "":
            raise ValueError(f"'{cond}' is a jmp condition, not jmpf")
        if mn == "jmpf" and cond == "":
            raise ValueError("jmpf needs a condition")
        addr = val(target, 0, MAX_WORDS - 1, "jump target")
        conditional = not (op == 0 and cc == 0)
        return op, cc << 6 | addr, ("jump", addr, conditional)
    if mn == "wait":
        nargs(3)
        pol = val(t[0], 0, 1, "polarity")
        src = t[1].lower()
        if src not in WAIT_SRC:
            raise ValueError(f"unknown wait source '{t[1]}'")
        if src == "event":
            idx = WAIT_EVENT[t[2].lower()] if t[2].lower() in WAIT_EVENT else val(t[2], 0, 8, "event")
        else:
            idx = val(t[2], 0, 7 if src == "irq" else 23, "wait index")
        return 2, pol << 7 | WAIT_SRC[src] << 5 | idx, None
    if mn in ("in", "out"):
        table = IN_SRC if mn == "in" else OUT_DST
        if len(t) == 3 and t[2].lower() == "crc":
            crc = 1
        elif len(t) == 2:
            crc = 0
        else:
            raise ValueError(f"'{mn}' expects {'src' if mn == 'in' else 'dst'}, n [, crc]")
        key = t[0].lower()
        if key not in table:
            raise ValueError(f"unknown {mn} operand '{t[0]}'")
        jump = ("computed",) if mn == "out" and key == "pc" else None
        return (3 if mn == "in" else 4), table[key] << 5 | crc << 4 | nfield(t[1]), jump
    if mn in ("push", "pull"):
        ifc, blk, chain = 0, 1, 0
        for x in t:
            x = x.lower()
            if x == ("iffull" if mn == "push" else "ifempty"):
                ifc = 1
            elif x == "block":
                blk = 1
            elif x == "noblock":
                blk = 0
            elif x == "chain" and mn == "push":
                chain = 1
            else:
                raise ValueError(f"unknown {mn} option '{x}'")
        return 5, (mn == "pull") << 7 | ifc << 6 | blk << 5 | chain << 4, None
    if mn == "mov":
        nargs(2)
        dst, src = t[0].lower(), t[1].lower()
        mop = 0
        for prefix, code in (("!", 1), ("~", 1), ("::", 2), ("><", 3)):
            if src.startswith(prefix):
                mop, src = code, src[len(prefix):]
                break
        if dst not in MOV_DST:
            raise ValueError(f"unknown mov destination '{dst}'")
        if src not in MOV_SRC:
            raise ValueError(f"unknown mov source '{src}'")
        jump = ("computed",) if dst == "pc" else None
        return 6, MOV_DST[dst] << 5 | mop << 3 | MOV_SRC[src], jump
    if mn == "set":
        nargs(2)
        dst = t[0].lower()
        if dst not in SET_DST:
            raise ValueError(f"unknown set destination '{dst}'")
        return 7, SET_DST[dst] << 5 | val(t[1], 0, 31, "set value"), None
    if mn in ("ldx", "ldy"):
        nargs(1)
        return (8 if mn == "ldx" else 9), val(t[0], 0, 255, "imm8"), None
    if mn in ("add", "sub", "xor", "and", "shl", "shr"):
        nargs(2)
        r = t[0].lower()
        if r not in ("x", "y"):
            raise ValueError("ALU register must be x or y")
        other = "y" if r == "x" else "x"
        rbit = int(r == "y")
        if t[1].lower() in ("x", "y"):
            if t[1].lower() != other:
                raise ValueError(f"ALU second register must be '{other}'")
            if mn not in ALU_REG:
                raise ValueError(f"'{mn}' takes an immediate")
            return 0xA, ALU_REG[mn] << 5 | rbit << 4, None
        if mn not in ALU_IMM:
            raise ValueError(f"'{mn}' takes the other register ({other})")
        return 0xA, ALU_IMM[mn] << 5 | rbit << 4 | val(t[1], 0, 15, "ALU immediate"), None
    if mn == "crc":
        if not t:
            raise ValueError("crc needs an operation")
        sub = t[0].lower()
        if sub in ("init", "check"):
            nargs(1)
            return 0xB, (0 if sub == "init" else 2) << 5, None
        if sub == "feed":
            nargs(2)
            return 0xB, 1 << 5 | val(t[1], 1, 16, "feed width"), None
        if sub == "preset":
            nargs(2)
            pv = CRC_PRESET.get(t[1].lower())
            pv = val(t[1], 0, 7, "preset") if pv is None else pv
            return 0xB, 3 << 5 | pv, None
        raise ValueError(f"unknown crc operation '{sub}'")
    if mn == "irq":
        if len(t) >= 1 and t[0].lower() in IRQ_MODE:
            mode, rest = IRQ_MODE[t[0].lower()], t[1:]
        else:
            mode, rest = 0, t
        rel = 0
        if rest and rest[-1].lower() == "rel":
            rel, rest = 1, rest[:-1]
        if len(rest) != 1:
            raise ValueError("irq expects [mode] index [rel]")
        return 0xC, mode << 6 | rel << 5 | val(rest[0], 0, 7, "irq index"), None
    if mn == "tmr":
        if not t:
            raise ValueError("tmr needs an operation")
        sub = t[0].lower()
        if sub in ("reload0", "reload1", "stop"):
            nargs(1)
            return 0xD, {"reload0": 0, "reload1": 1, "stop": 3}[sub] << 6, None
        if sub == "start":
            nargs(2)
            return 0xD, 2 << 6 | val(t[1], 0, 63, "timer immediate"), None
        raise ValueError(f"unknown tmr operation '{sub}'")
    if mn == "codec":
        if not t or t[0].lower() not in CODEC_OP:
            raise ValueError("codec expects hunt, rxoff, eop or line <symbol>")
        cop = CODEC_OP[t[0].lower()]
        if cop != 3:
            nargs(1)
            return 0xE, cop << 5, None
        nargs(2)
        sym = CODEC_SYM.get(t[1].lower())
        if sym is None:
            sym = val(t[1], 0, 3, "line symbol")
        return 0xE, 3 << 5 | sym, None
    if mn in SYS_OP:
        nargs(0)
        end = ("end",) if mn in ("halt", "bkpt") else None
        return 0xF, SYS_OP[mn] << 5, end
    if mn == "sync":
        nargs(1)
        return 0xF, 4 << 5 | val(t[0], 0, 15, "sync mask"), None
    if mn == "sys":
        nargs(2)
        return 0xF, val(t[0], 0, 7, "sys op") << 5 | val(t[1], 0, 31, "sys arg"), None
    raise ValueError(f"unknown instruction '{mn}'")


def _ds(p, ins):
    ss_count = p.ss_bits + p.ss_opt
    dbits = 4 - ss_count
    d = 0
    names = dict(p.defines)
    if ins.delay is not None:
        d = evaluate(ins.delay, names)
        if not 0 <= d < (1 << dbits):
            raise ValueError(f"delay {d} out of range 0..{(1 << dbits) - 1} "
                             f"({dbits} delay bits with this side-set)")
    if ins.side is not None:
        if p.ss_bits == 0:
            raise ValueError("'side' used without .side_set")
        s = evaluate(ins.side, names)
        if not 0 <= s < (1 << p.ss_bits):
            raise ValueError(f"side-set value {s} out of range 0..{(1 << p.ss_bits) - 1}")
        field = (1 << p.ss_bits | s) if p.ss_opt else s
    else:
        if p.ss_bits and not p.ss_opt:
            raise ValueError("side-set value required (side_set is not 'opt')")
        field = 0
    return (field << dbits) | d, d


def _config(p, errors):
    names = p.defines

    def get(k, lo, hi, default=None):
        if k not in p.cfg:
            return default
        v, ln = p.cfg[k]
        if k in ("in_shift", "out_shift"):
            if v.lower() not in ("left", "right"):
                errors.append(f"line {ln}: {k} must be left or right")
                return 0
            return int(v.lower() == "right")
        try:
            x = evaluate(v, names)
        except ValueError as ex:
            errors.append(f"line {ln}: {ex}")
            return 0
        if not lo <= x <= hi:
            errors.append(f"line {ln}: {k}={x} out of range {lo}..{hi}")
            return 0
        return x

    cfg = {}
    n_insns = len(p.insns)
    top = p.wrap if p.wrap is not None else max(n_insns - 1, 0)
    bottom = p.wrap_target if p.wrap_target is not None else 0
    cfg["WRAP"] = top | bottom << 6
    cfg["EXECCTRL"] = ((p.ss_bits + p.ss_opt) | p.ss_opt << 3 | p.ss_pindirs << 4
                       | get("jmp_pin", 0, 23, 0) << 5)
    cfg["SHIFTCTRL"] = (get("push_thresh", 1, 16, 16) & 15 | (get("pull_thresh", 1, 16, 16) & 15) << 4
                        | get("autopush", 0, 1, 0) << 8 | get("autopull", 0, 1, 0) << 9
                        | get("in_shift", 0, 1, 0) << 10 | get("out_shift", 0, 1, 0) << 11
                        | get("chain_out", 0, 1, 0) << 14)
    if PIN0_KEYS & p.cfg.keys():
        cfg["PINCTRL0"] = (get("in_base", 0, 23, 0) | get("out_base", 0, 23, 0) << 5
                           | get("out_count", 0, 16, 0) << 10)
    if PIN1_KEYS & p.cfg.keys():
        cfg["PINCTRL1"] = (get("set_base", 0, 23, 0) | get("set_count", 0, 5, 0) << 5
                           | get("ss_base", 0, 23, 0) << 8)
    if "clkdiv" in p.cfg:
        v, ln = p.cfg["clkdiv"]
        try:
            f = float(v)
        except ValueError:
            errors.append(f"line {ln}: clkdiv must be a number")
            f = 1.0
        if not 1.0 <= f < 65536:
            errors.append(f"line {ln}: clkdiv {f} out of range 1..65535.996")
            f = 1.0
        i = int(f)
        frac = round((f - i) * 256)
        if frac == 256:
            i, frac = i + 1, 0
        if i > 0xFFFF:
            errors.append(f"line {ln}: clkdiv {f} rounds above the 16-bit integer limit")
        cfg["CLKDIV_INT"], cfg["CLKDIV_FRAC"] = i, frac
    if "clkdiv_int" in p.cfg:
        cfg["CLKDIV_INT"] = get("clkdiv_int", 0, 0xFFFF)
        cfg.setdefault("CLKDIV_FRAC", 0)
    if "clkdiv_frac" in p.cfg:
        cfg["CLKDIV_FRAC"] = get("clkdiv_frac", 0, 255)
        cfg.setdefault("CLKDIV_INT", 1)
    for k in ("tmr_reload0", "tmr_reload1", "tmr_prescale") + tuple(sorted(CODEC_KEYS)):
        if k in p.cfg:
            cfg[k.upper()] = get(k, 0, 0xFFFF)
    return cfg


def _assemble_prog(p):
    errors, warnings = [], []
    if len(p.insns) > MAX_WORDS:
        errors.append(f"line {p.lineno}: program '{p.name}' has {len(p.insns)} words "
                      f"(IMEM holds {MAX_WORDS})")
    if p.wrap_target is not None and p.wrap_target >= len(p.insns):
        errors.append(f"line {p.lineno}: .wrap_target after the last instruction")
    words, meta = [], []
    names = dict(p.defines)
    names.update(p.labels)
    sync_masks = set()
    for ins in p.insns:
        try:
            if ins.mnemonic == ".word":
                w = evaluate(" ".join(ins.toks), names)
                if not 0 <= w <= 0xFFFF:
                    raise ValueError(".word out of range")
                words.append(w)
                meta.append(dict(cost=None, jump=("computed",), blocking=False))
                continue
            op, operand, jump = _encode(p, ins)
            ds, d = _ds(p, ins)
            words.append(op << 12 | ds << 8 | operand)
            if ins.mnemonic == "sync":
                sync_masks.add(operand & 15)
            meta.append(dict(cost=1 + d, jump=jump,
                             blocking=is_blocking(ins.mnemonic, [x.lower() for x in ins.toks])))
        except ValueError as ex:
            errors.append(f"line {ins.lineno}: {ex}")
            words.append(0)
            meta.append(dict(cost=1, jump=None, blocking=False))
    if len(sync_masks) > 1:
        warnings.append(f"program '{p.name}': sync used with different masks "
                        f"{sorted(sync_masks)}; all engines in a barrier must use the same mask")
    cfg = _config(p, errors)
    report, terr = check_timing(p, meta, cfg)
    errors.extend(terr)
    if errors:
        raise AsmError(errors)
    return Program(name=p.name, words=words, config=cfg, timing_report=report,
                   labels=dict(p.labels), lines=[i.lineno for i in p.insns],
                   source=[i.text for i in p.insns], warnings=warnings, period=p.period)


def assemble_all(text, defines=None):
    """Assemble every .program in `text`; -> dict name -> Program. Raises AsmError."""
    progs, errors = _parse(text, defines)
    out, all_err = {}, list(errors)
    for p in progs:
        try:
            out[p.name] = _assemble_prog(p)
        except AsmError as ex:
            all_err.extend(ex.errors)
    if all_err:
        raise AsmError(all_err)
    if not out:
        raise AsmError(["no instructions"])
    return out


def assemble(text, name=None, defines=None):
    """Assemble `text` and return one Program (the named one, else the first)."""
    progs = assemble_all(text, defines)
    if name is None:
        return next(iter(progs.values()))
    if name not in progs:
        raise AsmError([f"no program named '{name}'"])
    return progs[name]
