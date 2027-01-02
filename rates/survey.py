"""Measure a selected signal from each historical family at the model pads."""
import json
from pathlib import Path

import pexasm
from bench import usb
from host.pex_usb_commit import commit_sources
from helpers import go, firmware, install, owner
from pexsim import Chip, regs as R
from host.pex_examples import EXAMPLES, FRACTIONS_50
from host.pex_spdif import stereo
from host.pex_eth import frame_words
from host.pex_dcc import packet
from host.register_read import request
from test_can import chip, words
from test_usb_dev import Bench
from bench.usb import token, PID
from ps2_ref import frame
import sdi12_ref
import can_ref


def pad(name, pin, divider, fifo, cycles, od=0, **cfg):
    """Return [clock, level] on each change, including initial sample."""
    c = chip()
    engine = int(name in ('eth_tx', 'can_tx'))
    integer, frac = divmod(round(divider*256), 256)
    install(c, engine, firmware(name), CLKDIV_INT=integer, CLKDIV_FRAC=frac, **cfg)
    c.write_reg(R.GLOBAL['PIN_OD'], od)
    if name == 'sdi12':
        c.write_reg(R.GLOBAL['PIN_INV_LO'], 1)
    if od:
        for _ in range(4*integer):
            c.step(0, 255)
    for gpio in range(8) if pin < 8 else range(13, 19):
        owner(c, gpio, 2+engine)
    for w in fifo:
        c.write_reg(R.eng(engine, 'TXFIFO'), w)
    edges = []
    bus = 255
    for t in range(cycles):
        p = c.step(0, bus)
        bus = (p['uio_out'] & p['uio_oe']) | (~p['uio_oe'] & 255)
        bit = (bus >> pin if pin < 8 else p['uo_out'] >> (pin-11)) & 1
        if not edges or edges[-1][1] != bit:
            edges.append([t, bit])
    assert not c.engines[engine].trapped, name
    return edges


def run(name):
    if name == 'ps2_rx':
        c = Chip()
        install(c, 0, firmware(name))
        edges = []
        for t in range(44000):
            clk = int(t % 4000 < 2000)
            data = frame(0x1c)[t//4000]
            c.step(clk << 3 | data << 4, 0)
            if not edges or edges[-1][1] != clk:
                edges.append([t, clk])
        assert c.read_reg(R.eng(0, 'RXFIFO')) == sum(v << (5+i) for i, v in enumerate(frame(0x1c)))
        return edges
    if name == 'usb_commit':
        c = chip()
        match, line = map(pexasm.assemble, commit_sources(30))
        install(c, 0, match, start=False, CLKDIV_INT=1)
        install(c, 1, line, start=False, CLKDIV_INT=1, CDC_CTRL=usb.USB_CTRL,
                CDC_BITP=64, CDC_PINS=usb.DP, CDC_SYNC=0x8000, CDC_SMASK=0xff00)
        for pin in (usb.DP, usb.DM):
            owner(c, pin, 3)
        for pin in (13, 14):
            owner(c, pin, 2)
        go(c, 0, 1)
        b = usb.UsbCable(c, 4)
        b.idle(10)
        assert b.reply(b.send(token('SETUP')))[0] is None
        request_packet = usb.data_packet('DATA0', [0, 5, 30, 0, 0, 0, 0, 0])
        assert b.reply(b.send(request_packet))[0] == bytes([PID['ACK']])
    elif name == 'usb_dev':
        b = Bench(dev_period=32)
        b.idle(20)
        assert b.reply(b.send(token('IN')))[0] == bytes([PID['NAK']])
    if name in ('usb_commit', 'usb_dev'):
        return [[t, dp] for t, (dp, _) in enumerate(b.bus)
                if b.drivers[t] == 'engine 1 codec' and dp != b.bus[t-1][0]]
    return pad(name, *CASES[name], **OPTIONS.get(name, {}))


CASES = {
    'cec': (0, 5000, [0x4480], 1550000, 1),
    'sdi12': (0, 50e6/9600, sdi12_ref.words('?!', False), 480000),
    'rc5': (0, 50e6/5625, [0xe544], 480000),
    'rc6': (0, 4444, [0x0511], 400000),
    'sirc': (0, 5000, [0x95], 400000),
    'dali': (0, 50e6/12000, [0xfe80], 300000),
    'em4100': (0, 2560, [0xffff, 0, 0, 0], 240000),
    'qi_strength': (0, 2500, [0x7fff, 0, 0], 210000),
    'lin': (0, 651, EXAMPLES['lin'][2], 72000),
    'wiegand_tx': (17, 500, [25, 0, 0], 170000),
    'adb_command': (0, 250, [0x2c00], 120000, 1),
    'hdq_read': (0, 250, [0x52], 100000),
    'dcc': (0, 100, packet(3, 0x60), 80000),
    'j1850_vpw': (0, 400, [0x686a, 0xf101, 0x0c8b], 60000),
    'dht22': (2, 50, [0], 52000, 4),
    'onewire': (0, 250, [0x44cc], 40000, 1),
    'uart_tx': (13, 50e6/460800, [0x55], 5000),
    'spi_ctrl_m0': (13, 2, [0xa500], 160),
    'i2c_write': (1, 45, [0xa000, 0x5580], 7000, 3),
    'usb_dev': (0,),
    'usb_commit': (0,),
    'nec_tx': (14, 50e6/114000, [0xff00, 0xff00], 35000),
    'ws2812': (13, 6.25, [0xaaa0, 0x5550], 1800),
    'tm1637': (2, 50, [0x340], 7000, 12),
    'hd44780': (18, 50, [0x12, 0x12], 5400),
    'jtag': (15, 1, [0xffff], 200),
    'ps2_rx': (8,),
    'can_tx': (0, 1, words(can_ref.with_crc(0x555, b'')), 3200),
    'eth_tx': (0, 1, frame_words(), 2500),
    'apa102': (1, 5, [0xff12, 0x3456, 0xe9ab, 0xcdef], 3000),
    'microwire': (1, 16, [0xd280], 2000),
    'nes_pad': (1, 50, [], 7000),
    'hx711': (0, 25, [], 4000),
    'tdm_audio': (1, 10, [0x8001, 0x7ffe, 0x5555, 0xaaaa], 3000),
    'arinc429': (0, 50, [0x56a5, 0x1234], 18000),
    'sent': (0, 150, [0x123, 0x4562], 40000),
    'ssi_encoder': (0, 25, [], 2000),
    'biss_c': (0, 25, [], 4000),
    'irda_sir': (0, 27, [0x34c], 6000),
    'i2c_read': (1, 20, request(0x5a, 7, 3), 5000, 3),
    'mil1553': (0, 5, [0x0000, 0x8000], 1500),
    'spdif': (0, 1, stereo(0, 0), 1300),
    'pd_crc': (0, 50e6/4800000, [0xaaaa]*4, 9000),
    'sd_native': (1, 50, [0x4000, 0, 0x95], 30000),
    'swim_srst': (0, 12.5, [], 1800),
    'joy_poll': (0, 5, [0], 2000),
    'sht_status': (1, 50, [0], 8000),
}
for name in ['swd', 'mdio', 'i2s', 'dshot', 'dmx512']:
    div, pins, data = EXAMPLES[name]
    CASES[name] = (int(pins > 1), div+FRACTIONS_50.get(name, 0)/256, data, 15000)

OPTIONS = {
    'uart_tx': dict(PINCTRL0=R.pinctrl0(out_base=13, out_count=1), PINCTRL1=R.pinctrl1(ss_base=13)),
    'spi_ctrl_m0': dict(PINCTRL0=R.pinctrl0(in_base=8, out_base=14, out_count=1),
                        PINCTRL1=R.pinctrl1(ss_base=13)),
    'ws2812': dict(PINCTRL1=R.pinctrl1(ss_base=13)),
    'can_tx': dict(CDC_CTRL=0x731, CDC_BITP=800, CDC_PINS=0, CDC_SMASK=0),
    'eth_tx': dict(CDC_CTRL=0x205, CDC_BITP=64, CDC_PINS=0),
}

# family, program, observed feature, first and last edge index, units spanned,
# unit of the result. A zero count means report elapsed time directly.
WINDOWS = [
    ('UART', 'uart_tx', '8N1 start through stop edge, 55 hex', 2, 11, 9, 'baud'),
    ('SPI', 'spi_ctrl_m0', 'mode 0 SCK', 1, 15, 7, 'Hz'),
    ('I²C', 'i2c_write', 'address SCL, no stretch', 2, 16, 7, 'Hz'),
    ('USB', 'usb_dev', 'LS device NAK sync', 0, 6, 6, 'bit/s'),
    ('USB', 'usb_commit', 'FS device ACK sync', 0, 6, 6, 'bit/s'),
    ('NEC infrared', 'nec_tx', 'leader carrier', 1, 49, 24, 'Hz'),
    ('WS2812', 'ws2812', 'LED bit cells', 1, 45, 22, 'bit/s'),
    ('DHT22 / AM2302', 'dht22', 'host start low', 1, 2, 0, 'µs'),
    ('TM1637', 'tm1637', 'byte CLK', 2, 16, 7, 'Hz'),
    ('HD44780', 'hd44780', 'E high', 1, 2, 0, 'µs'),
    ('SDI-12', 'sdi12', 'recorder ? start to stop edge', 2, 5, 9, 'baud'),
    ('Wiegand', 'wiegand_tx', 'consecutive DATA0 pulses', 2, 8, 3, 'bit/s'),
    ('JTAG', 'jtag', 'TCK', 1, 15, 7, 'Hz'),
    ('PS/2', 'ps2_rx', 'peer CLK, received 1C hex', 1, 21, 10, 'Hz'),
    ('CAN 2.0A', 'can_tx', 'SOF and alternating identifier', 1, 12, 11, 'bit/s'),
    ('Ethernet', 'eth_tx', 'Manchester preamble', 2, 50, 48, 'bit/s'),
    ('1-Wire', 'onewire', 'reset low', 1, 2, 0, 'µs'),
    ('SWD', 'swd', 'SWCLK during first reset', 2, 112, 55, 'Hz'),
    ('MDIO', 'mdio', 'MDC', 2, 128, 63, 'Hz'),
    ('I²S', 'i2s', 'BCLK', 2, 130, 64, 'Hz'),
    ('DShot600', 'dshot', 'word bit cells', 2, 32, 15, 'bit/s'),
    ('LIN', 'lin', 'sync character', 3, 12, 9, 'baud'),
    ('DMX512', 'dmx512', 'null start code low', 3, 4, 9, 'baud'),
    ('HDMI-CEC', 'cec', 'header bit cells', 3, 9, 3, 'bit/s'),
    ('APA102', 'apa102', 'pixel clocks', 66, 192, 63, 'Hz'),
    ('Microwire', 'microwire', 'READ clock', 2, 50, 24, 'Hz'),
    ('NES controller', 'nes_pad', 'button clock', 2, 16, 7, 'Hz'),
    ('HX711', 'hx711', 'PD_SCK burst', 2, 48, 23, 'Hz'),
    ('four-slot TDM', 'tdm_audio', 'bit clock', 2, 130, 64, 'Hz'),
    ('ARINC 429', 'arinc429', 'adjacent ONE pulses', 10, 12, 1, 'bit/s'),
    ('SENT', 'sent', '56-tick sync pulse interval', 1, 3, 0, 'µs'),
    ('SSI encoder', 'ssi_encoder', 'clock', 1, 23, 11, 'Hz'),
    ('BiSS-C', 'biss_c', 'MA clock', 1, 69, 34, 'Hz'),
    ('IrDA SIR', 'irda_sir', 'adjacent zero pulses', 2, 4, 1, 'baud'),
    ('J1850 VPW', 'j1850_vpw', 'first short symbol', 3, 4, 0, 'µs'),
    ('SMBus', 'i2c_read', 'Read Word address SCL', 2, 16, 7, 'Hz'),
    ('MIL-STD-1553', 'mil1553', 'zero bits after sync', 4, 32, 14, 'bit/s'),
    ('DCC', 'dcc', 'preamble ones only', 2, 26, 12, 'bit/s'),
    ('S/PDIF', 'spdif', 'stereo pair cadence from one frame', 2, 66, 1, 'Hz'),
    ('USB PD', 'pd_crc', 'alternating BMC preamble', 2, 74, 48, 'bit/s'),
    ('EM4100', 'em4100', 'Manchester header ones', 2, 16, 7, 'bit/s'),
    ('native SD', 'sd_native', 'CMD0 clock', 162, 256, 47, 'Hz'),
    ('Qi', 'qi_strength', 'preamble ones', 2, 14, 6, 'bit/s'),
    ('RC6', 'rc6', 'mode bit, envelope', 6, 8, 1, 'bit/s'),
    ('SWIM', 'swim_srst', 'reset command zeros', 1, 9, 4, 'bit/s'),
    ('HDQ8', 'hdq_read', 'address cells', 3, 17, 7, 'bit/s'),
    ('Joybus', 'joy_poll', 'poll cells', 1, 17, 8, 'bit/s'),
    ('SHT1x', 'sht_status', 'first five command clocks', 6, 14, 4, 'Hz'),
    ('Apple Desktop Bus', 'adb_command', 'command cells', 3, 19, 8, 'bit/s'),
    ('DALI', 'dali', 'start and leading ones', 1, 13, 6, 'bit/s'),
    ('RC5', 'rc5', 'start bits, envelope', 1, 5, 2, 'bit/s'),
    ('Sony SIRC', 'sirc', 'first one mark, envelope', 3, 4, 0, 'µs'),
]

PERIOD_PS = {'eth_tx': 25000, 'usb_dev': 20832, 'usb_commit': 20832, 'spdif': 20346}
ROOT = Path(__file__).resolve().parent


def report(traces):
    assert len({row[0] for row in WINDOWS}) == 51
    assert len(WINDOWS) == len(CASES) == len(traces)
    assert {row[1] for row in WINDOWS} == set(CASES) == set(traces)
    rows = ['# Measured model windows', '',
            'Family | Firmware | Pad | Clock period (ps) | Feature | Edges | Cells | Cycles | Result',
            '---|---|---|---:|---|---:|---:|---:|---:']
    for family, name, feature, a, b, count, unit in WINDOWS:
        edges = traces[name]
        assert all(v != w and t < u for (t, v), (u, w) in zip(edges, edges[1:])), name
        cycles = edges[b][0] - edges[a][0]
        ps = PERIOD_PS.get(name, 20000)
        result = count * 1e12/(cycles*ps) if count else cycles*ps/1e6
        pad_id = CASES[name][0]
        rows.append(f'{family} | `{name}` | G{pad_id} | {ps} | {feature} | {a}–{b} | '
                    f'{count or "—"} | {cycles} | {result:,.3f} {unit}')
    return '\n'.join(rows) + '\n'


def products(traces):
    data = '{\n' + ',\n'.join(f'  "{n}": {json.dumps(traces[n])}' for n in sorted(traces)) + '\n}\n'
    return {'edges.json': data, 'results.md': report(traces)}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--write', action='store_true', help='replace both products after replay')
    group.add_argument('--offline', action='store_true', help='only recompute from saved edges')
    args = parser.parse_args()
    if args.offline:
        traces = json.loads((ROOT / 'edges.json').read_text())
    else:
        traces = {name: run(name) for name in CASES}
    for file, content in products(traces).items():
        if args.write:
            (ROOT / file).write_text(content)
        elif content != (ROOT / file).read_text():
            raise SystemExit(f'{file} differs')
    print('51 families, 52 windows checked' + (' from saved edges' if args.offline else ' by model replay'))
