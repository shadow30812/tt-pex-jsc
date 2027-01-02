#!/usr/bin/env bash
# Run from repository root, with models as for challenge/sim.sh.
set -euo pipefail
export PYTHONPATH=$PWD/sw:$PWD/sw/tests
export GRADER="$PWD/wire:$PWD/challenge/grader" PEX_GRADER_MODULE=grade_wire
base=${WIRE_OUT:-$(mktemp -d)}
echo "$base"
for id in "${@:-01 02 03 04 05}"; do
    for number in $id; do
        export DECLARATION="$PWD/wire/trial/$number.json"
        dir=$base/$number
        python3 -m partition "$DECLARATION" "$dir"
        export TARGET="$dir/e0.pex"
        cmp "$TARGET" challenge/packet/controller.pex
        for mode in rtl gate; do
            bash challenge/sim.sh "$mode" "$dir/e1.pex" "$dir/$mode"
        done
        cmp "$dir/rtl/result.json" "$dir/gate/result.json"
    done
done
