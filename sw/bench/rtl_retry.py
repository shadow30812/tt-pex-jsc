"""EP0 short-read retries with the management port idle throughout the data stage."""
import cocotb
from cocotb.triggers import ClockCycles
from test_usb_fs_device import device, U, firmware
from host.pex_usb_ep0 import EndpointZero, DEVICE
from host.pex_usb_retry import cached_read
from bench.rtl_autonomy import save, watch_host


@cocotb.test(timeout_time=8, timeout_unit="ms")
async def retry(dut):
    pex, exchange, _ = await device(dut)
    original = firmware("usb_fs_dev")
    ep = EndpointZero(pex, original.words)
    ack = bytes([U.PID["ACK"]])
    await exchange(U.token("SETUP"), gap=8)
    await exchange(U.data_packet("DATA0", bytes.fromhex("8006000100000400")), ack)
    assert await ep.setup()

    async def install(fw):
        await pex.ewrite(1, "DBG", 1)
        await pex.load(1, fw.words)
        await pex.configure(1, dict(fw.config, CLKDIV_INT=1))
        await pex.ewrite(1, "PC", 0)
        await pex.run(1)
        await ClockCycles(dut.clk, 100)

    cache = cached_read(DEVICE[:4])
    await install(cache)
    cs = []
    monitor = cocotb.start_soon(watch_host(dut, cs))
    await exchange(ack)
    await exchange(U.token("IN", addr=1))
    token = U.token("IN")
    await exchange(token[:-1] + bytes([token[-1] ^ 8]))
    expected = U.data_packet("DATA1", bytes.fromhex("12010002"))
    for _ in range(3):
        await exchange(token, expected)
    await exchange(ack)
    await exchange(token)
    monitor.cancel()
    assert not cs
    await install(original)
    await exchange(U.token("OUT"), gap=8)
    await exchange(U.data_packet("DATA1", []), ack)
    save("retry", [len(cache.words), expected.hex(), 3, cs])
