"""Scheduled digital CAN bus resolver. No transceiver or management service."""
import cocotb
import pexasm
from partition import compile_pair
from cocotb.triggers import FallingEdge
from test import reset, Pex, R
from host.pex_can_contender import image
from bench.rtl_autonomy import watch_host, save
from can_ref import wire_bits, decode


@cocotb.test(timeout_time=2, timeout_unit='ms')
@cocotb.parametrize(case=['early', 'late', 'stuffed', 'win', 'missing', 'delimiter', 'eof', 'busy', 'dlc0', 'dlc1', 'dlc2', 'dlc3', 'dlc4', 'dlc5', 'dlc6', 'dlc7', 'dlc8', 'retry8', 'loss8', 'late_start', 'compact0', 'compact1', 'compact8'])
async def contend(dut, case):
    compact = case.startswith('compact')
    paired = compact or case.startswith('dlc') or case in ('retry8', 'loss8', 'late_start')
    payload = bytes.fromhex('00ff55aa7e81f00f')[:(1 if case == 'late_start' else int(case[-1]))] if paired else b'\xa5'
    if case in ('retry8', 'loss8'):
        payload = bytes(8)
    label = case
    case = {'retry8':'missing', 'loss8':'late'}.get(case,case)
    ident = {'stuffed': 0x7ff, 'busy': 0x024}.get(case, 0x123)
    opponent = {'early': 0x023, 'late': 0x122, 'stuffed': 0x7fe, 'win': 0x124}.get(case)
    own = wire_bits(ident, payload)
    peer = wire_bits(opponent, [0x3c]) if opponent is not None else None
    loss = peer is not None and opponent < ident
    mismatch = next((j for j, (a,b) in enumerate(zip(own,peer or [])) if a!=b), None)
    retry = loss or case in ('missing','delimiter','eof')
    await reset(dut)
    pex = Pex(dut)
    if paired:
        programs, report = compile_pair(dict(transaction='can-data', identifier=ident,
                                              hex=payload.hex(), deadline_cycles=7000,
                                              objective='fewest-engines' if compact else 'balanced'))
        paired = report['active_engines'] == 2
        if compact:
            assert paired == (len(payload) == 8)
        assert report['bound_cycles'] == 50*len(own)
        images = [pexasm.assemble(program) for program in programs[:report["active_engines"]]]
    else:
        images = [image(ident, 0xa5)]
    for engine, fw in enumerate(images):
        await pex.load(engine, fw.words)
        await pex.configure(engine, fw.config)
    await pex.set_owner(0, 2)
    dut.uio_drv.value = 0xf7
    await pex.enable(3 if paired else 1)
    if paired:
        await pex.run(1)
    await pex.run(0)
    cs = []
    monitor = cocotb.start_soon(watch_host(dut,cs))
    samples = []
    busy = 800 if case == 'busy' else 20

    async def step(external):
        await FallingEdge(dut.clk)
        tx = int(dut.uio_out.value)&1 if int(dut.uio_oe.value)&1 else 1
        bus = tx & external
        dut.uio_drv.value = 0xf7 | (bus<<3)
        samples.append((tx,bus))
        return tx

    for _ in range(busy):
        assert await step(0) == 1
    if case == 'late_start':
        # Another SOF arrives while E0 is finishing the quiet-bus test.
        for _ in range(610):
            assert await step(1) == 1
        for level in wire_bits(0x7ff, b''):
            for _ in range(50):
                assert await step(level) == 1
    attempts = []
    for attempt in range(1+int(retry)):
        for _ in range(1800):
            if not await step(1):
                break
        else:
            raise AssertionError('no SOF')
        start = len(samples)-1
        attempts.append(start)
        winner = peer if loss and not attempt else own
        ack = len(winner)-9
        for t in range(1,50*len(winner)):
            i = t//50
            external = 1
            if not attempt and peer and (loss or i <= mismatch):
                external = peer[i]
            if i == ack and (attempt or case != 'missing'):
                external = 0
            if not attempt and ((case == 'delimiter' and i == ack-1) or
                                (case == 'eof' and i == ack+4)):
                external = 0
            tx = await step(external)
            expected = 1 if loss and not attempt and i >= mismatch else own[i]
            if not attempt and case == 'missing' and ack+1 <= i < ack+7:
                expected = 0
            assert tx == expected, (case,attempt,t,tx,expected)
        if attempt or case not in ('missing','delimiter','eof'):
            bits = [b for _,b in samples[start+25::50]]
            assert bits[ack] == 0
            assert decode(bits) == (opponent if loss and not attempt else ident,
                                    bytes([0x3c]) if loss and not attempt else payload)
        for _ in range(150):
            assert await step(1) == 1
    for _ in range(800):
        assert await step(1) == 1
    monitor.cancel()
    assert not cs
    flags = await pex.read(R.IRQ_FLAGS)
    expected = 1 | (2 if loss else 4 if case=='missing' else 8 if retry else 0)
    assert flags & 15 == expected, (case,flags,expected)
    save('can-'+label, [attempts, flags, [[i,*v] for i,v in enumerate(samples)
                                         if i==0 or v != samples[i-1]]])
