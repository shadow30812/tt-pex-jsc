"""Pin checks for the three unscored alternatives in the second draw."""
from pathlib import Path
import sys
from bench.diverse_check import check, edges


def swim(folder):
    for name, width in (("swim", 25), ("swim_nack", 250), ("swim_absent", 0)):
        raw = (folder / (name + ".bin")).read_bytes()
        times = edges(raw)
        assert raw[0] == raw[-1] == 1
        expected = [275*i + offset for i in range(5) for offset in (0, 250)]
        if width:
            expected.extend([1375, 1375+width])
        assert [t-times[0] for t in times] == expected
        print("PASS", name, "reply low cycles", width)


def rc6(raw):
    times = edges(raw)
    start = times[1]
    assert all((t-start) % 22220 == 0 for t in times[1:])
    assert times[-1] < start + 52*22220 and raw[-1] == 0
    halves = raw[start+11110:start+52*22220:22220]
    assert halves[:8] == bytes([1]*6 + [0]*2)
    assert halves[16:20] == bytes([1, 1, 0, 0])
    data = halves[8:16] + halves[20:]
    assert all(a != b for a, b in zip(data[::2], data[1::2]))
    assert int(''.join(map(str, data[::2])), 2) == 0x80511


def qi(raw):
    times = edges(raw)[1:]
    assert all((t-times[0]) % 12500 == 0 for t in times)
    ticks = [(t-times[0]) // 12500 for t in times]
    assert [i for i in ticks if not i % 2] == list(range(0, 97, 2))
    assert ticks[-1] == 96
    bits = [int(i in ticks) for i in range(1, 96, 2)]
    assert bits[:15] == [1]*15
    for start, byte in zip((15, 26, 37), (1, 85, 84)):
        frame = bits[start:start+11]
        assert frame[0] == 0 and frame[-1] == 1 and sum(frame[1:10]) % 2 == 1
        assert sum(v << i for i, v in enumerate(frame[1:9])) == byte


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    swim(folder)
    check(folder, {
        "ir_rc6": (rc6, "ir=0", ["Field: 0", "Toggle: 1", *"0000010100010001"]),
        "qi": (qi, "qi=0", ["Signal Strength: 85", "Checksum OK"]),
    })
    # The stock decoder emits all bits but can omit the byte summaries
    # when the final command bit runs into idle. Require an exact payload.
    annotations = (folder / "ir_rc6.txt").read_text().splitlines()
    data = [line.partition(": ")[2] for line in annotations]
    assert "".join(v for v in data if v in ("0", "1")) == "1100010000010100010001"
