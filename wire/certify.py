"""Check a restricted PEX binary pair using ISA v1. See certificates.md."""
import argparse
import json
from pathlib import Path


GATEWAY = [int(w, 16) for w in """
7c01 5ca0 6047 20a0 2020 1087 0003 60a3 7027 2021 20a1 3001 0089 6026  a0e1 1043
6026 a0cf 10e7 2021 7000 20a1 2021 68ab 5830 58a0 7827 4c01 20a1 2021  009b 7001
60a3 20a1 3001 6026 a0cf 10d6 0003 2021 7000 20a1 2021 7001 60a3 7027  20a1 3001
f060 20e2 10bb 00ae 7800 5830 fc00 20a1 2021 7001 002d 6026 a0cf 10c3  0007
""".split()]

# ACK falling edge to visible read token, including synchronization and slack.
TOKEN = 15


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items), 'duplicate JSON key')
    return obj


def read(path):
    obj = json.loads(path.read_text(), object_pairs_hook=unique)
    require(type(obj) is dict, f'expected object in {path}')
    return obj


def image(directory, engine):
    obj = read(directory / f'e{engine}.json')
    require(set(obj) == {'words', 'config'}, 'image fields')
    words = obj['words']
    require(type(words) is list and 1 <= len(words) <= 64 and
            all(type(w) is int and 0 <= w <= 65535 for w in words), 'IMEM')
    ctrl, shift, pins, side = (322, 2048, 1448, 3584) if engine else (42, 0, 1024, 288)
    expected = dict(WRAP=len(words)-1, EXECCTRL=ctrl, SHIFTCTRL=shift,
                    PINCTRL0=pins, PINCTRL1=side, CLKDIV_INT=1, CLKDIV_FRAC=0)
    require(obj['config'] == expected and all(type(v) is int for v in obj['config'].values()),
            f'E{engine} config')
    return words


class Decoder:
    """Consume all words. Unmasked bits (including side and delay) must match."""
    def __init__(self, words):
        self.words = words
        self.pc = 0

    def peek(self):
        require(self.pc < len(self.words), 'truncated E1')
        return self.words[self.pc]

    def take(self, base, variable=0):
        w = self.peek()
        require(w & ~variable == base, f'E1 PC {self.pc}: unexpected {w:04x}')
        self.pc += 1
        return w & variable

    def constant(self, load):
        return self.take(load, 255) * 256 + self.take(load, 255)

    def phase(self, side, op, loop=None):
        # OUT/IN or NOP followed by optional padding, then (low reply
        # or high command only) a mandatory decrement back to the header.
        prefix = side << 10
        ticks = 1 + (self.take(prefix | op, 0x300) >> 8) if op is not None else 0
        if self.peek() & ~0x300 == prefix | 0xf000:
            ticks += 1 + (self.take(prefix | 0xf000, 0x300) >> 8)
        if loop is not None:
            ticks += 1 + (self.take(prefix | 0x80 | loop, 0x300) >> 8)
        return ticks

    def command(self):
        self.take(0x50a0)  # selector
        reverse = self.take(0x6047, 0x10)
        ys = list(range(256))
        if reverse:
            ys = [int(f'{v:016b}'[::-1], 2) for v in ys]
        while self.peek() & 0xfff0 in (0xa0d0, 0xa0f0):
            shift = self.peek() & 0xfff0
            n = self.take(shift, 15)
            ys = [(y << n) & 65535 if shift == 0xa0d0 else y >> n for y in ys]
        if self.peek() >> 12 == 8:
            literal = self.constant(0x8000)
            self.take(0xa050)
            ys = [(y + literal) & 65535 for y in ys]
        self.take(0x50a0)  # token
        attempt = self.pc
        self.take(0x68c2)  # OSR = Y, SELECT high
        length = 1 + self.take(0x7820, 31)
        require(length <= 15 and max(ys) < 1 << length, 'command overlaps spare bits')
        # Recover each bit as a truth table over all 256 selector values.
        table = {tuple((v >> i) & 1 for v in range(256)): chr(97+i) for i in range(8)}
        table.update({(b,)*256: str(b) for b in (0, 1)})
        cmd = ''.join(table.get(tuple(y >> i & 1 for y in ys), '?') for i in range(length))
        body = cmd.strip('01')
        require(body and (body in 'abcdefgh' or body in 'hgfedcba'), 'selector slice')
        return cmd, attempt

    def analyze(self):
        cmd, attempt = self.command()
        send = self.pc
        half = self.phase(2, 0x4001)
        require(3 <= half <= 8 and self.phase(3, None, send) == half, 'command timing')
        self.take(0x6803)  # clear G13
        timeout = self.take(0xd880, 63)
        require(timeout >= 12, 'timer')
        self.take(0x2889)  # WAIT G9 immediately after TMR
        on_timeout = self.take(0x18c0, 63)
        on_busy = self.take(0x1880, 63)
        self.take(0x68a3)
        count = 1 + self.take(0x7820, 31)
        sample = self.pc
        require(self.phase(3, 0xf000) == half and
                self.phase(2, 0x3001, sample) == half, 'sample timing')
        post = self.pc

        lsb = self.peek() == 0x6036
        if lsb:
            self.take(0x6036)
            if count < 16:
                self.take(0xa0e0 | (16-count))  # SHR X
            self.take(0x60c1)
        else:
            self.take(0x60c6)
        checked = not lsb and self.peek() & 0xfff0 == 0x4020
        if checked:
            width = self.take(0x4020, 15)
            self.take(0x4040 | width)
        else:
            width = self.take(0x4040, 15)
            if lsb and self.peek() & 0xfff0 == 0x4020:
                self.take(0x4020 | width)
                checked = True
        require(1 <= width <= 8 and count == width*(1+checked), 'field width')
        check = None
        if checked:
            self.take(0xa080)
            self.take(0x60c2)
            check = self.constant(0x9000)
            require(check < 1 << width, 'check mask')
            invalid = self.take(0x1040, 63)
            compare_end = self.pc
            self.take(0x6047)
        flip = 0
        if self.peek() >> 12 == 8:
            flip = self.constant(0x8000)
            require(flip <= 255, 'result mask')
            self.take(0xa090)
        deliver = self.take(0, 63)
        good_end = self.pc
        if checked:
            require(invalid == self.pc, 'invalid target')
            self.take(0x6043)
            self.take(0x90ff)
            self.take(deliver)
        require(on_timeout == self.pc, 'timeout target')
        self.take(0x6043)
        self.take(0x90fd)
        self.take(deliver)
        require(on_busy == self.pc, 'busy target')
        retry = self.peek() == 0x6022
        if retry:
            self.take(0x6022)
            self.take(0xa0ef)
            again = self.take(0x40, 63)
        else:
            self.take(0xf000)
        self.take(0x6043)
        self.take(0x90fe)
        require(deliver == self.pc, 'delivery target')
        self.take(0xa0d8)
        self.take(0x60a2)
        self.take(0x5030)
        self.take(0)
        if retry:
            require(again == self.pc, 'retry target')
            self.take(0x8080)
            self.take(0x8000)
            self.take(0xa050)
            self.take(attempt)
        require(self.pc == len(self.words), 'trailing code')

        # Through JMP FLAG inclusive. Charge the full WAIT even on success.
        common = 2 + 2*half*len(cmd) + 2 + timeout + 1
        data = common + 3 + 2*half*count
        costs = dict(timeout=common+3, busy=common+1+deliver-on_busy,
                     good=data+good_end-post)
        if checked:
            costs['invalid'] = data + compare_end-post + 3
        paths = {}
        for n in range(1+retry):
            for outcome, cost in costs.items():
                if retry and n == 0 and outcome == 'busy':
                    continue
                # Busy branch, marker test, load/add marker and jump.
                prefix = n * (common + 1 + 3 + 4)
                paths['retry_'*n + outcome] = TOKEN + attempt + prefix + cost + 3
        return dict(transaction='wire', command=cmd, timeout=timeout, half=half,
                    retry=int(retry), order='lsb' if lsb else 'msb', width=width,
                    check_xor=check, result_xor=flip), paths


def certify(directory, spec=None):
    require(image(directory, 0) == GATEWAY, 'gateway identity')
    words = image(directory, 1)
    recovered, paths = Decoder(words).analyze()
    report = read(directory / 'report.json')
    deadline = report.get('deadline_cycles')
    claimed = report.get('bound_cycles')
    bound = max(paths.values())
    require(type(deadline) is int and type(claimed) is int and
            bound <= claimed < deadline <= 65535, 'bound or deadline')
    recovered['deadline_cycles'] = deadline
    if spec is not None:
        require(json.dumps(recovered, sort_keys=True) == json.dumps(spec, sort_keys=True),
                'declaration mismatch')
    return dict(spec=recovered, spec_checked=spec is not None, words=[len(GATEWAY), len(words)],
                token_cycles=TOKEN, paths=paths, bound_cycles=bound)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--spec', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(certify(args.directory, read(args.spec) if args.spec else None), indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
