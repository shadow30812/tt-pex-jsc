"""50 MHz G0, G1, G2 and G8 captures for the peripheral tests."""
import cocotb
from chip_timing import CLK_PS
from bench import rtl_clocked as bus, rtl_peripherals as devices
from bench.sigrok_capture import record

CASES = {
    "nes_pad": (devices.nes_pad, ()),
    "hx711": (devices.hx711, ()),
    "flash_id": (devices.read_device, ("flash_id",)),
    "sd_idle": (devices.read_device, ("sd_idle",)),
    "max7219": (devices.display, ("max7219",)),
    "tlc5947": (devices.display, ("tlc5947",)),
    "microwire": (bus.microwire, ()),
}


@cocotb.test(timeout_time=4, timeout_unit="ms")
@cocotb.parametrize(name=list(CASES))
async def capture(dut, name):
    assert CLK_PS == 20000
    case, args = CASES[name]
    await record(dut, name, case, "sda scl uio_out g8", args)
