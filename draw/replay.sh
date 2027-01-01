#!/usr/bin/env bash
# Run from repo root. Set MODELS and M6_NETLIST as in docs/v1.12.md.
set -euo pipefail
export DRAW_IMAGES=$(realpath "$1")
export DRAW_IDS=${2:-"1 2 3 4 5 6 7 8 9 10 11 12"}
export PEX_GRADER_MODULE=grade_draw GRADER="$PWD/draw"
out=$(mktemp -d)
echo "$out"
for mode in rtl gate; do
    bash challenge/sim.sh "$mode" /dev/null "$out/$mode"
done
cmp "$out/rtl/result.json" "$out/gate/result.json"
