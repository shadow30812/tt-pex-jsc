"""Run stock OpenOCD through PEX's actual SPI programming port and JTAG pads."""
import os
from pathlib import Path
import socket
import subprocess
import tempfile

import cocotb
from cocotb.triggers import FallingEdge
from bench.rtl_clocked import prepare
from chip_timing import CLK_PS
from jtag_ref import Chain


@cocotb.test(timeout_time=50, timeout_unit='ms')
async def scan(dut):
    assert CLK_PS == 20000
    pex = await prepare(dut, "jtag", 0, 1, [])
    # One pair per FIFO word allows stopping the clock at any scan length.
    await pex.configure(0, {"SHIFTCTRL": 0x0F21})
    for pin in (13, 14, 15):
        await pex.set_owner(pin, 2)
    tap = Chain(0x4BA00477)
    observed = []

    async def cable():
        while True:
            await FallingEdge(dut.clk)
            clk, tms, tdi = (int(p.value) for p in (dut.g15, dut.g13, dut.g14))
            if clk and not tap.tck:
                observed.append((tms, tdi))
            tap.step(clk, tms, tdi)
            dut.g8.value = tap.tdo

    cocotb.start_soon(cable())
    await pex.run(0)
    sent = []

    async def cycle(pair):
        sent.append((pair >> 1, pair & 1))
        await pex.push(0, [(pair >> 1) | ((pair & 1) << 1)])
        _, words = await pex.pop(0, 1)
        assert len(observed) == len(sent)
        return b'1' if words[0] & 0x8000 else b'0'

    folder = Path(os.environ['PEX_CAPTURES'])
    folder.mkdir(exist_ok=True, parents=True)
    log = folder/'openocd.log'
    with tempfile.TemporaryDirectory(dir='/tmp') as tmp, socket.socket(socket.AF_UNIX) as server:
        path = tmp+'/pex.sock'
        server.bind(path)
        server.listen(1)
        server.settimeout(10)
        config = f"""
            gdb_port disabled
            tcl_port disabled
            telnet_port disabled
            adapter driver remote_bitbang
            remote_bitbang host {path}
            remote_bitbang port 0
            transport select jtag
            jtag newtap pex tap -irlen 4 -expected-id 0x4ba00477
            init
            irscan pex.tap 8
            drscan pex.tap 16 0xa53c
            echo "PEX_READBACK=[drscan pex.tap 16 0x397e]"
            shutdown
        """
        with log.open('w') as output:
            proc = subprocess.Popen(['openocd', '-c', config], stdout=output, stderr=subprocess.STDOUT)
            try:
                connection, _ = server.accept()
                with connection:
                    connection.settimeout(15)
                    level, sampled, done = 0, False, False
                    while not done:
                        commands = connection.recv(4096)
                        assert commands, log.read_text()
                        for cmd in commands:
                            if 48 <= cmd <= 55:
                                new = cmd-48
                                if new & 4 and not level & 4:
                                    if not sampled:
                                        await cycle(new & 3)
                                    else:
                                        assert (level & 3) == (new & 3)
                                    sampled = False
                                level = new
                            elif cmd == ord('R'):
                                # OpenOCD samples TDO in the low phase, immediately
                                # before the matching high command. PEX clocks both.
                                assert not level & 4 and not sampled
                                connection.sendall(await cycle(level & 3))
                                sampled = True
                            elif cmd == ord('Q'):
                                done = True
                                break
                            else:
                                assert cmd in b'Bbr', chr(cmd)
                assert proc.wait(timeout=10) == 0
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    text = log.read_text().lower()
    assert 'tap/device found: 0x4ba00477' in text and 'pex_readback=a53c' in text
    assert 'error:' not in text and observed == sent and not sampled
    assert tap.taps[0].user == 0x397e
    (folder/'pairs.txt').write_text(''.join(f'{a}{b}\n' for a,b in observed))
    dut._log.info("Verified %d physical TCK edges", len(observed))
