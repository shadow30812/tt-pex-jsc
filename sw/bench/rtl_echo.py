"""Exercise runtime payload echo, full-frame FCS and negative cases."""
import random
import cocotb
from cocotb.triggers import ClockCycles, Timer
from scapy.layers.l2 import Ether
from bench.rtl_ethernet import halves, PRE
from bench.rtl_packet import fcs
from bench.rtl_autonomy import save, watch_host
from host.pex_eth_echo import echo_pair
from test import _codec_bench, _capture_pin


@cocotb.test(timeout_time=6, timeout_unit='ms')
@cocotb.parametrize(size=[2, 4, 6])
async def echo(dut, size):
    pex, _, _ = await _codec_bench(dut)
    for i, fw in enumerate(echo_pair(size)):
        await pex.load(i, fw.words)
        cfg = dict(fw.config, CLKDIV_INT=1)
        if i:
            cfg.update(CDC_BITP=64, CDC_CTRL=0x205, CDC_PINS=3<<5)
        await pex.configure(i, cfg)
    await pex.set_owner(0, 3)
    await pex.set_owner(19, 2)
    dut.uio_drv.value = 0xf7
    await pex.enable(3)
    await pex.run(0)
    await pex.run(1)
    await ClockCycles(dut.clk, 60)
    cs, wave, log = [], [], []
    monitor = cocotb.start_soon(watch_host(dut, cs))
    capture = _capture_pin(dut, 0, wave, idle=-1)
    station, peer = '02:00:02:00:02:00', '06:00:06:00:06:00'
    rng = random.Random(731)
    for i, kind in enumerate(['ok','crc','ok','dst','ok','src','ok','type','ok',
                              'pad','ok','body','ok','trailing','ok','short_header','ok','short_data','ok',
                              'short_fcs','ok','empty_body','ok','ok','ok']):
        token = [bytes(size),bytes(size),bytes([255])*size][i] if i<3 else rng.randbytes(size)
        req = bytearray(bytes(Ether(dst=station,src=peer,type=0x88b5))+token+bytes(46-size))
        if kind in ('dst','src','type','pad'):
            req[{'dst':3,'src':10,'type':13,'pad':50}[kind]] ^= 1
        frame = bytearray(PRE+req+fcs(req))
        if kind in ('short_header', 'short_data', 'short_fcs', 'empty_body'):
            frame = frame[:dict(short_header=15, short_data=25, short_fcs=71, empty_body=8)[kind]]
        if kind == 'trailing':
            frame.extend(b'\x00\x00')
        if kind in ('crc','body'):
            frame[-1 if kind=='crc' else 23] ^= 8
        start = len(wave)
        for level in halves(frame):
            dut.uio_drv.value = 0xf7 | (level<<3)
            await Timer(50,unit='ns')
        dut.uio_drv.value = 0xf7
        await ClockCycles(dut.clk,3300)
        w = wave[start:]
        if kind == 'ok':
            reply = bytes(Ether(dst=peer,src=station,type=0x88b6))+token+bytes(46-size)
            expected = [v for v in halves(PRE+reply+fcs(reply)) for _ in range(2)]
            assert 1 in w, (i,kind)
            offset = w.index(1)-2
            assert offset >= 2304+384
            assert w[offset:offset+2304] == expected, (i,offset)
            assert 1 not in w[offset+2304:]
        else:
            assert all(v == 0 for v in w), (i,kind)
        # Preserve idle (-1), driven low and driven high separately.
        changes = [[j, v] for j, v in enumerate(w) if not j or v != w[j-1]]
        log.append([kind, token.hex(), len(w), changes])
    capture.cancel()
    monitor.cancel()
    assert not cs
    save('echo' if size == 4 else f'echo-{size}',log)
