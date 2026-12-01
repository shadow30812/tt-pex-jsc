"""pytest driver for the random lockstep bench.

    cd test/lockstep && ../../pex/bin/python -m pytest -q             # 4 random seeds
    SEEDS=10 CYCLES=20000 ../../pex/bin/python -m pytest -q          # longer
    SEED=1234 ../../pex/bin/python -m pytest -q -k one               # replay one seed
    ../../pex/bin/python -m pytest -q -k directed                     # directed scenarios
"""
import os
import pathlib
import random

import pytest
from cocotb_tools.runner import get_runner

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parents[1] / "src"
SOURCES = ["tt_um_shadow30812_pex.v", "pex_reset_sync.v", "pex_host_spi.v", "pex_csr.v",
           "pex_engine.v", "pex_imem.v", "pex_fifo.v", "pex_clkdiv.v", "pex_crc.v", "pex_pins.v",
           "pex_codec.v"]
# PEX_SRAM=1: IMEM in the IHP SRAM macro (behavioural model) instead of flip-flops
SRAM = os.environ.get("PEX_SRAM") == "1"
IP = HERE.parent / "ip" / "ihp_sram"
# PEX_CODEC=1: line codec built into every engine (isa.md 13); programs use it (progs.py)
CODEC = os.environ.get("PEX_CODEC") == "1"
# PEX_CODEC1=1: codec in engine 1 only, no CRC unit in engine 1 (the area-limited variant)
CODEC1 = os.environ.get("PEX_CODEC1") == "1"
# PEX_COVERAGE=<dir>: build with Verilator (>= 5.036) and write line/toggle coverage there,
# one file per seed (summarise with test/coverage/summarize.py)
COVERAGE = os.environ.get("PEX_COVERAGE")
BUILD = HERE / ("sim_build" + ("_sram" if SRAM else "") + ("_codec1" if CODEC1 else "_codec" if CODEC else "")
                + ("_cov" if COVERAGE else ""))


def build():
    runner = get_runner("verilator" if COVERAGE else "icarus")
    extra = [IP / "RM_IHPSG13_1P_64x16_c2.v", IP / "RM_IHPSG13_1P_core_behavioral.v"] if SRAM else []
    args = (["--timing", "--coverage-line", "--coverage-toggle", "-Wno-fatal", "-Wno-lint", "-Wno-style"]
            if COVERAGE else ["-g2012"])
    runner.build(sources=[SRC / s for s in SOURCES] + extra + [HERE.parent / "tb.v"], hdl_toplevel="tb",
                 build_dir=BUILD, timescale=("1ns", "1ps"), build_args=args,
                 defines={**({"PEX_SRAM": 1, "FUNCTIONAL": 1} if SRAM else {}),
                          **({"PEX_CODEC1": 1} if CODEC1 else {"PEX_CODEC": 1} if CODEC else {})})
    return runner


def run_seed(seed, cycles=None, module="lockstep"):
    runner = build()
    xml = runner.test(hdl_toplevel="tb", test_module=module, test_dir=HERE, build_dir=BUILD,
                      results_xml=str(BUILD / f"results_{seed}.xml"),
                      plusargs=[f"+verilator+coverage+file+{COVERAGE}/lockstep_{seed}.dat"] if COVERAGE else [],
                      extra_env={"SEED": str(seed), "CYCLES": str(cycles or os.environ.get("CYCLES", "6000")),
                                 "PEX_CODEC": "1" if CODEC else "", "PEX_CODEC1": "1" if CODEC1 else ""})
    from cocotb_tools.check_results import get_results
    _, fails = get_results(xml)
    assert fails == 0, f"lockstep mismatch, replay with SEED={seed}"


def test_directed():
    """directed.py: CRC presets, timer status, irq clear, push threshold, SET trap, single step,
    CRC instructions trapping on an engine without a CRC unit (CODEC1 builds)"""
    run_seed("directed", module="directed")


SEEDS = [random.randrange(2**32) for _ in range(int(os.environ.get("SEEDS", "4")))]
# seeds that once found a problem, run every time (docs/tests.md "What lockstep has found")
# (seed, cycles): 700996577 needs 20000 cycles to reach its barrier; 2974239515 and 1115662597
# a host TXFIFO write in the same cycle as a chain push (volume run 2); 530883849 a CRC width
# change without init (volume run 3)
REGRESSION = [(7, None), (113, None), (201, None), (700996577, 20000),
              (2974239515, 20000), (1115662597, 20000), (530883849, 20000),
              (4271486750, 20000), (4166433136, 20000)]


@pytest.mark.parametrize("seed,cycles", REGRESSION)
def test_regression(seed, cycles):
    run_seed(seed, cycles)


@pytest.mark.parametrize("seed", SEEDS)
def test_random(seed):
    run_seed(seed)


@pytest.mark.skipif(not os.environ.get("SEED"), reason="set SEED to replay")
def test_one():
    run_seed(int(os.environ["SEED"]))
