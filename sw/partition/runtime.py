"""Split a constant prefix and runtime input between CRC and serial engines."""
import pexasm
from pexsim import Chip, regs
from . import serial_sources


def programs(prefix, count, mode, inline):
    uart = mode == 'uart'
    feed = ['.program runtime', '.config in_base=8', 'crc preset ccitt',
            'crc init', 'wait 1 pin 0']
    emit = ['mov isr, x' if uart else 'mov isr, ><x', 'push block chain']
    for i, value in enumerate(prefix):
        feed.extend([f'ldx {value}', 'crc feed 8'])
        if i >= inline:
            feed.extend(emit)
    fetch = ['input: pull block', 'mov x, osr']
    if count > 4:
        feed[1] += ' out_shift=right autopull=1 pull_thresh=16'
        fetch = ['input: out x, 8']
    feed.extend([f'set y, {count-1}', *fetch,
                 'crc feed 8', *emit, 'jmp y--, input', 'mov x, crc',
                 'mov isr, ><x' if uart else 'mov isr, x',
                 'push block chain', *emit, 'halt'])
    frame = prefix + bytes(count+2)
    # The output loop only needs the length of the streamed tail.
    _, send = serial_sources(frame, len(frame)-inline, mode)
    return '\n'.join(feed)+'\n', send


def profile(pair, count, fill):
    # Both engines wait on G8. Data touches no branch condition. Simulate
    # blocking PULL, full FIFO backpressure and the one-bit-per-clock CRC.
    chip = Chip(has_crc=[True,False], has_codec=[False,True])
    for i, fw in enumerate(pair):
        if not chip.load(i, fw.words):
            raise ValueError('load failed')
        for key, value in fw.config.items():
            chip.write_reg(regs.eng(i,key),value)
    for _ in range(count if count <= 4 else (count+1)//2):
        chip.write_reg(regs.eng(0,'TXFIFO'), fill if count <= 4 else fill*257)
    chip.write_reg(regs.GLOBAL['CTRL'],3)
    for i in (0,1):
        chip.write_reg(regs.eng(i,'DBG'),0)
    for _ in range(16):
        chip.step(0,255)
    peak = 0
    for tick in range(1,4097):
        chip.step(8,255)
        peak = max(peak,len(chip.engines[1].tx))
        if all(e.halted for e in chip.engines):
            if any(e.tx or e.rx for e in chip.engines):
                raise ValueError('leftover FIFO words')
            return tick,peak
    raise ValueError('no completion within 4096 clocks')


def candidates(spec, prefix, mode):
    count = spec['runtime_bytes']
    if type(count) is not int or not 1 <= count <= 8:
        raise ValueError('runtime_bytes must fit the four-word E0 TX FIFO (1..8)')
    if spec.get('checksum') != 'crc16-ccitt':
        raise ValueError('runtime_bytes requires crc16-ccitt')
    if len(prefix) > 24:
        raise ValueError('prefix exceeds runtime compiler search limit of 24 bytes')
    for inline in range(len(prefix)+1):
        sources = programs(prefix,count,mode,inline)
        try:
            pair = [pexasm.assemble(s) for s in sources]
        except pexasm.AsmError:
            # The common placement checker records the exact assembly error.
            yield sources, {}
            continue
        cycles, peak = profile(pair,count,0)
        if profile(pair,count,255) != (cycles,peak):
            raise ValueError('data-dependent schedule')
        yield sources, dict(bound_cycles=cycles+4, peak=peak, model_cycles=cycles,
                            runtime_bytes=count, inline=inline,
                            input_packing="low-byte" if count <= 4 else "little-endian-pairs", dividers=[1,1],
                            streamed=len(prefix)+count+2-inline, period_ps=20000,
                            origin='G8 rising to completion, E0 TX preloaded',
                            roles=['CRC-16/CCITT-FALSE and producer',mode])
