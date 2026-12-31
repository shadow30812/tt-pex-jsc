"""Pi 5 controller. Both lines are open drain. Record observed SDA and SCL."""
import datetime
import json
import time
from contextlib import ExitStack

import gpiod
import random


def record(**values):
    print(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                          **values)), flush=True)


class OpenDrain:
    """Avoid reconfiguring a released line, especially SCL during stretch."""
    def __init__(self, line):
        self.line = line
        self.value = 1

    def set_value(self, value):
        if self.value != value:
            self.line.set_value(value)
            self.value = value

    def get_value(self):
        return self.line.get_value()


def tick():
    time.sleep(0.00005)


def high():
    scl.set_value(1)
    start = time.monotonic_ns()
    tick()
    low = not scl.get_value()
    while not scl.get_value():
        if time.monotonic_ns() - start > 200_000_000:
            raise TimeoutError("SCL stuck low")
        tick()
    if low:
        stretches.append([len(samples), time.monotonic_ns() - start])
    tick()


def start():
    sda.set_value(1)
    tick()
    high()
    if not sda.get_value():
        raise RuntimeError("SDA not released")
    sda.set_value(0)
    tick()
    scl.set_value(0)
    tick()


def stop():
    sda.set_value(0)
    tick()
    high()
    sda.set_value(1)
    tick()
    if not (sda.get_value() and scl.get_value()):
        raise RuntimeError("bus busy after STOP")


def bit(value):
    sda.set_value(value)
    tick()
    high()
    level = sda.get_value()
    tick()
    if not scl.get_value() or sda.get_value() != level:
        raise RuntimeError("unstable high phase")
    samples.append(str(level))
    scl.set_value(0)
    tick()
    return level


def send(value):
    for i in reversed(range(8)):
        v = (value >> i) & 1
        if bit(v) != v:
            raise RuntimeError("unexpected SDA level in transmitted byte")
    return bit(1) == 0


def read(last):
    value = 0
    for _ in range(8):
        value = (value << 1) | bit(1)
    if bit(int(last)) != int(last):
        raise RuntimeError("controller ACK readback")
    return value


def exchange(selectors, split, count):
    samples.clear()
    stretches.clear()
    if selectors:
        start()
        for v in [0xa4, *selectors]:
            if not send(v):
                raise RuntimeError('write NACK')
        if split:
            stop()
    start()
    if not send(0xa5):
        raise RuntimeError('read NACK')
    value = [read(i==count-1) for i in range(count)]
    stop()
    record(case='read', selectors=selectors, split=split, value=value,
           samples=''.join(samples), stretches=stretches.copy())


samples, stretches = [], []
with ExitStack() as stack:
    chip = gpiod.Chip('gpiochip0')
    stack.callback(chip.close)
    scl, sda = chip.get_line(3), chip.get_line(4)
    for line in (scl, sda):
        line.request(consumer='pex-open-drain', type=gpiod.LINE_REQ_DIR_OUT,
                     flags=gpiod.LINE_REQ_FLAG_OPEN_DRAIN | gpiod.LINE_REQ_FLAG_BIAS_PULL_UP,
                     default_val=1)
        stack.callback(line.release)
        stack.callback(line.set_value, 1)
    scl, sda = OpenDrain(scl), OpenDrain(sda)
    tick()
    if not (scl.get_value() and sda.get_value()):
        raise RuntimeError('bus busy')
    try:
        start()
        ack = send(0xa6)
        stop()
        record(case='wrong-address', ack=ack, samples=''.join(samples))
        if ack:
            raise RuntimeError('unexpected ACK')
        rng = random.Random(525741)
        sequence = [([],1), ([255],2), ([0],32), ([30],4), ([32],1), ([9,0],3)]
        sequence += [([rng.randrange(32)],rng.randint(1,6)) for _ in range(22)]
        sequence += [([255],1), ([0],3)]
        for i, (selectors,count) in enumerate(sequence):
            exchange(selectors, bool(i % 2), count)
    except Exception as e:
        record(error=str(e), samples=''.join(samples))
        raise
