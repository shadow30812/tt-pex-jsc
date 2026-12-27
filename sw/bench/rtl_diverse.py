"""Host framing for the three selected transactions on the 50 MHz part."""
import cocotb
from cocotb.triggers import ClockCycles
from chip_timing import CLK_PS, tick_divider
from bench.rtl_clocked import prepare
from bench.sigrok_capture import record
import zlib


def pd_words():
    codes = [30, 9, 20, 21, 10, 11, 14, 15, 18, 19, 22, 23, 26, 27, 28, 29]
    header = bytes.fromhex("4100")
    packet = header + zlib.crc32(header).to_bytes(4, "little")
    symbols = [24, 24, 24, 17]
    for byte in packet:
        symbols.extend([codes[byte & 15], codes[byte >> 4]])
    symbols.append(13)
    data = sum(symbol << (5*i) for i, symbol in enumerate(symbols))
    return [0xAAAA]*4 + [(data >> i) & 65535 for i in range(0, 85, 16)]


def tag_words():
    frame = 511
    parity = 0
    for digit in range(1, 11):
        parity ^= digit
        frame = frame << 5 | digit << 1 | (digit.bit_count() & 1)
    frame = frame << 5 | parity << 1
    return [(frame >> i) & 65535 for i in (48, 32, 16, 0)]


async def transmit(dut, name):
    if name == "usb_power_delivery":
        words = pd_words()
        pex = await prepare(dut, "pd_crc", 1, 10, words[:4])
        await pex.configure(0, tick_divider(4_800_000))
        await pex.run(0)
        await pex.send(0, words[4:])
        await ClockCycles(dut.clk, 80000)
    elif name == "em4100":
        pex = await prepare(dut, "em4100", 1, 2560, tag_words())
        await pex.run(0)
        await ClockCycles(dut.clk, 1_720_000)
    else:
        pex = await prepare(dut, "sd_native", 2, 50, [0x4000, 0, 0x95])
        await pex.run(0)
        await ClockCycles(dut.clk, 30000)
    assert int(dut.uio_oe.value) == (3 if name == "sdcard_sd" else 1)


@cocotb.test(timeout_time=45, timeout_unit="ms")
@cocotb.parametrize(name=["usb_power_delivery", "sdcard_sd", "em4100"])
async def capture(dut, name):
    assert CLK_PS == 20000
    await record(dut, name, transmit, "sda scl" if name == "sdcard_sd" else "sda", (name,))
