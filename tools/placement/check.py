"""Independent checker for single-shot SPI. No compiler or PEX model imports.

The input is two raw images and the external setup contract. Reject all
control flow except counted, straight-line shift loops. Check pads starting
at the synchronized WAIT retirement plus four pad pipeline clocks.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def check(images, payload, owners=(3,3,3), available=1300):
    need(tuple(owners) == (3,3,3), 'pin ownership')
    feed, send = images
    for image in images:
        if image is not None:
            words = image['words']
            need(0 < len(words) <= 64 and all(type(w) is int and 0 <= w <= 65535
                                            for w in words), 'image size or word')
    need(send is not None, 'missing sender')
    producer = [] if feed is None else feed['words']
    if feed is not None:
        need(feed['config'] == dict(WRAP=len(producer)-1,EXECCTRL=0,
                                    SHIFTCTRL=0x4100,PINCTRL0=8), 'producer setup')
        need(producer[0] == 0x20a0 and producer[-1] == 0xf020, 'producer endpoints')
        need((len(producer)-2)%3 == 0, 'producer length')
        for i in range(1,len(producer)-1,3):
            a,b,push = producer[i:i+3]
            need(a>>8 == b>>8 == 0x80 and push == 0x3020, 'FIFO handoff')
    code = send['words']
    need(send['config'] == dict(WRAP=len(code)-1,EXECCTRL=2,SHIFTCTRL=0,
                                PINCTRL0=0x608,PINCTRL1=0xe00), 'sender setup')
    need(code[0] == 0x28a0 and code[-1] == 0xf820, 'sender endpoints')
    # Expand supported instructions to a bounded sequence of bus actions.
    actions = []
    pos = 1
    stop = len(code)-1
    loops = 1
    if feed is None and code[pos] & 0xffe0 == 0x7840:
        loops = (code[pos]&31)+1
        need(loops > 1 and code[stop-1] == 0xc2, 'outer repeat')
        actions.append(('idle',2))
        pos += 1
        stop -= 1
    while pos < stop:
        word = code[pos]
        idle = 0x800 if pos == 1 else 0
        if word >> 12 == 8:
            need(pos+7 < len(code), 'inline length')
            a,b,mov = code[pos:pos+3]
            need(a & 0xff00 == b & 0xff00 == 0x8000|idle and mov == 0x60c1|idle,
                 'inline load')
            value = ((a & 255)<<8) | (b & 255)
            repeat = 1
            pos += 3
        else:
            need(pos+7 < len(code), 'loop length')
            need(word & 0xffe0 == 0x7040|idle and code[pos+1] == 0x50a0,
                 'counted pull')
            value = None
            repeat = (word & 31)+1
            pos += 2
        count = code[pos]-0x7020+1
        need(count in (8,16) and code[pos+1:pos+4] ==
             [0x4101,0x580|(pos+1),0xf000], 'bit loop')
        if value is None:
            need(code[pos+4] == 0xc0|(pos-1), 'word loop')
            actions.append(('idle',idle>>10))
        for _ in range(repeat):
            if value is None:
                actions.append(('pull',0))
            else:
                actions.extend([('idle',idle>>10)]*2+[('load',value)])
            actions.append(('idle',0))
            for _ in range(count):
                actions.extend([('out',0),('idle',0),('idle',1),('idle',1)])
            actions.append(('idle',0))
            if value is None:
                actions.append(('idle',0))
        pos += 4 + int(value is None)
    need(pos == stop, 'fallthrough')
    if loops > 1:
        need(len(actions)>1 and all(op != 'pull' for op,_ in actions), 'repeat body')
        actions = actions[:1]+(actions[1:]+[('idle',0)])*loops
    actions.append(('release',2))
    # E0 executes two LDX then IN, stalled on a full FIFO. Both engines
    # use pre-edge occupancy, including simultaneous requests at 0 and 4.
    fifo, bits, samples = [], [], [2]*5
    pc = 1
    action = peak = stalls = mosi = 0
    shift = None
    while action < len(actions):
        need(len(samples) <= available, 'deadline')
        op,arg = actions[action]
        level = len(fifo)
        if pc < len(producer)-1:
            if producer[pc] == 0x3020:
                if level < 4:
                    fifo.append(((producer[pc-2]&255)<<8) | (producer[pc-1]&255))
                    pc += 1
            else:
                pc += 1
        if op == 'pull' and level == 0:
            need(pc < len(producer)-1 or fifo, 'missing payload')
            stalls += 1
        else:
            action += 1
            if op == 'pull':
                shift = fifo.pop(0)
            elif op == 'load':
                shift = arg
                arg = 2 if action == 3 and loops == 1 else 0
            elif op == 'out':
                need(shift is not None, 'empty shift')
                mosi = shift >> 15
                bits.append(str(mosi))
                shift = (shift<<1)&65535
        peak = max(peak,len(fifo))
        samples.append(arg | (mosi<<2))
    need(not fifo and pc >= len(producer)-1, 'unused payload')
    need(''.join(bits) == ''.join(f'{x:08b}' for x in payload), 'payload')
    return len(samples)-1, peak, stalls, samples


def audit(root, captures):
    rows = json.loads((root/'summary.json').read_text())
    contracts = [(2,90),(8,300),(16,600),(18,660),(22,805),(24,900),(32,1200),(8,240)]
    expected = {f'{arm}-{n}-{budget}': (n,budget)
                for n,budget in contracts for arm in 'ABC'}
    need(len(rows) == len(expected) and {r['name'] for r in rows} == set(expected),
         'case inventory')
    for row in rows:
        n,budget = expected[row['name']]
        need(row['deadline'] == budget and
             row['payload'] == sha256(f'PEX Jan1 placement {n}'.encode()).digest()[:n].hex(),
             'contract')
        if 'refused' in row:
            continue
        name = row['name']
        record = json.loads((root/(name+'.json')).read_text())
        sizes = [len(im['words']) if im else 0 for im in record['images']]
        need(row['words'] == sizes, name+' capacity')
        t, peak, stalls, samples = check(record['images'],bytes.fromhex(row['payload']))
        need(t == row['elapsed'] and peak == row['peak'], name+' model')
        need((t <= row['deadline']) == row['within'], name+' deadline')
        if 'plan' in row:
            plan = row['plan']
            need(plan['words'] == sizes and plan['dividers'] == [1,1],name+' setup')
            need(peak == plan['peak'] and stalls == plan['empty_waits'], name+' FIFO')
            need(t <= plan['bound_cycles'] <= row['deadline'], name+' declared bound')
        for folder in captures:
            actual = json.loads((folder/(name+'.json')).read_text())
            need(not actual['management'] and actual['elapsed'] == t, name+' service')
            need(actual['samples'] == record['samples'], name+' model waveform')
        need(record['samples'] == samples + [samples[-1]]*(1300-len(samples)),
             name+' decoded waveform')
        print(name,t,peak,stalls)


if __name__ == '__main__':
    audit(Path(sys.argv[1]),list(map(Path,sys.argv[2:])))
