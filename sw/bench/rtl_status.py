"""Host-idle DATA1 retries and status for a scheduled descriptor request."""
import cocotb
from cocotb.triggers import ClockCycles
from test_usb_fs_device import U, firmware
from bench.usb_turnaround import device
from host.pex_usb_ep0 import EndpointZero, DEVICE
import pexasm
from partition import compile_pair
from bench.rtl_autonomy import save, watch_host


@cocotb.test(timeout_time=12, timeout_unit="ms")
@cocotb.parametrize(size=[4, 8])
async def status(dut, size):
    pex, exchange, _ = await device(dut)
    ep = EndpointZero(pex, firmware("usb_fs_dev").words)
    ack = bytes([U.PID["ACK"]])
    await exchange(U.token("SETUP"), gap=8)
    req = bytes.fromhex("800600010000") + bytes([size, 0])
    await exchange(U.data_packet("DATA0", req), ack)
    assert await ep.setup()
    sources, report = compile_pair(dict(transaction='usb-status', hex=DEVICE[:size].hex(),
                                        deadline_cycles=13))
    pair = [pexasm.assemble(src) for src in sources]
    assert report['words'] == [len(f.words) for f in pair]
    for i, fw in enumerate(pair):
        await pex.ewrite(i, "DBG", 1)
        await pex.load(i, fw.words)
        await pex.configure(i, dict(fw.config, CLKDIV_INT=1))
        await pex.ewrite(i, "PC", 0)
    await pex.run(0)
    await pex.run(1)
    await ClockCycles(dut.clk, 100)
    cs = []
    monitor = cocotb.start_soon(watch_host(dut, cs))
    await exchange(ack)
    await exchange(U.token("IN", addr=1))
    token = U.token("IN")
    await exchange(token[:-1] + bytes([token[-1] ^ 8]))
    expected = U.data_packet("DATA1", bytes.fromhex("1201000200000008")[:size])
    delays = []
    for _ in range(3):
        delays.append(await exchange(token, expected))
    assert max(delays) <= report["bound_cycles"]
    await exchange(ack)
    await exchange(token)
    empty = U.data_packet("DATA1", [])
    await exchange(empty)
    await exchange(U.token("OUT", addr=1), gap=8)
    await exchange(empty)
    await exchange(U.token("OUT"), gap=8)
    await exchange(U.data_packet("DATA1", [], corrupt=True))
    await exchange(U.token("OUT"), gap=8)
    await exchange(empty, ack)
    await exchange(token)
    monitor.cancel()
    assert not cs
    save(f"status-{size}", [[len(f.words) for f in pair], expected.hex(), delays, ack.hex(), cs])
