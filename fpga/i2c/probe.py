"""Pi 5 controller. Both lines are open drain. Record observed SDA and SCL."""
import datetime
import json
import time
from contextlib import ExitStack

import gpiod


def record(**values):
    print(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                          **values)), flush=True)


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


def run(payload, split=False):
    samples.clear()
    stretches.clear()
    start()
    if payload is None:
        ack = send(0xa6)
        stop()
        record(case="wrong-address", samples=''.join(samples), ack=ack)
        if ack:
            raise RuntimeError("0x53 responded")
        return
    for value in [0xa4, *payload]:
        if not send(value):
            raise RuntimeError(f"NACK writing {value:02x}")
    if split:
        stop()
        time.sleep(.030)
    start()
    if not send(0xa5):
        raise RuntimeError("NACK reading")
    rx = bytes(read(i+1 == len(payload)) for i in range(len(payload)))
    stop()
    record(case="stop-start" if split else "restart", tx=payload.hex(),
           rx=rx.hex(), samples=''.join(samples), stretches=stretches.copy())
    if rx != bytes(b ^ 0xa5 for b in payload):
        raise RuntimeError("payload mismatch")
    return bool(stretches)


samples, stretches = [], []
with ExitStack() as stack:
    chip = gpiod.Chip('gpiochip0')
    stack.callback(chip.close)
    scl, sda = chip.get_line(3), chip.get_line(4)
    for line in (scl, sda):
        line.request(consumer="pex-open-drain", type=gpiod.LINE_REQ_DIR_OUT,
                     flags=gpiod.LINE_REQ_FLAG_OPEN_DRAIN | gpiod.LINE_REQ_FLAG_BIAS_PULL_UP,
                     default_val=1)
        stack.callback(line.release)
        stack.callback(line.set_value, 1)
    tick()
    if not (scl.get_value() and sda.get_value()):
        raise RuntimeError("bus not idle")
    seen = 0
    try:
        run(None)
        for value in [0x00, 0xff, 0x5a, 0xa5, 0x01, 0x80, 0x3c, 0xc3]:
            seen += run(bytes([value]))
        run(bytes([0x69]), split=True)
        run(None)
        seen += run(bytes([0x10, 0xef, 0x00]))
        seen += run(bytes([0xb6]))
        if not seen:
            raise RuntimeError("no stretch observed")
    except Exception as e:
        record(error=str(e), samples=''.join(samples), stretches=stretches)
        raise
