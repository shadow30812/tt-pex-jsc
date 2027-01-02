"""Edge-level peer for the compiled gateway. Independent of compiler code."""


def bits(value, spec):
    order = range(spec['width'])
    if spec['order'] == 'msb':
        order = reversed(order)
    return [value >> k & 1 for k in order]


def requests(s):
    top = (1 << s['width']) - 1
    # The last read uses the same channel as the missing READY case.
    for channel, value, busy, error, wait in [
        (0,0,0,0,7), (255,top,1,0,s['timeout']-5),
        (83,top//2,2,0,7), (41,1,0,1,7), (169,0,0,0,None),
        (169,top//3,0,0,s['timeout']-5)]:
        yield Peer(s,channel,value,busy,error,wait)


class Peer:
    def __init__(self, s, channel, data, busy, error, wait):
        self.channel = channel
        self.cmd = [int(x) if x.isdigit() else channel >> (ord(x)-97) & 1
                    for x in s['command']]
        self.reply = bits(data,s)
        if s['check_xor'] is not None:
            self.reply += bits(data ^ s['check_xor'] ^ error,s)
        else:
            error = 0
        self.busy, self.wait = busy,wait
        self.attempts = min(busy+1,1+s['retry'])
        self.expected = (253 if wait is None else 254 if busy > s['retry']
                         else 255 if error else data ^ s['result_xor'])
        self.half = s['half']
        self.edges = []
        self.pad = self.input = self.attempt = 0

    def step(self,t,pad):
        delta = self.pad ^ pad
        old = self.input
        self.pad = pad
        assert 0 <= pad < 8
        if delta & 4:
            assert pad in (0,4) and not delta & 2, ('select',pad)
            if pad:
                self.attempt += 1
                assert self.attempt <= self.attempts
                self.n = 0
                self.low = t
                self.ready = None
            else:
                assert self.n == len(self.cmd) + (len(self.reply) if self.wait and self.attempt > self.busy else 0)
                assert t-self.low >= self.half
                if self.wait is not None:
                    assert self.ready is not None
                else:
                    assert t-self.low >= 12
        if pad & 4:
            if delta & 2:
                if pad & 2:
                    if self.n == len(self.cmd):
                        assert self.ready is not None and self.attempt > self.busy
                    elif self.n:
                        assert t - self.low == self.half
                    if self.n < len(self.cmd):
                        assert self.cmd[self.n] == pad & 1, ('command', self.cmd, self.n,pad)
                    else:
                        assert self.input & 1 == self.reply[self.n-len(self.cmd)]
                    self.n += 1
                    self.high = t
                else:
                    assert t-self.high == self.half
                    self.low = t
            if not pad & 2:
                k = self.n-len(self.cmd)
                if k == 0 and t-self.low == self.wait:
                    self.input = 6 if self.attempt <= self.busy else 2 | self.reply[0]
                    self.ready = t
                if 0 < k < len(self.reply) and t-self.low == 1:
                    self.input = 2 | self.reply[k]
        elif not delta & 4:
            self.input = 0
            assert pad == 0
        if delta or old != self.input:
            self.edges.append([t,pad,self.input])
        return self.input

    def finish(self,value):
        assert self.attempt == self.attempts and not self.pad
        assert value == self.expected, (self.channel,value,self.expected)
