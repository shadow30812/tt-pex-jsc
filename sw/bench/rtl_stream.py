"""Send host-framed streams over the real SPI port and decode G0."""
import os
import sys
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, Timer, ValueChange
from cocotb.utils import get_sim_time

from chip_timing import CLK_PS, FCLK_HZ, tick_divider
from test import Pex, reset
from host.pex_stream import STREAMS, words
from bench.stream_pins import check

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from helpers import firmware


@cocotb.test(timeout_time=100, timeout_unit="ms")
@cocotb.parametrize(name=list(STREAMS))
async def stream(dut, name):
    await reset(dut)
    pex = Pex(dut)
    program = firmware("pin_stream")
    rate, levels = STREAMS[name]
    payload = words(levels)
    await pex.load(0, program.words)
    await pex.configure(0, dict(program.config, **tick_divider(rate*4)))
    await pex.enable(1)
    await pex.set_owner(0, 2)
    await pex.push(0, payload[:4])
    edges = []

    async def receiver():
        while True:
            await ValueChange(dut.sda)
            assert int(dut.uio_oe.value) == 1
            edges.append((int(get_sim_time("ps")) // CLK_PS, int(dut.sda.value)))

    monitor = cocotb.start_soon(receiver())
    start = int(get_sim_time("ps")) // CLK_PS
    idle = int(dut.sda.value)
    await pex.run(0)
    if len(payload) > 4:
        await pex.send(0, payload[4:])
    await Timer(round((len(levels)+3)*1e12/rate), unit="ps")
    await ClockCycles(dut.clk, 2)
    monitor.cancel()
    end = int(get_sim_time("ps")) // CLK_PS
    check(name, edges, FCLK_HZ, end)
    folder = os.environ.get("PEX_STREAM_CAPTURES")
    if folder and name in {"midi", "modbus", "rc5", "dali"}:
        assert FCLK_HZ == 50_000_000 and idle == 1
        path = Path(folder) / (name + ".bin")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as capture:
            for tick, value in edges + [(end, None)]:
                capture.write(bytes([idle]) * (tick - start))
                start, idle = tick, value
