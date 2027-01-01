"""One-shot mode-zero SPI with two payload bytes per FIFO word."""


def candidates(data):
    from . import fifo_schedule

    if len(data) < 2:
        raise ValueError('pair packing needs at least two wire bytes')
    # E0 has 64 words for WAIT, 3 instructions per transfer and HALT.
    for pairs in range(1, min(20, len(data)//2)+1):
        prefix = len(data) - 2*pairs
        feed = ['.program packed_feed',
                '.config in_base=8 autopush=1 push_thresh=16 chain_out=1',
                'wait 1 pin 0']
        for i in range(prefix,len(data),2):
            feed.extend([f'ldx {data[i]}', f'ldx {data[i+1]}', 'in x, 16'])
        feed.append('halt')

        send = ['.program packed_spi', '.side_set 2',
                '.config in_base=8 out_count=1 ss_base=14 out_base=16 out_shift=left',
                'wait 1 pin 0 side 2']
        # Put an odd byte first, left aligned. Never pad the physical frame.
        i = 0
        while i < prefix:
            size = 1 if (prefix-i)%2 else 2
            side = 2 if i == 0 else 0
            low = data[i+1] if size == 2 else 0
            send.extend([f'ldx {data[i]} side {side}', f'ldx {low} side {side}',
                         f'mov osr, x side {side}', f'set x, {8*size-1} side 0',
                         f'b{i}: out pins, 1 side 0 [1]', f'jmp x--, b{i} side 1 [1]',
                         'nop side 0'])
            i += size
        send.extend([f'set y, {pairs-1} side {0 if prefix else 2}',
                     'next: pull block side 0', 'set x, 15 side 0',
                     'serial: out pins, 1 side 0 [1]', 'jmp x--, serial side 1 [1]',
                     'nop side 0', 'jmp y--, next side 0', 'halt side 2'])
        # Prefix literals take 5 control cycles plus 4 per transmitted bit.
        # The streamed tail adds PULL, SET, NOP and JMP per 16 bits.
        ticks = 32*prefix + 5*((prefix+1)//2)
        schedule = fifo_schedule(pairs, produce=3, first_pull=ticks+2, interval=68)
        yield ('\n'.join(feed)+'\n','\n'.join(send)+'\n'), dict(
            **schedule, inline=prefix, streamed=2*pairs, packing='pairs',
            transfers=pairs, period_ps=20000, origin='G8 rising to completion',
            dividers=[1,1], roles=['packed producer','spi'])
