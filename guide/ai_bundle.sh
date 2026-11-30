#!/usr/bin/env bash
# ai_bundle.sh -- pack project files into one text file to upload to an AI assistant
# (guide/11_ai_assistant.md). Run from the repo root:
#
#   bash guide/ai_bundle.sh core            # handoff, spec, guide index: always start with this
#   bash guide/ai_bundle.sh rtl             # src/*.v, src/config.json, info.yaml
#   bash guide/ai_bundle.sh model           # sw/ (model, assembler, firmware, model tests)
#   bash guide/ai_bundle.sh tests           # test/ benches (chip, lockstep, unit) and formal/
#   bash guide/ai_bundle.sh guide           # every guide page
#   bash guide/ai_bundle.sh all             # all of the above (fits a 1M-token context)
#   bash guide/ai_bundle.sh files a.v b.py  # exactly the files named
#
# Output: ai_bundle/<topic>.txt (git-ignored). Each file is wrapped in
# "===== FILE: path =====" lines so the assistant can tell them apart.
set -euo pipefail
cd "$(dirname "$0")/.."
topic=${1:-core}
shift || true
out_dir=ai_bundle
mkdir -p "$out_dir"
out="$out_dir/$topic.txt"

case "$topic" in
  core)  files=(guide/09_handoff.md guide/11_ai_assistant.md guide/README.md README.md docs/isa.md
                docs/regs.md docs/spec_questions.md info.yaml) ;;
  rtl)   files=(src/*.v src/config.json info.yaml) ;;
  model) files=(sw/README.md sw/pexsim/*.py sw/pexasm/*.py sw/regs/*.py sw/firmware/*.pex
                sw/firmware/*_config.py sw/tests/*.py) ;;
  tests) files=(test/README.md test/Makefile test/tb.v test/*.py test/lockstep/*.py test/unit/*.py
                test/unit/*.v formal/*.sby formal/*.sv) ;;
  guide) files=(guide/*.md) ;;
  all)   files=(guide/*.md README.md docs/*.md docs/*.yaml info.yaml src/*.v src/config.json
                sw/README.md sw/pexsim/*.py sw/pexasm/*.py sw/regs/*.py sw/firmware/*.pex
                sw/firmware/*_config.py sw/tests/*.py test/README.md test/Makefile test/tb.v
                test/*.py test/lockstep/*.py test/unit/*.py test/unit/*.v formal/*.sby formal/*.sv
                .github/workflows/*.yaml) ;;
  files) files=("$@") ;;
  *) echo "unknown topic '$topic' (core rtl model tests guide all files)" >&2; exit 1 ;;
esac

{
  echo "PEX project bundle '$topic', commit $(git rev-parse --short HEAD) on branch $(git branch --show-current), made $(date -u +%Y-%m-%dT%H:%MZ)"
  echo "Uncommitted changes: $(git status --short | wc -l) file(s)"
  for f in "${files[@]}"; do
    [ -f "$f" ] || continue
    echo
    echo "===== FILE: $f ====="
    cat "$f"
    echo "===== END: $f ====="
  done
} > "$out"
echo "wrote $out ($(wc -c < "$out") bytes, about $(( $(wc -c < "$out") / 4 )) tokens)"
