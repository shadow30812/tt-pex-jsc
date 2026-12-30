"""External Classic CAN sender and dominant-low bus. No management after arming."""
import cocotb
from cocotb.triggers import FallingEdge
from test import reset, Pex, R
from helpers import firmware
from can_ref import wire_bits, wave, stuff, with_crc, frame_bits, crc15, msb
from bench.rtl_autonomy import save, watch_host


def stimulus(case):
    data = bytes.fromhex('00ff55aa7e81f00f')[:int(case[-1]) if case[-1].isdigit() else 8]
    ident = 0 if case == 'stuff' else 0x123
    bits = wire_bits(ident, data)
    if case in ('tail', 'tail_bad'):
        bits = wire_bits(9, b'')
        assert bits[-16:-10] == [0]*5+[1]
        if case == 'tail_bad':
            bits[-11] = 0
    elif case == 'crc':
        raw = with_crc(ident, data)
        raw[-1] ^= 1
        bits = stuff(raw) + [1]*10
    elif case == 'stuff':
        assert bits[:6] == [0]*5+[1]
        bits[5] = 0
    elif case == 'delimiter':
        bits[-10] = 0
    elif case in ('ide', 'rtr', 'dlc_bad'):
        raw = frame_bits(ident, data)
        raw[dict(ide=13, rtr=12, dlc_bad=18)[case]] = 1
        bits = stuff(raw + msb(crc15(raw), 15)) + [1]*10
    return bits


@cocotb.test(timeout_time=2, timeout_unit='ms')
@cocotb.parametrize(case=[f'dlc{i}' for i in range(9)] +
                    ['fast', 'slow', 'crc', 'stuff', 'delimiter', 'ide', 'rtr', 'dlc_bad', 'tail', 'tail_bad'])
async def acknowledge(dut, case):
    await reset(dut)
    pex = Pex(dut)
    for engine, name in enumerate(('can_ack_crc', 'can_ack_line')):
        fw = firmware(name)
        await pex.load(engine, fw.words)
        cfg = dict(fw.config)
        if engine:
            cfg.update(CDC_CTRL=0x531, CDC_BITP=800, CDC_PINS=(3 << 5) | 14)
        await pex.configure(engine, cfg)
    await pex.set_owner(0, 3)
    await pex.set_owner(19, 2)
    dut.uio_drv.value = 0xff
    await pex.enable(3)
    await pex.run(0)
    await pex.run(1)
    cs, edges = [], []
    monitor = cocotb.start_soon(watch_host(dut, cs))
    valid = case in ('fast', 'slow', 'tail') or case[-1].isdigit()
    period = dict(fast=49.5, slow=50.5).get(case, 50)
    t = 0
    previous = None
    for bits, p, expect in [(stimulus(case), period, valid), (wire_bits(0x711, b'\xaa'), 50, True)]:
        low = []
        start = 100 + round((len(bits)-9)*p)
        for i, level in enumerate(wave(bits, p, idle_before=100, idle_after=150)):
            await FallingEdge(dut.clk)
            tx = int(dut.uio_out.value)&1 if int(dut.uio_oe.value)&1 else 1
            dut.uio_drv.value = 0xf7 | ((tx & level) << 3)
            if not tx:
                low.append(i)
            if (level, tx) != previous:
                edges.append([t, level, tx])
                previous = level, tx
            t += 1
        if expect:
            assert len(low) == 50 and abs(low[0]-start) <= 3 and low[-1]-low[0] == 49, (
                case, start, low[:2], len(low))
        else:
            assert not low, (case, low[:2])
    monitor.cancel()
    assert not cs
    flags = await pex.read(R.IRQ_FLAGS)
    assert flags & 3 == (1 if valid else 3), (case, flags)
    save('ack-'+case, [flags, edges])
