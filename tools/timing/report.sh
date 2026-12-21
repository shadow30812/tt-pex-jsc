#!/bin/bash
# Summarize an extracted Tiny Tapeout GDS_logs artifact, including failed runs.
set -eu
shopt -s nullglob
dirs=("$1"/runs/*)
[ "${#dirs[@]}" -eq 1 ]
run=${dirs[0]}
ls "$run"
if [ -f "$run/pdk.json" ]; then cat "$run/pdk.json"; fi
if [ -f "$run/error.log" ]; then tail -30 "$run/error.log"; fi
if [ -f "$run/flow.log" ]; then tail -35 "$run/flow.log"; fi
if [ ! -f "$run/resolved.json" ]; then find "$run" -name summary.rpt; exit 1; fi
grep -E '"(EXTRA_EXCLUDED_CELLS|CLOCK_PERIOD|SYNTH_STRATEGY|SYNTH_ABC_BUFFERING|MAX_FANOUT_CONSTRAINT|PL_TARGET_DENSITY_PCT|PL_TIMING_DRIVEN|PL_ROUTABILITY_DRIVEN|DESIGN_REPAIR_REMOVE_BUFFERS|RUN_POST_GRT.*|.*SLACK_MARGIN)"' "$run/resolved.json"
grep -h -m1 '_PNR_EXCLUDED_CELLS' "$run"/*-openroad-repairdesignpostgpl/_env*.tcl | head -2
for f in "$run"/*-yosys-synthesis/*.abc; do cat "$f"; done
for f in "$run"/*-openroad-{globalplacement,repairdesign*,resizertiming*,globalrouting}/*.log; do
    echo "$f"
    grep -Ei 'removed .*buffer|inserted .*buffer|resized .*instance|timing.driven|repair_(design|timing)|overflow|slack margin' "$f" | tail -12
done
for f in "$run"/*-openroad-stapostpnr/summary.rpt; do
    cat "$f"
    for path in "${f%/*}"/nom_slow*/max.rpt; do
        sed -n '1,/slack (/p' "$path" | head -100
    done
    for c in "${f%/*}"/nom_*; do
        echo "${c##*/}"
        for r in max min; do
            grep -m2 -E '^(Startpoint|Endpoint):' "$c/$r.rpt"
        done
        grep -iE 'unconstrained|no clock|missing.*delay' "$c/checks.rpt" | head -10
    done
done
if [ -f "$run/final/metrics.json" ]; then
    grep -E '"(design__instance__area__(stdcell|macros)|design__instance__utilization|power__total|design__max_.*violation__count__corner:.*|timing__.*__tns|.*unconstrained.*)"' "$run/final/metrics.json"
    python3 "$(dirname "$0")/pex_timing.py" "$1"
else
    for state in "$run"/*-openroad-stapostpnr/state_out.json; do
        python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1]))["metrics"]))' "$state" > "$run/sta-metrics.json"
        python3 "$(dirname "$0")/pex_timing.py" "$1"
    done
fi
