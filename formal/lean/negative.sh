#!/usr/bin/env bash
# Both mutated designs must elaborate and each must give a counterexample.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=${1:-$(mktemp -d)}
mkdir -p "$out/src"
out=$(realpath "$out")
python3 - "$out/src" <<'PY'
from pathlib import Path
import sys
for block, before, after in [
    ("clkdiv", "15'd0, sum[8]", "15'd0, ~sum[8]"),
    ("fifo", "mem[wa2]         <= din2", "mem[wa2]         <= (!rst && !flush && do_push) ? din : din2"),
]:
    name = f"pex_{block}.v"
    text = (Path("src") / name).read_text()
    if text.count(before) != 1:
        raise ValueError("mutation site changed")
    (Path(sys.argv[1]) / name).write_text(text.replace(before, after))
PY
for block in clkdiv fifo; do
  yosys -q -p "read_verilog \"$out/src/pex_$block.v\"; hierarchy -check -top pex_$block; proc; memory_map; opt_clean; techmap; simplemap; opt_clean; check -assert; write_json \"$out/$block.json\""
done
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
if sorted(failed) != ["divider_matches", "fifo_matches"]:
    raise SystemExit(f"unexpected failures: {failed}")
print("Both changed RTL blocks have Lean counterexamples.")
PY
