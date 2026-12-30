"""USB FS fixed control transfer with no installation after SETUP."""
import cocotb
from cocotb.triggers import ClockCycles
from bench.usb_turnaround import device
from test_usb_fs_device import U
from bench.rtl_autonomy import save, watch_host
from partition import compile_pair
import pexasm


@cocotb.test(timeout_time=3, timeout_unit='ms')
@cocotb.parametrize(size=[2, 4, 6, 8], address=[0, 7, 127])
async def fixed(dut, size, address):
    pex, exchange, _ = await device(dut)
    sources, report = compile_pair(dict(transaction='usb-fixed',
        hex='1201000200000008'[:2*size], deadline_cycles=21 if address else 20, address=address))
    for i, src in enumerate(sources):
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
    req = bytes.fromhex('800600010000')+bytes([size,0])
    data = U.data_packet('DATA1', bytes.fromhex('1201000200000008')[:size])
    empty = U.data_packet('DATA1', [])
    await exchange(U.token('IN', addr=address))
    for bad in [U.data_packet('DATA0', req, corrupt=True),
                U.data_packet('DATA0', req[:6]+bytes([10-size,0])),
                U.data_packet('DATA0', req) + b'\x00',
                U.data_packet('DATA0', req[:-2])]:
        await exchange(U.token('SETUP', addr=address), gap=8)
        await exchange(bad)
        await exchange(U.token('IN', addr=address))
    # A new SETUP carrying a DATA1 packet must invalidate a prior read.
    await exchange(U.token('SETUP', addr=address), gap=8)
    await exchange(U.data_packet('DATA0', req), ack)
    await exchange(U.token('SETUP', addr=address), gap=8)
    await exchange(U.data_packet('DATA1', req))
    await exchange(U.token('IN', addr=address))
    for _ in range(2):
        await exchange(U.token('SETUP', addr=address), gap=8)
        timings.append(await exchange(U.data_packet('DATA0', req), ack))
        await exchange(U.token('IN', addr=address ^ 1))
        await exchange(U.token('IN', addr=address, endp=1))
        damaged = bytearray(U.token('IN', addr=address))
        damaged[-1] ^= 0x08
        await exchange(bytes(damaged))
        for _ in range(2):
            timings.append(await exchange(U.token('IN', addr=address), data))
        await exchange(ack)
        await exchange(U.token('OUT', addr=address), gap=8)
        await exchange(U.data_packet('DATA1', [], corrupt=True))
        for _ in range(2):
            await exchange(U.token('OUT', addr=address), gap=8)
            timings.append(await exchange(empty, ack))
        await exchange(U.token('IN', addr=address))
    monitor.cancel()
    assert not cs and max(timings) <= report["bound_cycles"]
    save(f'fixed-{size}' + (f'-a{address}' if address else ''), [timings, cs])
