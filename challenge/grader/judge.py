"""Frozen, pin-only PEX challenge scorer. Run as a cocotb module in test/.

Use TARGET and ANSWER for the controller and candidate source paths. Set
PEX_CAPTURES to a fresh directory. Keep result.json private during grading.
"""
import hashlib
import json
import os
from pathlib import Path
from random import Random

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, with_timeout
import pexasm
from chip_timing import CLK_PS
from bench.rtl_autonomy import watch_host, now
from bench.rtl_partition import StretchMaster, measure_low
from test import Pex, R, reset

SEED = 0x8D217AE6


def require(condition, category):
    if not condition:
        raise AssertionError(category)


async def setup(dut, report):
    require(CLK_PS == 20000, 'clock')
    await reset(dut)
    host = Pex(dut)
    for e, key in enumerate(('TARGET', 'ANSWER')):
        raw = Path(os.environ[key]).read_bytes()
        image = report[key] = dict(sha256=hashlib.sha256(raw).hexdigest())
        fw = pexasm.assemble(raw.decode())
        image.update(words=len(fw.words), config=fw.config)
        require(1 <= len(fw.words) <= 64, 'instruction memory')
        require(fw.config.get('CLKDIV_INT', 1) in (0, 1)
                and not fw.config.get('CLKDIV_FRAC', 0), 'divider')
        if e:
            require(not fw.config["SHIFTCTRL"] & 0x300, "automatic FIFO operation")
            ops = {w >> 12 for w in fw.words}
            require(12 not in ops and 11 not in ops, 'IRQ or CRC')
            require(all(w >> 12 != 5 or (w & 255) in (0xa0, 0x30)
                        for w in fw.words), 'FIFO operation')
            require(5 in ops, 'missing FIFO operation')
        await host.load(e, fw.words)
        await host.configure(e, dict(fw.config, CLKDIV_INT=1, CLKDIV_FRAC=0))
    await host.write(R.PIN_OD, 3)
    await host.write(R.PIN_FILT0, 15)
    await host.push(0, [0x52])
    await host.enable(3)
    await host.run(1)
    await host.run(0)
    for pin in (*range(13, 19), 0, 1):
        await host.set_owner(pin, 3 if pin > 1 else 2)
    require(int(dut.cs_n.value) == 1, 'host selected')
    report['setup_end'] = now()


def cases():
    rng = Random(SEED)
    # Selector, measurement, check corruption mask, busy count, READY delays
    vectors = [(0, 0, 0, 0, [7]), (255, 253, 0, 1, [43, 43]),
               (255, 127, 0, 0, [43]), (85, 0, 0, 2, [7, 7]),
               (85, 254, 0, 0, [8]), (170, 255, 0, 1, [7, 43]),
               (128, 1, 0, 0, [42]), (1, 0, 0, 2, [43, 43]),
               (1, 170, 0, 1, [43, 7]), (254, 85, 255, 0, [9])]
    for i in range(24):
        busy = (0, 1, 0, 1, 2, 0)[i % 6]
        vectors.append((rng.randrange(256), rng.randrange(254),
                        1 << (i // 2) if i < 16 and i % 2 else 0, busy,
                        [rng.randint(7, 43) for _ in range(min(2, busy + 1))]))
    for s, m, mask, busy, delays in vectors:
        c = 255 ^ m ^ mask
        value = 254 if busy == 2 else m if m < 254 and c + m == 255 else 255
        yield dict(selector=s, measurement=m, check=c, busy=busy, delays=delays,
                   expected=value, expected_command=s | 0x500, attempts=[],
                   edges=[], passed=False)


class Peer:
    """Sample stable pad outputs at mid-cycle. Change inputs before next tick."""
    row = None
    pads = inputs = 0
    active = False
    failure = None

    def sample(self, t, pads):
        row = self.row
        delta = self.pads ^ pads
        self.pads = pads
        require(pads < 8, 'unused output')
        if not row:
            require(not pads, 'activity between requests')
            return
        cmd, clk, selected = pads & 1, pads & 2, pads & 4
        old = self.inputs
        if delta & 4:
            require(not clk and not cmd and not delta & 2, 'SELECT edge')
            if selected:
                attempts = row['attempts']
                n = len(attempts)
                require('A' in row and t > row['A'], 'pre-token activity')
                require(n < len(row['delays']), 'extra attempt')
                if n:
                    require(5 <= t - self.end <= 24, 'retry gap')
                self.attempt = dict(start=t, busy=n < row['busy'], delay=row['delays'][n],
                                    command_bits=[], reply_bits=[])
                attempts.append(self.attempt)
                self.high = self.low = self.change = t
                self.count = 0
                self.active = True
            else:
                a = self.attempt
                require(self.count == (11 if a['busy'] else 27), 'pulse count')
                require(t - self.low >= 3, 'final low')
                require('ready' in a, 'deselected before READY')
                require(3 <= t - (a['ready'] if a['busy'] else self.low) <= 18,
                        'deselection delay')
                a['end'] = self.end = t
                self.active = False
        if not selected:
            require(not cmd and not clk, 'activity outside SELECT')
            if not delta & 4:
                self.inputs = 0
        else:
            a = self.attempt
            if delta & 1:
                require(not clk and (self.count < 11 or self.count == 11 and not cmd),
                        'CMD transition')
                self.change = t
            if delta & 2:
                if clk:
                    require(t - self.low >= 3, 'short low')
                    if self.count == 11:
                        require('ready' in a and 3 <= t - a['ready'] <= 18, 'READY response')
                    elif self.count:
                        require(t - self.low <= 8, 'long low')
                    self.high = t
                    self.count += 1
                    if self.count <= 11:
                        require(t - self.change >= 2, 'CMD setup')
                        a['command_bits'].append(cmd)
                        if self.count == 11:
                            a['command'] = sum(b << k for k, b in enumerate(a['command_bits']))
                            a['command_byte'] = a['command'] & 255
                            require(a['command'] == row['expected_command'], 'command bits')
                    else:
                        require(not a['busy'] and self.count <= 27, 'unexpected reply clock')
                        a['reply_bits'].append(self.inputs & 1)
                else:
                    require(3 <= t - self.high <= 8, 'CLK high')
                    self.low = t
            if not clk and self.count == 11:
                require(t - self.low < 3 or not cmd, 'CMD return')
                if t - self.low == a['delay']:
                    a['ready'] = t
                    self.inputs = 6 if a['busy'] else 2 | (row['measurement'] >> 7)
            if not clk and 12 <= self.count < 27 and t == self.low + 1:
                pair = row['measurement'] * 256 + row['check']
                self.inputs = 2 | ((pair >> (26 - self.count)) & 1)
        if delta or old != self.inputs:
            row['edges'].append([t, pads, self.inputs])


async def monitor(dut, peer, events):
    if events is not None:
        engine = dut.user_project.g_eng[1].u_eng
    while True:
        await FallingEdge(dut.clk)
        t = now()
        try:
            if events is not None:
                require(not int(engine.halted.value), 'E1 stopped')
                for signal, data in (('tx_pop', 'tx_dout'), ('chain_push', 'chain_data')):
                    if int(getattr(engine, signal).value):
                        events.append([t + 1, signal, int(getattr(engine, data).value)])
            previous = peer.inputs
            peer.sample(t, int(dut.uo_out.value) >> 2)
            if peer.inputs != previous:
                dut.g8.value = peer.inputs & 1
                dut.g9.value = (peer.inputs >> 1) & 1
                dut.g10.value = peer.inputs >> 2
        except Exception as exc:
            peer.failure = exc
            return


async def read_ack(dut, row):
    for _ in range(9):
        await FallingEdge(dut.scl)
    row['A'] = now()


async def transaction(dut, master, row, lows):
    row['start'] = now()
    await master.send_start()
    require(not await master.send_byte(0xa4), 'write address NACK')
    require(not await master.send_byte(row['selector']), 'selector NACK')
    await master.send_start()
    anchor = cocotb.start_soon(read_ack(dut, row))
    require(not await master.send_byte(0xa5), 'read address NACK')
    await anchor
    first = len(lows)
    row['observed'] = await master.recv_byte(True)
    require(len(lows) == first + 9, 'SCL count')
    row['scl_low'] = lows[first]
    await master.send_stop()
    row['stop'] = now()


def check_row(row, events):
    attempts = row['attempts']
    require(len(attempts) == len(row['delays']) and 'end' in attempts[-1], 'attempts')
    end = attempts[-1]['end']
    row['retries'] = len(attempts) - 1
    row['sensor_cycles'] = end - row['A']
    require(row['observed'] == row['expected'], 'result byte')
    if events is not None:
        require([event[1:] for event in events] ==
                [['tx_pop', row['selector']], ['tx_pop', 65535],
                 ['chain_push', row['expected'] << 8]], 'FIFO sequence or word')
        token, push = events[1][0], events[2][0]
        require(row['A'] < token < attempts[0]['start'], 'token order')
        require(end < push < row['A'] + 640, 'push timing')


@cocotb.test(timeout_time=40, timeout_unit='ms')
async def grade(dut):
    directory = Path(os.environ['PEX_CAPTURES'])
    directory.mkdir(parents=True, exist_ok=True)
    frames, lows, tasks, rows = [], [], [], []
    report = dict(seed=SEED, clock_ps=CLK_PS, management=frames, rows=rows, passed=False,
                  edge_fields=['cycle', 'G15..13', 'G10..8'], master_hz=400000)
    events = None if os.environ.get('GATES') == 'yes' else []
    peer = Peer()
    try:
        await setup(dut, report)
        for coro in (watch_host(dut, frames), measure_low(dut, lows), monitor(dut, peer, events)):
            tasks.append(cocotb.start_soon(coro))
        await ClockCycles(dut.clk, 1500)
        master = StretchMaster(sda=dut.sda, sda_o=dut.sda_dev, scl=dut.scl,
                               scl_o=dut.scl_dev, speed=report['master_hz'])
        for row in cases():
            if peer.failure:
                raise peer.failure
            peer.row = row
            rows.append(row)
            try:
                await with_timeout(transaction(dut, master, row, lows), 250, 'us')
            finally:
                if peer.failure:
                    raise peer.failure
            check_row(row, None if events is None else events[3*(len(rows)-1):])
            require(not frames, 'management transfer')
            row['passed'] = True
            peer.row = None
        await ClockCycles(dut.clk, 1500)
        if peer.failure:
            raise peer.failure
        require(events is None or len(events) == len(rows)*3, 'extra FIFO activity')
        require(not frames, 'management transfer')
        report['passed'] = True
    except Exception as exc:
        report['failure'] = dict(case=len(rows), category=str(exc) or type(exc).__name__,
                                 cycle=now())
        raise
    finally:
        for task in tasks:
            task.cancel()
        if events is not None:
            (directory/'witness.json').write_text(json.dumps(events, indent=2) + '\n')
        (directory/'result.json').write_text(json.dumps(report, indent=2) + '\n')
