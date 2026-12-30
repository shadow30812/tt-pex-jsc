"""Independent scheduled peer shared by the pin and cycle-model benches."""
from can_ref import wire_bits, wave, with_crc, stuff, decode, frame_bits, msb, crc15

RESPONSE = 0x321, b'\x42'


def exchange(case, response=RESPONSE, size=8, identifier=0x123, checkpoint=None):
    """Yield the peer level, consume the station's TX level at each clock."""
    payload = bytes.fromhex('00ff55aa7e81f00f')[:size]
    request = wire_bits(identifier, payload)
    reply = wire_bits(*response)
    ack = len(reply)-9
    starts = []
    t = 0
    expected = 1
    if case == 'corrupt':
        raw = with_crc(identifier, payload)
        raw[-1] ^= 1
        bad_stuff = wire_bits(0, b'')
        bad_stuff[5] = 0
        bad_length = frame_bits(0x123, bytes(8))
        bad_length[18] = 1  # Reserved in this receiver, with a fresh CRC.
        bad_delimiter = request.copy()
        bad_delimiter[-10] = 0
        for bad in (stuff(raw)+[1]*10, bad_stuff, bad_delimiter,
                    stuff(bad_length+msb(crc15(bad_length), 15))+[1]*10):
            for level in wave(bad, 50, 100, 1800):
                tx = yield level
                assert tx == 1, 'station ACKed or replied to a malformed frame'
                t += 1
        expected |= 2
    failures = {
        'clean': [], 'full': [], 'corrupt': [], 'retry': ['missing', 'delimiter', 'ack_delimiter'],
        'passive': ['missing']*18, 'busoff': ['delimiter']*32, 'recover': ['delimiter']*32,
    }[case]
    if failures:
        expected |= 4
    if len(failures) >= 16:
        expected |= 64
    repeats = {'full': 4, 'recover': 2}.get(case, 1)
    requests = (request, wire_bits(0x711, b'')) * repeats
    for index, bits in enumerate(requests):
        lows = []
        for pos, level in enumerate(wave(bits, 50, idle_before=100)):
            if (yield level) == 0:
                lows.append(pos)
            t += 1
        start = 100 + (len(bits)-9)*50
        assert len(lows) == 50 and abs(lows[0]-start) <= 3 and lows[-1]-lows[0] == 49
        off = case == 'busoff' or (case == 'recover' and index == 1)
        if case == 'recover':
            # One missed ACK then success leaves a nonzero saved TEC of 7.
            faults = (['missing'], failures, ['missing'], [])[index]
        else:
            faults = failures if not index else []
        for attempt, fault in enumerate(faults + ([] if off else ['ok'])):
            for gap in range(1300):
                tx = yield 1
                t += 1
                if not tx:
                    break
            else:
                raise AssertionError(('no response', index, attempt))
            # At least three idle bits, then eight more in passive suspend.
            assert gap >= (550 if attempt >= 16 else 150), (attempt, gap)
            starts.append(t-1)
            observed = []
            for pos in range(1, 50*len(reply)):
                bit = pos//50
                dominant = ((bit == ack and fault != 'missing') or
                            (bit == ack-1 and fault == 'delimiter') or
                            (bit == ack+1 and fault == 'ack_delimiter'))
                tx = yield int(not dominant)
                t += 1
                active = fault == 'missing' and attempt < 16 and ack+1 <= bit < ack+7
                assert tx == (0 if active else reply[bit]), (case, attempt, bit, pos, tx)
                if pos % 50 == 25:
                    observed.append(tx & int(not dominant))
            if fault == 'ok':
                assert not observed[ack] and decode(observed) == response
        if case == 'recover' and index == 0 and checkpoint:
            checkpoint('saved')
        if case == 'recover' and off:
            expected |= 8
            if checkpoint:
                checkpoint('off')
            # Split a long idle interval with one dominant bit. Even the
            # valid request 62,000 clocks later must elicit no ACK or reply.
            for level in [1]*62000 + [0]*50 + wave(request, 50, 62000, 73000):
                tx = yield level
                t += 1
                assert tx == 1, 'premature bus-off recovery'
            if checkpoint:
                checkpoint('rearmed')
        if case == 'busoff':
            # A second valid request must elicit neither an ACK nor a response.
            for level in wave(request, 50, 2100, 4100):
                tx = yield level
                assert tx == 1, 'bus-off station drove the bus'
            return expected | 8, starts
    for _ in range(1500):
        tx = yield 1
        assert tx == 1
    return expected, starts
