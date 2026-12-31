#!/usr/bin/env bash
# Demand counterexamples for every injected fault, never just a compiler error.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=${1:-$(mktemp -d)}
mkdir -p "$out/src"
out=$(realpath "$out")
python3 - "$out/src" <<'PY'
from pathlib import Path
import sys
sources = {}
for block, before, after in [
    ("crc", "r[width_m1] ^ bit_in", "r[width_m1] ^ ~bit_in"),
    ("crc", "feed_bits & fmask", "(feed_bits ^ 16'd1) & fmask"),
    ("pins", "== 3'd2 + e[2:0]", "== 3'd3 - e[2:0]"),
    ("engine", "sync_arr & running", "sync_arr | running"),
    ("tt_um_shadow30812_pex", "arrived[k] &&", "arrived[k] ||"),
    ("clkdiv", "15'd0, sum[8]", "15'd0, ~sum[8]"),
    ("fifo", "mem[wa2]         <= din2", "mem[wa2]         <= (!rst && !flush && do_push) ? din : din2"),
]:
    name = block + ".v" if block.startswith("tt_") else f"pex_{block}.v"
    text = sources.get(name, (Path("src") / name).read_text())
    if text.count(before) != 1:
        raise ValueError("mutation site changed")
    sources[name] = text.replace(before, after)
for name, text in sources.items():
    (Path(sys.argv[1]) / name).write_text(text)
PY
bash formal/lean/lower.sh "$out/src" "$out"
python3 formal/lean/extract.py "$out" > "$out/Mutants.lean"
cat formal/lean/Properties.lean >> "$out/Mutants.lean"
if lean -s 131072 "$out/Mutants.lean" > "$out/mutants.log" 2>&1; then
  echo "Mutations went undetected" >&2
  exit 1
fi
python3 - "$out" <<'PY'
from pathlib import Path
import re
import sys
out = Path(sys.argv[1])
source = (out / "Mutants.lean").read_text().splitlines()
errors = [line for line in (out / "mutants.log").read_text().splitlines() if "error:" in line]
failed = []
for line in errors:
    match = re.search(r"Mutants\.lean:(\d+):\d+: error: The prover found a counterexample", line)
    if not match:
        raise SystemExit(line)
    decl = next(s for s in reversed(source[:int(match[1])]) if s.startswith("theorem "))
    failed.append(decl.split()[1])
expected = ["barrier_matches", "crc_matches", "divider_matches", "fifo_matches",
            "pins_match", "queue_matches", "sync0_matches", "sync1_matches"]
if sorted(failed) != expected:
    raise SystemExit(f"unexpected failures: {failed}")
print("All seven injected faults have Lean counterexamples.")
PY
