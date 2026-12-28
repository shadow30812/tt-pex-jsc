"""Only run on a free, verified Acorn Pi 5 with the live loader."""
import datetime
import json
import time
from contextlib import ExitStack
from pathlib import Path

import gpiod
import serial

images=json.loads(Path('images.json').read_text())
clock=time.monotonic_ns
failed=[]


def record(case,good,**kw):
    print(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                          case=case,passed=good,**kw)),flush=True)
    if not good:
        failed.append(case)


def pause(us):
    deadline=clock()+int(us*1000)
    while clock()<deadline:
        pass


def xfer(data):
    answer=[]
    for b in bytes([len(data)])+data:
        port.write(bytes([b]))
        response=port.read(1)
        if not response:
            raise TimeoutError('UART adapter timeout')
        answer.append(response[0])
    if answer[0]!=0x79:
        raise RuntimeError('UART adapter lost framing')
    return bytes(answer[1:])


def reg(addr):
    return int.from_bytes(xfer(bytes([0,addr,0,0,0]))[-2:],'big')


def load(name):
    xfer(b'')
    c.set_value(1)
    d.set_value(1)
    time.sleep(.003)
    if reg(0)!=0x5045:
        raise RuntimeError('wrong chip ID')
    for frame in images[name]:
        xfer(bytes.fromhex(frame))
    time.sleep(.003)
    record('load',reg(3)&0x101==0,program=name,words=len(images[name][0])//4-1)


def receive(case,words,irq=None,**kw):
    level=reg(0x52)>>4&15
    flags=reg(5)
    got=[reg(0x51) for _ in range(level)]
    record(case,got==words and (irq is None or flags & irq==irq),
           words=got,expected=words,flags=flags,**kw)


def wiegand():
    load('wiegand_rx')
    for facility,card in [(18,0x3456),(255,1),(0,0)]:
        raw=(facility<<16)|card
        v=((raw>>12).bit_count()%2<<25)|(raw<<1)|(1-(raw&4095).bit_count()%2)
        for i in reversed(range(26)):
            line=c if v>>i&1 else d
            line.set_value(0);pause(60);line.set_value(1);pause(1940)
        time.sleep(.032)
        receive('wiegand',[v>>10,v&1023,26],1,facility=facility,card=card)


def ps2():
    load('ps2_rx_resync')
    for value,n in [(0x1c,11),(0xf0,4),(0x5a,11),(0xff,11)]:
        frame=(1<<10)|((1-value.bit_count()%2)<<9)|(value<<1)
        for i in range(n):
            d.set_value(frame>>i&1);pause(20)
            c.set_value(0);pause(40);c.set_value(1);pause(20)
        d.set_value(1);time.sleep(.003)
        receive('ps2',[frame<<5] if n==11 else [],1 if n==4 else None,value=value,n=n)


def nec():
    load('nec_rx')
    for addr,cmd in [(0x12,0x34),(0xaa,0x55),(0x00,0xff)]:
        data=[addr|(255-addr)<<8,cmd|(255-cmd)<<8]
        d.set_value(0);pause(9000);d.set_value(1);pause(4500)
        for word in data:
            for i in range(16):
                d.set_value(0);pause(562);d.set_value(1);pause(1687 if word>>i&1 else 562)
        d.set_value(0);pause(562);d.set_value(1);time.sleep(.005)
        receive('nec',data,1,addr=addr,cmd=cmd)


def sample(us):
    start=clock()
    last=1
    edges=[]
    while clock()-start < us*1000:
        state=d.get_value()
        if state!=last:
            edges.append((clock()-start)//1000)
            last=state
    return edges


def fresh():
    load('fresh')
    c.set_value(0);time.sleep(.045)
    for value,n in [(211,8),(210,8),(108,8),(211,4),(211,8),(109,8),(108,8)]:
        for i in reversed(range(8-n,8)):
            d.set_value(value>>i&1);pause(3000);c.set_value(1);pause(3000);c.set_value(0)
        d.set_value(1)
        edges=sample(16000)
        widths=[b-a for a,b in zip(edges,edges[1:])]
        expect=[2000,3000,5000] if value==211 else [5000,3000,2000]
        good=not edges
        if n==8 and value in (211,108):
            good=(len(edges)==4 and 1000<=edges[0]<=3000 and
                  all(abs(a-b)<=250 for a,b in zip(widths,expect)))
        record('fresh',good,value=value,n=n,edges_us=edges)
        time.sleep(.043)


def pulse_count():
    load('pulse_count')
    for value,mode in [(0,'ok'),(7,'ok'),(3,'bad'),(3,'ok'),(6,'short'),(6,'ok'),
                       (1,'ok'),(2,'ok'),(4,'ok'),(5,'ok')]:
        word=(value<<3)|(7-value)
        if mode=='bad':
            word^=1
        for i in reversed(range(3 if mode=='short' else 0,6)):
            width=1000 if word>>i&1 else 4000
            c.set_value(0);pause(width);c.set_value(1);pause(7000-width)
        edges=sample(35000)
        valid=not edges
        if mode=='ok':
            valid=len(edges)==2*(value+1) and all(1200<=b-a<=1800 for a,b in zip(edges,edges[1:]))
        record('pulse_count',valid,value=value,mode=mode,word=word,edges_us=edges)
        time.sleep(.020)


with ExitStack() as stack:
    port=stack.enter_context(serial.Serial('/dev/ttyAMA0',115200,timeout=.3,exclusive=True))
    chip=gpiod.Chip('gpiochip0')
    stack.callback(chip.close)
    c,d=chip.get_line(3),chip.get_line(4)
    for line in (c,d):
        line.request(consumer='pex-live',type=gpiod.LINE_REQ_DIR_OUT,
                     flags=gpiod.LINE_REQ_FLAG_OPEN_DRAIN|gpiod.LINE_REQ_FLAG_BIAS_PULL_UP,
                     default_val=1)
        stack.callback(line.release)
        stack.callback(line.set_value,1)
    time.sleep(.02)
    if not c.get_value() or not d.get_value():
        raise RuntimeError('bus not released')
    wiegand()
    ps2()
    nec()
    fresh()
    pulse_count()
    xfer(b'')
    if failed:
        raise RuntimeError(failed)
