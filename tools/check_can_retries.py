"""Cycle-model regressions for the paired classic CAN sender at 50 MHz."""
import random

import pexasm
from can_ref import wire_bits
from helpers import go, install, owner
from partition import compile_pair
from test_can import chip


def sender(identifier, data):
    sources, plan = compile_pair(dict(transaction='can-data', identifier=identifier,
                                      hex=data.hex(), deadline_cycles=7000))
    dut = chip()
    for index, source in enumerate(sources):
        install(dut, index, pexasm.assemble(source), start=False)
    owner(dut, 0, 2)
    go(dut, 0, 1)
    return dut, plan


def step(dut, external=1):
    tx = dut.pins.uio_out & 1 if dut.pins.uio_oe & 1 else 1
    dut.step(0, (tx & external) << 3)
    return tx


def retries(dut, identifier, data):
    # Sample every cycle. Withhold ACK twice before allowing the frame to finish.
    bits = wire_bits(identifier, data)
    ack = len(bits) - 9
    for attempt in range(3):
        for _ in range(1400):
            if not step(dut):
                break
        else:
            raise AssertionError(('missing start', identifier, data.hex(), attempt))
        for clock in range(1, len(bits)*50):
            index = clock // 50
            tx = step(dut, int(attempt != 2 or index != ack))
            error = attempt != 2 and ack+1 <= index < ack+7
            assert tx == (0 if error else bits[index]), (identifier, attempt, clock)
    for _ in range(100):
        if dut.irq_flags == 5:
            return
        step(dut)
    raise AssertionError(('missing ACK error or completion IRQ', dut.irq_flags))


def late_peer(start, identifier):
    dut, _ = sender(0x123, b'\x01')
    for _ in range(start):
        assert step(dut) == 1
    for value in wire_bits(identifier, b''):
        for _ in range(50):
            assert step(dut, value) == 1, (start, identifier)
    assert any(not step(dut) for _ in range(1600)), 'sender failed to resume'


if __name__ == '__main__':
    rng = random.Random(57)
    seen = set()
    for _ in range(5000):
        ident = rng.randrange(2048)
        payload = rng.randbytes(rng.randrange(9))
        device, report = sender(ident, payload)
        alignment = report['body_bits'] % 16
        if alignment not in seen:
            retries(device, ident, payload)
            seen.add(alignment)
        if len(seen) == 16:
            break
    assert len(seen) == 16
    print('Two missed ACKs then a win at all 16 final word alignments')
    # Sweep an entire bit around the old 610-clock reproducer. This is
    # deliberately earlier than the final synchronizer latency window.
    for offset in range(585, 780):
        for peer_id in (0, 0x7ff, 0x555, 0x444):
            late_peer(offset, peer_id)
    print('780 late peer starts deferred correctly')
