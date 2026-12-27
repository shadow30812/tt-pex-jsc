"""One-shot 10 Mbit/s Ethernet transmission, arbitrary MACs and bounded payload."""
import os
from pathlib import Path
from struct import pack
import cocotb
from host.pex_packets import examples
from cocotb.triggers import ClockCycles
from chip_timing import CLK_PS
from host.pex_eth import compile_packet
from test import _codec_bench, _capture_pin, R


def fcs(body):
    state = 0xFFFFFFFF
    for byte in body:
        state ^= byte
        for _ in range(8):
            state = (state >> 1) ^ (0xEDB88320 if state & 1 else 0)
    return (state ^ 0xFFFFFFFF).to_bytes(4, "little")


@cocotb.test(timeout_time=5, timeout_unit="ms")
@cocotb.parametrize(length=[0, 46, 47, 54])
async def packet(dut, length):
    assert CLK_PS == 25000
    pex, codec, _ = await _codec_bench(dut)
    assert codec[1]
    dst = b"\xff"*6 if not length else bytes.fromhex("020304050607")
    src = bytes.fromhex("02112233abcd")
    payload = bytes((i*73+length) & 255 for i in range(length))
    await send(dut, pex, dst, src, 0x88B6, payload)


@cocotb.test(timeout_time=5, timeout_unit="ms")
@cocotb.parametrize(name=list(examples()))
async def network(dut, name):
    assert CLK_PS == 25000
    pex, codec, _ = await _codec_bench(dut)
    assert codec[1]
    data = await send(dut, pex, *examples()[name])
    folder = Path(os.environ["PEX_CAPTURES"])
    folder.mkdir(parents=True, exist_ok=True)
    # Classic Ethernet PCAP starts at the destination MAC and omits the FCS.
    header = pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1)
    record = pack("<IIII", 0, 0, len(data), len(data))
    (folder / (name + ".pcap")).write_bytes(header + record + data)


async def send(dut, pex, dst, src, ethertype, payload):
    programs, fifo = compile_packet(dst, src, ethertype, payload)
    for e, program in enumerate(programs):
        await pex.load(e, program.words)
        cfg = dict(program.config, CLKDIV_INT=1)
        if e:
            cfg.update(CDC_BITP=64, CDC_CTRL=0x205, CDC_PINS=0)
        await pex.configure(e, cfg)
    await pex.set_owner(0, 3)
    await pex.enable(3)
    await pex.push(1, fifo)
    await pex.run(0)
    wave = []
    task = _capture_pin(dut, 0, wave, idle=-1)
    await pex.run(1)
    await ClockCycles(dut.clk, 3400)
    task.cancel()
    assert await pex.read(R.IRQ_FLAGS) & 1
    assert not (await pex.eread(1, "CDC_STAT") & 0x8400)
    body = dst + src + ethertype.to_bytes(2, "big") + payload + bytes(max(0, 46-len(payload)))
    expected = b"\x55"*7 + b"\xd5" + body + fcs(body)
    start = wave.index(1)-2
    assert start >= 0
    decoded = bytearray()
    for i in range(len(expected)):
        value = 0
        for bit in range(8):
            j = start + i*32 + bit*4
            v = wave[j+2]
            assert wave[j:j+4] == [1-v, 1-v, v, v]
            value |= v << bit
        decoded.append(value)
    assert bytes(decoded) == expected
    end = start+len(expected)*32
    assert wave[end:end+384] == [0]*384
    return bytes(decoded[8:-4])
