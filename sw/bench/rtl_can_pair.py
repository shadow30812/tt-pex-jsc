"""Cross-check two loaded PEX instances with no scripted ACK or retry."""
import cocotb
import pexasm
from cocotb.triggers import FallingEdge
from test import Pex, reset, R
from bench.rtl_autonomy import watch_host, save
from can_ref import wire_bits, decode
from partition import compile_pair
from helpers import firmware


def drive(node):
    return (int(node.uio_out.value) & 1) if int(node.uio_oe.value) & 1 else 1


@cocotb.test(timeout_time=3, timeout_unit='ms')
@cocotb.parametrize(fault=[False, True])
async def pair(dut, fault):
    tx, rx = dut.source_node, dut.sink_node
    reset_tx = cocotb.start_soon(reset(tx))
    await reset(rx)
    await reset_tx
    a, b = Pex(tx), Pex(rx)
    ident = 0x123
    payload = bytes.fromhex('00ff55aa7e81f00f')
    bits = wire_bits(ident, payload)
    programs, _ = compile_pair(dict(transaction='can-data', identifier=ident,
                                    hex=payload.hex(), deadline_cycles=7000))
    for i, name in enumerate(('can_ack_crc', 'can_ack_line')):
        sender = pexasm.assemble(programs[i])
        receiver = firmware(name)
        await a.load(i, sender.words)
        await a.configure(i, sender.config)
        await b.load(i, receiver.words)
        cfg = dict(receiver.config)
        if i:
            cfg.update(CDC_CTRL=0x531, CDC_BITP=800, CDC_PINS=(3 << 5) | 14)
        await b.configure(i, cfg)
    await a.set_owner(0, 2)
    await b.set_owner(0, 3)
    await b.set_owner(19, 2)
    for host in (b, a):
        await host.enable(3)
        await host.run(1)
        await host.run(0)
    cs, events, starts, lows, frame = [], [], [], [], []
    monitors = [cocotb.start_soon(watch_host(n, cs)) for n in (tx, rx)]
    ack = (len(bits)-9)*50
    prev = None
    for t in range(2*50*len(bits)+5000):
        await FallingEdge(tx.clk)
        x, y = drive(tx), drive(rx)
        if not x and (not starts or t-starts[-1] > 50*len(bits)):
            starts.append(t)
        age = t-starts[-1] if starts else -1
        corrupt = fault and len(starts) == 1 and ack-50 <= age < ack
        bus = x & y
        tx.uio_drv.value = 0xf7 | (bus << 3)
        rx.uio_drv.value = 0xf7 | ((0 if corrupt else bus) << 3)
        if (x, y, corrupt) != prev:
            events.append([t, x, y, int(corrupt)])
            prev = (x, y, corrupt)
        if not y:
            assert len(starts) == 1+int(fault)
            lows.append(age)
        if len(starts) == 1+int(fault) and age % 50 == 25 and age < len(bits)*50:
            frame.append(bus)
    for monitor in monitors:
        monitor.cancel()
    assert not cs and len(starts) == 1+int(fault), (cs, starts)
    assert len(lows) == 50 and abs(lows[0]-ack) <= 3 and lows[-1]-lows[0] == 49
    assert frame[-9] == 0 and decode(frame) == (ident, payload)
    flags = [await a.read(R.IRQ_FLAGS), await b.read(R.IRQ_FLAGS)]
    assert flags == ([5, 3] if fault else [1, 1]), flags
    save('pair-retry' if fault else 'pair-clean', [starts, flags, events])
