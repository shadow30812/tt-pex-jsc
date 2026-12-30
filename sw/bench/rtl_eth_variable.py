"""One load, changing Ethernet senders and lengths, unmodified 40 MHz engines."""
from base64 import b64encode
import random

import cocotb
from cocotb.triggers import ClockCycles, Timer
from scapy.layers.l2 import Ether

from bench.rtl_autonomy import save, watch_host
from bench.rtl_ethernet import halves, PRE
from bench.rtl_packet import fcs
from chip_timing import CLK_PS
from host.pex_eth_variable import variable_pair
from test import _codec_bench, _capture_pin


def cases():
    # Reuse the same image throughout. Every rejection precedes a valid request.
    yield 'ok', 64
    for kind, size, recovery in (
            ('runt', 63, 65), ('oversize', 1519, 1518), ('dst', 94, 66),
            ('group', 64, 83), ('type', 127, 128), ('fcs', 1518, 1517),
            ('body', 67, 67), ('short', 66, 69), ('partial', 70, 70),
            ('sfd', 64, 64), ('embedded', 1519, 129)):
        yield kind, size
        yield 'ok', recovery
    for size in (255, 256, 257, 511, 512, 513, 1023, 1024, 1025, 64):
        yield 'ok', size


def packet(rng, kind, size):
    peer = bytes([rng.randrange(128) << 1]) + rng.randbytes(5)
    station = bytes.fromhex('020001000000')
    token = rng.randbytes(2)
    req = bytearray(bytes(Ether(dst=station, src=peer, type=0x88b5)) +
                    token + rng.randbytes(size - 20))
    if kind in ('dst', 'group', 'type'):
        req[{'dst': 5, 'group': 6, 'type': 13}[kind]] ^= 1
    frame = bytearray(PRE + req + fcs(req))
    if kind in ('fcs', 'body', 'sfd'):
        frame[{'fcs': -1, 'body': 24, 'sfd': 7}[kind]] ^= 1
    elif kind == 'short':
        del frame[15:]
    elif kind == 'embedded':
        # A false start inside a jumbo frame must not escape into the next hunt.
        nested = req[:60]
        frame.extend(bytes(20) + PRE + nested + fcs(nested))
    reply = bytes(Ether(dst=peer, src=station, type=0x88b6)) + token + bytes(size - 20)
    wire = list(halves(frame))
    if kind == 'partial':
        wire.extend([0, 1, 1, 0, 0, 1])
    return wire, PRE + reply + fcs(reply), peer, token


@cocotb.test(timeout_time=40, timeout_unit='ms')
async def variable(dut):
    assert CLK_PS == 25000
    pex, codec, _ = await _codec_bench(dut)
    assert codec[1]
    for i, fw in enumerate(variable_pair()):
        assert len(fw.words) <= 64
        await pex.load(i, fw.words)
        await pex.configure(i, dict(fw.config, CLKDIV_INT=1))
    await pex.set_owner(0, 3)
    await pex.set_owner(19, 2)
    dut.uio_drv.value = 0xf7
    await pex.enable(3)
    await pex.run(0)
    await pex.run(1)
    await ClockCycles(dut.clk, 60)
    cs, wave, log = [], [], []
    monitor = cocotb.start_soon(watch_host(dut, cs))
    capture = _capture_pin(dut, 0, wave, idle=-1)
    rng = random.Random(0x8023)
    for index, (kind, size) in enumerate(cases()):
        wire, reply, peer, token = packet(rng, kind, size)
        wave.clear()
        for level in wire:
            dut.uio_drv.value = 0xf7 | (level << 3)
            await Timer(50, unit='ns')
        dut.uio_drv.value = 0xf7
        await ClockCycles(dut.clk, 1024 + (32 * len(reply) if kind == 'ok' else 0))
        samples = wave.copy()
        tag = index, kind, size, peer.hex()
        gap = None
        if kind == 'ok':
            assert 1 in samples, tag
            start = samples.index(1) - 2
            gap = start - 2 * len(wire)
            expected = [v for v in halves(reply) for _ in range(2)]
            assert gap >= 384 and all(v == 0 for v in samples[:start]), tag
            assert samples[start:start+len(expected)] == expected, tag
            assert all(v == 0 for v in samples[start+len(expected):]), tag
        else:
            assert all(v == 0 for v in samples), tag
        # Preserve every digital sample, including any release. Map -1/0/1 to 0/1/2.
        log.append(dict(kind=kind, size=size, peer=peer.hex(), token=token.hex(),
                        gap=gap, tx=b64encode(bytes(v+1 for v in samples)).decode()))
    monitor.cancel()
    capture.cancel()
    assert not cs
    save('eth-variable', log)
