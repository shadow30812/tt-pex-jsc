"""50 MHz digital interfaces. Timing is measured at the simulated pads."""
import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, FallingEdge, ValueChange, ReadOnly
from cocotb.utils import get_sim_time
from bench.rtl_clocked import prepare, firmware
from chip_timing import CLK_PS
from test import reset, Pex, I2cRecorder, TARGET


def now():
    assert CLK_PS == 20000
    return int(get_sim_time("ps")) // CLK_PS


async def output(dut, name, pins, div, words, duration, *, raw_ps=False):
    pex = await prepare(dut, name, pins, div, words)
    edges = []

    async def watch():
        while True:
            await ValueChange(dut.uio_out)
            await ReadOnly()
            stamp = int(get_sim_time("ps")) if raw_ps else now()
            edges.append((stamp, int(dut.uio_out.value) & ((1 << pins)-1)))

    task = cocotb.start_soon(watch())
    await pex.run(0)
    await ClockCycles(dut.clk, duration)
    task.cancel()
    assert int(dut.uio_oe.value) == (1 << pins)-1
    return edges


@cocotb.test(timeout_time=2, timeout_unit="ms")
async def arinc429(dut):
    transitions = await output(dut, "arinc429", 2, 50, [0x56A5, 0x1234], 20000)
    assert len(transitions) == 64
    word = 0
    for i in range(32):
        t, polarity = transitions[2*i]
        assert t == transitions[0][0] + 500*i
        assert polarity in (1, 2)
        assert transitions[2*i+1] == (t+250, 0)
        word |= (polarity == 1) << i
    assert word == 0x123456A5 and word.bit_count() % 2 == 1
    assert now() - transitions[-1][0] >= 2000


@cocotb.test(timeout_time=2, timeout_unit="ms")
async def sent(dut):
    edges = await output(dut, "sent", 1, 150, [0x0123, 0x4562], 40000)
    falls = [t for t, v in edges if v == 0]
    assert len(falls) == 10 and falls[1]-falls[0] == 56*150
    assert all((t+750, 1) in edges for t in falls)
    values = [(b-a)/150-12 for a, b in zip(falls[1:], falls[2:])]
    assert values[:-1] == list(range(7))
    table = [0,13,7,10,14,3,9,4,1,12,6,11,15,2,8,5]
    crc = 5
    for nibble in values[1:-1]:
        crc = table[crc] ^ int(nibble)
    assert values[-1] == table[crc]


@cocotb.test(timeout_time=2, timeout_unit="ms")
async def step_dir(dut):
    edges = await output(dut, "step_dir", 2, 50, [], 5000)
    pulses = [(t, v) for t, v in edges if v & 1]
    assert [v for _, v in pulses] == [3]*5 + [1]*3
    for t, v in pulses:
        assert (t+200, v-1) in edges
    assert all(b-a >= 400 for (a, _), (b, _) in zip(pulses, pulses[1:]))
    assert (pulses[5][0]-250, 0) in edges


@cocotb.test(timeout_time=2, timeout_unit="ms")
async def quadrature(dut):
    edges = await output(dut, "quadrature", 2, 50, [], 6500)
    assert [v for t, v in edges] == [1,3,2,0]*4 + [2,3,1,0]*2
    for i, ((t, _), (u, _)) in enumerate(zip(edges, edges[1:])):
        assert u-t == (250 if i == 15 else 200)


def position(header, frame):
    if header != 2 or frame >> 6 & 3 != 3:
        return None
    crc = 0
    for bit in reversed(range(6, 32)):
        high = ((frame >> bit) ^ (crc >> 5)) & 1
        crc = ((crc << 1) & 63) ^ (3 if high else 0)
    return frame >> 8 if (frame & 63) == (crc ^ 63) else None


@cocotb.test(timeout_time=2, timeout_unit="ms")
@cocotb.parametrize(mode=["ssi", "valid", "bad_crc", "bad_header"])
async def encoder(dut, mode):
    ssi = mode == "ssi"
    pex = await prepare(dut, "ssi_encoder" if ssi else "biss_c", 1, 25, [])
    dut.g8.value = 1
    word = 0xA56 if ssi else ((0 if mode == "bad_header" else 2) << 32) | 0x65C432E3
    if mode == "bad_crc":
        word ^= 1

    async def sensor():
        await ValueChange(dut.uio_oe)
        await FallingEdge(dut.sda)
        start = now()
        for i in range(12 if ssi else 35):
            await RisingEdge(dut.sda)
            assert now() == start + 50 + i*100
            await ClockCycles(dut.clk, 5)
            dut.g8.value = (word >> ((11 if ssi else 34)-i)) & 1
        await RisingEdge(dut.sda)
        dut.g8.value = 0

    task = cocotb.start_soon(sensor())
    await pex.run(0)
    await task
    await ClockCycles(dut.clk, 200)
    _, data = await pex.pop(0, 1 if ssi else 3)
    assert int(dut.sda.value) == 1
    if ssi:
        assert data == [0xA56]
    else:
        assert data == [word >> 32, (word >> 16) & 65535, word & 65535]
        assert position(data[0], data[1]*65536 + data[2]) == (0x65C432 if mode == "valid" else None)


@cocotb.test(timeout_time=2, timeout_unit="ms")
@cocotb.parametrize(held=["sda", "scl", "free"])
async def guarded_i2c(dut, held):
    from host.i2c_guard import guarded_writer
    from test import I2C_DIV
    await reset(dut)
    pex = Pex(dut)
    fw = guarded_writer()
    assert len(fw.words) <= 64
    await pex.load(0, fw.words)
    await pex.configure(0, dict(fw.config, CLKDIV_INT=I2C_DIV))
    await pex.write(0x18, 3)
    await pex.enable(1)
    await pex.run(0)
    await pex.set_owner(0, 2)
    await pex.set_owner(1, 2)
    if held == "free":
        target = I2cRecorder(sda=dut.sda, sda_o=dut.sda_dev, scl=dut.scl,
                             scl_o=dut.scl_dev, addr=TARGET)
    else:
        dut.uio_drv.value = 0xFE if held == "sda" else 0xFD
    activity = []

    async def watch():
        while True:
            await ValueChange(dut.uio_oe)
            activity.append(int(dut.uio_oe.value) & 3)

    task = cocotb.start_soon(watch())
    await pex.push(0, [TARGET << 9, 0x5A80])
    await ClockCycles(dut.clk, 6000)
    flags = await pex.read(0x05)
    task.cancel()
    if held == "free":
        assert target.written == [0x5A] and flags & 7 == 0
    else:
        assert flags & 7 == 4
        assert not any(activity) and not int(dut.uio_oe.value) & 3
        dut.uio_drv.value = 0xFF
        await ClockCycles(dut.clk, 100)
        assert int(dut.sda.value) == int(dut.scl.value) == 1


@cocotb.test(timeout_time=2, timeout_unit="ms")
async def irda_sir(dut):
    edges = await output(dut, "irda_sir", 1, 27, [(0xA6 << 1) | 0x200], 6000)
    pulses = [t for t, level in edges if level]
    assert len(edges) == 10
    assert [t-pulses[0] for t in pulses] == [i*432 for i in [0, 1, 4, 5, 7]]
    assert all((t+81, 0) in edges for t in pulses)
    assert now() >= pulses[0]+4320


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def j1850_vpw(dut):
    edges = await output(dut, "j1850_vpw", 1, 400, [0x686A, 0xF101, 0x0C8B], 340000)
    assert len(edges) == 50
    assert edges[1][0]-edges[0][0] == 10000
    data = 0
    for (t, level), (u, _) in zip(edges[1:], edges[2:]):
        assert u-t in (3200, 6400)
        data = 2*data + int((u-t == 3200) == bool(level))
    assert data >> 8 == 0x686AF1010C
    crc = 255
    for i in reversed(range(8, 48)):
        high = ((data >> i) ^ (crc >> 7)) & 1
        crc = ((crc << 1) & 255) ^ (0x1D if high else 0)
    assert (crc ^ 255) == data & 255
    assert edges[-1][1] == 0 and now()-edges[-1][0] >= 15000


@cocotb.test(timeout_time=2, timeout_unit="ms")
@cocotb.parametrize(case=["mcp3008", "temperature", "open"])
async def converter(dut, case):
    adc = case == "mcp3008"
    pex = await prepare(dut, "mcp3008" if adc else "max6675", 3, 25,
                        [0xD800] if adc else [])
    sample = {"mcp3008": 0x2A5, "temperature": 0x0C88, "open": 4}[case]
    dut.g8.value = 0

    async def device():
        command = 0
        for i in reversed(range(17 if adc else 16)):
            await RisingEdge(dut.scl)
            assert not int(dut.uio_out.value) & 4
            if adc and i >= 12:
                command = 2*command + int(dut.sda.value)
            await FallingEdge(dut.scl)
            if i:
                dut.g8.value = (sample >> (i-1)) & 1
        if adc:
            assert command == 0b11011

    task = cocotb.start_soon(device())
    await pex.run(0)
    await task
    await ClockCycles(dut.clk, 125)
    assert int(dut.uio_out.value) & 4
    _, data = await pex.pop(0, 1)
    assert data == [sample]
    if not adc:
        temperature = None if data[0] & 4 else (data[0] >> 3) / 4
        assert temperature == (None if case == "open" else 100.25)
