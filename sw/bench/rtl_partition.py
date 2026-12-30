"""Check compiler output at the pads, with no management SPI after setup."""
import hashlib
import json
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from cocotbext.i2c import I2cMaster
import pexasm
from partition import HERE, compile_pair
from test import reset, Pex, R
from bench.rtl_autonomy import watch_host, now, save


async def load(dut, name):
    await reset(dut)
    pex = Pex(dut)
    spec = json.loads((HERE/'examples'/f'{name}.json').read_text())
    sources, report = compile_pair(spec)
    for e, src in enumerate(sources):
        fw = pexasm.assemble(src)
        await pex.load(e, fw.words)
        await pex.configure(e, dict(fw.config, CLKDIV_INT=report['dividers'][e]))
    if name in ('gateway', 'registers', 'memory', 'bank', 'wide'):
        await pex.write(R.PIN_OD, 3)
        await pex.write(R.PIN_FILT0, 15)
        await pex.push(0, [0x52])
    await pex.enable(3)
    await pex.run(1)
    await pex.run(0)
    pins = {'gateway': [14, 15, 17], 'held': [13], 'frame': [14, 15, 16]}
    for pin in pins.get(name, pins['gateway']):
        await pex.set_owner(pin, 3)
    if name in ('gateway', 'registers', 'memory', 'bank', 'wide'):
        for pin in (0, 1):
            await pex.set_owner(pin, 2)
    await ClockCycles(dut.clk, 1500)
    return report


@cocotb.test(timeout_time=2, timeout_unit='ms')
@cocotb.parametrize(name=['held', 'frame'])
async def serial(dut, name):
    report = await load(dut, name)
    frames = []
    monitor = cocotb.start_soon(watch_host(dut, frames))
    start = now()
    dut.g8.value = 1
    data = bytearray()
    if name == 'held':
        expected = hashlib.sha256(b'52576860127').digest()[:18]
        for _ in expected:
            await FallingEdge(dut.g13)
            await Timer(120, unit='ns')
            value = 0
            for bit in range(8):
                value |= int(dut.g13.value) << bit
                await Timer(80, unit='ns')
            assert dut.g13.value == 1
            data.append(value)
        await Timer(40, unit='ns')
    else:
        msg = bytes.fromhex('5045580102030405060708090a0b')
        crc = 65535
        for b in msg:
            crc ^= b << 8
            for _ in range(8):
                crc = ((crc << 1) ^ (0x1021 if crc & 32768 else 0)) & 65535
        expected = msg + crc.to_bytes(2, 'big')
        await FallingEdge(dut.g15)
        for _ in expected:
            byte = 0
            for _ in range(8):
                await RisingEdge(dut.g14)
                assert dut.g15.value == 0
                byte = 2*byte + int(dut.g16.value)
            data.append(byte)
        await RisingEdge(dut.g15)
    elapsed = now()-start
    dut._log.info('%s bytes=%s elapsed=%d report=%s', name, data.hex(), elapsed, report)
    assert data == expected and elapsed <= report['bound_cycles'] and not frames
    monitor.cancel()
    save(name, [data.hex(), elapsed, report])


async def measure_low(dut, low):
    while True:
        await FallingEdge(dut.scl)
        t = now()
        await RisingEdge(dut.scl)
        low.append(now()-t)


class StretchMaster(I2cMaster):
    # cocotbext-i2c 0.1.2 recv_bit samples *before* releasing SCL.
    # Sample midway through the actual high phase after any stretch.
    async def recv_bit(self):
        self._set_sda(1)
        await self._half_bit_t
        self._set_scl(1)
        if not int(self.scl.value):
            await RisingEdge(self.scl)
        await self._half_bit_t
        level = int(self.sda.value)
        await self._half_bit_t
        assert int(self.scl.value) and int(self.sda.value) == level
        self._set_scl(0)
        await self._half_bit_t
        return level


@cocotb.test(timeout_time=20, timeout_unit='ms')
async def gateway(dut):
    report = await load(dut, 'gateway')
    ctrl = StretchMaster(sda=dut.sda, sda_o=dut.sda_dev, scl=dut.scl, scl_o=dut.scl_dev, speed=25000)
    frames = []
    monitor = cocotb.start_soon(watch_host(dut, frames))

    low = []
    scl = cocotb.start_soon(measure_low(dut, low))

    async def flash(offset, ident):
        await FallingEdge(dut.g15)
        cmd = 0
        for _ in range(8):
            await RisingEdge(dut.g14)
            cmd = 2*cmd + int(dut.uo_out.value[6])
        assert cmd == 159
        for byte in ident[:offset+1]:
            for bit in reversed(range(8)):
                await FallingEdge(dut.g14)
                dut.g9.value = byte >> bit & 1
                await RisingEdge(dut.g14)
        await RisingEdge(dut.g15)

    replies = []
    for offset, ident in [(2, b'AB\xe3'), (255, None), (0, b'XYZ')]:
        await ctrl.send_start()
        assert not await ctrl.send_byte(0xa4)
        assert not await ctrl.send_byte(offset)
        await ctrl.send_start()
        task = cocotb.start_soon(flash(offset, ident)) if ident else None
        assert not await ctrl.send_byte(0xa5)
        base = len(low)
        start = now()
        value = await ctrl.recv_byte(True)
        # Includes the controller's data clocks, so check the stretch separately.
        elapsed = now()-start
        assert len(low) == base + 9 and low[base] <= report['bound_cycles']
        await ctrl.send_stop()
        if task:
            await task
        assert value == (ident[offset] if ident else 255)
        replies.append([value, elapsed, low[base]])
    scl.cancel()
    monitor.cancel()
    assert not frames
    save('gateway', replies)


@cocotb.test(timeout_time=45, timeout_unit='ms')
@cocotb.parametrize(name=['registers', 'memory', 'bank', 'wide'])
async def register_reads(dut, name):
    import random
    report = await load(dut, name)
    ctrl = StretchMaster(sda=dut.sda, sda_o=dut.sda_dev, scl=dut.scl,
                         scl_o=dut.scl_dev, speed=25000)
    rng = random.Random(4242)
    frames, replies, starts = [], [], []
    host = cocotb.start_soon(watch_host(dut, frames))

    low = []
    intervals = []
    async def check_sck():
        last = None
        while True:
            await RisingEdge(dut.g14)
            if last is not None:
                intervals.append(now()-last)
                assert intervals[-1] >= 4*report['dividers'][1]
            last = now()

    async def count_selects():
        while True:
            await FallingEdge(dut.g15)
            starts.append(now())

    async def peer(address, data):
        await FallingEdge(dut.g15)
        header = [0x80 | address] if name == 'registers' else [3, address]
        if name == 'wide':
            header = [3, address >> 8, address & 255]
        if name == 'bank':
            header = [11, 0x12, 0xab, address]
        for byte in header:
            actual = 0
            for _ in range(8):
                await RisingEdge(dut.g14)
                assert not int(dut.g15.value)
                actual = actual*2 + int(dut.uo_out.value[6])
            assert actual == byte, (actual, byte)
        if name in ('memory', 'bank'):
            for _ in range(8):
                await RisingEdge(dut.g14)
        for bit in reversed(range(8)):
            await FallingEdge(dut.g14)
            dut.g9.value = data >> bit & 1
            await RisingEdge(dut.g14)
            assert not int(dut.g15.value)
        await RisingEdge(dut.g15)
        assert not int(dut.g14.value)

    sck = cocotb.start_soon(check_sck())
    scl = cocotb.start_soon(measure_low(dut, low))
    cs = cocotb.start_soon(count_selects())
    limit = 32 if name == 'registers' else 256
    requests = [(None, 1), (limit-2, 4), (6, 1), (6, 3), (0, 2)]
    if name == 'registers':
        requests.insert(2, (255, 1))
    if name == 'wide':
        limit = 65536
        requests = [(None, 1), (b'\x40', 1), (0x12fe, 4), (0xfffe, 4),
                    (b'abc', 1), (0, 2), (0x8000, 3), (0xffff, 1)]
        await ctrl.send_start()
        assert await ctrl.send_byte(0xa6)
        await ctrl.send_stop()
    for address, length in requests:
        await ctrl.send_start()
        if address is not None:
            assert not await ctrl.send_byte(0xa4)
            selector = (address if isinstance(address, bytes) else
                        address.to_bytes(2 if name == 'wide' else 1, 'big'))
            for octet in selector:
                assert not await ctrl.send_byte(octet)
            if isinstance(address, bytes):
                address = None
            await ctrl.send_start()
        expected = [rng.randrange(255) if address is not None and address+i < limit
                    else None for i in range(length)]

        async def serve():
            for i, data in enumerate(expected):
                if data is not None:
                    await peer(address+i, data)

        task = cocotb.start_soon(serve())
        before = len(starts)
        assert not await ctrl.send_byte(0xa5)
        for index, data in enumerate(expected):
            base = len(low)
            actual = await ctrl.recv_byte(index == length-1)
            assert actual == (255 if data is None else data), (address, index, actual, data)
            before += int(data is not None)
            # A fast peer can already see the next select during the
            # low phase following the controller's ACK.
            ahead = name == 'wide' and index+1 < length and expected[index+1] is not None
            assert before <= len(starts) <= before + int(ahead)
            if len(starts) > before:
                assert starts[-1] >= now()-1000  # after the ACK clock
            assert len(low) == base + 9
            assert low[base] <= report['bound_cycles']
            replies.append([address, index, actual, low[base]])
        await task
        await ctrl.send_stop()
    sck.cancel()
    valid = 12 if name == 'wide' else 8
    assert len(intervals) == valid*report["sck_edges_per_read"]-1
    scl.cancel()
    cs.cancel()
    host.cancel()
    assert not frames and len(starts) == valid
    save(name, replies)
