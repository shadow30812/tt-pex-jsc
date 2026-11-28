"""Static timing checker (isa.md section 4: every instruction occupies 1 + D ticks).

Rules (see sw/README.md, "Timing checker"):
- Timing points are: instructions marked with `.boundary`, instructions that block by
  construction (`wait`, `push`/`pull` without `noblock`, `irq wait`, `irq take`, `sync`),
  and, if there are none, the wrap target.
- Every path that starts at a timing point and runs until the next timing point must take
  exactly `.period` ticks (the end point's own ticks are not counted).
- A loop that contains no timing point is itself checked: one iteration must take exactly
  `.period` ticks, and its first instruction becomes a timing point.
- `halt`/`bkpt` end a path (not checked). `out pc`, `mov pc` and `.word` cannot be followed
  and are reported as errors when a period is set.
- `in`/`out` with autopush/autopull are assumed not to stall (the FIFO keeps up).
"""

MAX_PATHS = 20000


def _succ(i, meta, top, bottom, n):
    j = meta[i]["jump"]
    if j and j[0] == "computed":
        return None
    if j and j[0] == "end":
        return []
    fall = bottom if i == top else i + 1
    out = []
    if j and j[0] == "jump":
        out.append(j[1])
        if not j[2]:
            return out
    out.append(fall)
    return out


def check_timing(p, meta, cfg):
    n = len(meta)
    lines = [ins.lineno for ins in p.insns]
    errors = []
    rep = [f"program {p.name}: {n} words"]
    rep.append("addr  line  ticks  source")
    for i, ins in enumerate(p.insns):
        c = meta[i]["cost"]
        mark = " B" if (ins.boundary or meta[i]["blocking"]) else "  "
        rep.append(f"{i:4d}  {ins.lineno:4d}  {'?' if c is None else c:>5}{mark} {ins.text}")
    if p.period is None or n == 0:
        return "\n".join(rep), errors
    N = p.period
    top = cfg["WRAP"] & 63
    bottom = (cfg["WRAP"] >> 6) & 63
    points = {i for i, ins in enumerate(p.insns) if ins.boundary or meta[i]["blocking"]}
    if not points:
        points = {bottom}
    results = []

    while True:
        new_point = None
        results = []
        paths = 0
        for start in sorted(points):
            stack = [(start, [start], meta[start]["cost"] or 0)]
            while stack and new_point is None:
                node, path, ticks = stack.pop()
                paths += 1
                if paths > MAX_PATHS:
                    errors.append(f"line {lines[start]}: too many paths to check")
                    return "\n".join(rep), errors
                succ = _succ(node, meta, top, bottom, n)
                if succ is None:
                    errors.append(f"line {lines[node]}: computed jump or raw word; "
                                  f"timing cannot be checked")
                    continue
                for s in succ:
                    if s >= n:
                        errors.append(f"line {lines[node]}: path runs past the last instruction")
                        continue
                    if s in points:
                        results.append((start, s, ticks, path))
                    elif s in path:
                        loop = path[path.index(s):]
                        lt = sum(meta[k]["cost"] or 0 for k in loop)
                        if lt != N:
                            errors.append(
                                f"line {lines[s]}: loop (lines {', '.join(str(lines[k]) for k in loop)})"
                                f" takes {lt} ticks per iteration, period is {N}")
                        new_point = s
                        break
                    else:
                        stack.append((s, path + [s], ticks + (meta[s]["cost"] or 0)))
        if new_point is None:
            break
        points.add(new_point)
        errors[:] = [e for e in errors if "loop (" in e]      # rerun path checks

    rep.append(f"period {N} ticks; timing points at lines "
               + ", ".join(str(lines[k]) for k in sorted(points)))
    seen = set()
    for start, end, ticks, path in results:
        key = (tuple(path), end)
        if key in seen:
            continue
        seen.add(key)
        ok = ticks == N
        rep.append(f"  {'ok ' if ok else 'BAD'} line {lines[start]} -> line {lines[end]}: "
                   f"{ticks} ticks via lines {', '.join(str(lines[k]) for k in path)}")
        if not ok:
            errors.append(f"line {lines[start]}: path to line {lines[end]} takes {ticks} ticks, "
                          f"period is {N} (via lines {', '.join(str(lines[k]) for k in path)})")
    return "\n".join(rep), errors


def describe_rate(cfg, period, fclk):
    """Human-readable tick / period timing for a clock frequency."""
    div = cfg.get("CLKDIV_INT", 1) or 1
    div = div + cfg.get("CLKDIV_FRAC", 0) / 256
    tick = div / fclk
    out = [f"fclk {fclk:g} Hz, clkdiv {div:g}: tick = {tick * 1e9:.3f} ns"]
    if period:
        out.append(f"period {period} ticks = {period * tick * 1e9:.3f} ns "
                   f"({1 / (period * tick):.6g} Hz)")
    return "\n".join(out)
