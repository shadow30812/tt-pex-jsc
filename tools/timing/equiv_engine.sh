#!/bin/bash
# Run from the repo root. Compare both engine configurations against a git revision.
set -eu
gold=$(mktemp -d)
trap 'rm -f "$gold/pex_engine.v"; rmdir "$gold"' EXIT
git show "${1:?provide the reference commit}:src/pex_engine.v" > "$gold/pex_engine.v"
for engine in 0 1; do
    params="chparam -set ENG $engine -set HAS_CRC $((1-engine)) -set HAS_CODEC $engine pex_engine"
    yosys -Q -p "
        read_verilog -sv $gold/pex_engine.v
        $params
        proc; opt_clean
        rename pex_engine gold
        read_verilog -sv src/pex_engine.v
        $params
        proc; opt_clean
        rename pex_engine gate
        equiv_make gold gate equiv
        hierarchy -top equiv
        equiv_simple -seq 1
        equiv_induct -seq 2
        equiv_status -assert
    "
done
