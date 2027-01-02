"""Tick-level Pebble Echo 8 peer. Call accept before step on the acceptance tick."""


class Peer:
    def __init__(self, q, attempts):
        self.t = -1
        self.pulse = self.echo = self.tx = self.clk = self.frame = 0
        self.pending = self.echo_start = self.end = None
        self.hold_until = -1
        self.tx_changed = -100
        self.done = True
        if q is not None:
            self.accept(0, q, attempts)

    def accept(self, t, q, attempts):
        assert self.done and t == self.t + 1 and 0 <= q <= 255
        assert len(attempts) == (1 if attempts[0][0] == 'ok' else 2)
        assert all(k in ('ok', 'bad', 'silent') and
                   (k == 'silent' or 0 <= r <= 255) for k, r in attempts)
        self.q, self.attempts = q, tuple(attempts)
        self.done = False
        self.index = 0
        self.latest = t + 4096

    def _service(self, t, pulse, echo):
        if pulse and not self.pulse:
            assert self.pending is None, (t, 'missed echo')
            self.pending = t
        if echo and not self.echo:
            assert self.pending is not None and 1 <= t-self.pending <= 32, (t, 'echo rise')
            self.pending = None
            self.echo_start = t
        elif self.echo and not echo:
            assert 8 <= t-self.echo_start <= 32, (t, 'echo width')
            self.echo_start = None
        if echo:
            assert t-self.echo_start < 32, (t, 'echo stuck high')
        if self.pending is not None:
            assert t-self.pending < 32, (t, 'missing echo')
        self.pulse, self.echo = pulse, echo

    def step(self, t, pads, pulse):
        assert t == self.t + 1
        self.t = t
        frame, clk, tx, echo = ((pads >> i) & 1 for i in range(4))
        self._service(t, pulse, echo)
        if tx != self.tx:
            assert t > self.hold_until, (t, 'TX hold')
            self.tx_changed = t
        ready = rx = 0
        if not self.frame:
            if not self.done:
                assert t <= self.latest, (t, 'late frame')
            if frame:
                assert not self.done and not clk, (t, 'unexpected frame or CLK high')
                assert self.end is None or t-self.end >= 64, (t, 'frame gap')
                self.kind, r = self.attempts[self.index]
                if self.kind != 'silent':
                    self.reply = (r << 8) | ((255-r) ^ int(self.kind == 'bad'))
                self.edge = t
                self.count = 0
                self.ready_at = None
        else:
            dt = t-self.edge
            if not frame:
                assert not self.clk and not clk, (t, 'frame closes on high clock')
                if self.kind == 'silent':
                    assert self.count == 8 and 512 <= dt <= 2048, (t, 'silent close', dt)
                else:
                    assert self.count == 24 and 16 <= dt <= 1024, (t, 'reply close', dt)
                self.end = t
                self.index += 1
                self.done = self.index == len(self.attempts)
                self.latest = t + 2048
            elif not self.clk and self.count == 24:
                assert not clk and dt <= 1024, (t, 'extra clock or late close')
            elif not self.clk and self.count == 8 and self.kind == 'silent':
                assert not clk and dt <= 2048, (t, 'clock or late close during silence')
            else:
                if not self.clk and self.count == 8:
                    dt = t-self.ready_at
                    minimum = 8
                else:
                    minimum = 32
                assert dt <= 1024, (t, 'late clock', self.count)
                if clk != self.clk:
                    assert dt >= minimum, (t, 'early clock', self.count, dt)
                    self.edge = t
                    if clk:
                        self.count += 1
                        assert t-self.tx_changed >= 8, (t, 'TX setup')
                        self.hold_until = t+8
                        expected = (self.q >> (8-self.count)) & 1 if self.count <= 8 else 0
                        assert tx == expected, (t, 'TX bit', self.count, expected, tx)
                    elif self.count == 8 and self.kind != 'silent':
                        self.ready_at = t+64+16*(self.q % 16)
        if not frame:
            assert not (clk or tx), (t, 'idle outputs')
        else:
            if self.count >= 9:
                assert not tx, (t, 'TX during reply')
            if self.ready_at is not None and t >= self.ready_at:
                ready = 1
                bit = min(15, self.count - 8 - clk)
                rx = (self.reply >> (15-bit)) & 1
        self.frame, self.clk, self.tx = frame, clk, tx
        return ready | (rx << 1)

    def finish(self):
        assert self.done and not self.frame, (self.t, 'unfinished request')
        assert self.pending is None and not self.echo, (self.t, 'unfinished echo')


def _test():
    def run(fault):
        p = Peer(0x85, [('silent', 0), ('bad', 0x3c)])
        def drive(n, pads):
            for _ in range(n):
                t = p.t+1
                echo = 20 <= t < 28 and fault != 'echo'
                yield p.step(t, pads | (8*echo), int(16 <= t < 64))
        def send(n, pads):
            return list(drive(n, pads))
        send(10, 0)
        for i in range(2):
            for b in '10000101':
                data = 4*int(b)
                send(31 if fault == 'phase' else 32, 1+data)
                send(32, 3+data)
            if i == 0:
                assert not any(send(512, 1))
                send(63 if fault == 'gap' else 64, 0)
            else:
                assert not any(send(144, 1))
                send(7 if fault == 'ready' else 8, 1)
                for j, b in enumerate('0011110011000010'):
                    if j:
                        send(32, 1)
                    assert send(32, 3) == [1+2*int(b)]*32
                send(16, 1)
                send(64, 0)
        p.finish()
    run(None)
    for fault in ('echo', 'phase', 'gap', 'ready'):
        try:
            run(fault)
        except AssertionError as error:
            print(fault, 'rejected', error)
        else:
            raise AssertionError(fault)
    print('peer self-test passed')


if __name__ == '__main__':
    _test()
