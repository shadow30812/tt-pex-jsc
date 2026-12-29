"""Sample the simulated pads during existing end-to-end tests, one byte per clock."""
import os
from pathlib import Path

import cocotb
from cocotb.triggers import ReadOnly, RisingEdge, First, ValueChange, Event, ClockCycles
from cocotb.utils import get_sim_time
import test
from chip_timing import CLK_PS
from bench import rtl_examples, rtl_extra_pins

# Bit zero first. SDA and SCL include the external responder and pull-ups.
CASES = {
    "uart": (test.test_project, "g13"),
    "spi": (test.test_spi_controller, "g14 g15 g16 g8"),
    "i2c": (test.test_i2c_write, "scl sda"),
    "usb": (test.test_usb_dev, "uio_drv"),
    "can": (test.test_can, "sda"),
    "ws2812": (test.test_ws2812, "g14"),
    "jtag": (rtl_extra_pins.jtag_idcode, "g14 g8 g15 g13"),
    "ps2": (rtl_extra_pins.keyboard, "g8 g9"),
}
for example in ("onewire", "swd", "mdio", "i2s", "lin", "dmx512", "cec"):
    CASES[example] = (rtl_examples.demo, "sda scl uio_out" if example == "i2s" else "sda scl")


async def observe(dut, signals, changes, stop):
    await RisingEdge(dut.rst_n)
    while not stop.is_set():
        await ReadOnly()
        value = 0
        for bit, signal in enumerate(signals):
            sample = int(signal.value)
            if signal is dut.uio_drv:
                sample = (sample >> 2) & 3
            elif signal is dut.uio_out:
                sample = (sample >> 2) & 1
            value |= sample << bit
        changes.append((int(get_sim_time("ps")), value))
        await First(stop.wait(), *(ValueChange(s) for s in signals))


@cocotb.test(timeout_time=120, timeout_unit="ms")
@cocotb.parametrize(name=list(CASES))
async def capture(dut, name):
    assert CLK_PS in (20000, 20832)
    case, pins = CASES[name]
    args = (name,) if case is rtl_examples.demo else (False,) if name == "ps2" else ()
    await record(dut, name, case, pins, args)


async def record(dut, name, case, pins, args):
    changes = []
    stop = Event()
    task = cocotb.start_soon(observe(dut, [getattr(dut, p) for p in pins.split()], changes, stop))
    await getattr(case, 'func', case)(dut, *args)
    # LIN 2.x decoder finalizes the checksum after two idle UART frames.
    # CEC needs two bit periods after ACK release before labeling it.
    await ClockCycles(dut.clk, {"lin": 60000, "cec": 120000}.get(name, 96))
    stop.set()
    await task
    assert len(changes) > 2
    # Sample at the midpoint of each clock. Preserve the real idle intervals.
    start = changes[0][0]
    samples = bytearray()
    for (t, level), (end, _) in zip(changes, changes[1:] + [(int(get_sim_time("ps")), 0)]):
        n = (end - start + CLK_PS // 2) // CLK_PS
        samples.extend(bytes([level]) * (n - len(samples)))
    if name == "dmx512":
        # The decoder treats either polarity held >88 us as BREAK.
        # Limit pre-trigger idle to 10 us, preserving the entire actual break.
        trigger = next(i for i, sample in enumerate(samples) if not sample & 1)
        samples = samples[max(0, trigger - 10_000_000 // CLK_PS):]
    out = Path(os.environ["PEX_CAPTURES"])
    out.mkdir(exist_ok=True, parents=True)
    (out / (name + ".bin")).write_bytes(samples)
    (out / (name + ".hz")).write_text(str(round(1e12 / CLK_PS)) + "\n")
