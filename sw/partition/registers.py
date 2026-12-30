"""Generate SPI mode 0 register reads for simulated peripherals only."""


def compile_reads(spec, target):
    bits = spec.get('address_bits')
    framing = spec.get('framing')
    if framing not in ('msb-read', 'read-03', 'fast-0b'):
        raise ValueError('framing must be msb-read, read-03 or fast-0b')
    compact = framing == 'msb-read'
    limit = 7 if compact else 8
    if type(bits) is not int or not 1 <= bits <= limit:
        raise ValueError(f'address_bits must be 1..{limit}')
    dummy = spec.get('dummy_clocks', 0)
    if type(dummy) is not int or not 0 <= dummy <= 8:
        raise ValueError('dummy_clocks must be 0..8')
    hz = spec.get('max_sck_hz')
    if type(hz) is not int or not 12500 <= hz <= 250000:
        raise ValueError('max_sck_hz must be 12500..250000')
    divider = (12500000 + hz - 1) // hz
    # Keep the next address in Y. A token asks for one byte. A one-past-end
    # or invalid address stays invalid until the controller writes a new one.
    header = ('ldx 0 side 2\nldx 128 side 2\nadd x, y side 2\nshl x, 8 side 2'
              if compact else 'ldx 3 side 2\nldx 0 side 2\nadd x, y side 2')
    clocks = 8 if compact else 16
    prefix = ''
    if framing == 'fast-0b':
        page = spec.get('page')
        if type(page) is not int or not 0 <= page <= 65535 or dummy != 8:
            raise ValueError('fast-0b requires a 16-bit page and eight dummy clocks')
        # Emit 0B and the high address byte first. Keep CS low while
        # combining the page's low byte with the runtime selector in Y.
        prefix = f'''ldx 11 side 2
ldx {page >> 8} side 2
mov osr, x side 2
set x, 15 side 0
upper: out pins, 1 side 0 [1]
jmp x--, upper side 1 [1]
'''
        header = f'ldx {page & 255} side 0\nldx 0 side 0\nadd x, y side 0'
    padding = ''
    if dummy:
        padding = f'''set x, {dummy-1} side 0 [1]
pad: nop side 1 [1]
jmp x--, pad side 0 [1]
'''
    peer = f'''.program register_read
.side_set 2
.config ss_base=14 out_base=17 out_count=1 out_shift=left in_base=9 in_shift=left
mov y, !null side 2
idle: pull block side 2
mov x, osr side 2
shr x, 8 side 2
jmpf flag, select side 2
mov x, y side 2
shr x, {bits} side 2
jmp !x, issue side 2
mov isr, !null side 2
jmp reply side 2
issue: {prefix}{header}
mov osr, x side {0 if prefix else 2}
set x, {clocks-1} side 0
cmd: out pins, 1 side 0 [1]
jmp x--, cmd side 1 [1]
{padding}mov isr, null side 0 [1]
set x, 7 side 0
sample: in pins, 1 side 1 [1]
jmp x--, sample side 0 [1]
mov x, isr side 2
shl x, 8 side 2
mov isr, x side 2
add y, 1 side 2
reply: push block chain side 2
jmp idle side 2
select: mov y, osr side 2
jmp idle side 2
'''
    # One selector plus one token. Allow 40 E1 ticks for dispatch, setup,
    # selector, turnaround and FIFO phase, plus 20 E0 ticks to release SCL.
    count = clocks + dummy + 8 + (16 if prefix else 0)
    report = dict(bound_cycles=(4*count+40)*divider+1000, peak=2, return_peak=1,
                  origin='SCL fall after read ACK, per byte', period_ps=20000,
                  dividers=[50, divider], roles=['target', 'SPI register reader'],
                  address_count=1 << bits, sck_edges_per_read=count,
                  simulation_only=True, framing=framing)
    return (target, peer), report


def wide_reads(spec, target):
    """Track a big-endian selector across writes, reads and repeated STARTs."""
    hz = spec.get('max_sck_hz')
    if type(hz) is not int or not 12500 <= hz <= 250000:
        raise ValueError('max_sck_hz must be 12500..250000')
    divider = (12500000 + hz - 1) // hz
    # ISR contains the matched address byte. Mark a fresh write with
    # 0x148 (0xa4 << 1), distinct from selector bytes and read token ffff.
    old = 'shl   x, 15\n        jmpf  flag, rbyte'
    if target.count(old) != 1 or target.count('write:  wait') != 1:
        raise ValueError('I2C ACK loop changed')
    target = target.replace(old, 'jmp   !x, rbyte').replace(
        'write:  wait', 'write:  in null, 1\n        push block chain\n        wait')
    peer = """.program wide_read
.side_set 2
.config ss_base=14 out_base=17 out_count=1 out_shift=left in_base=9 in_shift=left
invalid: pull block side 2
mov x, osr side 2
shr x, 8 side 2
jmp !x, invalid side 2
shr x, 1 side 2
jmp !x, begin side 2
error: mov isr, !null side 2
push block chain side 2
jmp invalid side 2
begin: pull block side 2
mov x, osr side 2
shr x, 8 side 2
jmp !x, high side 2
shr x, 1 side 2
jmp !x, begin side 2
jmp error side 2
high: mov y, osr side 2
shl y, 8 side 2
pull block side 2
mov x, osr side 2
shr x, 8 side 2
jmp !x, low side 2
shr x, 1 side 2
jmp !x, begin side 2
jmp error side 2
low: mov x, osr side 2
add y, x side 2
ready: pull block side 2
mov x, osr side 2
shr x, 8 side 2
jmp !x, invalid side 2
shr x, 1 side 2
jmp !x, begin side 2
ldx 3 side 2
ldx 0 side 2
mov osr, x side 2
set x, 7 side 0
cmd: out pins, 1 side 0 [1]
jmp x--, cmd side 1 [1]
mov osr, y side 0 [1]
set x, 15 side 0
addr: out pins, 1 side 0 [1]
jmp x--, addr side 1 [1]
mov isr, null side 0 [1]
set x, 7 side 0
sample: in pins, 1 side 1 [1]
jmp x--, sample side 0 [1]
mov x, isr side 2
shl x, 8 side 2
mov isr, x side 2
push block chain side 2
add y, 1 side 2
jmpf flag, invalid side 2
jmp ready side 2
"""
    # A selector is three words including the marker, plus one token.
    # Allocate 64 dispatch ticks beyond the 32 four-tick wire clocks.
    return (target, peer), dict(bound_cycles=192*divider+1000, peak=4, return_peak=1,
        origin='SCL fall after read ACK, per byte', period_ps=20000, dividers=[50, divider],
        roles=['I2C target at 0x52', 'SPI 03 with 16-bit address'], address_count=65536,
        sck_edges_per_read=32, simulation_only=True, selector_bytes=2)
