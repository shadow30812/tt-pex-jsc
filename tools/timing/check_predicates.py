"""Exhaustively compare the proposed PEX predicates with the original arithmetic."""
from itertools import product


def autopush():
    cases = 0
    for count, encoded_n, encoded_thr in product(range(32), range(16), range(16)):
        n, threshold = encoded_n or 16, encoded_thr or 16
        original = min(16, count + n) >= threshold
        remaining = max(0, threshold - count)
        assert (n >= remaining) == original, (count, n, threshold)
        cases += 1
    return cases


def fifo(depth):
    cases = 0
    for level, push, push2, pop in product(range(depth + 1), *([range(2)] * 3)):
        full = level == depth
        first = push and not full
        take = pop and level != 0
        original = push2 and level + first - take < depth
        room = take or (not full and (level != depth - 1 or not first))
        assert (push2 and room) == original, (depth, level, push, push2, pop)
        cases += 1
    return cases


if __name__ == "__main__":
    print("Autopush cases passed", autopush())
    for d in (2, 4, 8):
        print("FIFO depth", d, "cases passed", fifo(d))
