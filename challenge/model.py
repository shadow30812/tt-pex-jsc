"""Run new transactions through both emitted IMEM images in the Python cycle model."""
import argparse
import json
from pathlib import Path

import pexasm
from helpers import install, owner
from partition import compile_pair
from pexsim import Chip, regs as R

SPEC = Path(__file__).resolve().parents[1]/'sw/partition/examples/vane.json'


class Bus:
    def __init__(self, sources):
        self.chip = c = Chip(has_codec=[False, True], has_crc=[True, False])
        for i, source in enumerate(sources):
            install(c, i, pexasm.assemble(source), CLKDIV_INT=1)
        c.write_reg(R.GLOBAL['PIN_OD'], 3)
        c.write_reg(R.GLOBAL['PIN_FILT0'], 15)
        c.write_reg(R.eng(0, 'TXFIFO'), 0x52)
        self.sda = self.scl = 1
        self.pads = self.inputs = self.t = 0
        self.commands = []
        self.tick(10)
        for i in (0, 1, 13, 14, 15):
            owner(c, i, 2 if i < 2 else 3)
        self.tick(32)

    def lines(self):
        return (self.sda | self.scl << 1) & ~self.chip.pins.uio_oe

    def tick(self, n):
        for _ in range(n):
            pads = self.chip.pins.uo_out >> 2
            delta = self.pads ^ pads
            self.pads = pads
            if pads & 4:
                if delta & 4:
                    self.count = self.command = 0
                if delta & 2:
                    if pads & 2:
                        if self.count < 11:
                            self.command |= (pads & 1) << self.count
                        self.count += 1
                    else:
                        self.fall = self.t
                        if self.count == 11:
                            self.commands.append(self.command)
                if not pads & 2 and 11 <= self.count < 27:
                    if self.t-self.fall == (self.delay if self.count == 11 else 1):
                        bit = self.pair >> (26-self.count) & 1
                        self.inputs = 6 if len(self.commands) <= self.busy else 2 | bit
            elif not delta & 4:
                self.inputs = 0
            self.chip.step(2 | self.inputs << 3, self.lines())
            self.t += 1

    def high(self):
        self.scl = 1
        for _ in range(800):
            self.tick(1)
            if self.lines() & 2:
                self.tick(61)
                return
        raise RuntimeError('SCL timeout')

    def bit(self, b):
        self.tick(31)
        self.sda = b
        self.tick(32)
        self.high()
        value = self.lines() & 1
        self.scl = 0
        return value

    def send(self, byte, start=False):
        if start:
            self.bit(1)
            self.scl = 1
            self.sda = 0
            self.tick(63)
            self.scl = 0
        for i in reversed(range(8)):
            self.bit(byte >> i & 1)
        if self.bit(1):
            raise RuntimeError('NACK')

    def read(self, selector, value, busy, delay, corrupt):
        self.pair = value << 8 | (255 ^ value ^ corrupt)
        self.delay, self.busy = delay, busy
        self.commands.clear()
        self.send(0xa4, True)
        self.send(selector)
        self.send(0xa5, True)
        result = 0
        for _ in range(8):
            result = result*2 + self.bit(1)
        self.bit(1)
        self.tick(30)
        self.sda = 0
        self.tick(33)
        self.high()
        self.sda = 1
        self.tick(64)
        expected = 254 if busy == 2 else 255 if corrupt or value > 253 else value
        print(f'channel {selector:02X}  request {self.commands}  busy {busy}  '
              f'pair {self.pair:04X}  I²C {result:02X}  expected {expected:02X}')
        if result != expected or self.commands != [selector | 0x500]*min(2, busy+1):
            raise RuntimeError('wire mismatch')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--slow', action='store_true')
    for key, limit, default in [('channel',255,127), ('value',255,42), ('busy',2,1),
                                ('delay',43,43), ('corrupt',255,0)]:
        p.add_argument('--'+key, type=lambda x: int(x,0), default=default,
                       choices=range(7 if key=='delay' else 0, limit+1), metavar=key.upper())
    a = p.parse_args()
    spec = json.loads(SPEC.read_text())
    if a.slow:
        spec['objective'] = 'slowest'
    sources, report = compile_pair(spec)
    bus = Bus(sources)
    bus.read(a.channel, a.value, a.busy, a.delay, a.corrupt)
    bus.read(0, 10, 2, 7, 0)
    bus.read(255, 253, 0, 13, 1)
    bus.read(255, 253, 0, 13, 0)
