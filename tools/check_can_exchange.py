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
    def checkpoint(phase):
        e = dut.engines[0]
        if phase == 'saved':
            assert e.isr == 7, e.isr
        elif phase == 'off':
            assert e.y == 263 and e.isr == 0, (e.y, e.isr)
        elif phase == 'rearmed':
            assert e.isr == 0, e.isr
    bus = exchange(case, response, size, identifier, checkpoint)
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
    # Each success subtracts one, saturating at zero. Recovery resets the count.
    tec = {'clean': 0, 'full': 0, 'corrupt': 0, 'retry': 22, 'passive': 126, 'busoff': 256, 'recover': 6}[case]
    actual = dut.engines[0].y if case == 'busoff' else dut.engines[0].isr
    assert actual == tec, (case, actual, tec)
    answer = [bytes.fromhex('00ff55aa7e81f00f')[size-1] if size else 65535]
    if case!='busoff': answer.append(65535)
    if case in ('full', 'recover'): answer *= 2
    assert dut.engines[1].rxfifo == answer, (case, dut.engines[1].rxfifo,answer)
    return len(starts)


if __name__ == '__main__':
    for name in ('clean', 'full', 'corrupt', 'retry', 'passive', 'busoff', 'recover'):
        print(name, check(name), 'transmissions')
    for n in range(9):
        for ident, reply in [(0, (0, b'')), (0x123, RESPONSE), (0x7ff, (0x7ff, b'\xff'))]:
            check('clean', reply, n, ident)
    print('27 additional request and response combinations passed')
