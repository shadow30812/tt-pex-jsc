"""Hold off management SPI while the USB host repeatedly polls EP0."""
import cocotb
from cocotb.triggers import ClockCycles
from test_usb_fs_device import device, U
from bench.rtl_autonomy import watch_host, now, save


@cocotb.test(timeout_time=5, timeout_unit="ms")
@cocotb.parametrize(polls=[1, 8, 32])
async def service(dut, polls):
    pex, exchange, queue = await device(dut)
    setup = bytes(U.GET_DESCRIPTOR[:6] + [4, 0])
    await exchange(U.token("SETUP"), gap=8)
    await exchange(U.data_packet("DATA0", setup), bytes([U.PID["ACK"]]))
    frames = []
    watch = cocotb.start_soon(watch_host(dut, frames))
    start = now()
    for _ in range(polls):
        await ClockCycles(dut.clk, 1200)
        await exchange(U.token("IN"), bytes([U.PID["NAK"]]))
    elapsed = now()-start
    watch.cancel()
    assert not frames and elapsed == polls * 1440
    _, words = await pex.pop(0, 4)
    assert b"".join(w.to_bytes(2, "little") for w in words) == setup
    answer = U.data_packet("DATA1", U.DEVICE_DESC[:4])
    await queue(answer)
    await exchange(U.token("IN"), answer)
    await exchange(bytes([U.PID["ACK"]]))
    await exchange(U.token("OUT"), gap=8)
    await exchange(U.data_packet("DATA1", []), bytes([U.PID["ACK"]]))
    save(f"ep0-{polls}", dict(naks=polls, cycles=elapsed, host_frames=frames,
                              response=answer.hex(), status_ack=True))
