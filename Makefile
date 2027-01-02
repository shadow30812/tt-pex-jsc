.PHONY: unseen-challenge unseen-rtl unseen-gates
export PYTHONPATH := $(CURDIR)/sw:$(CURDIR)/sw/tests
unseen-challenge:
	cd challenge/grader && sha256sum -c SHA256SUMS
	python3 challenge/replay.py
	python3 challenge/model.py $(ARGS)

unseen-rtl: unseen-challenge
	bash challenge/run.sh rtl

unseen-gates: unseen-challenge
	bash challenge/run.sh gate

.PHONY: wire-lab wire-challenge wire-gates
wire-lab:
	python3 wire/live/server.py

wire-challenge:
	cd draw && sha256sum -c SHA256SUMS
	cd wire/trial && sha256sum -c SHA256SUMS
	python3 draw/score.py
	python3 draw/verify.py
	python3 draw/concurrency/compare.py
	python3 fpga/draw/build.py | cmp - fpga/draw/evidence/images.json
	python3 fpga/draw/local.py
	python3 fpga/draw/check.py fpga/draw/evidence/results.jsonl
	python3 wire/verify.py

wire-gates: wire-challenge
	bash wire/fresh.sh

.PHONY: echo-challenge echo-full echo-gates
echo-challenge:
	python3 -c 'import sys; sys.exit(0 if __debug__ else "enable assertions")'
	sha256sum -c pebble/freeze.sha256 reed/freeze.sha256 pebble/first.sha256 reed/first.sha256
	python3 pebble/rebuild.py
	python3 pebble/grader/peer.py
	python3 pebble/grader/check.py
	python3 reed/grader/reedpeer.py
	python3 reed/grader/judge.py reed/reed.pex
	python3 reed/grader/archive.py
	python3 duel/tournament.py
	python3 duel/bound/check.py
	python3 duel/simple/check.py
	python3 fpga/translate/local.py
	python3 fpga/translate/replay.py
	python3 fpga/translate/slow.py

echo-full: echo-challenge
	python3 rates/survey.py --offline
	python3 wire/upsets.py
	python3 pebble/grader/check.py --sweep
	python3 fpga/translate/local.py --all
	python3 rates/survey.py

echo-gates: echo-challenge
	bash pebble/fresh.sh

.PHONY: judge judge-full
judge:
	sha256sum --quiet -c tally/freeze.sha256 tally/handin.sha256
	python3 tally/replay.py
	@set -eu; out=$$(mktemp -d); trap 'rm -rf "$$out"' EXIT; \
	MODEL_ONLY=1 bash allocate/replay.sh "$$out/new"; \
	PYTHONPATH=tools/placement python3 allocate/verify.py allocate/frame.json "$$out/new" allocate/records

judge-full: judge
	python3 tally/check.py
	python3 tally/model.py
	PYTHONPATH=tools/placement:sw:sw/tests python3 allocate/test_schedule.py
