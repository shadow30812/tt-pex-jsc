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
