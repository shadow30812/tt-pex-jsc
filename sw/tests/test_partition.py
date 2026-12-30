import pytest
import pexasm
from partition import compile_pair, schedule


@pytest.mark.parametrize('kind', ['spi', 'uart'])
def test_balanced(kind):
    spec = dict(transaction=kind, hex='a55a'*8, deadline_cycles=1000)
    sources, info = compile_pair(spec)
    assert info['words'] == [len(pexasm.assemble(s).words) for s in sources]
    assert 0 < info['inline'] < 16 and info['peak'] == 4
    assert max(info['words']) < 40
    assert info['feasible'] > 1
    with pytest.raises(ValueError, match='cycles'):
        compile_pair(dict(spec, deadline_cycles=20))
    with pytest.raises(ValueError, match='IMEM'):
        compile_pair(dict(spec, hex='fe'*30))


def test_schedule():
    for n in range(1, 26):
        for k in range(1, min(n, 16)+1):
            for mode in ('spi', 'uart'):
                result = schedule(n, k, mode)
                assert 1 <= result['peak'] <= 4
                assert result['empty_waits'] <= 2


def test_endpoints():
    for size in (4, 8):
        spec = dict(transaction='usb-status', hex='1201000200000008'[:2*size], deadline_cycles=13)
        _, report = compile_pair(spec)
        assert report['words'] == [6+size*3//2, 63]
        with pytest.raises(ValueError, match='budget'):
            compile_pair(dict(spec, deadline_cycles=12))
    _, info = compile_pair(dict(transaction='i2c-rdid', deadline_cycles=100000))
    assert info['words'] == [63, 33]
    with pytest.raises(ValueError, match='unsupported'):
        compile_pair(dict(transaction='i2c-rdid', opcode=6, deadline_cycles=100000))


def test_register_formats():
    for framing, width in [('msb-read', 7), ('read-03', 8)]:
        for bits in range(1, width+1):
            for dummy in range(9):
                spec = dict(transaction='i2c-registers', address_bits=bits,
                            framing=framing, dummy_clocks=dummy,
                            max_sck_hz=123456, deadline_cycles=200000)
                _, report = compile_pair(spec)
                assert report['address_count'] == 2**bits
                assert report['simulation_only'] and max(report['words']) <= 64
                divider = report['dividers'][1]
                assert 12500000/divider <= 123456 < 12500000/(divider-1)
                with pytest.raises(ValueError, match='budget'):
                    compile_pair(dict(spec, deadline_cycles=report['bound_cycles']-1))


def test_register_rejection():
    spec = dict(transaction='i2c-registers', address_bits=5, framing='msb-read',
                max_sck_hz=125000, deadline_cycles=12000)
    for key, value in [('address_bits', 8), ('address_bits', True), ('dummy_clocks', 9),
                       ('dummy_clocks', -1), ('max_sck_hz', 0), ('max_sck_hz', 250001),
                       ('framing', 'write'), ('opcode', 6), ('hex', 'ff')]:
        with pytest.raises(ValueError, match=key):
            compile_pair({**spec, key: value})


def test_runtime_crc():
    for mode in ('spi','uart'):
        spec = dict(transaction=mode, hex='504558303132333435', runtime_bytes=4,
                    checksum='crc16-ccitt', deadline_cycles=650)
        pair, plan = compile_pair(spec)
        assert 'crc feed' in pair[0] and 'crc' not in pair[1]
        assert 0 < plan['inline'] < 9 and plan['peak'] == 4
        assert plan['feasible'] > 1
        for count in range(1,9):
            _, short = compile_pair(dict(spec, hex='', runtime_bytes=count))
            assert short['streamed'] == count+2
        for bad in (True,0,9):
            with pytest.raises(ValueError, match='runtime_bytes'):
                compile_pair(dict(spec, runtime_bytes=bad))
        with pytest.raises(ValueError, match='budget'):
            compile_pair(dict(spec, deadline_cycles=10))
        with pytest.raises(ValueError, match='checksum|crc16'):
            compile_pair(dict(spec, checksum='none'))


def test_fixed_usb_capacity():
    for length, words in ((2,57),(4,60),(6,61),(8,64)):
        spec = dict(transaction='usb-fixed', hex='1201000200000008'[:2*length],
                    deadline_cycles=20)
        _, plan = compile_pair(spec)
        assert plan['words'] == [words,63]
        with pytest.raises(ValueError, match='budget'):
            compile_pair(dict(spec,deadline_cycles=19))


def test_can_deadline_and_capacity():
    from can_ref import wire_bits
    for n in range(9):
        for ident in (0, 0x123, 0x7ff):
            data = bytes([0xff if ident else 0])*n
            duration = 50*len(wire_bits(ident, data))
            spec = dict(transaction='can-data', identifier=ident, hex=data.hex(),
                        deadline_cycles=duration)
            _, report = compile_pair(spec)
            assert report['bound_cycles'] == duration
            assert report['words'][0] == 50 and report['words'][1] <= 29
            with pytest.raises(ValueError, match='budget'):
                compile_pair(dict(spec, deadline_cycles=duration-1))
    for invalid in (dict(identifier=True), dict(identifier=2048), dict(hex='00'*9)):
        with pytest.raises(ValueError):
            compile_pair(dict(spec, **invalid))


def test_fixed_address_range():
    spec = dict(transaction='usb-fixed', hex='1201000200000008', deadline_cycles=21)
    from host.pex_usb_fixed import address_word
    from bench.usb import token
    for address in range(128):
        assert address_word(address).to_bytes(2, 'little') == token('IN', address)[1:]
        _, report = compile_pair(dict(spec, address=address))
        assert report['words'] == [64, 64 if address else 63]
        assert report['bound_cycles'] == (21 if address else 20)
    for address in (-1, False, 128):
        with pytest.raises(ValueError):
            compile_pair(dict(spec, address=address))
    with pytest.raises(ValueError, match='budget'):
        compile_pair(dict(spec, address=7, deadline_cycles=20))


def test_banked_gateway_limits():
    spec = dict(transaction='i2c-registers', address_bits=8, framing='fast-0b',
                page=65535, dummy_clocks=8, max_sck_hz=125000, deadline_cycles=24200)
    _, plan = compile_pair(spec)
    assert plan['sck_edges_per_read'] == 48 and plan['bound_cycles'] == 24200
    assert plan['simulation_only']
    for bad in (dict(page=-1), dict(page=65536), dict(page=True), dict(dummy_clocks=0),
                dict(framing='read-03'), dict(deadline_cycles=24199)):
        with pytest.raises(ValueError):
            compile_pair(dict(spec, **bad))


def test_can_placement_uses_actual_stuffed_length():
    from can_ref import wire_bits, stuff, frame_bits
    seen = set()
    for size in range(9):
        for ident in (0, 0x123, 0x7ff):
            for byte in (0, 0x55, 0xff):
                data = bytes([byte])*size
                spec = dict(transaction='can-data', identifier=ident, hex=data.hex(),
                            deadline_cycles=50*len(wire_bits(ident, data)))
                _, plan = compile_pair(dict(spec, objective='fewest-engines'))
                prefix = stuff(frame_bits(ident, data)[:13])
                bits = len(wire_bits(ident, data))-10-len(prefix)
                inline = bits <= 32
                assert plan['active_engines'] == (1 if inline else 2)
                assert plan['peak'] == (0 if inline else 4)
                assert plan['feasible'] == 1 + int(inline)
                assert compile_pair(spec)[1]['active_engines'] == 2
                seen.add((size, inline))
    assert {(0, True), (1, True), (1, False), (8, False)} <= seen
    with pytest.raises(ValueError, match='fewest-engines'):
        compile_pair(dict(spec, objective='unknown'))
