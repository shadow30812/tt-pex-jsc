"""Pi 5 controller. Both lines are open drain. Record observed SDA and SCL."""
import datetime
import json
import time
from contextlib import ExitStack

import gpiod
import serial
from pathlib import Path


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


def transfer(data):
    result = bytearray()
    for b in bytes([len(data)]) + data:
        port.write(bytes([b]))
        v = port.read(1)
        if len(v) != 1:
            raise TimeoutError('UART')
        result.extend(v)
    if result[0] != 0x79:
        raise RuntimeError('loader framing')
    return result[1:]


def reg(addr):
    return int.from_bytes(transfer(bytes([0, addr, 0, 0, 0]))[-2:], 'big')


def load(addr):
    transfer(b'')
    if reg(0) != 0x5045:
        raise RuntimeError('chip ID')
    for line in plan['frames']:
        frame = bytes.fromhex(line)
        if line == '40500052':
            frame = frame[:3] + bytes([addr])
        transfer(frame)
    if reg(3) & 0x101:
        raise RuntimeError('engine fault')
    record(case='load', addr=addr)


def trial(addr, miss, split, data):
    samples.clear()
    stretches.clear()
    start()
    ack = send(miss)
    stop()
    record(case='miss', word=miss, ack=ack, samples=''.join(samples))
    if ack:
        raise RuntimeError('wrong address ACK')
    samples.clear()
    stretches.clear()
    start()
    payload = bytes.fromhex(data)
    for byte in bytes([addr*2]) + payload:
        if not send(byte):
            raise RuntimeError('write NACK')
    if split:
        stop()
    start()
    if not send(addr*2+1):
        raise RuntimeError('read NACK')
    # Empty TX FIFO. Release both lines and observe physical SCL before
    # servicing RX over the independent UART. First data bit rises on refill.
    sda.set_value(1)
    scl.set_value(1)
    begin = time.monotonic_ns()
    tick()
    if scl.get_value():
        raise RuntimeError('missing SCL hold')
    count = reg(0x52) >> 4 & 15
    if count != len(payload):
        raise RuntimeError(f'RX count {count}')
    got = bytes(reg(0x51) for _ in range(count))
    if got != payload or scl.get_value():
        raise RuntimeError('RX data or SCL hold')
    for v in got:
        transfer(bytes([64, 0x50, v ^ 0xa5, 0]))
    tick()
    if not scl.get_value():
        raise RuntimeError('SCL failed to rise')
    elapsed = time.monotonic_ns() - begin
    reply = bytes(read(i == count-1) for i in range(count))
    stop()
    level = reg(0x52) & 255
    record(case='exchange', addr=addr, split=split, tx=data, fifo=got.hex(),
           rx=reply.hex(), samples=''.join(samples), service_ns=elapsed, level=level)
    if level or reply != bytes(v ^ 0xa5 for v in payload):
        raise RuntimeError('reply or residual data')


plan = json.loads(Path('plan.json').read_text())
samples, stretches = [], []
with ExitStack() as stack:
    port = stack.enter_context(serial.Serial('/dev/ttyAMA0',115200,timeout=.3,exclusive=True))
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
    active = None
    try:
        for case in plan['cases']:
            if active != case['addr']:
                active = case['addr']
                load(active)
            trial(**case)
    except Exception as e:
        record(error=str(e), samples=''.join(samples))
        raise
    finally:
        transfer(b'')
