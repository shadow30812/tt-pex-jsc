"""Two autonomous PEX chips on a resolved, nominal 1 Mbit/s digital CAN bus."""
from can_ref import wire_bits
from check_can_retries import sender
from helpers import firmware, go, install, owner
from test_can import chip


def receiver():
    dut = chip()
    install(dut, 0, firmware('can_ack_crc'), start=False)
    install(dut, 1, firmware('can_ack_line'), start=False,
            CDC_CTRL=0x531, CDC_BITP=800, CDC_PINS=(3 << 5) | 14)
    owner(dut, 0, 3)
    owner(dut, 19, 2)
    go(dut, 0, 1)
    return dut


def drive(dut):
    return dut.pins.uio_out & 1 if dut.pins.uio_oe & 1 else 1


def check(identifier, payload, fault):
    source, _ = sender(identifier, payload)
    sink = receiver()
    bits = wire_bits(identifier, payload)
    ack = 50*(len(bits)-9)
    starts, pulses = [], []
    # A bad delimiter at the receiver leaves the sender's local bus intact.
    # This isolates a receive-side error from the sender's form-error path.
    for tick in range(2*50*len(bits)+5000):
        tx, rx = drive(source), drive(sink)
        if not tx and (not starts or tick-starts[-1] > 50*len(bits)):
            starts.append(tick)
        age = tick-starts[-1] if starts else -1
        damage = fault and len(starts) == 1 and ack-50 <= age < ack
        if not rx:
            pulses.append(age)
            assert len(starts) == 1+int(fault), (identifier, payload, starts, age)
        bus = tx & rx
        source.step(0, bus << 3)
        sink.step(0, (0 if damage else bus) << 3)
        if source.irq_flags & 1:
            break
    assert source.irq_flags == (5 if fault else 1), (identifier, starts, source.irq_flags)
    assert sink.irq_flags == (3 if fault else 1), (identifier, sink.irq_flags)
    assert len(starts) == 1+int(fault)
    assert len(pulses) == 50 and abs(pulses[0]-ack) <= 3 and pulses[-1]-pulses[0] == 49


if __name__ == '__main__':
    total = 0
    for n in range(9):
        for ident, fill in [(0, bytes(8)), (0x123, bytes(range(8))), (0x7ff, b'\xff'*8)]:
            for fault in (False, True):
                check(ident, fill[:n], fault)
                total += 1
    print(f'{total} two-chip exchanges passed, including {total//2} forced retries')
