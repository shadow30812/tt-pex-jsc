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
