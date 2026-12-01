"""Summarise a Verilator coverage.dat: line (incl. branch) and toggle points hit, per src file.
python test/coverage/summarize.py test/coverage/chip_ff.dat [more.dat ...] (merged)."""
import collections
import re
import sys

hits = {}
for path in sys.argv[1:]:
    for line in open(path, errors="replace"):
        if not line.startswith("C '"):
            continue
        key, cnt = line[3:].rsplit("' ", 1)
        key = key.replace("/test/../src/", "/src/")      # chip and lockstep builds spell it differently
        hits[key] = hits.get(key, 0) + int(cnt)
tot = collections.defaultdict(lambda: [0, 0, 0, 0])
for key, cnt in hits.items():
    f = dict(re.findall(r"\x01(\w+)\x02([^\x01]*)", "\x01" + key))
    src = f.get("f", "")
    if "/src/" not in src or src.endswith("sram_bb.v"):
        continue
    kind = 2 if f.get("page", "").startswith("v_toggle") else 0
    name = src.split("/src/")[1]
    tot[name][kind] += 1
    tot[name][kind + 1] += cnt > 0
print("| File | Line/branch points hit | Toggle points hit |\n|---|---|---|")
T = [0, 0, 0, 0]
for name in sorted(tot):
    t = tot[name]
    T = [a + b for a, b in zip(T, t)]
    print(f"| `{name}` | {t[1]}/{t[0]} ({100 * t[1] / max(1, t[0]):.0f} %) | "
          f"{t[3]}/{t[2]} ({100 * t[3] / max(1, t[2]):.0f} %) |")
print(f"| **all** | {T[1]}/{T[0]} ({100 * T[1] / T[0]:.1f} %) | {T[3]}/{T[2]} ({100 * T[3] / T[2]:.1f} %) |")
