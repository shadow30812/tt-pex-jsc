#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=${1:-$(mktemp -d)}
mkdir -p "$out"
out=$(realpath "$out")
yosys -V
lean --version
for block in clkdiv fifo; do
  yosys -q -p "read_verilog src/pex_$block.v; hierarchy -check -top pex_$block; proc; memory_map; opt_clean; techmap; simplemap; opt_clean; check -assert; write_json \"$out/$block.json\""
done
python3 formal/lean/extract.py "$out" > "$out/Proof.lean"
cat formal/lean/Properties.lean >> "$out/Proof.lean"
lean -s 131072 "$out/Proof.lean" | tee "$out/lean.log"
if grep -Eq 'sorryAx|declaration uses .sorry.' "$out/lean.log"; then exit 1; fi
test "$(grep -c 'depends on axioms:' "$out/lean.log")" -eq 6
