"""Pin test for back-to-back SET_ADDRESS and SET_CONFIGURATION without SPI service."""
import cocotb
from cocotb.triggers import ClockCycles
import pexasm
from bench.usb_turnaround import device
from bench.rtl_autonomy import save, watch_host
from host.pex_usb_commit import commit_sources
from test_usb_fs_device import U


@cocotb.test(timeout_time=3, timeout_unit='ms')
@cocotb.parametrize(address=[1, 7, 127])
async def control(dut, address):
    pex, exchange, _ = await device(dut)
    for pin in (13, 14):
        await pex.set_owner(pin, 2)
    for i, src in enumerate(commit_sources(address)):
        fw = pexasm.assemble(src)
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

    for addr, code, value, old, new in [(0, 5, address, 0, 1), (address, 9, 1, 1, 3)]:
        req = bytes([0, code, value, 0, 0, 0, 0, 0])
        setup = U.token('SETUP', addr)
        token = U.token('IN', addr)
        assert state() == old
        await exchange(token)
        for bad in [U.data_packet('DATA0', req, corrupt=True),
                    U.data_packet('DATA0', req[:2]+bytes([value ^ 1])+req[3:]),
                    U.data_packet('DATA0', req[:-2]),
                    U.data_packet('DATA0', req)+b'\0',
                    U.data_packet('DATA0', req[:4]+b'\1'+req[5:]),
                    U.data_packet('DATA0', req[:6]+b'\1'+req[7:])]:
            await exchange(setup, gap=8)
            await exchange(bad)
            await exchange(token)
            assert state() == old
        await exchange(setup, gap=8)
        timings.append(await exchange(U.data_packet('DATA0', req), ack))
        await exchange(setup, gap=8)
        await exchange(U.data_packet('DATA1', req))
        await exchange(token)
        await exchange(setup, gap=8)
        timings.append(await exchange(U.data_packet('DATA0', req), ack))
        await exchange(U.token('IN', address ^ addr))
        await exchange(U.token('IN', addr, endp=1))
        timings.append(await exchange(token, zlp))
        assert state() == old
        await ClockCycles(dut.clk, 96)
        await exchange(ack)
        assert state() == old
        timings.append(await exchange(token, zlp))
        # A simulated peer at another address gets its own data ACK.
        await exchange(U.token('IN', addr ^ 1))
        await exchange(U.data_packet('DATA1', [0xA5]))
        await exchange(ack)
        assert state() == old
        timings.append(await exchange(token, zlp))
        await exchange(ack + b'\x00')
        await exchange(bytes([U.PID['NAK']]))
        assert state() == old
        timings.append(await exchange(token, zlp))
        assert state() == old
        await exchange(ack)
        assert state() == new
        await exchange(token)
    monitor.cancel()
    assert not cs
    save(f'usb-commit-{address}', [timings, cs, state()])
