"""L1 unit tests: one cocotb bench per block, driven from pytest.

    cd test/unit && ../../pex/bin/python -m pytest -q          # all blocks
    SEED=123 ../../pex/bin/python -m pytest -q -k fifo         # one block, fixed seed

Each bench compares the RTL cycle by cycle against a small Python reference of the
relevant isa.md / regs.yaml section. Build products go to test/unit/sim_build/.
"""
import os
import pathlib

import pytest
from cocotb_tools.runner import get_runner

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent.parent / "src"


def run(toplevel, sources, module, parameters=None, extra=(), defines=None):
    params = parameters or {}
    tag = toplevel + "".join(f"_{k}{v}" for k, v in sorted(params.items())).replace('"', "")
    runner = get_runner("icarus")
    runner.build(sources=[SRC / s for s in sources] + [HERE / s for s in extra],
                 hdl_toplevel=toplevel, parameters=params,
                 build_dir=HERE / "sim_build" / tag, timescale=("1ns", "1ps"),
                 build_args=["-g2012"], defines=defines or {}, always=True)
    xml = runner.test(hdl_toplevel=toplevel, test_module=module, test_dir=HERE,
                      build_dir=HERE / "sim_build" / tag, results_xml=str(HERE / "sim_build" / tag / "results.xml"),
                      extra_env={"SEED": os.environ.get("SEED", "")})
    from cocotb_tools.check_results import get_results
    _, fails = get_results(xml)
    assert fails == 0


@pytest.mark.parametrize("depth", [2, 4, 8])
def test_fifo(depth):
    run("pex_fifo", ["pex_fifo.v"], "unit_fifo", {"DEPTH": depth})


def test_clkdiv():
    run("pex_clkdiv", ["pex_clkdiv.v"], "unit_clkdiv")


def test_pins():
    run("pex_pins", ["pex_pins.v"], "unit_pins", {"N_ENG": 2})


def test_host_spi():
    run("tb_host_spi", ["pex_host_spi.v", "pex_fifo.v"], "unit_host_spi",
        extra=["tb_host_spi.v"])


def test_csr():
    run("pex_csr", ["pex_csr.v"], "unit_csr", {"N_ENG": 2})


IHP_SRAM = ["../ip/ihp_sram/RM_IHPSG13_1P_64x16_c2.v", "../ip/ihp_sram/RM_IHPSG13_1P_core_behavioral.v"]


@pytest.mark.parametrize("impl", ["FF", "SRAM"])
@pytest.mark.parametrize("depth", [64, 32])
def test_imem(impl, depth):
    sram = impl == "SRAM"
    run("pex_imem", ["pex_imem.v"], "unit_imem", {"DEPTH": depth, "IMPL": f'"{impl}"'},
        extra=IHP_SRAM if sram else (), defines={"FUNCTIONAL": 1} if sram else None)
