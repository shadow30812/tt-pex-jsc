"""Opt-in USB deadline boundary check at the original 27 ns reference clock."""

import cocotb

from chip_timing import CLK_NS
from test import check_usb_dev


@cocotb.test(timeout_time=3, timeout_unit="ms")
@cocotb.parametrize(ticks=(155, 156))
async def usb_turnaround(dut, ticks):
    assert CLK_NS == 27, "the measured timer boundary uses the 27 ns clock"
    cycles = await check_usb_dev(dut, turnaround_ticks=ticks)
    dut._log.info(f"timer reload {ticks}: {cycles} cycles from EOP to reply")
    setup, *other = cycles
    assert setup == ticks + 30
    assert len(other) == 3 and all(2 * 5000 / 7.5 <= k * CLK_NS <= 5000 for k in other)
    assert (setup * CLK_NS <= 5000) == (ticks == 155)
