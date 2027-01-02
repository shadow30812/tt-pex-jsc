"""Execute emitted assembly against external I2C and sensor fixtures."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from challenge.model import Bus
from partition import compile_pair
from wire.peer import requests


class Bridge(Bus):
    active = None

    def tick(self,n):
        for _ in range(n):
            pad = self.chip.pins.uo_out >> 2
            if self.active is not None:
                self.inputs = self.active.step(self.t,pad)
            self.chip.step(2 | self.inputs << 3,self.lines())
            self.t += 1

    def high(self):
        self.scl = 1
        for _ in range(2000):
            self.tick(1)
            if self.lines() & 2:
                self.tick(61)
                return
        raise RuntimeError('stuck SCL')

    def read_peer(self,peer):
        self.active = peer
        self.send(0xa4,True)
        self.send(peer.channel)
        self.send(0xa5,True)
        value = 0
        for _ in range(8):
            value = value*2 + self.bit(1)
        self.bit(1)
        self.tick(30)
        self.sda = 0
        self.tick(33)
        self.high()
        self.sda = 1
        self.tick(64)
        peer.finish(value)
        return value


def run(spec):
    sources,report = compile_pair(spec)
    bridge = Bridge(sources)
    results = [bridge.read_peer(p) for p in requests(spec)]
    print(spec['command'],report['words'],report['bound_cycles'],bytes(results).hex(' '))
    return results


if __name__=='__main__':
    for file in sys.argv[1:]:
        run(json.loads(Path(file).read_text()))
