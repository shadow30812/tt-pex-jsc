"""Welland Acorn bridge, G0 to GPIO4 input, GPIO3 open drain pulse source."""
import json
import time
from contextlib import ExitStack
from pathlib import Path

import gpiod
import serial


def transfer(data):
    reply=[]
    for b in bytes([len(data)])+data:
        port.write(bytes([b]))
        v=port.read(1)
        if not v:
            raise TimeoutError('UART byte')
        reply.append(v[0])
    if reply[0]!=0x79:
        raise RuntimeError('framing')
    return bytes(reply[1:])


def reg(i):
    return int.from_bytes(transfer(bytes([0,i,0,0,0]))[-2:],'big')


with ExitStack() as stack:
    port=stack.enter_context(serial.Serial('/dev/ttyAMA0',115200,timeout=.3,exclusive=True))
    chip=gpiod.Chip('gpiochip0')
    stack.callback(chip.close)
    trigger,data=chip.get_line(3),chip.get_line(4)
    trigger.request(consumer='pex-source',type=gpiod.LINE_REQ_DIR_OUT,
                    flags=gpiod.LINE_REQ_FLAG_OPEN_DRAIN|gpiod.LINE_REQ_FLAG_BIAS_PULL_UP,
                    default_val=1)
    stack.callback(trigger.release)
    stack.callback(trigger.set_value,1)
    data.request(consumer='pex-events',type=gpiod.LINE_REQ_EV_BOTH_EDGES,
                 flags=gpiod.LINE_REQ_FLAG_BIAS_PULL_UP)
    stack.callback(data.release)
    transfer(b'')
    time.sleep(.003)
    assert reg(0) == 0x5045
    for frame in json.loads(Path('images.json').read_text()):
        transfer(bytes.fromhex(frame))
    time.sleep(.125)
    assert reg(3) & 0x101 == 0 and trigger.get_value() and data.get_value()
    while data.event_wait(sec=0, nsec=10000):
        data.event_read()

    clock = time.monotonic_ns
    from check import CASES
    for value, mode in CASES:
        bits = f'{value:08b}' + f'{255-value:08b}'
        if mode == 'bad':
            bits = bits[:-1] + str(1-int(bits[-1]))
        elif mode == 'short':
            bits = bits[:8]
        requests, edges = [], []
        for bit in bits:
            width = 1000 if bit == '1' else 4000
            for level, us in ((0, width), (1, 7000-width)):
                trigger.set_value(level)
                now = clock()
                requests.append([now, level])
                if not level:
                    cell = now
                deadline = cell + (7000 if level else width)*5000
                # Let Linux schedule background work between edges.
                slack = deadline-clock()-1200000
                if slack > 0:
                    time.sleep(slack / 1e9)
                while clock() < deadline:
                    pass
        deadline = clock() + 325000000
        while clock() < deadline:
            if data.event_wait(sec=0, nsec=5000000):
                ev = data.event_read()
                edges.append([ev.sec*1000000000+ev.nsec, int(ev.type == gpiod.LineEvent.RISING_EDGE)])
        print(json.dumps(dict(value=value, mode=mode, requests=requests,
                              edges=edges, end=clock(), status=reg(3))), flush=True)
    transfer(b'')
