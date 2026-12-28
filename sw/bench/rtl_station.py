"""Scapy peer. No live network or management SPI during the exchange."""
import cocotb
from cocotb.triggers import ClockCycles, Timer
from scapy.layers.l2 import Ether, ARP
from scapy.layers.inet import IP, ICMP
from bench.rtl_ethernet import halves, PRE
from bench.rtl_packet import fcs
from bench.rtl_autonomy import save, watch_host
from host.pex_station import station
from test import _codec_bench, _capture_pin, R

A, B = '02:11:22:33:ab:cd', '02:03:04:05:06:07'
X, Y = '192.0.2.1', '192.0.2.2'


@cocotb.test()
@cocotb.parametrize(name=['arp','icmp'], fault=['ok','target','fcs','source','payload','padding'])
async def respond(dut, name, fault):
    pex, _, _ = await _codec_bench(dut)
    programs, fifo = station(name)
    for i, fw in enumerate(programs):
        await pex.load(i, fw.words)
        cfg = dict(fw.config, CLKDIV_INT=1)
        if i:
            cfg.update(CDC_BITP=64, CDC_CTRL=0x205, CDC_PINS=3<<5)
        await pex.configure(i, cfg)
    await pex.set_owner(0, 3)
    dut.uio_drv.value = 0xf7
    await pex.enable(3)
    await pex.push(1, fifo)
    await pex.run(0)
    await pex.run(1)
    await ClockCycles(dut.clk, 60)
    cs, wave = [], []
    monitor = cocotb.start_soon(watch_host(dut, cs))
    capture = _capture_pin(dut, 0, wave, idle=-1)
    dest = '192.0.2.3' if fault == 'target' else Y
    if name == 'arp':
        req = Ether(src=A,dst='ff:ff:ff:ff:ff:ff')/ARP(hwsrc=A,psrc=X,pdst=dest)
        rep = Ether(src=B,dst=A)/ARP(op=2,hwsrc=B,psrc=Y,hwdst=A,pdst=X)
    else:
        req = Ether(src=A,dst=B)/IP(src=X,dst=dest,id=42)/ICMP(id=0x1234,seq=1)/b'PEX'
        rep = Ether(src=B,dst=A)/IP(src=Y,dst=X,id=42)/ICMP(type=0,id=0x1234,seq=1)/b'PEX'
    data = bytes(req).ljust(60,b'\0')
    pkt = bytearray(PRE + data + fcs(data))
    if fault == 'fcs':
        pkt[-1] ^= 1
    if fault in ('source','payload','padding'):
        # Flip a previously unchecked bit while deliberately retaining the FCS.
        pkt[8 + {'source':7, 'payload':21, 'padding':59}[fault]] ^= 0x40
    for level in halves(pkt):
        dut.uio_drv.value = 0xf7 | (level<<3)
        await Timer(50,unit='ns')
    dut.uio_drv.value = 0xf7
    await ClockCycles(dut.clk, 3000)
    capture.cancel()
    monitor.cancel()
    assert not cs
    flags = await pex.read(R.IRQ_FLAGS) & 3
    assert flags == (1 if fault == 'ok' else 2), flags
    if fault == 'ok':
        start = wave.index(1)-2
        expected = bytes(rep).ljust(60,b'\0')
        assert start >= 2304+384, start
        assert wave[start:start+2304] == [v for v in halves(PRE+expected+fcs(expected)) for _ in range(2)]
        assert 1 not in wave[start+2304:]
    else:
        assert 1 not in wave
    save(name+fault, dict(ones=[i for i,v in enumerate(wave) if v==1], flags=flags))
