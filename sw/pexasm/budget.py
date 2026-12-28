"""Service times for counted pin loops with a ready FIFO and integer clock."""
from fractions import Fraction


def ticks(program):
    """One wrap, excluding initialization. Reject unsupported or data-dependent paths."""
    cfg = program.config
    start, end = divmod(cfg['WRAP'], 64)
    mask = 15 >> (cfg['EXECCTRL'] & 7)
    pc, count, total = start, {}, 0
    for _ in range(65536):
        if not start <= pc <= end:
            raise ValueError('branch leaves wrap')
        word = program.words[pc]
        op, arg = word >> 12, word & 255
        total += 1 + ((word >> 8) & mask)
        if op == 7 and arg>>5 in (1,2):
            count[(arg>>5)+1] = arg & 31
        elif op == 0 and arg>>6 in count:
            r = arg>>6
            if count[r]:
                count[r] -= 1
                pc = arg & 63
                continue
            del count[r]
        elif not ((op == 15 and arg == 0) or (op == 5 and arg == 160)
                  or (op in (3,4,7) and arg>>5 == 0)):
            raise ValueError(f'unbounded or unsupported instruction at {pc}')
        if pc == end:
            return total
        pc += 1
    raise ValueError('loop bound exceeded')


def budget(program, repeats, divider, arrival, burst, deadline, depth=4, hz=50_000_000):
    """Periodic arrivals. First dequeue occurs 1..divider clocks after first arrival.
    Track offered load until first backpressure. Deadline ends at service completion.
    """
    if any(type(v) is not int or v <= 0 for v in
           (repeats, divider, arrival, burst, deadline, depth, hz)):
        raise ValueError('positive integer inputs required')
    service = ticks(program)*repeats*divider
    growth = max(0, service-arrival)
    # Item i cannot enter until item i-depth has begun service.
    first = None
    if growth:
        first = depth + max(0, (depth*arrival-divider)//growth+1) + 1
    peak = divider + (burst-1)*growth + service
    return dict(service=service, rate=Fraction(hz,service), stable=service <= arrival,
                pressure=first, finish_bound=peak, safe=(first is None or burst<first) and peak<=deadline)
