#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=${1:-$(mktemp -d)}
mkdir -p "$out"
out=$(realpath "$out")
yosys -V
lean --version
bash formal/lean/lower.sh src "$out"
python3 formal/lean/extract.py "$out" > "$out/Proof.lean"
cat formal/lean/Properties.lean formal/lean/Placement.lean formal/lean/Wire.lean >> "$out/Proof.lean"
lean -s 131072 "$out/Proof.lean" | tee "$out/lean.log"
if grep -Eq 'sorryAx|declaration uses .sorry.' "$out/lean.log"; then exit 1; fi
test "$(grep -c 'depends on axioms:' "$out/lean.log")" -eq 22
