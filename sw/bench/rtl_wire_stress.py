"""Digital wire stress. Independent peers know no firmware instruction timing."""
import pexasm
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, Timer
from chip_timing import CLK_PS
from test import Pex, reset, R
from bench.rtl_clocked import firmware
from bench.rtl_autonomy import save


def ticks(n):
    return Timer(n * CLK_PS, unit='ps')


async def start(dut, name, divider, **registers):
    assert CLK_PS == 20000
    await reset(dut)
    dut.g8.value = dut.g9.value = 1
    pex = Pex(dut)
    fw = firmware(name)
    await pex.load(0, fw.words)
    await pex.configure(0, dict(fw.config, CLKDIV_INT=divider, **registers))
    if name == 'i2c_target':
        await pex.write(R.PIN_OD, 3)
        await pex.write(R.PIN_FILT0, 15)
        await pex.push(0, [0x52])
    await pex.enable(1)
    await pex.run(0)
    if name == 'i2c_target':
        await pex.set_owner(0, 2)
        await pex.set_owner(1, 2)
    await ClockCycles(dut.clk, 50)
    return pex


async def drain(pex):
    count = (await pex.eread(0, 'FIFO_STAT') >> 4) & 15
    assert count <= 4
    return (await pex.pop(0, count))[1] if count else []


def uart_peer(dut, pex):
    async def send(byte, bit=40, rise=0, jitter=0, bad=False):
        await FallingEdge(dut.clk)
        previous = 1
        for index, level in enumerate([0] + [(byte >> k) & 1 for k in range(8)] + [int(not bad)]):
            width = bit + (jitter if index % 2 else -jitter)
            lag = rise if level and not previous else 0
            if lag:
                await ticks(lag)
            dut.g8.value = level
            await ticks(width - lag)
            previous = level
        dut.g8.value = 1
        await ticks(120)
        data = [w >> 8 for w in await drain(pex)]
        flag = await pex.read(R.IRQ_FLAGS) & 1
        if flag:
            await pex.write(R.IRQ_FLAGS, 1)
        return data, flag

    return send


@cocotb.test(timeout_time=10, timeout_unit='ms')
async def uart(dut):
    pex = await start(dut, 'uart_rx', 5)
    send = uart_peer(dut, pex)
    rows = []
    for bit in (38, 39, 40, 41, 42):
        for rise in (0, 4, 10, 18, 28):
            for jitter in (0, 2):
                value = 0x55
                data, irq = await send(value, bit, rise, jitter)
                assert await send(0x96) == ([0x96], 0)
                rows.append(dict(bit=bit, rise=rise, jitter=jitter, received=data, irq=irq,
                                 probe=0x96))
                if bit == 40 and rise <= 10:
                    assert data == [value] and not irq
    assert await send(0xA5, bad=True) == ([0xA5], 1)
    assert await send(0x3C) == ([0x3C], 0)
    save('stress-uart', dict(sent=0x55, rows=rows, bad_stop=[0xA5, 1], probe=0x3C))


@cocotb.test(timeout_time=15, timeout_unit='ms')
async def keyboard(dut):
    pex = await start(dut, 'ps2_rx_resync', 1, TMR_PRESCALE=49)

    async def send(byte, low, high, rise, prefix=11, bad=False):
        bits = [0] + [(byte >> k) & 1 for k in range(8)]
        bits += [(1 ^ (sum(bits) & 1)) ^ int(bad), 1]
        await FallingEdge(dut.clk)
        for value in bits[:prefix]:
            # Both lines are released to one. Data changes 500 clocks
            # after the nominal rising edge. Clock rise lags by 'rise'.
            await ticks(500 - rise)
            lag = rise if value and not int(dut.g9.value) else 0
            if lag:
                await ticks(lag)
            dut.g9.value = value
            await ticks(high - 500 - lag)
            dut.g8.value = 0
            await ticks(low + rise)
            dut.g8.value = 1

        dut.g9.value = 1
        await ticks(50)
        return sum(v << (5+k) for k, v in enumerate(bits))

    cases = []
    for low, high, rise in ((1500, 1500, 0), (1500, 2300, 200), (2200, 1800, 300)):
        expected = await send(0x5A, low, high, rise)
        assert await drain(pex) == [expected]
        cases.append([low, high, rise, expected])
    bad = await send(0x43, 1500, 1500, 0, bad=True)
    assert await drain(pex) == [bad] and not (await pex.read(R.IRQ_FLAGS) & 1)
    for length in (1, 5, 10):
        await send(0x55, 1500, 1500, 0, prefix=length)
        await ticks(55000)
        assert await pex.read(R.IRQ_FLAGS) & 1
        assert await drain(pex) == []
        await pex.write(R.IRQ_FLAGS, 1)
        word = await send(0x1C, 1500, 1500, 100)
        assert await drain(pex) == [word] and not (await pex.read(R.IRQ_FLAGS) & 1)
    save('stress-ps2', dict(cases=cases, bad_parity_raw=bad, cuts=[1,5,10], probe=0x1C))


@cocotb.test(timeout_time=5, timeout_unit='ms')
async def i2c(dut):
    pex = await start(dut, 'i2c_target', 1)
    await FallingEdge(dut.clk)
    await Timer(1, unit='ns')
    rows = []

    async def transfer(addr, byte, nbits, sda_lag, scl_lag, low, high):
        # Controller decisions occur 1 ns after the falling clock. Resolve
        # both open-drain drivers on the next falling edge, before sampling.
        request = [1, 1]
        delays = [sda_lag, scl_lag]

        async def cable():
            left = [0, 0]
            while True:
                await FallingEdge(dut.clk)
                oe = int(dut.uio_oe.value)
                assert not (oe & int(dut.uio_out.value) & 3)
                pins = 0xfc
                for k in range(2):
                    if not request[k] or oe & (1 << k):
                        left[k] = delays[k]
                    elif left[k]:
                        left[k] -= 1
                    else:
                        pins |= 1 << k
                dut.uio_drv.value = pins

        run = cocotb.start_soon(cable())

        async def clock(value):
            request[1] = 0
            await ticks(10)
            request[0] = value
            await ticks(low-10)
            request[1] = 1
            await ticks(high//2)
            assert int(dut.scl.value)
            sample = int(dut.sda.value)
            await ticks(high-high//2)
            assert int(dut.scl.value) and int(dut.sda.value) == sample
            return sample

        assert int(dut.sda.value) and int(dut.scl.value)
        request[0] = 0
        await ticks(high)
        for shift in reversed(range(8)):
            b = (addr << 1) >> shift & 1
            assert await clock(b) == b
        ack = 1 - await clock(1)
        assert ack == int(addr == 0x52)
        if ack:
            for shift in reversed(range(8-nbits, 8)):
                b = byte >> shift & 1
                assert await clock(b) == b
            if nbits == 8:
                assert await clock(1) == 0
        # STOP while the target is still waiting for a new data bit.
        request[1] = 0
        await ticks(10)
        request[0] = 0
        await ticks(low-10)
        request[1] = 1
        await ticks(high)
        assert int(dut.scl.value) and not int(dut.sda.value)
        request[0] = 1
        await ticks(high)
        assert int(dut.sda.value) and int(dut.scl.value)
        run.cancel()
        words = await drain(pex)
        assert words == ([byte] if ack and nbits == 8 else []), words
        rows.append(dict(addr=addr, data=byte, bits=nbits, ack=ack, words=words,
                         sda=sda_lag, scl=scl_lag, low=low, high=high))
        await FallingEdge(dut.clk)
        await Timer(1, unit='ns')

    for profile in [(0, 0, 75, 50), (5, 15, 75, 50), (15, 5, 85, 40),
                    (15, 15, 75, 50), (40, 40, 240, 260)]:
        await transfer(0x53, 0, 0, *profile)
        await transfer(0x52, 0x55, 8, *profile)
        for prefix in (1, 3, 6):
            await transfer(0x52, 0xAA, prefix, *profile)
            await transfer(0x52, 0x69, 8, *profile)
    save('stress-i2c', rows)


def calibrated(bit, rise):
    """Place the sample midway between the latest rise and next bit edge."""
    def delay(n):
        ops = []
        while n:
            step = min(n, 16)
            ops.append(f'nop [{step-1}]')
            n -= step
        return '\n'.join(ops)
    # WAIT and SET each consume one cycle. IN and JMP do the same in the loop.
    return pexasm.assemble(f'''.program calibrated
.config in_base=8 jmp_pin=8 in_shift=right autopush=1 push_thresh=8
wait 1 pin 0
.wrap_target
start: wait 0 pin 0
set x, 7
{delay(bit + (bit + rise)//2 - 2)}
bit: in pins, 1
{delay(bit - 2)}
jmp x--, bit
jmpf pin, start
irq set 0
wait 1 pin 0
.wrap
''')


async def train(dut, pex, bit, rise):
    # E1 sees G8 only through the normal input path. Idle between pulses
    # lets the host retrieve both edge records before the four-word FIFO fills.
    logic = firmware('logic_analyzer')
    await pex.enable(0)
    await pex.ewrite(1, 'DBG', 1)
    await pex.ewrite(1, 'PC', 0)
    await pex.load(1, logic.words)
    await pex.configure(1, dict(logic.config, PINCTRL0=8, CLKDIV_INT=1))
    await pex.enable(2)
    await pex.run(1)
    await ticks(50)
    if (await pex.eread(1, 'FIFO_STAT') >> 4) & 15:
        initial = (await pex.pop(1, 2))[1]
        assert initial[1] & 1
    widths = []
    for n in (1, 2):
        await FallingEdge(dut.clk)
        dut.g8.value = 0
        await ticks(n * bit + rise)
        dut.g8.value = 1
        await ticks(50)
        assert (await pex.eread(1, 'FIFO_STAT') >> 4) & 15 == 4
        t0, a, t1, b = (await pex.pop(1, 4))[1]
        assert (a & 1, b & 1) == (0, 1)
        widths.append((t1 - t0) % 65536)
    await pex.enable(0)
    return widths


async def install(pex, bit, rise):
    fw = calibrated(bit, rise)
    assert len(fw.words) <= 64
    await pex.enable(0)
    await pex.ewrite(0, 'DBG', 1)
    await pex.ewrite(0, 'PC', 0)
    await pex.load(0, fw.words)
    await pex.configure(0, dict(fw.config, CLKDIV_INT=1))
    await pex.enable(1)
    await pex.run(0)
    await ticks(50)
    return len(fw.words)


@cocotb.test(timeout_time=40, timeout_unit='ms')
async def retimed(dut):
    assert CLK_PS == 20000
    await reset(dut)
    dut.g8.value = 1
    pex = Pex(dut)
    send = uart_peer(dut, pex)
    rows = []
    for bit in (38, 39, 40, 41, 42):
        for rise in (0, 4, 10, 18, 28):
            widths = await train(dut, pex, bit, rise)
            period = widths[1] - widths[0]
            lag = widths[0] - period
            assert (period, lag) == (bit, rise)
            size = await install(pex, period, lag)
            for jitter in (0, 2):
                got = []
                for value in (0x55, 0xaa, 0x00, 0xff):
                    data, irq = await send(value, bit, rise, jitter)
                    assert data == [value] and not irq, (bit, rise, jitter, value, data, irq)
                    got.extend(data)
                assert await send(0xa5, bit, rise, jitter, True) == ([0xa5], 1)
                assert await send(0x96, bit, rise, jitter) == ([0x96], 0)
                rows.append(dict(bit=bit, rise=rise, jitter=jitter, words=size, widths=widths,
                                 received=got, bad_stop=[0xa5, 1], probe=0x96))
    save('stress-retimed', rows)


@cocotb.test(timeout_time=10, timeout_unit='ms')
async def rate_only(dut):
    """Control for the effect of matching just the bit period."""
    assert CLK_PS == 20000
    await reset(dut)
    dut.g8.value = 1
    pex = Pex(dut)
    send = uart_peer(dut, pex)
    rows = []
    for bit in (38, 39, 40, 41, 42):
        await install(pex, bit, 0)
        for rise in (0, 4, 10, 18, 28):
            for jitter in (0, 2):
                data, irq = await send(0x55, bit, rise, jitter)
                assert await send(0x96, bit) == ([0x96], 0)
                rows.append(dict(bit=bit, rise=rise, jitter=jitter, received=data,
                                 irq=irq, probe=0x96))
    save('stress-rate', rows)
