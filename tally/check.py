"""Independent Tally Four checker. All trace times are integer nanoseconds."""
MS = 1_000_000


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _times(edges, name, end):
    _require(type(edges) in (list, tuple), f"bad {name} trace")
    result = []
    for i, edge in enumerate(edges):
        _require(type(edge) in (list, tuple) and len(edge) == 2, f"bad {name} edge {i}")
        t, level = edge
        _require(type(t) is int and 0 <= t <= end, f"{name} time {i}")
        _require(not result or t > result[-1], f"{name} order {i}")
        _require(type(level) is int and level == i % 2, f"{name} level {i}")
        result.append(t)
    return result


def check(row):
    """Return the observed pulse count or raise ValueError for a failed record."""
    _require(type(row) is dict, "expected a record")
    word, end = row.get("word"), row.get("end")
    _require(type(word) is int and 0 <= word <= 255, "bad word")
    _require(type(end) is int and end >= 0, "bad observation end")
    req = _times(row.get("requests"), "REQUEST", end)
    _require(len(req) == 16 and req[0] >= 100 * MS, "request count or idle")
    origin = req[-2]
    _require(end - origin >= 240 * MS, "short observation")
    for i in range(8):
        t = req[2*i]
        if i:
            _require(41 * MS <= t - req[2*i-2] <= 49 * MS, f"cell spacing {i}")
        bit = (word >> (7-i)) & 1
        width = req[2*i+1] - t
        _require(abs(width - (5 + 20*bit)*MS) <= 4*MS, f"request bit {i}")

    reply = _times(row.get("edges"), "REPLY", end)
    occupied = word >> 4
    valid = (word & 15) == (15 ^ occupied)
    count = 5 - bin(occupied).count("1") if valid else 0
    _require(len(reply) == count*2, f"expected {count} reply pulses")
    if count:
        _require(50*MS <= reply[0] - origin <= 100*MS, "reply start")
        _require(reply[-1] - origin <= 210*MS, "reply deadline")
        for i, (a, b) in enumerate(zip(reply, reply[1:])):
            _require(8*MS <= b-a <= 12*MS, f"reply interval {i}")
    return len(reply) // 2


def _test():
    from copy import deepcopy

    def sample(word, count, start=50, interval=8):
        req = []
        t = 100*MS + 7
        for i, bit in enumerate(f"{word:08b}"):
            if i:
                t += (41 if i % 2 else 49)*MS
            width = (1 if i % 2 else 9) + 20*int(bit)
            req.extend([[t, 0], [t + width*MS, 1]])
        reply = [[t + (start + interval*i)*MS, i % 2] for i in range(count*2)]
        return dict(word=word, requests=req, edges=reply, end=t+240*MS)

    for word in range(256):
        bits = f"{word:08b}"
        count = 1 + bits[:4].count("0") if all(a != b for a,b in zip(bits, bits[4:])) else 0
        for start, interval in [(50, 8), (100, 12)]:
            _require(check(sample(word, count, start, interval)) == count, "positive test")

    def reject(row):
        try:
            check(row)
        except ValueError:
            return
        raise AssertionError(f"unexpected pass: {row!r}")

    good = sample(0xA5, 3)
    for key in good:
        bad = deepcopy(good)
        del bad[key]
        reject(bad)
    for key, value in [('word', True), ('word', 256), ('word', 0x5A),
                       ('end', good['end']-1), ('edges', None), ('requests', [])]:
        reject(dict(good, **{key:value}))
    for name in ('requests', 'edges'):
        for edge in ([0], [None, 0], [1, 1], [-1, 0], [good['end']+1, 0], [1, False]):
            bad = deepcopy(good)
            bad[name][0] = edge
            reject(bad)
    for name, index, delta in [('requests', 0, -8), ('requests', 1, 1),
                               ('requests', 2, -1), ('requests', 3, -1),
                               ('edges', 0, -1), ('edges', 1, -1), ('edges', 2, -1)]:
        bad = deepcopy(good)
        bad[name][index][0] += delta
        reject(bad)
    for args in [(0xA7, 1), (0xA5, 0), (0xA5, 4), (0xF0, 1, 101),
                 (0x0F, 5, 100, 13), (0xA5, 3, 60, 13)]:
        reject(sample(*args))
    reject(dict(good, edges=good['edges'][:-1]))
    reject(dict(good, edges=good['edges'] + [[good['end'], 0]]))
    print("Tally Four self-tests passed")


if __name__ == "__main__":
    _test()
