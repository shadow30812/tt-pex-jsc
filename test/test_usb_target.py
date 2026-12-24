"""Check the USB low-speed device deadline at the candidate chip clock."""

import cocotb

from chip_timing import CLK_NS, CLK_PS
from test import check_usb_dev


@cocotb.test(timeout_time=3, timeout_unit="ms")
@cocotb.parametrize(late=(False, True))
async def usb_deadline(dut, late):
    # Measured worst EOP-to-timer and timer-to-drive overhead for these fixtures.
    limit = 5_000_000 // CLK_PS
    ticks = limit - {25000: 29, 24390: 8, 23000: 8, 22222: 8, 22000: 8, 21738: 8, 21276: 8, 20832: 8, 20000: 8}[CLK_PS] + int(late)
    setup, *other = await check_usb_dev(dut, turnaround_ticks=ticks)
    dut._log.info(f"timer {ticks}, replies {[setup, *other]} cycles at {CLK_NS} ns")
    assert max(setup, *other) == limit + int(late)
    assert (max(setup, *other) * CLK_PS > 5_000_000) == late
    assert len(other) == 3
    assert all(2 * 5000 / 7.5 <= k * CLK_NS for k in [setup, *other])
