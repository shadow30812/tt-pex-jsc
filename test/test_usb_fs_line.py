"""Preloaded USB full-speed line coding only. No enumeration or device transactions."""
import cocotb

from chip_timing import CLK_PS
from test import check_usb_line


@cocotb.test()
async def usb_fs_line(dut):
    assert CLK_PS == 20832
    await check_usb_line(dut, full_speed=True)
