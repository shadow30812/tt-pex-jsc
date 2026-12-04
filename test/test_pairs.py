# SPDX-License-Identifier: Apache-2.0
"""Pairwise concurrency tests: Two protocols on the two engines at the same time, while
a third coroutine makes random host register reads on the same SPI bridge. Every protocol
is checked by its independent model, exactly as in test.py, so a pass also shows that
the engines don't disturb each other's timing.

  uart_spi   UART TX (engine 0, G13)  +  SPI controller (engine 1)
  uart_i2c   UART TX (engine 1, G13)  +  I2C write (engine 0, G0/G1 open drain)
  spi_i2c    SPI controller (engine 1) + I2C write (engine 0)
  uart_full  UART TX (engine 0, G13)  +  UART RX (engine 1, G8), both directions at once
  spi_ctrl_periph  SPI controller (engine 1) clocks SPI peripheral (engine 0) on the same
             chip, the bench wiring G14/G15/G16 -> G9/G8/G10 and MISO G13 -> G11
  i2c_ctrl_target  I2C controller (engine 0, G0/G1) writes to I2C target (engine 1, G6/G7)
             on the same chip, one open-drain bus (the bench ANDs the two pin pairs)
  i2c_arbitration  two I2C controllers (engine 0 G0/G1, engine 1 G6/G7) race on one bus:
             the one sending a 1 against a 0 loses, lets go and raises IRQ 1
  bridge_uart_spi  UART RX (engine 0) chained straight into SPI (engine 1), host idle

spi_ctrl_periph and i2c_ctrl_target are controller-versus-target tests: both ends
of the bus are PEX firmware, so neither side's timing is borrowed from a bus model.

SEED=<n> fixes the host traffic and the data; the seed is in the log. Pins only, so they
also run at gate level."""
import importlib
import os
import random

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge, with_timeout
from cocotbext.spi import SpiBus, SpiConfig
from cocotbext.spi.devices.generic import SpiSlaveLoopback
from cocotbext.uart import UartSink, UartSource
from chip_timing import FCLK_HZ, tick_divider
from pexhost import Pex, R

from test import (
    BAUD,
    CS_PIN,
    I2C_CFG,
    I2C_DIV,
    I2C_TARGET_ADDR,
    I2C_WRITE,
    MISO_PIN,
    MOSI_PIN,
    SCK_PIN,
    SPI_CTRL_M0,
    SPI_DIV,
    SPI_PERIPH_CFG,
    SPI_PERIPH_DIV,
    SPI_PERIPH_M0,
    TARGET,
    TX_PIN,
    UART_TX,
    I2cRecorder,
    i2c_transfer,
    reset,
    uart_cfg,
)

UART_RX = [0x20A0, 0x2020, 0x7A27, 0x3001, 0x0683, 0x1081, 0xC000, 0x20A0]   # sw/firmware/uart_rx
UART_RX_CFG = {"WRAP": 0x0047, "EXECCTRL": 0x0100, "SHIFTCTRL": 0x0508, "PINCTRL0": 0x0008}
# Slower than TX so the host can drain the RX FIFO during concurrent traffic.
RX_BAUD = 250_000


def rng_for(dut):
    seed = int(os.environ.get("SEED") or random.randrange(2**32))
    dut._log.info(f"SEED={seed}")
    return random.Random(seed)


# ---------------------------------------------------------------- setup (before streams)
# Setup does read-modify-write sequences (CTRL, PIN_OWNER), so it runs before the streams
# start; while they run, each stream only makes single-frame accesses.

async def setup_uart_tx(pex, e):
    await pex.load(e, UART_TX)
    await pex.configure(e, uart_cfg(BAUD))


async def setup_uart_rx(pex, e):
    await pex.load(e, UART_RX)
    await pex.configure(e, {**UART_RX_CFG, **tick_divider(8 * RX_BAUD)})


async def setup_spi(pex, e):
    await pex.load(e, SPI_CTRL_M0)
    await pex.configure(e, {
        "CLKDIV_INT": SPI_DIV, "WRAP": 2, "EXECCTRL": 0x0001, "SHIFTCTRL": 0x0388,
        "PINCTRL0": (1 << 10) | (MOSI_PIN << 5) | MISO_PIN, "PINCTRL1": SCK_PIN << 8})
    await pex.write(R.GPIO_OUT_HI, 1 << (CS_PIN - 16))   # CS_N high
    await pex.write(R.GPIO_OE_HI, 1 << (CS_PIN - 16))


async def setup_i2c(pex):
    await pex.load(0, I2C_WRITE)
    await pex.configure(0, {"CLKDIV_INT": I2C_DIV, **I2C_CFG})
    await pex.write(R.PIN_OD, 0b11)                   # G0, G1 open drain


async def start_engines(pex, owners):
    """Enable and run both engines on the same CTRL write, then hand out the pins."""
    await pex.enable(0b0011)
    await pex.run(0)
    await pex.run(1)
    for pin, code in owners:
        await pex.set_owner(pin, code)


# ---------------------------------------------------------------- streams (run concurrently)

async def stream_uart_tx(dut, pex, e, msg):
    sink = UartSink(dut.g13, baud=BAUD, bits=8)
    await pex.send(e, list(msg))
    got = bytearray()
    for _ in msg:
        got += await with_timeout(sink.read(1), 200, "us")
    dut._log.info(f"UART TX (engine {e}) received {bytes(got)!r}")
    assert bytes(got) == bytes(msg), "UART TX"


async def stream_uart_rx(dut, pex, e, msg):
    source = UartSource(dut.g8, baud=RX_BAUD, bits=8)
    await source.write(bytes(msg))
    got = []
    for _ in range(4000):
        if len(got) == len(msg):
            break
        if (await pex.eread(e, "FIFO_STAT")) >> 4 & 0xF:
            _, words = await pex.pop(e, 1)
            got.append((words[0] >> 8) & 0xFF)
    dut._log.info(f"UART RX (engine {e}) got {bytes(got)!r}")
    assert bytes(got) == bytes(msg), "UART RX"
    assert (await pex.read(R.IRQ_FLAGS)) & 1 == 0, "no framing error"


async def stream_spi(dut, pex, e, msg):
    target = SpiSlaveLoopback(
        SpiBus(dut, sclk_name="g14", mosi_name="g15", miso_name="g8", cs_name="g16"),
        SpiConfig(word_width=8, sclk_freq=None, cpol=False, cpha=False, msb_first=True))
    got = []
    for b in msg:
        await pex.write(R.GPIO_OUT_HI, 0)             # CS_N low
        await pex.push(e, [b << 8])
        for _ in range(400):
            if (await pex.eread(e, "FIFO_STAT")) >> 4 & 0xF:
                break
        else:
            assert False, "SPI: no RX word"
        _, words = await pex.pop(e, 1)
        await pex.write(R.GPIO_OUT_HI, 1 << (CS_PIN - 16))   # CS_N high
        got.append(words[0] & 0xFF)
    dut._log.info(f"SPI sent {[hex(b) for b in msg]}, received {[hex(b) for b in got]}")
    assert got == [0] + list(msg[:-1]), "SPI loopback"
    assert await target.get_contents() == msg[-1]


async def stream_i2c(dut, pex, data):
    target = I2cRecorder(sda=dut.sda, sda_o=dut.sda_dev, scl=dut.scl, scl_o=dut.scl_dev, addr=TARGET)
    for b in data:
        await i2c_transfer(dut, pex, TARGET << 1, b)
    dut._log.info(f"I2C target received {[hex(b) for b in target.written]}")
    assert target.written == list(data), "I2C write"
    assert (await pex.read(R.IRQ_FLAGS)) & 1 == 0, "no NACK expected"


async def host_traffic(dut, pex, rng, stop):
    """Random reads that must not disturb anything: ID, TSTAMP (must count up), STATUS and
    engine PCs. Random gaps between them."""
    reads = last_ts = 0
    while not stop[0]:
        await ClockCycles(dut.clk, rng.randrange(0, 300))
        kind = rng.randrange(4)
        if kind == 0:
            assert await pex.read(R.ID) == 0x5045, "ID"
        elif kind == 1:
            ts = await pex.read(R.TSTAMP)
            assert ts != last_ts, "TSTAMP stopped"
            last_ts = ts
        elif kind == 2:
            await pex.read(R.STATUS)
        else:
            await pex.eread(rng.randrange(2), "PC")
        reads += 1
    dut._log.info(f"host traffic: {reads} random reads")
    return reads


async def run_pair(dut, pex, streams):
    rng = rng_for(dut)
    stop = [False]
    noise = cocotb.start_soon(host_traffic(dut, pex, rng, stop))
    tasks = [cocotb.start_soon(s) for s in streams]
    for t in tasks:
        await t
    stop[0] = True
    assert await noise > 0, "host traffic never ran"


async def begin(dut):
    await reset(dut)
    return Pex(dut)


def data(rng, n):
    return bytes(rng.randrange(256) for _ in range(n))


@cocotb.test()
async def uart_spi(dut):
    pex = await begin(dut)
    await setup_uart_tx(pex, 0)
    await setup_spi(pex, 1)
    await start_engines(pex, [(TX_PIN, 2), (SCK_PIN, 3), (MOSI_PIN, 3), (CS_PIN, 1)])
    r = random.Random(1)
    await run_pair(dut, pex, [stream_uart_tx(dut, pex, 0, data(r, 12)), stream_spi(dut, pex, 1, data(r, 6))])


@cocotb.test()
async def uart_i2c(dut):
    pex = await begin(dut)
    await setup_i2c(pex)
    await setup_uart_tx(pex, 1)
    await start_engines(pex, [(TX_PIN, 3), (0, 2), (1, 2)])
    r = random.Random(2)
    await run_pair(dut, pex, [stream_uart_tx(dut, pex, 1, data(r, 12)), stream_i2c(dut, pex, data(r, 3))])


@cocotb.test()
async def spi_i2c(dut):
    pex = await begin(dut)
    await setup_i2c(pex)
    await setup_spi(pex, 1)
    await start_engines(pex, [(SCK_PIN, 3), (MOSI_PIN, 3), (CS_PIN, 1), (0, 2), (1, 2)])
    r = random.Random(3)
    await run_pair(dut, pex, [stream_spi(dut, pex, 1, data(r, 6)), stream_i2c(dut, pex, data(r, 3))])


@cocotb.test()
async def uart_full(dut):
    pex = await begin(dut)
    dut.g8.value = 1                                  # RX line idle high before the engine runs
    await setup_uart_tx(pex, 0)
    await setup_uart_rx(pex, 1)
    await start_engines(pex, [(TX_PIN, 2)])
    r = random.Random(4)
    await run_pair(dut, pex, [stream_uart_tx(dut, pex, 0, data(r, 12)), stream_uart_rx(dut, pex, 1, data(r, 12))])


def asm(name, old, new):
    """A firmware program from sw/firmware with its .config pins moved: (words, CONFIG)."""
    import sys
    sw = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sw")
    sys.path.insert(0, sw)
    from pexasm.asm import assemble
    text = open(os.path.join(sw, "firmware", name + ".pex")).read()
    assert old in text
    p = assemble(text.replace(old, new))
    return p.words, p.config


@cocotb.test()
async def spi_ctrl_periph(dut):
    """Both ends of an SPI bus on one chip: engine 1 runs spi_ctrl_m0 (SCK G14, MOSI G15,
    MISO G11, CS_N on host GPIO G16) at or below fclk/20 at the submitted clock, engine 0 runs spi_periph_m0 (MOSI G8, SCK G9,
    CS_N G10, MISO G13). The bench is only wires (one cycle each). Each byte: the host queues
    the peripheral's reply, the controller sends a byte and must get that reply back, and the
    peripheral must receive the byte; random host reads run all the time."""
    pex = await begin(dut)
    dut.g10.value = 1
    await pex.load(0, SPI_PERIPH_M0)
    await pex.configure(0, SPI_PERIPH_CFG)
    await pex.load(1, SPI_CTRL_M0)
    await pex.configure(1, {
        "CLKDIV_INT": SPI_PERIPH_DIV, "WRAP": 2, "EXECCTRL": 0x0001, "SHIFTCTRL": 0x0388,
        "PINCTRL0": (1 << 10) | (MOSI_PIN << 5) | 11, "PINCTRL1": SCK_PIN << 8})
    await pex.write(R.GPIO_OUT_HI, 1 << (CS_PIN - 16))
    await pex.write(R.GPIO_OE_HI, 1 << (CS_PIN - 16))
    await start_engines(pex, [(TX_PIN, 2), (SCK_PIN, 3), (MOSI_PIN, 3), (CS_PIN, 1)])

    async def wires():
        from cocotb.triggers import FallingEdge
        while True:
            await FallingEdge(dut.clk)
            o = int(dut.uo_out.value)
            dut.g9.value = o >> 3 & 1                 # SCK  G14 -> G9
            dut.g8.value = o >> 4 & 1                 # MOSI G15 -> G8
            dut.g10.value = o >> 5 & 1                # CS_N G16 -> G10
            dut.ui_hi.value = (o >> 2 & 1) << 2       # MISO G13 -> G11 (ui_in[6])
    w = cocotb.start_soon(wires())

    async def stream(msg, reply):
        got, seen = [], []
        for b, r in zip(msg, reply):
            await pex.push(0, [r << 8])               # the peripheral's reply first
            await pex.write(R.GPIO_OUT_HI, 0)         # CS_N low
            await pex.push(1, [b << 8])
            for _ in range(400):
                if (await pex.eread(1, "FIFO_STAT")) >> 4 & 0xF:
                    break
            else:
                assert False, "SPI controller: no RX word"
            _, words = await pex.pop(1, 1)
            got.append(words[0] & 0xFF)
            await pex.write(R.GPIO_OUT_HI, 1 << (CS_PIN - 16))
            _, words = await pex.pop(0, 1)
            seen.append(words[0] & 0xFF)
        dut._log.info(f"SPI: controller sent {msg.hex()}, peripheral got {bytes(seen).hex()}, "
                      f"peripheral replied {reply.hex()}, controller got {bytes(got).hex()}")
        assert seen == list(msg), "MOSI bytes at the peripheral engine"
        assert got == list(reply), "MISO bytes at the controller engine"

    r = random.Random(5)
    await run_pair(dut, pex, [stream(data(r, 8), data(r, 8))])
    w.cancel()


@cocotb.test()
async def i2c_ctrl_target(dut):
    """Both ends of an I2C bus on one chip: engine 0 runs i2c_write (SDA G0, SCL G1), engine 1
    runs i2c_target moved to SDA G6, SCL G7 (its pin-change window G6-G13 then excludes the
    controller's pins). The bench joins the pairs into one open-drain bus: each line is the
    AND of both pins' drives, seen one cycle later. Writes to the target's address are ACKed
    and arrive in the target's RX FIFO, a write to another address is NACKed (IRQ 0)."""
    pex = await begin(dut)
    words, cfg = asm("i2c_target", "in_base=0 out_base=0 out_count=1 set_base=0 set_count=1 "
                     "ss_base=1 jmp_pin=1", "in_base=6 out_base=6 out_count=1 set_base=6 "
                     "set_count=1 ss_base=7 jmp_pin=7")
    dut.uio_drv.value = 0xFF
    await setup_i2c(pex)                              # controller, engine 0, G0/G1
    await pex.load(1, words)
    await pex.configure(1, {**cfg, "CLKDIV_INT": 1})
    await pex.write(R.PIN_OD, 0b11000011)
    await pex.push(1, [I2C_TARGET_ADDR])
    await start_engines(pex, [(0, 2), (1, 2), (6, 3), (7, 3)])

    async def bus():
        from cocotb.triggers import FallingEdge
        while True:
            await FallingEdge(dut.clk)
            oe = int(dut.uio_oe.value)
            sda = int(not (oe & 1 or oe >> 6 & 1))
            scl = int(not (oe >> 1 & 1 or oe >> 7 & 1))
            dut.uio_drv.value = 0b00111100 | (sda * 0b01000001) | (scl * 0b10000010)
    b = cocotb.start_soon(bus())

    async def stream(msg):
        for x in msg:
            await i2c_transfer(dut, pex, I2C_TARGET_ADDR << 1, x)
        got = []
        for _ in range(len(msg)):
            _, w = await pex.pop(1, 1)
            got.append(w[0] & 0xFF)
        dut._log.info(f"I2C: controller wrote {msg.hex()}, target engine got {bytes(got).hex()}")
        assert got == list(msg), "bytes at the target engine"
        assert (await pex.read(R.IRQ_FLAGS)) & 1 == 0, "every byte ACKed"
        await i2c_transfer(dut, pex, (I2C_TARGET_ADDR ^ 1) << 1, 0x55)
        assert (await pex.read(R.IRQ_FLAGS)) & 1, "another address is NACKed"
        await pex.write(R.IRQ_FLAGS, 1)

    r = random.Random(6)
    await run_pair(dut, pex, [stream(data(r, 3))])
    b.cancel()


@cocotb.test()
async def i2c_arbitration(dut):
    """Two I2C controllers on one bus: engine 0 runs i2c_write on G0/G1, engine 1 runs it moved
    to G6/G7, and the bench joins the pairs (and the cocotbext-i2c target) into one open-drain
    bus. Both transfers are queued while the engines are disabled and start on the same CTRL
    write. Same address, data 0x5A against 0x3C: engine 0 sends a 1 where engine 1 sends a 0,
    so engine 0 must lose arbitration (IRQ 1), let go of the bus and drop its last byte, and
    the target must receive engine 1's transfer intact. Then a loss in the address byte."""
    pex = await begin(dut)
    target = I2cRecorder(sda=dut.sda, sda_o=dut.sda_dev, scl=dut.scl, scl_o=dut.scl_dev,
                         addr=TARGET)
    words, cfg = asm("i2c_write", "in_base=0 out_base=0 out_count=1 set_base=0 set_count=1 "
                     "ss_base=1 jmp_pin=0", "in_base=6 out_base=6 out_count=1 set_base=6 "
                     "set_count=1 ss_base=7 jmp_pin=6")
    dut.uio_drv.value = 0xFF
    await setup_i2c(pex)
    await pex.load(1, words)
    await pex.configure(1, {**cfg, "CLKDIV_INT": I2C_DIV})
    await pex.write(R.PIN_OD, 0b11000011)
    await start_engines(pex, [(0, 2), (1, 2), (6, 3), (7, 3)])

    async def bus():
        from cocotb.triggers import FallingEdge
        while True:
            await FallingEdge(dut.clk)
            oe = int(dut.uio_oe.value)
            sda = int(not (oe & 1 or oe >> 6 & 1)) & int(dut.sda_dev.value)
            scl = int(not (oe >> 1 & 1 or oe >> 7 & 1)) & int(dut.scl_dev.value)
            dut.uio_drv.value = 0b00111100 | (sda * 0b01000001) | (scl * 0b10000010)
    b = cocotb.start_soon(bus())

    async def race(a_bytes, b_bytes):
        target.written = []
        await pex.enable(0)
        await pex.push(0, [x << 8 for x in a_bytes[:-1]] + [a_bytes[-1] << 8 | 0x80])
        await pex.push(1, [x << 8 for x in b_bytes[:-1]] + [b_bytes[-1] << 8 | 0x80])
        await pex.enable(0b0011)
        await ClockCycles(dut.clk, 4 * 9 * 12 * I2C_DIV)
        dut._log.info(f"I2C race {bytes(a_bytes).hex()} vs {bytes(b_bytes).hex()}: target got "
                      f"{bytes(target.written).hex()}")
        assert (await pex.read(R.IRQ_FLAGS)) == 0b10, "engine 0 lost arbitration, no NACK"
        for e in (0, 1):
            assert await pex.eread(e, "PC") == 1, "back at pull block"
            assert (await pex.eread(e, "FIFO_STAT")) & 0xF == 0, "rest of the transfer dropped"
        assert int(dut.sda.value) == 1 and int(dut.scl.value) == 1, "bus released"
        await pex.write(R.IRQ_FLAGS, 0b10)
        return bytes(target.written)

    assert await race([TARGET << 1, 0x01, 0x5A], [TARGET << 1, 0x01, 0x3C]) == bytes([0x01, 0x3C])
    assert await race([(TARGET + 1) << 1, 0x11, 0x22], [TARGET << 1, 0x33]) == bytes([0x33])
    b.cancel()


@cocotb.test()
async def bridge_uart_spi(dut):
    await check_uart_spi_bridge(dut, 0)


async def check_uart_spi_bridge(dut, mode):
    """A protocol bridge with the host idle: bytes arriving on UART RX (engine 0, G8) leave on
    SPI (engine 1, SCK G14, MOSI G15) without passing through the host. Both programs are the
    unchanged sw/firmware/uart_rx and spi_ctrl_m0..m3; the only difference from the other tests is
    configuration: engine 0's SHIFTCTRL.chain_out makes its autopush go to engine 1's TX FIFO
    instead of its own RX FIFO, and engine 1's autopush is off (nobody reads what MISO
    returns). The host sets CS_N low once and then makes no SPI access at all while 32 random
    bytes cross the bridge; a receiver on the pins checks every byte, MSB first."""
    pex = await begin(dut)
    uart = UartSource(dut.g8, baud=RX_BAUD, bits=8)   # line idles high before engine 0 starts
    await setup_uart_rx(pex, 0)
    await pex.configure(0, {"SHIFTCTRL": UART_RX_CFG["SHIFTCTRL"] | 1 << 14})     # chain_out
    fw = importlib.import_module(f"spi_ctrl_m{mode}_config")
    await pex.load(1, fw.WORDS)
    await pex.configure(1, {**fw.CONFIG, "CLKDIV_INT": SPI_DIV,
                            "SHIFTCTRL": fw.CONFIG["SHIFTCTRL"] & ~(1 << 8),  # autopush off
                            "PINCTRL0": (1 << 10) | (MOSI_PIN << 5) | 9,   # MISO on G9
                            "PINCTRL1": SCK_PIN << 8})
    await pex.write(R.GPIO_OUT_HI, 1 << (CS_PIN - 16))
    await pex.write(R.GPIO_OE_HI, 1 << (CS_PIN - 16))
    await start_engines(pex, [(SCK_PIN, 3), (MOSI_PIN, 3), (CS_PIN, 1)])
    await pex.write(R.GPIO_OUT_HI, 0)                 # CS_N low, once
    dut.g9.value = 0

    idle, phase = mode >> 1, mode & 1
    sample_edge = RisingEdge if 1 ^ idle ^ phase else FallingEdge
    assert int(dut.g14.value) == idle
    got, host_frames = [], 0

    async def spi_rx():
        bits = []
        while True:
            await sample_edge(dut.g14)
            await ReadOnly()
            if int(dut.g16.value) == 0:
                bits.append(int(dut.g15.value))
                if len(bits) == 8:
                    got.append(sum(b << (7 - i) for i, b in enumerate(bits)))
                    bits = []

    async def host_watch():
        nonlocal host_frames
        while True:
            await FallingEdge(dut.cs_n)
            host_frames += 1

    r = random.Random(7)
    msg = data(r, 32)
    rx = cocotb.start_soon(spi_rx())
    hw = cocotb.start_soon(host_watch())
    await uart.write(bytes(msg))
    await ClockCycles(dut.clk, len(msg) * 10 * round(FCLK_HZ / RX_BAUD) + 20_000)
    rx.cancel()
    hw.cancel()
    dut._log.info(f"bridge: UART in {msg.hex()}, SPI out {bytes(got).hex()}, host frames {host_frames}")
    assert bytes(got) == msg, "every byte crosses the bridge, in order"
    assert host_frames == 0, "the host stayed idle"
    assert int(dut.g14.value) == idle
