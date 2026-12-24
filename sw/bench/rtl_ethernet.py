"""Fixed 10 Mbit/s Ethernet frame, digital Manchester interface at 40 MHz."""
import zlib

import cocotb
from cocotb.triggers import ClockCycles, Timer

from chip_timing import CLK_PS
from test import R, _capture_pin, _codec_bench

PRE = b"\x55" * 7 + b"\xd5"
BODY = bytes.fromhex("ffffffffffff 020000000001 88b5") + b"".join(
    i.to_bytes(2, "little") for i in reversed(range(23)))
FCS = zlib.crc32(BODY).to_bytes(4, "little")
FRAME = PRE + BODY + FCS


def halves(packet):
    for byte in packet:
        for i in range(8):
            bit = (byte >> i) & 1
            yield 1 - bit
            yield bit


async def setup(dut, tx, suffix=1, ethertype=0x88B5):
    assert CLK_PS == 25000
    pex, codec, _ = await _codec_bench(dut)
    from helpers import firmware
    from host.pex_eth import frame_words
    assert codec[1]
    fw = firmware("eth_tx" if tx else "eth_rx")
    assert len(fw.words) <= 64
    await pex.load(1, fw.words)
    await pex.configure(1, dict(fw.config, CLKDIV_INT=1, CDC_BITP=64,
                                CDC_CTRL=0x205 if tx else 5, CDC_PINS=0 if tx else 3 << 5))
    if tx:
        await pex.set_owner(0, 3)
    else:
        dut.uio_drv.value = 0xF7
    await pex.enable(2)
    await pex.push(1, frame_words(suffix, ethertype))
    return pex


@cocotb.test(timeout_time=2, timeout_unit="ms")
@cocotb.parametrize(alternate=[False, True])
async def transmit(dut, alternate):
    if alternate:
        pex = await setup(dut, True, 0xCAFE, 0x88B6)
        body = BODY[:10] + bytes.fromhex("cafe88b6") + BODY[14:]
    else:
        pex = await setup(dut, True)
        body = BODY
    frame = PRE + body + zlib.crc32(body).to_bytes(4, "little")
    assert len(frame) == 72 and zlib.crc32(frame[8:]) == 0x2144DF1C
    wave = []
    task = _capture_pin(dut, 0, wave, idle=-1)
    await pex.run(1)
    await ClockCycles(dut.clk, 3000)
    task.cancel()
    assert await pex.read(R.IRQ_FLAGS) & 1
    assert not (await pex.eread(1, "CDC_STAT") & 0x8400)
    start = wave.index(1) - 2
    expected = [level for level in halves(frame) for _ in range(2)]
    assert start >= 0 and wave[start:start+2304] == expected
    assert wave[start+2304:start+2688] == [0]*384
    dut._log.info(f"576 bits in 57.6 us, FCS {frame[-4:].hex()}, 9.6 us idle checked")


@cocotb.test(timeout_time=2, timeout_unit="ms")
@cocotb.parametrize(case=[*range(16), "slow", "fast", "payload", "fcs", "sfd", "type"])
async def receive(dut, case):
    pex = await setup(dut, False)
    await pex.run(1)
    phase = case if isinstance(case, int) else 7
    await Timer(1_000_000 + phase * CLK_PS // 16, unit="ps")
    packet = bytearray(FRAME)
    errors = {"payload": 35, "fcs": -1, "sfd": 7, "type": 20}
    if case in errors:
        packet[errors[case]] ^= 0x80
    half_ps = {"slow": 50005, "fast": 49995}.get(case, 50000)
    for level in halves(packet):
        dut.uio_drv.value = 0xF7 | level << 3
        await Timer(half_ps, unit="ps")
    dut.uio_drv.value = 0xF7
    await ClockCycles(dut.clk, 30)
    flags = await pex.read(R.IRQ_FLAGS) & 3
    assert not (await pex.eread(1, "CDC_STAT") & 0x4000)
    assert flags == (2 if case in errors else 1)
