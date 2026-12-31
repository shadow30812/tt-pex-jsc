"""Run a fixed three-request script in one firmware load at 48 MHz."""
import cocotb
from cocotb.triggers import ClockCycles
from bench.usb_turnaround import device
from bench.rtl_autonomy import save, watch_host
from host.pex_usb_sequence import images
from test_usb_fs_device import U


@cocotb.test(timeout_time=3, timeout_unit='ms')
async def sequence(dut):
    pex, exchange, _ = await device(dut)
    for pin in (13, 14):
        await pex.set_owner(pin, 2)
    for i, fw in enumerate(images()):
        await pex.ewrite(i, 'DBG', 1)
        await pex.load(i, fw.words)
        await pex.configure(i, dict(fw.config, CLKDIV_INT=1))
        await pex.ewrite(i, 'PC', 0)
    await pex.run(0)
    await pex.run(1)
    await ClockCycles(dut.clk, 100)
    cs, timings = [], []
    monitor = cocotb.start_soon(watch_host(dut, cs))
    ack = bytes([U.PID['ACK']])
    zlp = U.data_packet('DATA1', [])

    def state():
        return (int(dut.uo_out.value) >> 2) & 3

    for address, setup, payload, old, new in (
        (0, '8006000100000200', b'\x12\x01', 0, 0),
        (0, '00051e0000000000', b'', 0, 1),
        (30, '0009010000000000', b'', 1, 3),
    ):
        req = bytes.fromhex(setup)
        token = U.token('IN', address)
        assert state() == old
        await exchange(token)
        for bad in (U.data_packet('DATA0', req, corrupt=True),
                    U.data_packet('DATA1', req),
                    U.data_packet('DATA0', req)+b'\0',
                    U.data_packet('DATA0', req[:-2]),
                    U.data_packet('DATA0', req[:-1]+b'\x01')):
            await exchange(U.token('SETUP', address), gap=8)
            await exchange(bad)
            await exchange(token)
            assert state() == old
        await exchange(U.token('SETUP', address), gap=8)
        timings.append(await exchange(U.data_packet('DATA0', req), ack))
        await exchange(U.token('IN', address ^ 1))
        await exchange(U.token('IN', address, endp=1))
        if not payload:
            timings.append(await exchange(token, zlp))
            await ClockCycles(dut.clk, 96)
            await exchange(ack)
            assert state() == old
            timings.append(await exchange(token, zlp))
            await exchange(U.token('IN', address ^ 1))
            await exchange(U.data_packet('DATA1', [0xA5]))
            await exchange(ack)
            assert state() == old
        for attempt in range(2):
            timings.append(await exchange(token, U.data_packet('DATA1', payload)))
            assert state() == old
            if attempt == 0:
                await exchange(ack+b'\0')
                assert state() == old
        await exchange(ack)
        assert state() == new
        if payload:
            for bad in [U.data_packet('DATA1', [], corrupt=True), U.data_packet('DATA0', [])]:
                await exchange(U.token('OUT', address), gap=8)
                await exchange(bad)
            await exchange(U.token('OUT', address), gap=8)
            timings.append(await exchange(zlp, ack))
        await exchange(token)
    monitor.cancel()
    assert not cs
    save('usb-sequence', [timings, cs, state()])
