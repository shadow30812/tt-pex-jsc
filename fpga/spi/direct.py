"""Check five separately triggered raw mode-0 CSV windows and UART readbacks."""
import csv
import json
from pathlib import Path
import sys


def decode(rows, expected):
    previous = None
    bits = []
    selects = 0
    for row in rows:
        t, cs, clk, mosi, miso = map(int, row)
        if any(v not in (0, 1) for v in (cs, clk, mosi, miso)):
            raise ValueError("non-binary channel")
        if previous is None:
            first = t
            if cs != 1 or clk:
                raise ValueError("capture must start deselected and clock low")
        else:
            old_t, old_cs, old_clk, old_do, old_di = previous
            if not 0 < t - old_t <= 10000:
                raise ValueError("timestamps must increase with gaps no larger than 10 us")
            if cs != old_cs:
                if clk or old_clk:
                    raise ValueError("clock active at select transition")
                if not cs:
                    selects += 1
                elif len(bits) != 32:
                    raise ValueError("short or long transaction")
            if cs and clk:
                raise ValueError("clock high while deselected")
            if not old_clk and clk:
                pair = (old_do, mosi) if len(bits) < 8 else (old_di, miso)
                if pair[0] != pair[1]:
                    raise ValueError("ambiguous data edge")
                bits.append(str(pair[1]))
        previous = t, cs, clk, mosi, miso
    if previous is None or not cs or clk or t - first < 65000000:
        raise ValueError("missing idle boundary or short window")
    if selects != int(expected) or (expected and int(''.join(bits), 2) != 0x9f010219):
        raise ValueError("unexpected select count, opcode or device ID")
    return "010219" if expected else ""


def check(folder):
    records = (folder / "results.jsonl").read_text().splitlines()
    for index, (line, command) in enumerate(zip(records, (159, 0, 159, 255, 159), strict=True)):
        record = json.loads(line)
        with (folder / f"{index}.csv").open(newline="") as f:
            rows = csv.reader(f)
            if next(rows) != ["time_ns", "cs_n", "sck", "mosi", "miso"]:
                raise ValueError("expected raw, evenly sampled four-channel CSV")
            result = decode(rows, command == 159)
        if record["request"] != command or record["uart"] != result:
            raise ValueError(f"UART mismatch in window {index}")
    print("Five windows match the supplied UART records. Verify probe provenance separately.")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
