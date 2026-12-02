"""One CAN 2.0A frame for the tour's waveform, from the reference model (sw/tests/can_ref.py).

  python3 tour/tools/can_wave.py > tour/can_frame.json

bits: bus levels SOF to end of frame (0 dominant); stuff: indexes of the inserted stuff bits;
fields: [name, first bus bit, last bus bit]."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../sw/tests"))
import can_ref as C  # noqa: E402

IDENT, DATA = 0x123, b"PEX"
raw = C.with_crc(IDENT, DATA)
names = ([("SOF", 1), ("identifier 0x123", 11), ("RTR", 1), ("IDE", 1), ("r0", 1), ("DLC = 3", 4)]
         + [(f"data '{chr(b)}'", 8) for b in DATA] + [(f"CRC-15 {C.crc15(C.frame_bits(IDENT, DATA)):#06x}", 15)])
bits, stuff, owner, run, last = [], [], [], 0, None
k = 0
for b in raw:                                  # stuff by hand to remember where the extras went
    bits.append(b)
    owner.append(k)
    k += 1
    run = run + 1 if b == last else 1
    last = b
    if run == 5:
        stuff.append(len(bits))
        bits.append(1 - b)
        owner.append(k - 1)
        run, last = 1, 1 - b
assert bits == C.stuff(raw)
fields, i = [], 0
for name, n in names:
    idx = [j for j, o in enumerate(owner) if i <= o < i + n]
    fields.append([name, idx[0], idx[-1]])
    i += n
start = len(bits)
bits += [1, 1, 1] + [1] * 7
fields += [["CRC delim", start, start], ["ACK", start + 1, start + 1],
           ["ACK delim", start + 2, start + 2], ["end of frame", start + 3, start + 9]]
assert bits == C.wire_bits(IDENT, DATA) and C.decode(bits) == (IDENT, DATA)
json.dump({"ident": IDENT, "data": DATA.decode(), "bits": bits, "stuff": stuff, "fields": fields},
          sys.stdout)
print(f"{len(bits)} bus bits, {len(stuff)} stuff bits", file=sys.stderr)
