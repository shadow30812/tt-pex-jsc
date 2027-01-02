"""PEX transaction compiler. All capacities are measured after assembly."""
from pathlib import Path
import pexasm

HERE = Path(__file__).parent


def gateway():
    target = (HERE.parent / 'firmware/i2c_target.pex').read_text()
    # Route only complete writes. Ask for exactly one return word per read.
    for old, new in [('push  block', 'push  block chain'),
                     ('pull  block        side 0', 'mov isr, !null side 0\n        push block chain side 0\n        pull block side 0')]:
        if target.count(old) != 1:
            raise ValueError('I2C template changed')
        target = target.replace(old, new)
    return target, (HERE / 'rdid.pex').read_text()


def serial_sources(data, k, mode):
    """Inline a prefix and stream the last k bytes through the other TX FIFO."""
    uart = mode == 'uart'
    idle = 1 if uart else 2
    feed = ['.program feed', '.config in_base=8 autopush=1 push_thresh=16 chain_out=1',
            'wait 1 pin 0']
    send = ['.program send', '.side_set 1 opt' if uart else '.side_set 2',
            '.config in_base=8 out_count=1 ' +
            ('ss_base=13 out_base=13 out_shift=right' if uart else
             'ss_base=14 out_base=16 out_shift=left'), f'wait 1 pin 0 side {idle}']
    for i, byte in enumerate(data):
        literal = [f'ldx {byte}'] + ([] if uart else ['ldx 0'])
        if i >= len(data)-k:
            feed.extend(literal + ['in x, 16'])
            if i != len(data)-k:
                continue
            send += [f'set y, {k-1} side {idle if not i else int(uart)}',
                     f'next: pull block side {int(uart)}']
        else:
            send += [f'{op} side {idle if not i else int(uart)}' for op in literal + ['mov osr, x']]
        if uart:
            send += ['set x, 7 side 0 [3]', f'b{i}: out pins, 1 [2]',
                     f'jmp x--, b{i}', 'nop side 1 [3]']
        else:
            send += ['set x, 7 side 0', f'b{i}: out pins, 1 side 0 [1]',
                     f'jmp x--, b{i} side 1 [1]', 'nop side 0']
    send += [f'jmp y--, next side {int(uart)}', f'halt side {idle}']
    feed.append('halt')
    return tuple('\n'.join(lines)+'\n' for lines in (feed, send))


def schedule(n, k, mode):
    """Single-shot transfer, dividers one. Both programs waiting for G8."""
    produce = 2 if mode == 'uart' else 3
    wire = 40 if mode == 'uart' else 34
    return fifo_schedule(k, produce, (n-k)*(produce+wire)+2, wire+2)


def fifo_schedule(k, produce, first_pull, interval):
    # At t=0 both wait instructions retire. A simultaneous empty read
    # or full write retries on the following clock, without bypass.
    push, pop = produce, first_pull
    level = peak = sent = taken = stalls = 0
    while taken < k:
        t = min(push, pop)
        put, get = t == push and level < 4, t == pop and level > 0
        if t == push:
            sent += put
            push = float('inf') if sent == k else t + (produce if put else 1)
        if t == pop:
            taken += get
            stalls += not get
            pop = t + (interval if get else 1)
        level += int(put)-int(get)
        peak = max(level, peak)
    # pop is now the cycle after the last loop jump. Allow two input
    # synchronizer and two output stages, plus two clocks for edge phase.
    return dict(peak=peak, empty_waits=stalls, bound_cycles=pop+6)


def compile_pair(spec):
    """Return sources and a checkable placement report or a specific rejection."""
    if not isinstance(spec, dict):
        raise ValueError('expected a JSON object')
    mode = spec.get('transaction')
    if mode == 'wire':
        from .wire import compile_wire
        return compile_wire(spec)
    if mode == 'vane':
        from .vane import compile_vane
        return compile_vane(spec)
    if mode not in ('i2c-cfi', 'fields', 'i2c-wide', 'can-data', 'spi', 'uart', 'usb-status', 'usb-fixed', 'i2c-rdid', 'i2c-registers'):
        raise ValueError('unsupported transaction')
    allowed = {'transaction', 'deadline_cycles'}
    if mode == 'i2c-cfi':
        allowed.update(('window_bits', 'spi_divider'))
    elif mode == 'i2c-registers':
        allowed.update(('address_bits', 'framing', 'dummy_clocks', 'max_sck_hz'))
        if spec.get('framing') == 'fast-0b':
            allowed.add('page')
    elif mode == 'fields':
        allowed.update(('fields', 'checksum', 'max_edge_cycles'))
    elif mode == 'i2c-wide':
        allowed.add('max_sck_hz')
    elif mode != 'i2c-rdid':
        allowed.add('hex')
    if mode in ('spi', 'uart'):
        allowed.update(('checksum', 'runtime_bytes'))
    if mode == 'usb-fixed':
        allowed.add('address')
    if mode == 'can-data':
        allowed.update(('identifier', 'objective'))
        if spec.get('objective', 'balanced') not in ('balanced', 'fewest-engines'):
            raise ValueError('expected balanced or fewest-engines')
    if mode == 'spi' and 'packing' in spec:
        if spec['packing'] != 'pairs' or 'runtime_bytes' in spec:
            raise ValueError('only fixed SPI frames support packing=pairs')
        allowed.add('packing')
    if set(spec)-allowed:
        raise ValueError(f'unsupported fields: {sorted(set(spec)-allowed)}')
    deadline = spec.get('deadline_cycles')
    if type(deadline) is not int or deadline <= 0:
        raise ValueError('positive integer deadline_cycles required')
    candidates = []
    if mode == 'i2c-cfi':
        from .cfi import placements
        candidates = placements(gateway()[0], spec.get('window_bits'), spec.get('spi_divider'))
    elif mode == 'fields':
        from .fields import candidates as field_candidates
        candidates = field_candidates(spec)
    elif mode == 'i2c-wide':
        from .registers import wide_reads
        candidates.append(wide_reads(spec, gateway()[0]))
    elif mode == 'i2c-registers':
        from .registers import compile_reads
        candidates.append(compile_reads(spec, gateway()[0]))
    elif mode == 'i2c-rdid':
        # Fresh, idle FIFOs. One selector and one read token, then one
        # response. Even at 32 SCK edges this needs < 180 slow ticks.
        candidates.append((gateway(), dict(bound_cycles=100000, peak=2,
                         return_peak=1, origin='SCL fall after read ACK', period_ps=20000,
                         dividers=[50, 500], roles=['target', 'flash'])))
    else:
        if not isinstance(spec.get('hex'), str):
            raise ValueError('a hexadecimal byte string is required')
        data = bytes.fromhex(spec['hex'])
        if mode == 'can-data':
            from host.pex_can_contender import sources as can_sources
            pair, plan = can_sources(spec.get('identifier'), data)
            candidates.append((pair, dict(plan, active_engines=2)))
            # Arbitration is one chunk. The single-engine loop can hold two
            # further 16-bit chunks, including every inserted stuff bit.
            if plan['body_bits'] <= 32:
                inline, = can_sources(spec.get('identifier'), data, single=True)
                candidates.append(((inline, '.program idle\nhalt\n'),
                    dict(plan, active_engines=1, peak=0, body_words=0,
                         roles=['arbitration and inline body', 'unused'])))
        elif 'runtime_bytes' in spec:
            from .runtime import candidates as runtime_candidates
            candidates.extend(runtime_candidates(spec, data, mode))
        elif mode == 'usb-fixed':
            from host.pex_usb_fixed import fixed_sources
            if len(data) not in (2, 4, 6, 8) or not bytes.fromhex('1201000200000008').startswith(data):
                raise ValueError('expected a 2, 4, 6 or 8 byte device descriptor prefix')
            address = spec.get('address', 0)
            sources = fixed_sources(len(data), address)
            candidates.append((sources, dict(bound_cycles=21 if address else 20, peak=4,
                origin='end of SE0 to first K on tested responses', period_ps=20832,
                roles=['SETUP matcher and producer', 'codec'], dividers=[1, 1], measured=address in (0, 7, 127))))
        elif mode == 'usb-status':
            from host.pex_usb_status import status_sources
            # The endpoint is tied to E1. Compile a constant packet producer
            # separately. The first word is prefilled and each subsequent
            # word takes three clocks versus >=64 clocks on the wire.
            if data not in (bytes.fromhex('12010002'), bytes.fromhex('1201000200000008')):
                raise ValueError('USB timing characterized only for descriptor prefixes of 4 or 8 bytes')
            feed, endpoint = status_sources(data)
            # Explore local constants versus a repeating external producer.
            # The endpoint must stay on E1. Inline DATA1 removes the FIFO loop.
            literals = feed.splitlines()[2:]
            inline = []
            for i in range(0, len(literals), 3):
                inline += literals[i:i+2] + ['mov osr, x', 'out codec, 16']
            local = endpoint.replace(f'set y, {len(literals)//3-1}\nwait 0 event se0',
                                     'wait 0 event se0').replace(
                    'send: pull\nout codec, 16\njmp y--, send', '\n'.join(inline))
            candidates.append((('.program idle\nhalt\n', local),
                               dict(bound_cycles=0, peak=0, uncharacterized=True)))
            candidates.append(((feed, endpoint), dict(bound_cycles=13, peak=4,
                origin='end of SE0 on tested IN, 100-cycle prefill', period_ps=20832,
                roles=['DATA1 producer', 'codec'], dividers=[1, 1], measured=True)))
        else:
            import binascii
            check = spec.get('checksum', 'none')
            if check not in ('none', 'crc16-ccitt'):
                raise ValueError('unsupported checksum')
            if not 1 <= len(data) <= 48:
                raise ValueError('expected 1..48 payload bytes')
            if check != 'none':
                data += binascii.crc_hqx(data, 0xffff).to_bytes(2, 'big')
            if spec.get('packing') == 'pairs':
                from .packed import candidates as packed_candidates
                candidates.extend(packed_candidates(data))
            else:
                for k in range(1, min(16, len(data))+1):
                    candidates.append((serial_sources(data, k, mode), dict(
                        **schedule(len(data), k, mode), streamed=k, inline=len(data)-k,
                        period_ps=20000, origin='G8 rising to completion', dividers=[1, 1],
                        roles=['literal producer', mode])))
    choices, rejected = [], []
    tried = 0
    for sources, report in candidates:
        tried += 1
        try:
            sizes = [len(pexasm.assemble(s).words) for s in sources]
        except pexasm.AsmError as exc:
            rejected.append(str(exc.errors[0]))
            continue
        if max(sizes) > 64:
            rejected.append(f'words {sizes} exceed 64')
        elif report.get('violation'):
            rejected.append(f"{report['placement']}: {report['violation']}")
        elif report.get('uncharacterized'):
            rejected.append(f'{sizes} words, uncharacterized USB timing')
        elif report['bound_cycles'] > deadline:
            rejected.append(f"{sizes} words need {report['bound_cycles']} cycles, budget {deadline}")
        else:
            priority = report['active_engines'] if spec.get('objective') == 'fewest-engines' else 0
            choices.append(((priority, max(sizes), sum(sizes), report['bound_cycles']), sources,
                            dict(report, words=sizes, deadline_cycles=deadline)))
    if not choices:
        raise ValueError(f'no feasible placement ({len(rejected)} tried): '+ '; '.join(rejected[-3:]))
    _, sources, report = min(choices, key=lambda item: item[0])
    report.update(candidates=tried, feasible=len(choices), rejected=rejected)
    return sources, report
