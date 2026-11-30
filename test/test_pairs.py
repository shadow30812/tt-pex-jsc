# SPDX-License-Identifier: Apache-2.0
"""Pairwise concurrency tests (plan 14.7, Core tier): two protocols on the two engines at
the same time, while a third coroutine makes random host register reads on the same SPI
bridge. Every protocol is checked by its independent model, exactly as in test.py, so a
pass also shows that the engines don't disturb each other's timing.

  uart_spi   UART TX (engine 0, G13)  +  SPI controller (engine 1)
  uart_i2c   UART TX (engine 1, G13)  +  I2C write (engine 0, G0/G1 open drain)
  spi_i2c    SPI controller (engine 1) + I2C write (engine 0)
  uart_full  UART TX (engine 0, G13)  +  UART RX (engine 1, G8), both directions at once

SEED=<n> fixes the host traffic and the data; the seed is in the log. Pins only, so they
also run at gate level."""
import os
import random

import cocotb
from cocotb.triggers import ClockCycles, with_timeout
from cocotbext.spi import SpiBus, SpiConfig
from cocotbext.spi.devices.generic import SpiSlaveLoopback
from cocotbext.uart import UartSink, UartSource

from pexhost import Pex, R
from test import (BAUD, CS_PIN, I2C_CFG, I2C_DIV, I2C_WRITE, MOSI_PIN, MISO_PIN, SCK_PIN,
                  SPI_CTRL_M0, SPI_DIV, TARGET, TX_PIN, UART_TX, I2cRecorder, i2c_transfer,
                  reset, uart_cfg)

UART_RX = [0x20A0, 0x2020, 0x7A27, 0x3001, 0x0683, 0x1081, 0xC000, 0x20A0]   # sw/firmware/uart_rx
UART_RX_CFG = {"WRAP": 0x0047, "EXECCTRL": 0x0100, "SHIFTCTRL": 0x0508, "PINCTRL0": 0x0008}
RX_BAUD = 250_000                # slower than TX: each received byte costs the host two
RX_DIV = 20                      # frames (FIFO_STAT, pop), ~13 us; 8 ticks/bit: 40 MHz / (8 x 20)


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
    await pex.configure(e, {"CLKDIV_INT": RX_DIV, **UART_RX_CFG})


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
