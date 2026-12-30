"""Replay scheduled request/reply and error confinement on the cycle model."""
from can_exchange_ref import exchange, RESPONSE
from helpers import go, install, owner
from host.pex_can_exchange import images
from test_can import chip


def check(case, response=RESPONSE, size=8, identifier=0x123):
    dut = chip()
    for i, fw in enumerate(images(*response)):
        install(dut, i, fw, start=False)
    owner(dut, 0, 3)
    owner(dut, 19, 2)
    go(dut, 0, 1)
    bus = exchange(case, response, size, identifier)
    level = next(bus)
    while True:
        tx = dut.pins.uio_out & 1 if dut.pins.uio_oe & 1 else 1
        dut.step(0, (tx & level) << 3)
        try:
            level = bus.send(tx)
        except StopIteration as end:
            flags, starts = end.value
            break
    assert dut.irq_flags == flags, (case, dut.irq_flags, flags, starts)
    # The final two successful transmissions each subtract one, saturating at 0.
    tec = {'clean': 0, 'corrupt': 0, 'retry': 22, 'passive': 126, 'busoff': 256}[case]
    actual = dut.engines[0].y if case == 'busoff' else dut.engines[0].isr
    assert actual == tec, (case, actual, tec)
    return len(starts)


if __name__ == '__main__':
    for name in ('clean', 'corrupt', 'retry', 'passive', 'busoff'):
        print(name, check(name), 'transmissions')
    for n in range(9):
        for ident, reply in [(0, (0, b'')), (0x123, RESPONSE), (0x7ff, (0x7ff, b'\xff'))]:
            check('clean', reply, n, ident)
    print('27 additional request and response combinations passed')
