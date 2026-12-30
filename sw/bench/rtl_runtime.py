"""Exercise runtime CRC with the same firmware and different host input words."""
import json
import random
import cocotb
import pexasm
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from test import reset, Pex
from bench.rtl_autonomy import now, save, watch_host
from partition import HERE, compile_pair


@cocotb.test(timeout_time=4, timeout_unit='ms')
@cocotb.parametrize(mode=['spi','uart'], count=list(range(1, 9)))
async def runtime(dut, mode, count):
    spec = json.loads((HERE/'examples/live.json').read_text())
    spec['runtime_bytes'] = count
    if mode == 'uart':
        spec.update(transaction=mode, deadline_cycles=650)
    if count > 4:
        spec.update(deadline_cycles=850)
    sources, plan = compile_pair(spec)
    programs = [pexasm.assemble(src) for src in sources]
    log = []
    for payload in (bytes(count), bytes([255])*count, random.Random(310).randbytes(count)):
        await reset(dut)
        pex = Pex(dut)
        for e, program in enumerate(programs):
            await pex.load(e, program.words)
            await pex.configure(e, dict(program.config, CLKDIV_INT=1))
        words = list(payload) if count <= 4 else [
            int.from_bytes(payload[i:i+2], 'little') for i in range(0, count, 2)]
        if count > 4 and count % 2:
            words[-1] |= 0xa500  # unused padding must never reach the wire or CRC
        await pex.push(0, words)
        await pex.enable(3)
        await pex.run(1)
        await pex.run(0)
        for pin in ([13] if mode=='uart' else [14,15,16]):
            await pex.set_owner(pin,3)
        await ClockCycles(dut.clk,80)
        cs = []
        watch = cocotb.start_soon(watch_host(dut,cs))
        message = bytes.fromhex(spec['hex'])+payload
        residue = 0xffff
        for octet in message:
            residue ^= octet << 8
            for _ in range(8):
                residue = ((residue << 1) ^ (0x1021 if residue & 0x8000 else 0)) & 0xffff
        expected = message + residue.to_bytes(2,'big')
        start = now()
        dut.g8.value = 1
        output = bytearray()
        if mode == 'spi':
            await FallingEdge(dut.g15)
            for _ in expected:
                value = 0
                for _ in range(8):
                    await RisingEdge(dut.g14)
                    assert not int(dut.g15.value)
                    value = value*2 + int(dut.g16.value)
                output.append(value)
            await RisingEdge(dut.g15)
        else:
            for _ in expected:
                await FallingEdge(dut.g13)
                await Timer(120,unit='ns')
                value = 0
                for i in range(8):
                    value |= int(dut.g13.value)<<i
                    await Timer(80,unit='ns')
                assert int(dut.g13.value)
                output.append(value)
                await Timer(40,unit='ns')
        elapsed = now()-start
        watch.cancel()
        assert not cs and output==expected and elapsed <= plan['bound_cycles'], (output,expected,elapsed)
        log.append([output.hex(),elapsed])
    save('runtime-'+mode+('' if count==4 else f'-{count}'),[log,plan])
