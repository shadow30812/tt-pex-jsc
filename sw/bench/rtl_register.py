"""Capture repeated START, direction change, ACKs, final NACK and STOP."""
import cocotb
from cocotb.triggers import ClockCycles
from test import reset, Pex, I2cRecorder
from bench.rtl_clocked import firmware
from bench.sigrok_capture import record
from host.register_read import request, unpack, smbus_word

CASES = {
    "lm75": (0x48, None, "1980"),
    "ds1307": (0x68, 0, "56341201271226"),
    "rtc8564": (0x51, 2, "56341227001226"),
    "eeprom24xx": (0x50, 0x24, "5045582100aa55ff"),
    "tca6408a": (0x20, 0, "a5"),
    "mxc6225xu": (0x15, 0, "12fb"),
    "nunchuk": (0x52, None, "816480888cf3"),
    "smbus": (0x5A, 7, "983ae9"),
    "bad_pec": (0x5A, 7, "983ae8"),
    "absent": (0x48, 0, "00"),
}


class Peripheral(I2cRecorder):
    def handle_start(self):
        self.starts += 1

    def handle_stop(self):
        self.stops += 1

    async def handle_read(self):
        return self.reply.pop(0)


async def read(dut, name):
    address, pointer, fixture = CASES[name]
    data = bytes.fromhex(fixture)
    await reset(dut)
    target = Peripheral(sda=dut.sda, sda_o=dut.sda_dev, scl=dut.scl,
                        scl_o=dut.scl_dev, addr=address if name != "absent" else 0x49)
    target.starts = target.stops = 0
    target.reply = list(data)
    pex = Pex(dut)
    image = firmware("i2c_read")
    assert len(image.words) <= 64
    await pex.load(0, image.words)
    await pex.configure(0, dict(image.config, CLKDIV_INT=20))
    await pex.write(0x18, 3)
    await pex.enable(1)
    await pex.run(0)
    await pex.set_owner(0, 2)
    await pex.set_owner(1, 2)
    await pex.push(0, request(address, pointer, len(data)))
    await ClockCycles(dut.clk, 24000)
    flags = await pex.read(0x05)
    assert int(dut.sda.value) == int(dut.scl.value) == 1
    assert not int(dut.uio_oe.value) & 3
    if name == "absent":
        assert flags & 1 and not target.written
        assert not (await pex.eread(0, "FIFO_STAT") & 0xF0)
        return
    assert not flags & 1
    assert target.written == ([] if pointer is None else [pointer]) and not target.reply
    assert (target.starts, target.stops) == (1 + int(pointer is not None), 1)
    _, words = await pex.pop(0, (len(data)+1)//2)
    got = unpack(words, len(data))
    assert got == data
    if name == "smbus":
        assert smbus_word(address, pointer, got) == 15000
    if name == "bad_pec":
        try:
            smbus_word(address, pointer, got)
        except ValueError:
            return
        raise AssertionError("bad PEC accepted")


@cocotb.test(timeout_time=3, timeout_unit="ms")
@cocotb.parametrize(name=list(CASES))
async def capture(dut, name):
    await record(dut, name, read, "scl sda", (name,))
