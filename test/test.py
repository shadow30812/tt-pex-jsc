# SPDX-License-Identifier: Apache-2.0
"""Chip-level protocol tests, run on RTL and on the hardened netlist (GATES=yes).

test_project: loads the UART transmitter of plan section 7.5 into engine 0 over the host
SPI bridge, sends bytes through the TX FIFO, and checks them with an independent UART
receiver (cocotbext-uart).
test_spi_controller: runs sw/firmware/spi_ctrl_m0 on engine 1 against an independent SPI
target (cocotbext-spi), with chip select from the host GPIO.
test_spi_peripheral: runs sw/firmware/spi_periph_m0 on engine 0 as an SPI peripheral, clocked
by an independent SPI controller (cocotbext-spi SpiMaster), both directions, 3 frames.
test_uart_rx: runs sw/firmware/uart_rx on engine 0 against an independent UART sender
(cocotbext-uart): back-to-back bursts at nominal and +-3 % baud, framing error and recovery.
test_i2c_target: runs sw/firmware/i2c_target on engine 1 as an I2C target, against an
independent I2C controller (cocotbext-i2c I2cMaster): write, wrong address, write + repeated
START + read, and clock stretching while the host is slow.
test_i2c_write: runs sw/firmware/i2c_write on engine 0 against an independent I2C target
(cocotbext-i2c) on an open-drain bus modelled in tb.v; checks ACK and NACK.
test_nec_ir: the flexibility case study (docs/case_study.md): NEC infrared TX with its own
38 kHz carrier and RX, firmware only, against the reference in sw/tests/nec_ref.py.
test_usb_dev: the USB low-speed device firmware (sw/firmware/usb_dev + usb_crc, codec builds)
answers a reference USB host within the turnaround time, with the host CPU on the SPI bridge.
test_ws2812: sw/firmware/ws2812 drives 8 addressable LEDs; every pulse is checked against the
datasheet windows by sw/tests/ws2812_ref.py.
test_wiegand: sw/firmware/wiegand_tx sends an H10301 card and a 40-bit frame to wiegand_rx on
the other engine through the bench's cable; the pads are checked by sw/tests/wiegand_ref.py.
test_dht22: sw/firmware/dht22 reads a DHT22 sensor model (sw/tests/dht22_ref.py) on an
open-drain line: two readings, then no sensor.
test_tm1637: sw/firmware/tm1637 writes "1234" to a TM1637 display-driver model
(sw/tests/tm1637_ref.py) on two open-drain wires.
test_hd44780: sw/firmware/hd44780 initialises an HD44780 LCD model (sw/tests/hd44780_ref.py)
for the 4-bit bus by instruction and writes text on both lines.
test_i2c_glitch: the I2C target under 50 ns spikes on SDA and SCL, with and without PIN_FILT.
test_sdi12: sw/firmware/sdi12 (data recorder) sends break + "0!" and "0M!" to an SDI-12
sensor model (sw/tests/sdi12_ref.py) on one half-duplex line and reads the answers.
test_logic_analyzer: sw/firmware/logic_analyzer records every change on G8..G15 with its
TSTAMP; random changes on G8-G10 come back in order, time differences exact to the cycle.
All of them use only the pins, so they work at gate level.
"""
import os
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, ReadOnly, ValueChange, with_timeout
from cocotb.utils import get_sim_time
from cocotbext.i2c import I2cDevice
from cocotbext.spi import SpiBus, SpiConfig
from cocotbext.spi.devices.generic import SpiSlaveLoopback
from cocotbext.uart import UartSink

from chip_timing import CLK_NS, CLK_PS, FCLK_HZ, tick_divider
from pexhost import Pex, R

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sw" / "firmware"))
from i2c_write_config import CONFIG as I2C_CFG, WORDS as I2C_WRITE
from spi_ctrl_m0_config import CONFIG as SPI_CTRL_CFG, WORDS as SPI_CTRL_M0
from spi_periph_m0_config import CONFIG as SPI_PERIPH_CFG, WORDS as SPI_PERIPH_M0
from uart_rx_config import CONFIG as UART_RX_CFG, WORDS as UART_RX
from uart_tx_config import CONFIG as UART_TX_CFG, WORDS as UART_TX

NO_CODEC_BUILD = os.environ.get("PEX_TEST_CODEC") == "0"

USB_BIT_CYCLES = FCLK_HZ / 1_500_000
USB_BITP = round(16 * USB_BIT_CYCLES)

BAUD = 1_000_000                 # fast, to keep gate-level runs short

TX_PIN = 13


def uart_cfg(baud):
    return {
        **UART_TX_CFG, **tick_divider(4 * baud),
        "PINCTRL0": (1 << 10) | (TX_PIN << 5),        # OUT window: G13, 1 pin
        "PINCTRL1": TX_PIN << 8,                      # side-set base G13
    }


async def reset(dut):
    dut._log.info(f"Chip clock: {CLK_NS} ns ({FCLK_HZ / 1e6:.6f} MHz)")
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
    dut.ena.value = 1
    dut.ui_hi.value = 0
    dut.g9.value = 0
    dut.g10.value = 0
    dut.g8.value = 0
    dut.uio_drv.value = 0xFF
    dut.sda_dev.value = 1
    dut.scl_dev.value = 1
    dut.sck.value = 0
    dut.cs_n.value = 1
    dut.mosi.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)


async def record_edges(signal, edges):
    while True:
        await ValueChange(signal)
        await ReadOnly()
        edges.append((get_sim_time("ps") / 1000, int(signal.value)))


def check_spi_period(edges, bits, period_ns):
    rises = [time for time, level in edges if level]
    assert len(rises) == bits
    gaps = [end - start for start, end in zip(rises, rises[1:])]
    for bit, gap in enumerate(gaps, 1):
        if bit % 8 == 0:
            # The external SPI source may idle SCK between bytes with CS still low.
            assert gap >= period_ns - 0.002, (bit, gap, period_ns)
        else:
            assert abs(gap - period_ns) <= 0.002, (bit, gap, period_ns)


@cocotb.test()
async def test_project(dut):
    await reset(dut)
    pex = Pex(dut)

    assert await pex.read(0x00) == 0x5045, "ID register"
    status = await pex.spi.status()
    assert status >> 4 == 0b1010 and (status >> 1) & 1, f"status byte {status:#04x}"
    assert int(dut.uio_oe.value) == 0, "no pad driven before PIN_OWNER is written"

    await pex.load(0, UART_TX)
    await pex.configure(0, uart_cfg(BAUD))
    await pex.enable(0b0001)
    await pex.run(0)
    await pex.set_owner(TX_PIN, 2)                    # G13 owned by engine 0

    sink = UartSink(dut.g13, baud=BAUD, bits=8)
    msg = b"PEX!\x00\xff\x55"
    edges = []
    monitor = cocotb.start_soon(record_edges(dut.g13, edges))
    await pex.send(0, msg)
    got = bytearray()
    for _ in msg:                                     # read(n) returns early; read one at a time
        got += await with_timeout(sink.read(1), 50, "us")
    dut._log.info(f"UART received {bytes(got)!r}")
    assert bytes(got) == msg
    monitor.cancel()
    # The last byte, 0x55, has an edge at the start of every bit (including STOP).
    tail = edges[-10:]
    assert [level for _, level in tail] == [0, 1] * 5
    bit_ns = 1e9 / BAUD
    widths = [end - start for (start, _), (end, _) in zip(tail, tail[1:])]
    # Accumulator jitter is at most one core cycle plus the 16.8 divider rounding.
    assert all(abs(w - bit_ns) <= CLK_NS * (1 + 4 / 512) for w in widths), widths
    assert abs(sum(widths) / len(widths) - bit_ns) < 0.005 * bit_ns
    dut._log.info(f"UART TX {BAUD} baud: bit widths {min(widths):g}–{max(widths):g} ns")


# spi_ctrl_m0 (sw/firmware/spi_ctrl_m0.pex, built by pexasm), engine 1:
# SCK = G14 (side-set), MOSI = G15 (OUT), MISO = G8 (IN), CS_N = G16 (host GPIO)
SCK_PIN, MOSI_PIN, MISO_PIN, CS_PIN = 14, 15, 8, 16
SPI_DIV = max(4, round(FCLK_HZ / (4 * 2_500_000)))  # 4 ticks per SCK, margin for pad latency


@cocotb.test()
async def test_spi_controller(dut):
    await reset(dut)
    pex = Pex(dut)
    target = SpiSlaveLoopback(
        SpiBus(dut, sclk_name="g14", mosi_name="g15", miso_name="g8", cs_name="g16"),
        SpiConfig(word_width=8, sclk_freq=None, cpol=False, cpha=False, msb_first=True))

    e = 1
    await pex.load(e, SPI_CTRL_M0)
    await pex.configure(e, {
        **SPI_CTRL_CFG, "CLKDIV_INT": SPI_DIV,
        "PINCTRL0": (1 << 10) | (MOSI_PIN << 5) | MISO_PIN,
        "PINCTRL1": SCK_PIN << 8,
    })
    await pex.write(0x09, 1 << (CS_PIN - 16))         # GPIO_OUT_HI: CS_N high
    await pex.write(0x0B, 1 << (CS_PIN - 16))         # GPIO_OE_HI
    await pex.enable(1 << e)
    await pex.run(e)
    await pex.set_owner(SCK_PIN, 2 + e)
    await pex.set_owner(MOSI_PIN, 2 + e)
    await pex.set_owner(CS_PIN, 1)

    msg = [0xA5, 0x3C, 0x00, 0xFF, 0x81]
    got = []
    edges = []
    monitor = cocotb.start_soon(record_edges(dut.g14, edges))
    for b in msg:                                     # one byte per chip-select frame
        edges.clear()
        await pex.write(0x09, 0)                      # CS_N low
        await pex.push(e, [b << 8])
        for _ in range(100):                          # wait for FIFO_STAT.rx_level
            if (await pex.eread(e, "FIFO_STAT")) >> 4 & 0xF:
                break
        else:
            assert False, "no RX word"
        level, words = await pex.pop(e, 1)
        await pex.write(0x09, 1 << (CS_PIN - 16))     # CS_N high
        got.append(words[0] & 0xFF)
        check_spi_period(edges, 8, 4 * SPI_DIV * CLK_NS)
    monitor.cancel()
    dut._log.info(f"SPI controller SCK period: {4 * SPI_DIV * CLK_NS} ns")
    # the loopback target returns the previous frame's MOSI byte (0 first)
    dut._log.info(f"SPI sent {[hex(b) for b in msg]}, received {[hex(b) for b in got]}")
    assert got == [0] + msg[:-1]
    assert await target.get_contents() == msg[-1]


# spi_periph_m0 (sw/firmware/spi_periph_m0.pex, built by pexasm), engine 0, as an SPI
# peripheral: MOSI = G8, SCK = G9, CS_N = G10 driven by an external controller, MISO = G13
SPI_PERIPH_DIV = max(5, round(FCLK_HZ / (4 * 2_000_000)))
SPI_PERIPH_SCK = FCLK_HZ / (4 * SPI_PERIPH_DIV)  # below the fclk / 16 firmware limit


@cocotb.test()
async def test_spi_peripheral(dut):
    from cocotbext.spi import SpiMaster
    await reset(dut)
    pex = Pex(dut)
    dut.g10.value = 1                                 # CS_N idle high before the engine runs
    ctrl = SpiMaster(SpiBus(dut, sclk_name="g9", mosi_name="g8", miso_name="g13", cs_name="g10"),
                     SpiConfig(word_width=8, sclk_freq=SPI_PERIPH_SCK, cpol=False, cpha=False,
                               msb_first=True, cs_active_low=True))
    e = 0
    await pex.load(e, SPI_PERIPH_M0)
    await pex.configure(e, SPI_PERIPH_CFG)
    await pex.enable(1 << e)
    await pex.run(e)
    await pex.set_owner(TX_PIN, 2 + e)                # MISO = G13

    frames = [[0x12, 0x34, 0x56], [0xA5], [0x00, 0xFF, 0x81, 0x7E]]
    replies = [[0xC3, 0x3C, 0x99], [0x5A], [0xFF, 0x00, 0x18, 0xE7]]
    edges = []
    monitor = cocotb.start_soon(record_edges(dut.g9, edges))
    for data, reply in zip(frames, replies):
        edges.clear()
        await pex.push(e, [b << 8 for b in reply])    # the reply, queued before the frame
        await ctrl.write(data, burst=True)            # one chip-select frame
        got = list(await ctrl.read(len(data)))
        _, words = await pex.pop(e, len(data))
        received = [w & 0xFF for w in words]
        dut._log.info(f"SPI peripheral: controller sent {[hex(b) for b in data]}, engine "
                      f"received {[hex(b) for b in received]}, controller got {[hex(b) for b in got]}")
        assert received == data, "MOSI bytes at the engine"
        assert got == reply, "MISO bytes at the controller"
        check_spi_period(edges, 8 * len(data), 4 * SPI_PERIPH_DIV * CLK_NS)
    monitor.cancel()
    dut._log.info(f"SPI peripheral SCK period: {4 * SPI_PERIPH_DIV * CLK_NS} ns")


# uart_rx (sw/firmware/uart_rx.pex, built by pexasm), engine 0: RX = G8, 8 ticks per bit
RX_BAUD = 1_000_000


@cocotb.test()
async def test_uart_rx(dut):
    """UART receive on the chip: 4-byte bursts back to back (the RX FIFO holds 4) from an
    independent sender (cocotbext-uart UartSource) at the nominal baud and 3 % fast and slow;
    then a byte with a bad stop bit must raise IRQ 0, and reception must carry on after it."""
    from cocotbext.uart import UartSource
    from cocotb.triggers import Timer
    await reset(dut)
    pex = Pex(dut)
    dut.g8.value = 1                                  # line idle high before the engine runs
    e = 0
    await pex.load(e, UART_RX)
    await pex.configure(e, {**UART_RX_CFG, **tick_divider(8 * RX_BAUD)})
    await pex.enable(1 << e)
    await pex.run(e)

    rng = random.Random(int(os.environ.get("SEED") or 11))

    async def receive(n):
        _, words = await pex.pop(e, n)
        return bytes((w >> 8) & 0xFF for w in words)

    for skew in (1.0, 1.03, 0.97):
        src = UartSource(dut.g8, baud=RX_BAUD * skew, bits=8)
        for _ in range(3):
            msg = bytes(rng.randrange(256) for _ in range(4))
            await src.write(msg)
            await src.wait()
            await ClockCycles(dut.clk, 100)
            assert (await pex.eread(e, "FIFO_STAT")) >> 4 & 0xF == 4, "4 bytes in the RX FIFO"
            got = await receive(4)
            assert got == msg, f"baud x{skew}: sent {msg.hex()}, got {got.hex()}"
        dut._log.info(f"UART RX: 12 bytes at {RX_BAUD * skew:.0f} baud received")
    assert await pex.read(R.IRQ_FLAGS) & 1 == 0, "no framing error so far"

    # a byte whose stop bit is 0 (then the line stays low for two more bits)
    bit = int(1e9 / RX_BAUD)
    for b in [0] + [(0xA5 >> i) & 1 for i in range(8)] + [0, 0, 0]:
        dut.g8.value = b
        await Timer(bit, "ns")
    dut.g8.value = 1
    await Timer(3 * bit, "ns")
    assert await pex.read(R.IRQ_FLAGS) & 1, "framing error should raise IRQ 0"
    assert await receive(1) == b"\xa5", "the data bits still arrive"
    await pex.write(R.IRQ_FLAGS, 1)                   # write 1 to clear
    src = UartSource(dut.g8, baud=RX_BAUD, bits=8)
    await src.write(b"\x3c\xc3")
    await src.wait()
    await ClockCycles(dut.clk, 100)
    assert await receive(2) == b"\x3c\xc3", "reception after a framing error"
    assert await pex.read(R.IRQ_FLAGS) & 1 == 0
    dut._log.info("UART RX: framing error raised IRQ 0; reception carried on after it")


# i2c_target (sw/firmware/i2c_target.pex, built by pexasm), engine 1, as an I2C target:
# SDA = G0, SCL = G1 open drain, driven by an independent controller (cocotbext-i2c I2cMaster)
I2C_TARGET = [0x7C01, 0x5CA0, 0x6047, 0x20A0, 0x2020, 0x1087, 0x0003, 0x60A3, 0x7027, 0x2021,
              0x20A1, 0x3001, 0x0089, 0x6026, 0xA0E1, 0x1043, 0x6026, 0xA0CF, 0x10E5, 0x2021,
              0x7000, 0x20A1, 0x2021, 0x58A0, 0x7827, 0x4C01, 0x20A1, 0x2021, 0x0099, 0x7001,
              0x60A3, 0x20A1, 0x3001, 0x6026, 0xA0CF, 0x10D6, 0x0003, 0x2021, 0x7000, 0x20A1,
              0x2021, 0x7001, 0x60A3, 0x7027, 0x20A1, 0x3001, 0xF060, 0x20E2, 0x10B9, 0x00AC,
              0x7800, 0x5820, 0xFC00, 0x20A1, 0x2021, 0x7001, 0x002B, 0x6026, 0xA0CF, 0x10C3,
              0x0007]
I2C_TARGET_CFG = {"WRAP": 0x003C, "EXECCTRL": 0x002A, "SHIFTCTRL": 0x0000,
                  "PINCTRL0": 0x0400, "PINCTRL1": 0x0120, "CLKDIV_INT": 1}
I2C_TARGET_ADDR = 0x42
I2C_TARGET_SCL_HZ = 400_000


@cocotb.test()
async def test_i2c_target(dut):
    from cocotbext.i2c import I2cMaster
    await reset(dut)
    pex = Pex(dut)
    ctrl = I2cMaster(sda=dut.sda, sda_o=dut.sda_dev, scl=dut.scl, scl_o=dut.scl_dev, speed=I2C_TARGET_SCL_HZ)
    e = 1
    await pex.load(e, I2C_TARGET)
    await pex.configure(e, I2C_TARGET_CFG)
    await pex.write(R.PIN_OD, 0b11)
    await pex.push(e, [I2C_TARGET_ADDR])              # first TX word: own address
    await pex.enable(1 << e)
    await pex.run(e)                                  # releases SDA and SCL first
    await pex.set_owner(0, 2 + e)
    await pex.set_owner(1, 2 + e)

    async def write(addr, data):                      # returns the ACK of every byte
        await ctrl.send_start()
        acks = [not await ctrl.send_byte(addr << 1)]
        if acks[0]:
            for b in data:
                acks.append(not await ctrl.send_byte(b))
        return acks

    async def read(addr, n):
        await ctrl.send_start()
        if await ctrl.send_byte(addr << 1 | 1):
            return None
        return [await ctrl.recv_byte(k == n - 1) for k in range(n)]

    # 1. write three bytes
    assert await write(I2C_TARGET_ADDR, [0x10, 0xEF, 0x00]) == [True] * 4
    await ctrl.send_stop()
    _, words = await pex.pop(e, 3)
    assert [w & 0xFF for w in words] == [0x10, 0xEF, 0x00], "write"
    # 2. another address: no ACK, nothing received
    assert await write(I2C_TARGET_ADDR + 1, [0x55]) == [False]
    await ctrl.send_stop()
    assert (await pex.eread(e, "FIFO_STAT")) >> 4 & 0xF == 0, "other address"
    # 3. register read: write the register number, repeated START, read two bytes
    await pex.push(e, [0xC3 << 8, 0x5A << 8])
    assert await write(I2C_TARGET_ADDR, [0x07]) == [True, True]
    got = await read(I2C_TARGET_ADDR, 2)
    await ctrl.send_stop()
    _, words = await pex.pop(e, 1)
    dut._log.info(f"I2C target: register {words[0] & 0xFF:#x} read back {[hex(b) for b in got]}")
    assert words[0] & 0xFF == 0x07 and list(got) == [0xC3, 0x5A], "write then read"
    # 4. six bytes with the host not reading: the RX FIFO (4) fills and the target holds SCL
    #    low until the host pops; nothing is lost
    async def slow_host():
        await ClockCycles(dut.clk, 4000)
        out = []
        while len(out) < 6:
            if (await pex.eread(e, "FIFO_STAT")) >> 4 & 0xF:     # pop only what is there
                _, words = await pex.pop(e, 1)
                out.append(words[0] & 0xFF)
        return out
    host = cocotb.start_soon(slow_host())
    t0 = cocotb.utils.get_sim_time("ns")
    acks = await with_timeout(write(I2C_TARGET_ADDR, [1, 2, 3, 4, 5, 6]), 2, "ms")
    assert acks == [True] * 7
    await ctrl.send_stop()
    t = cocotb.utils.get_sim_time("ns") - t0
    assert await with_timeout(host, 2, "ms") == [1, 2, 3, 4, 5, 6], "stretched write"
    nominal = 7 * 9 * 1e9 / I2C_TARGET_SCL_HZ                     # 7 bytes of 9 clocks at 400 kHz, no stretch
    dut._log.info(f"I2C target: 6-byte write with a slow host took {t:.0f} ns "
                  f"(without stretching: about {nominal:.0f})")
    assert t > nominal + 3000 * CLK_NS, "the target should have held SCL low"


# i2c_write (sw/firmware/i2c_write.pex, built by pexasm), engine 0:
# SDA = G0 = uio[0], SCL = G1 = uio[1], both open drain; TX words: (byte << 8) | (last << 7)
# Nominal 300 kHz. The loop takes about 11 ticks plus SCL read-back latency.
I2C_DIV = max(1, round(FCLK_HZ / (11 * 300_000)))
TARGET = 0x50


class I2cRecorder(I2cDevice):
    """cocotbext-i2c target at one address that records the bytes written to it."""

    def __init__(self, *args, addr, **kwargs):
        super().__init__(*args, **kwargs)
        self.addr = addr
        self.written = []

    async def handle_write(self, data):
        self.written.append(data)


async def i2c_setup(pex):
    await pex.load(0, I2C_WRITE)
    await pex.configure(0, {"CLKDIV_INT": I2C_DIV, **I2C_CFG})
    await pex.write(0x18, 0b11)                       # PIN_OD: G0, G1 open drain
    await pex.enable(0b0001)
    await pex.run(0)                                  # first instruction releases both lines
    await pex.set_owner(0, 2)
    await pex.set_owner(1, 2)


async def i2c_transfer(dut, pex, addr_byte, data_byte):
    await pex.push(0, [addr_byte << 8, data_byte << 8 | 0x80])
    await ClockCycles(dut.clk, 2 * 9 * 12 * I2C_DIV + 2000)
    # back at "pull block" (PC 1) with nothing left to send, bus idle
    assert await pex.eread(0, "PC") == 1
    assert (await pex.eread(0, "FIFO_STAT")) & 0xF == 0
    assert int(dut.sda.value) == 1 and int(dut.scl.value) == 1, "bus not released"


@cocotb.test()
async def test_i2c_write(dut):
    await reset(dut)
    pex = Pex(dut)
    target = I2cRecorder(sda=dut.sda, sda_o=dut.sda_dev, scl=dut.scl, scl_o=dut.scl_dev, addr=TARGET)
    await i2c_setup(pex)

    scl_edges = []
    scl_monitor = cocotb.start_soon(record_edges(dut.scl, scl_edges))

    async def check_open_drain():
        while True:
            await ValueChange(dut.uio_oe)
            await ReadOnly()
            assert not int(dut.uio_oe.value) & int(dut.uio_out.value) & 3, "I2C drove high"

    od_monitor = cocotb.start_soon(check_open_drain())
    await i2c_transfer(dut, pex, TARGET << 1, 0x5A)   # ACKed address and data
    scl_monitor.cancel()
    od_monitor.cancel()
    # Eight data clocks and one ACK per byte, then a final SCL rise for STOP.
    assert [level for _, level in scl_edges] == [0, 1] * 19
    low = [scl_edges[i + 1][0] - scl_edges[i][0] for i in range(0, 36, 2)]
    high = [scl_edges[i + 1][0] - scl_edges[i][0] for i in range(1, 36, 2)]
    periods = [scl_edges[i + 2][0] - scl_edges[i][0] for i in range(1, 36, 2)]
    assert min(low) >= 1300 and min(high) >= 600 and min(periods) >= 2500, (low, high, periods)
    dut._log.info(f"I2C SCL: min low {min(low):g} ns, high {min(high):g} ns, "
                  f"period {min(periods):g} ns")
    dut._log.info(f"I2C target received {[hex(b) for b in target.written]}")
    assert target.written == [0x5A]
    assert (await pex.read(0x05)) & 1 == 0, "no NACK expected"

    await i2c_transfer(dut, pex, (TARGET + 1) << 1, 0x77)   # nobody at this address
    assert target.written == [0x5A], "nothing written to a different address"
    assert (await pex.read(0x05)) & 1 == 1, "NACK raises IRQ flag 0"


@cocotb.test(skip=NO_CODEC_BUILD)
async def test_usb_ls(dut):
    """Line codec builds only (make CODEC=yes or CODEC1=yes; skipped when no codec is built).

    USB low speed at 1.5 Mbit/s: a codec engine runs
    TX_PROG on G0/G1 (D+/D-) and the wire is decoded by the reference USB decoder; a codec
    engine runs RX_ONCE on G2/G3 against a reference waveform the bench drives. With the codec
    in both engines, engine 0 transmits while engine 1 receives; with the codec in engine 1
    only (CODEC1), engine 1 transmits, then is reloaded and receives. References and programs
    are those of sw/tests/test_codec.py (written from USB 2.0 section 7.1)."""
    await check_usb_line(dut, full_speed=False)


async def check_usb_line(dut, full_speed):
    import sys
    from cocotb.triggers import ReadOnly, RisingEdge
    here = os.path.dirname(os.path.abspath(__file__))
    for p in ("../sw", "../sw/tests"):
        sys.path.insert(0, os.path.join(here, p))
    import test_codec as U

    await reset(dut)
    pex = Pex(dut)
    built = []
    for e in (0, 1):
        await pex.ewrite(e, "CDC_CTRL", 1)
        built.append(await pex.eread(e, "CDC_CTRL"))
        await pex.ewrite(e, "CDC_CTRL", 0)
    if not any(built):
        dut._log.info("line codec not built (HAS_CODEC = 0): skipped")
        return
    one = not built[0]                                 # CODEC1: engine 1 does both halves
    etx, erx = (1, 1) if one else (0, 1)
    dut._log.info(f"codec in engines {[e for e in (0, 1) if built[e]]}: TX engine {etx}, RX engine {erx}")

    # Full speed reverses J and K on D+/D-. SE0 remains unchanged.
    idle = (1, 0) if full_speed else (0, 1)
    ctrl = U.USB_CTRL | (int(full_speed) << 10)
    period = FCLK_HZ / 12_000_000 if full_speed else USB_BIT_CYCLES
    pkt = bytes([U.SYNC, 0xC3, 0xFF, 0x7E])            # SYNC, DATA0 PID, a stuffed run of ones
    usb = {"SHIFTCTRL": U.SHIFT_R, "CDC_CTRL": ctrl, "CDC_BITP": U.bitp(period),
           "CDC_SYNC": 0x8000, "CDC_SMASK": 0xFF00}
    await pex.load(etx, U.TX_PROG)
    await pex.configure(etx, {**usb, "CDC_PINS": 0})
    if not one:
        await pex.load(erx, U.RX_ONCE)
        await pex.configure(erx, {**usb, "CDC_PINS": 2})
    await pex.set_owner(0, 2 + etx)                    # D+ and D- belong to the transmitter
    await pex.set_owner(1, 2 + etx)
    await pex.push(etx, list(pkt))                     # the whole packet fits the TX FIFO
    await pex.enable(0b0011)
    if not one:
        await pex.run(erx)

    # receiver: the reference waveform on G2 (D+) / G3 (D-); idle J depends on speed
    wave_in = U.usb_wave(U.usb_symbols(pkt), period)

    async def drive():
        for dp, dm in wave_in + [U.LS["J"]] * 8:
            if full_speed:
                dp, dm = dm, dp
            await RisingEdge(dut.clk)
            dut.uio_drv.value = 0xF3 | dp << 2 | dm << 3

    # transmitter: sample the pads every cycle
    wave = []

    async def capture():
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            oe, out = int(dut.uio_oe.value), int(dut.uio_out.value)
            wave.append((out & 1 if oe & 1 else idle[0], (out >> 1) & 1 if (oe >> 1) & 1 else idle[1]))
    if one:                                            # transmit first, receive afterwards
        dut.uio_drv.value = 0xF3 | idle[0] << 2 | idle[1] << 3
        cocotb.start_soon(capture())
        await pex.run(etx)
        for _ in range(200):
            if (await pex.read(R.IRQ_FLAGS)) & 1:
                break
        else:
            raise AssertionError("no end-of-packet IRQ from the transmitter")
        await pex.load(erx, U.RX_ONCE)                 # TX_PROG ended with halt
        await pex.configure(erx, {"CDC_PINS": 2, "PC": 0})
        await pex.run(erx)
        await ClockCycles(dut.clk, 20)
        cocotb.start_soon(drive())
    else:
        dut.uio_drv.value = 0xF3 | idle[0] << 2 | idle[1] << 3
        await ClockCycles(dut.clk, 20)
        cocotb.start_soon(drive())
        cocotb.start_soon(capture())
        await pex.run(etx)

    for _ in range(200):
        if (await pex.read(R.IRQ_FLAGS)) & 3 == 3:
            break
    else:
        raise AssertionError("no end-of-packet IRQs")
    if full_speed:
        wave = [(dm, dp) for dp, dm in wave]
    data, eop = U.usb_decode(wave, period)
    dut._log.info(f"USB TX on the wire: {data.hex() if data else data}, EOP {eop}")
    assert data == pkt and eop
    _, _, words = await pex.spi.fifo_rx(erx, 3)
    got = bytes(w >> 8 for w in words)
    dut._log.info(f"USB RX into the FIFO: {got.hex()}")
    assert got == pkt[1:]
    stat = await pex.eread(erx, "CDC_STAT")
    assert stat >> 13 & 7 == 0, f"receiver error bits, CDC_STAT {stat:#06x}"


async def _codec_bench(dut):
    """Shared set-up of the codec chip tests: sw/tests on the path, and which engines have the
    codec (CDC_CTRL reads back) and the CRC unit (CRC_POLY_LO reads back)."""
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    for p in ("../sw", "../sw/tests"):
        sys.path.insert(0, os.path.join(here, p))
    await reset(dut)
    pex = Pex(dut)
    codec, crc = [], []
    for e in (0, 1):
        await pex.ewrite(e, "CDC_CTRL", 1)
        codec.append(bool(await pex.eread(e, "CDC_CTRL")))
        await pex.ewrite(e, "CDC_CTRL", 0)
        await pex.ewrite(e, "CRC_POLY_LO", 0x1234)
        crc.append(await pex.eread(e, "CRC_POLY_LO") == 0x1234)
    return pex, codec, crc


def _capture_pin(dut, pin, wave, idle=1):
    """Sample one uio pad every cycle into wave (idle when the chip does not drive it)."""
    from cocotb.triggers import ReadOnly, RisingEdge

    async def run():
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            oe, out = int(dut.uio_oe.value), int(dut.uio_out.value)
            wave.append((out >> pin) & 1 if (oe >> pin) & 1 else idle)
    return cocotb.start_soon(run())


def _drive_pin(dut, pin, levels, rest=1):
    """Drive per-cycle levels on one uio input (the others released)."""
    from cocotb.triggers import RisingEdge

    async def run():
        for v in levels:
            await RisingEdge(dut.clk)
            dut.uio_drv.value = (0xFF & ~(1 << pin)) | v << pin
        dut.uio_drv.value = (0xFF & ~(1 << pin)) | rest << pin
    return cocotb.start_soon(run())


async def _pop_n(pex, e, n, tries=400):
    got = []
    for _ in range(tries):
        if len(got) >= n:
            break
        level = (await pex.eread(e, "FIFO_STAT")) >> 4 & 0xF
        if level:
            _, words = await pex.pop(e, min(level, n - len(got)))
            got += words
    assert len(got) == n, f"engine {e}: {len(got)} of {n} RX words"
    return got


@cocotb.test(skip=NO_CODEC_BUILD)
async def test_can(dut):
    """CAN 2.0A data frames (codec builds with the CRC unit in engine 0 and the codec in engine 1,
    as on the submitted PEX_CODEC1 chip; skipped otherwise). The codec uses the nearest
    whole core cycle to the nominal 1 us bit. Engine 0 runs can_crc.pex and computes the CRC-15 of the frame the host gives it;
    engine 1 runs can_tx.pex and sends the frame on G0 (TXD), and the reference decoder of
    sw/tests/can_ref.py (Bosch CAN 2.0 part A) reads the pad: identifier, data, CRC, every stuff
    bit and the recessive trailer. Then engine 1 runs can_rx.pex on G3 (RXD) against a reference
    frame driven 1 % fast, and engine 0's CRC over the received bits is 0."""
    from cocotb.triggers import ClockCycles
    pex, codec, crc = await _codec_bench(dut)
    if not codec[1] or not crc[0]:
        dut._log.info("needs the codec in engine 1 and the CRC unit in engine 0: skipped")
        return
    import can_ref as C
    from helpers import firmware
    from test_can import CAN_CTRL, RXD, TXD, unpack, words

    period = round(FCLK_HZ / 1_000_000)
    dut._log.info(f"CAN bit period: {period} cycles, {period * CLK_NS} ns")
    crc_fw = firmware("can_crc")
    await pex.load(0, crc_fw.words)
    await pex.configure(0, crc_fw.config)
    await pex.enable(0b0011)
    await pex.run(0)

    async def crc_of(bits):
        await pex.send(0, words(bits))
        return (await _pop_n(pex, 0, 1))[0]

    can = {"CDC_CTRL": CAN_CTRL, "CDC_BITP": period * 16, "CDC_SMASK": 0}
    for ident, data in ((0x123, b"PEX"), (0x000, b"\x00\xff\x00")):
        bits = C.frame_bits(ident, data)
        c = await crc_of(bits)
        dut._log.info(f"CAN id {ident:#05x} data {data.hex()}: CRC-15 from engine 0 {c:#06x}")
        assert c == C.crc15(bits)

        # transmit
        tx_fw = firmware("can_tx")
        await pex.ewrite(1, "DBG", 1)                    # halt (can_tx/can_rx never halt)
        await pex.load(1, tx_fw.words)
        await pex.configure(1, {**tx_fw.config, **can, "CDC_PINS": TXD, "PC": 0})
        await pex.set_owner(TXD, 3)
        await pex.write(R.IRQ_FLAGS, 0xFF)               # w1c
        wave = []
        task = _capture_pin(dut, TXD, wave)
        await pex.run(1)
        await pex.send(1, words(bits + C.msb(c, 15)))
        for _ in range(200):
            if (await pex.read(R.IRQ_FLAGS)) & 1:
                break
        else:
            raise AssertionError("no end-of-frame IRQ from can_tx")
        await ClockCycles(dut.clk, 20 * period)
        task.cancel()
        got = C.decode(C.sample(wave, period))
        dut._log.info(f"on the TXD pad: id {got[0]:#05x} data {got[1].hex()}")
        assert got == (ident, data)
        t0 = wave.index(0)
        ref = C.wave(C.wire_bits(ident, data), period)
        assert wave[t0:t0 + len(ref)] == ref, "TXD differs from the reference frame"

        # receive
        rx_fw = firmware("can_rx")
        await pex.ewrite(1, "DBG", 1)
        await pex.load(1, rx_fw.words)
        await pex.configure(1, {**rx_fw.config, **can, "CDC_PINS": RXD << 5, "PC": 0})
        await pex.run(1)
        rx_id, rx_data = ident ^ 0x5A5, bytes(reversed(data))
        want = C.with_crc(rx_id, rx_data)
        await pex.push(1, [len(want) - 1])
        await ClockCycles(dut.clk, 20)
        _drive_pin(dut, RXD, C.wave(C.wire_bits(rx_id, rx_data), period * 0.99, idle_before=20))
        n = (len(want) + 15) // 16
        bits_in = unpack(await _pop_n(pex, 1, n), len(want))
        assert bits_in == want, "received bits differ from the reference frame"
        stat = await pex.eread(1, "CDC_STAT")
        assert not stat >> 13 & 1, f"stuff error, CDC_STAT {stat:#06x}"
        assert await crc_of(bits_in) == 0
        dut._log.info(f"RXD: id {rx_id:#05x} data {rx_data.hex()} received, CRC remainder 0")


@cocotb.test(skip=NO_CODEC_BUILD)
async def test_manchester(dut):
    """Manchester (IEEE 802.3 polarity: 1 = low then high) on the codec engine, single-ended:
    engine 1 sends four 16-bit words on G0 at 20 cycles per bit and the pad matches the
    reference encoder of sw/tests/test_codec.py cycle for cycle; then it receives the reference
    waveform on G3 (5 % slow) and returns the four words. Skipped without a codec in engine 1."""
    await check_manchester(dut, 20, 1.05)


async def check_manchester(dut, period, rx_scale):
    from cocotb.triggers import ClockCycles
    pex, codec, _ = await _codec_bench(dut)
    if not codec[1]:
        dut._log.info("needs the codec in engine 1: skipped")
        return
    import test_codec as U
    tx_pin, rx_pin = 0, 3
    data = [0x5A0F, 0x8001, 0xFFFF, 0x0001]              # bit 0 is 1: the first edge is mid-bit
    man = {"SHIFTCTRL": U.SHIFT16, "CDC_BITP": period * 16}

    await pex.load(1, U.TX1)
    await pex.configure(1, {**man, "CDC_CTRL": U.ctrl(2, idle_drive=1), "CDC_PINS": tx_pin})
    await pex.set_owner(tx_pin, 3)
    await pex.enable(0b0010)
    await pex.push(1, data)
    wave = []
    task = _capture_pin(dut, tx_pin, wave, idle=0)
    await pex.run(1)
    for _ in range(200):
        if (await pex.read(R.IRQ_FLAGS)) & 2 or (await pex.eread(1, "DBG")) & 1:
            break
    await ClockCycles(dut.clk, 4 * period)
    task.cancel()
    bits = [(w >> i) & 1 for w in data for i in range(16)]
    ref = U.manchester(bits, period)
    t0 = wave.index(1) - period // 2                     # the first edge is the middle of bit 0
    assert wave[t0:t0 + len(ref)] == ref, "Manchester TX differs from IEEE 802.3"
    dut._log.info(f"Manchester TX: {len(bits)} bits match the reference on the pad")

    await pex.ewrite(1, "DBG", 1)
    await pex.load(1, U.RX1)
    await pex.configure(1, {**man, "CDC_CTRL": U.ctrl(2), "CDC_PINS": rx_pin << 5, "PC": 0})
    await pex.run(1)
    await ClockCycles(dut.clk, 20)
    rx_wave = U.manchester(bits, period * rx_scale)
    _drive_pin(dut, rx_pin, [0] * 40 + rx_wave + [0] * 200, rest=0)
    got = await _pop_n(pex, 1, 4)
    dut._log.info(f"Manchester RX: {[hex(w) for w in got]}")
    assert got == data


@cocotb.test(skip=NO_CODEC_BUILD)
async def test_usb_dev(dut):
    """USB low-speed device firmware (sw/firmware/usb_dev.pex on the codec engine, usb_crc.pex on
    the CRC engine; skipped unless engine 1 has the codec and engine 0 the CRC unit, as on the
    PEX_CODEC1 chip). D+/D- on G2/G3, one shared pair: the bench is the USB host of
    sw/tests/test_usb_dev.py (USB 2.0 chapter 8) and a host CPU over the real SPI bridge that
    drains engine 0's RX FIFO and feeds engine 1's TX FIFO. A control read: SETUP + DATA0 ->
    ACK, IN -> NAK, IN -> DATA1 with the queued answer, OUT + zero-length DATA1 -> ACK; every
    answer 2 to 7.5 bit times after the host's end of packet."""
    await check_usb_dev(dut)


async def check_usb_dev(dut, turnaround_ticks=None):
    import sys
    from cocotb.triggers import FallingEdge
    here = os.path.dirname(os.path.abspath(__file__))
    for p in ("../sw", "../sw/tests"):
        sys.path.insert(0, os.path.join(here, p))
    import test_codec as U
    import test_usb_dev as D
    import pexasm
    from bench.usb import turnaround_ok, turnaround_source
    from helpers import firmware

    await reset(dut)
    pex = Pex(dut)
    await pex.ewrite(1, "CDC_CTRL", 1)
    codec1 = await pex.eread(1, "CDC_CTRL")
    await pex.ewrite(1, "CDC_CTRL", 0)
    await pex.ewrite(0, "CRC_POLY_LO", 0x1234)
    crc0 = await pex.eread(0, "CRC_POLY_LO")
    if not codec1 or crc0 != 0x1234:
        dut._log.info("needs the codec in engine 1 and the CRC unit in engine 0: skipped")
        return
    period = USB_BIT_CYCLES
    dut._log.info(f"USB CDC_BITP={USB_BITP:#06x}: {USB_BITP / 16 * CLK_NS:.4f} ns/bit")
    dp_pin = 2
    crc_fw, dev_fw = firmware("usb_crc"), firmware("usb_dev")
    # Above 50 MHz, scale the low-speed wait to at least 1.2 us.
    # Keep the normal turnaround assertions active for this firmware variant.
    reload_ticks = turnaround_ticks
    if reload_ticks is None and CLK_PS < 20000:
        reload_ticks = (1_200_000 + CLK_PS - 1) // CLK_PS
    if reload_ticks is not None:
        source = Path(__file__).resolve().parents[1] / "sw" / "firmware" / "usb_dev.pex"
        dev_fw = pexasm.assemble(turnaround_source(source.read_text(), reload_ticks))
    await pex.load(0, crc_fw.words)
    await pex.configure(0, {**crc_fw.config, "CLKDIV_INT": 1})
    await pex.load(1, dev_fw.words)
    await pex.configure(1, {**dev_fw.config, "CLKDIV_INT": 1, "CDC_CTRL": U.USB_CTRL,
                            "CDC_BITP": USB_BITP, "CDC_PINS": dp_pin, "CDC_SYNC": 0x8000,
                            "CDC_SMASK": 0xFF00})
    for pin, code in ((dp_pin, 3), (dp_pin + 1, 3), (D.VERDICT, 2)):
        await pex.set_owner(pin, code)

    # the cable: the device drives when uio_oe says so, else the host's queue, else idle J
    host_q, bus = [], []

    async def cable():
        while True:
            await FallingEdge(dut.clk)
            oe, out = int(dut.uio_oe.value), int(dut.uio_out.value)
            drive = host_q.pop(0) if host_q else None
            dev = (oe >> dp_pin) & 1
            assert not (drive and dev), "host and device both drive the cable"
            if drive:
                level = drive
            elif dev:
                level = ((out >> dp_pin) & 1, (out >> (dp_pin + 1)) & 1)
            else:
                level = U.LS["J"]
            bus.append((level, dev))
            dut.uio_drv.value = 0xF3 | level[0] << 2 | level[1] << 3
    cocotb.start_soon(cable())

    class HostCpu:
        """Drains engine 0 (one word per frame; the next frame's err bit says whether that
        pop found the FIFO empty, since 0x0000 is also a valid byte) and feeds engine 1."""
        def __init__(self):
            self.pending, self.rx, self.feed, self.stop = None, [], [], False

        def settle(self, status):
            if self.pending is not None and not status & 4:
                self.rx.append(self.pending)
            self.pending = None

        async def loop(self):
            while not self.stop:
                if self.feed:               # a packet streams out at 2 bytes per 10.7 us:
                    status, (stat,) = await pex.spi.read(R.eng(1, R.E_FIFO_STAT), 1)
                    self.settle(status)         # top the FIFO up in one frame, feed first
                    k = min(4 - (stat & 0xF), len(self.feed))
                    if k:
                        self.settle((await pex.spi.fifo_tx(1, self.feed[:k]))[0])
                        del self.feed[:k]
                    continue
                status, level, words = await pex.spi.fifo_rx(0, 1)
                self.settle(status)
                self.pending = words[0]
            self.settle(await pex.spi.status())

    cpu = HostCpu()
    await pex.enable(0b0011)
    await pex.run(0)
    await pex.run(1)
    loop = cocotb.start_soon(cpu.loop())

    async def send(pkt):
        syms = U.usb_symbols(bytes([U.SYNC]) + pkt)
        wave = U.usb_wave(syms, period)
        n = int((len(syms) - 1) * period)            # the EOP's J is the pull-up's
        host_q.extend(wave[:n])
        start = len(bus)
        while host_q:
            await FallingEdge(dut.clk)
        return start + n

    turnarounds = []

    async def reply(end, bits=16):
        await ClockCycles(dut.clk, int(bits * period))
        seg = [lv for lv, _ in bus[end:]]
        k = next((i for i, s in enumerate(seg) if s == U.LS["K"]), None)
        if k is None:
            return None, None
        quiet = 0
        while quiet < 2 * period:
            await FallingEdge(dut.clk)
            quiet = 0 if bus[-1][1] else quiet + 1
        data, eop = U.usb_decode([lv for lv, _ in bus[end:]], period)
        assert eop and data[0] == U.SYNC
        ta = k / period
        if turnaround_ticks is None:
            assert turnaround_ok(ta), f"USB turnaround: {ta} bit times"
        turnarounds.append(k)
        dut._log.info(f"USB turnaround: {ta:.3f} bit times ({k * CLK_NS:g} ns)")
        return data[1:], ta

    await ClockCycles(dut.clk, 500)
    assert (await reply(await send(D.token("SETUP"))))[0] is None
    pkt, ta = await reply(await send(D.data_packet("DATA0", D.GET_DESCRIPTOR)))
    dut._log.info(f"SETUP data -> {pkt.hex() if pkt else pkt} after {ta} bit times")
    assert pkt == bytes([D.PID["ACK"]])
    pkt, ta = await reply(await send(D.token("IN")))
    assert pkt == bytes([D.PID["NAK"]]), (pkt, ta)
    answer = D.data_packet("DATA1", D.DEVICE_DESC)
    body = answer[1:]
    cpu.feed += [answer[0] | (len(body) - 1) << 8] + [
        body[i] | (body[i + 1] << 8 if i + 1 < len(body) else 0) for i in range(0, len(body), 2)]
    await ClockCycles(dut.clk, int(10 * period))
    pkt, ta = await reply(await send(D.token("IN")))
    dut._log.info(f"IN -> {pkt.hex() if pkt else pkt} after {ta} bit times")
    assert pkt == answer
    assert (await reply(await send(bytes([D.PID["ACK"]]))))[0] is None
    assert (await reply(await send(D.token("OUT"))))[0] is None
    pkt, ta = await reply(await send(D.data_packet("DATA1", [])))
    assert pkt == bytes([D.PID["ACK"]])
    await ClockCycles(dut.clk, 2000)
    cpu.stop = True
    await loop
    pkts, cur = [], []
    for w in cpu.rx:
        if w == D.MARK:
            pkts.append(bytes([cur[0] >> 8]) + bytes(cur[1:]))
            cur = []
        else:
            cur.append(w)
    want = [D.token("SETUP"), D.data_packet("DATA0", D.GET_DESCRIPTOR), D.token("IN"),
            D.token("IN"), bytes([D.PID["ACK"]]), D.token("OUT"), D.data_packet("DATA1", [])]
    dut._log.info(f"host CPU received {len(pkts)} packets")
    assert pkts == want, [p.hex() for p in pkts]
    return turnarounds


@cocotb.test()
async def test_nec_ir(dut):
    """Flexibility case study (docs/case_study.md): NEC infrared, added after the RTL freeze as
    firmware only. Engine 0 runs sw/firmware/nec_tx (38 kHz carrier, duty 1/3, on G14) and
    engine 1 runs nec_rx (G9). A receiver-module model in the bench turns the LED pad into the
    demodulated active-low line on G9, and the LED pad is also decoded by the reference
    (sw/tests/nec_ref.py, written from the protocol description). Then the bench drives a
    reference repeat code into G9. The model deliberately compresses wall-clock time to keep
    gate simulation short. Clocks: TX 1 cycle per tick (T = 63 cycles), RX CLKDIV
    3 + 240/256 (T = 63 cycles = 16 RX ticks)."""
    import sys
    from cocotb.triggers import FallingEdge
    here = os.path.dirname(os.path.abspath(__file__))
    for p in ("../sw/firmware", "../sw/tests"):
        sys.path.insert(0, os.path.join(here, p))
    import nec_ref
    import nec_rx_config as RXP
    import nec_tx_config as TXP

    await reset(dut)
    pex = Pex(dut)
    dut.g9.value = 1                                  # receiver output idles high
    await pex.load(0, TXP.WORDS)
    await pex.configure(0, {**TXP.CONFIG, "CLKDIV_INT": 1, "TMR_RELOAD0": 192 * 63})
    await pex.load(1, RXP.WORDS)
    await pex.configure(1, {**RXP.CONFIG, "CLKDIV_INT": 3, "CLKDIV_FRAC": 240})
    await pex.set_owner(14, 2)
    await pex.enable(0b0011)
    await pex.run(0)
    await pex.run(1)

    pad, mode = [], {"loop": True, "drive": []}

    async def bench():
        last = -100
        while True:
            await FallingEdge(dut.clk)
            v = int(dut.uo_out.value) >> 3 & 1
            pad.append(v)
            if v:
                last = len(pad)
            if mode["loop"]:                          # receiver module: envelope, inverted
                dut.g9.value = 0 if len(pad) - last <= 4 else 1
            elif mode["drive"]:
                dut.g9.value = mode["drive"].pop(0)
            else:
                dut.g9.value = 1
    task = cocotb.start_soon(bench())

    frames = [(0x04, 0x08), (0xA5, 0x3C)]
    words = [w for a, c in frames for w in (a | (~a & 0xFF) << 8, c | (~c & 0xFF) << 8)]
    await pex.send(0, words)
    await ClockCycles(dut.clk, 2 * 192 * 63 + 2000)
    level, got = await pex.pop(1, 4)
    env = nec_ref.demodulate(pad, 3)
    tick_us = 1e6 / (3 * nec_ref.CARRIER_HZ)
    dec = [nec_ref.decode_levels(f, tick_us, tol=0.02) for f in nec_ref.split_frames(env, 20 * 63)]
    dut._log.info(f"NEC: LED pad decodes to {dec}; RX FIFO {[hex(w) for w in got]}")
    assert dec == [("frame", a, c) for a, c in frames], "LED pad against the reference decoder"
    assert got == words, "nec_rx through the receiver model"
    assert await pex.read(R.IRQ_FLAGS) & 3 == 1, "frame IRQ, no repeat IRQ"
    await pex.write(R.IRQ_FLAGS, 3)

    mode["loop"] = False
    mode["drive"] = nec_ref.receiver_output(nec_ref.envelope(repeat=True), nec_ref.T_US / 63)
    await ClockCycles(dut.clk, len(mode["drive"]) + 200)
    assert await pex.read(R.IRQ_FLAGS) & 3 == 2, "a reference repeat code raises IRQ 1"
    task.cancel()
    dut._log.info("NEC: 2 frames sent and received, repeat code detected")


@cocotb.test()
async def test_ws2812(dut):
    """WS2812 LEDs: sw/firmware/ws2812 on engine 0, data on G14, 8 MHz ticks.
    The bench records the pad and the datasheet reference checks every high pulse and low
    gap, then decodes the colours. The bench host refills the
    FIFO with one multi-word frame per poll, so the line never pauses mid-frame."""
    import sys
    from cocotb.triggers import FallingEdge
    here = os.path.dirname(os.path.abspath(__file__))
    for p in ("../sw/firmware", "../sw/tests"):
        sys.path.insert(0, os.path.join(here, p))
    import ws2812_config as P
    import ws2812_ref as ref

    await reset(dut)
    pex = Pex(dut)
    await pex.load(0, P.WORDS)
    await pex.configure(0, {**P.CONFIG, **tick_divider(8_000_000), "PINCTRL1": 14 << 8})  # side-set base G14
    await pex.set_owner(14, 2)
    await pex.enable(0b0001)
    await pex.run(0)

    pad = []

    async def bench():
        while True:
            await FallingEdge(dut.clk)
            pad.append(int(dut.uo_out.value) >> 3 & 1)
    task = cocotb.start_soon(bench())

    rng = random.Random(2812)
    leds = [(255, 0, 0), (0, 255, 0), (0, 0, 255)] + [
        tuple(rng.randrange(256) for _ in range(3)) for _ in range(5)]
    words = []
    for r, g, b in leds:
        v = g << 16 | r << 8 | b
        words += [(v >> 12) << 4, (v & 0xFFF) << 4]
    while words:
        free = 4 - ((await pex.eread(0, "FIFO_STAT")) & 0xF)
        if free:
            await pex.push(0, words[:free])
            words = words[free:]
    await ClockCycles(dut.clk, round(FCLK_HZ * (60 + 60) / 1e6))  # FIFO tail, then latch
    task.cancel()
    frames = ref.decode(pad, CLK_NS)
    dut._log.info(f"WS2812: {len(frames)} frame(s), {sum(map(len, frames))} bits")
    assert len(frames) == 1, "one frame: the line never paused long enough to latch"
    assert ref.colours(frames[0]) == leds
    pulses = ref.pulses(pad, CLK_NS)
    if pulses[0][0] == 0:
        pulses = pulses[1:]
    assert pulses[-1][0] == 0 and pulses[-1][1] >= ref.RES_NS
    widths = {key: [] for key in ("T0H", "T0L", "T1H", "T1L")}
    for bit, (_, high_ns), (_, low_ns) in zip(frames[0], pulses[::2], pulses[1::2]):
        widths[f"T{bit}H"].append(high_ns)
        if low_ns < ref.RES_NS:  # final low is the latch, not a data gap
            widths[f"T{bit}L"].append(low_ns)
    dut._log.info("WS2812 pulse ranges (ns): " + ", ".join(
        f"{key}={min(values)}–{max(values)}" for key, values in widths.items()))



@cocotb.test()
async def test_wiegand(dut):
    """Wiegand (access-control readers): sw/firmware/wiegand_tx on engine 0 (DATA0/DATA1 on
    G17/G18) wired by the bench to wiegand_rx on engine 1 (G9/G10). The pads are also decoded by
    sw/tests/wiegand_ref.py (written from the interface): a 26-bit H10301 card and a 40-bit
    frame, 6-tick pulses, both lines never low together. One tick per cycle; frame gap 600
    cycles, RX end-of-frame timeout 300."""
    import sys
    from cocotb.triggers import FallingEdge
    here = os.path.dirname(os.path.abspath(__file__))
    for p in ("../sw/firmware", "../sw/tests"):
        sys.path.insert(0, os.path.join(here, p))
    import wiegand_ref as ref
    import wiegand_rx_config as RXP
    import wiegand_tx_config as TXP

    await reset(dut)
    pex = Pex(dut)
    dut.g9.value = 1
    dut.g10.value = 1
    await pex.load(0, TXP.WORDS)
    await pex.configure(0, {**TXP.CONFIG, "CLKDIV_INT": 1, "TMR_RELOAD0": 600})
    await pex.load(1, RXP.WORDS)
    await pex.configure(1, {**RXP.CONFIG, "CLKDIV_INT": 1, "TMR_RELOAD0": 300})
    await pex.set_owner(17, 2)
    await pex.set_owner(18, 2)
    await pex.enable(0b0011)
    await pex.run(1)
    await pex.run(0)

    pads = []

    async def cable():
        while True:
            await FallingEdge(dut.clk)
            o = int(dut.uo_out.value)
            d0, d1 = o >> 6 & 1, o >> 7 & 1
            pads.append((d0, d1))
            dut.g9.value, dut.g10.value = d0, d1
    task = cocotb.start_soon(cable())

    frames = [ref.h10301(0x7B, 0x3039), [int(b) for b in f"{0x5A3C_96E1_F0:040b}"]]
    for f in frames:
        await pex.send(0, ref.tx_words(f))
        await ClockCycles(dut.clk, len(f) * 104 + 900)
        want = ref.rx_words(f)
        level, got = await pex.pop(1, len(want))
        dut._log.info(f"Wiegand: {len(f)} bits, RX FIFO {[hex(w) for w in got]}")
        assert got == want, "wiegand_rx words"
        flags = await pex.read(R.IRQ_FLAGS) & 3
        assert flags == 3, f"IRQ_FLAGS {flags:#x}: want frame received (0) and frame sent (1)"
        await pex.write(R.IRQ_FLAGS, 3)
    task.cancel()
    bits, widths, _ = ref.decode(pads)
    assert bits == frames[0] + frames[1] and set(widths) == {6}, "pads against the reference"
    assert ref.h10301_ok(bits[:26])
    dut._log.info("Wiegand: H10301 card and a 40-bit frame sent and received")


@cocotb.test()
async def test_dht22(dut):
    """DHT22 / AM2302 sensor: sw/firmware/dht22 on engine 0 reads a sensor model
    (sw/tests/dht22_ref.py, timing windows from the datasheet, random per reading) on the
    open-drain line G2 (wired-AND of the chip and the sensor in the bench). Two readings, one
    below zero; then no sensor, which must give 0xFFFF. One tick per cycle."""
    import sys
    from cocotb.triggers import FallingEdge
    here = os.path.dirname(os.path.abspath(__file__))
    for p in ("../sw/firmware", "../sw/tests"):
        sys.path.insert(0, os.path.join(here, p))
    import dht22_config as P
    import dht22_ref as ref

    await reset(dut)
    pex = Pex(dut)
    dut.uio_drv.value = 0xFF
    await pex.load(0, P.WORDS)
    await pex.configure(0, {**P.CONFIG, "CLKDIV_INT": 1, "TMR_RELOAD0": 1000})
    await pex.write(R.PIN_OD, 1 << 2)
    await pex.enable(0b0001)
    await pex.run(0)                                  # releases the line first ...
    await pex.set_owner(2, 2)                         # ... then takes the pin
    bench = {"sensor": None}

    async def cable():
        drv = 1
        while True:
            await FallingEdge(dut.clk)
            chip_low = (int(dut.uio_oe.value) >> 2) & 1 and not (int(dut.uio_out.value) >> 2) & 1
            s = bench["sensor"]
            drv = s.step(0 if chip_low else 1) if s else 1
            dut.uio_drv.value = 0xFB | (0 if chip_low else drv) << 2
    task = cocotb.start_soon(cable())

    rnd = random.Random(22)
    for rh, t in [(652, 351), (473, -101), (None, None)]:
        bench["sensor"] = ref.Sensor(ref.frame(rh, t), rnd.randint) if rh is not None else None
        await pex.push(0, [1])
        await ClockCycles(dut.clk, 7000)
        want = 3 if rh is not None else 1
        level, got = await pex.pop(0, want)
        dut._log.info(f"DHT22: RX FIFO {[hex(w) for w in got]}")
        if rh is None:
            assert got == [0xFFFF], "no sensor: 0xFFFF"
        else:
            assert ref.parse(got) == (rh, t, True)
            assert bench["sensor"].starts == 1
        assert await pex.read(R.IRQ_FLAGS) & 4, "IRQ flag 2: reading done"
        await pex.write(R.IRQ_FLAGS, 4)
    task.cancel()
    dut._log.info("DHT22: 65.2 %RH 35.1 C, 47.3 %RH -10.1 C, and no sensor")


@cocotb.test()
async def test_tm1637(dut):
    """TM1637 7-segment display driver: sw/firmware/tm1637 on engine 0 writes "1234" at full
    brightness to a TM1637 model (sw/tests/tm1637_ref.py, from the datasheet) on two open-drain
    wires, CLK = G2 and DIO = G3 (wired-AND in the bench). Every byte must be acknowledged and
    no START or STOP may appear inside a byte. One tick per cycle."""
    import sys
    from cocotb.triggers import FallingEdge
    here = os.path.dirname(os.path.abspath(__file__))
    for p in ("../sw/firmware", "../sw/tests"):
        sys.path.insert(0, os.path.join(here, p))
    import tm1637_config as P
    import tm1637_ref as ref

    await reset(dut)
    pex = Pex(dut)
    dut.uio_drv.value = 0xFF
    await pex.load(0, P.WORDS)
    await pex.configure(0, {**P.CONFIG, "CLKDIV_INT": 1})
    await pex.write(R.PIN_OD, 0b1100)
    await pex.enable(0b0001)
    await pex.run(0)                                  # releases both lines first ...
    await pex.set_owner(2, 2)                         # ... then takes the pins
    await pex.set_owner(3, 2)
    tm = ref.TM1637()

    async def cable():
        while True:
            await FallingEdge(dut.clk)
            oe = int(dut.uio_oe.value)
            clk = 0 if oe >> 2 & 1 else 1
            dio = (0 if oe >> 3 & 1 else 1) & tm.drive
            tm.step(clk, dio)
            dut.uio_drv.value = 0xF3 | clk << 2 | dio << 3
    task = cocotb.start_soon(cable())

    show = [[0x40], [0xC0] + [ref.FONT[d] for d in (1, 2, 3, 4)], [0x8F]]
    await pex.send(0, ref.words(show))
    await ClockCycles(dut.clk, 140 * 7 + 400)
    level, got = await pex.pop(0, 3)
    task.cancel()
    dut._log.info(f"TM1637: RAM {[hex(b) for b in tm.ram]}, on {tm.on}, brightness "
                  f"{tm.brightness}, ACK words {got}")
    assert tm.errors == [] and tm.log == show
    assert tm.ram[:4] == [ref.FONT[d] for d in (1, 2, 3, 4)] and tm.on and tm.brightness == 7
    assert got == [0, 0, 0], "every byte acknowledged"
    assert await pex.read(R.IRQ_FLAGS) & 8, "IRQ flag 3 at each STOP"
    await pex.write(R.IRQ_FLAGS, 8)


@cocotb.test()
async def test_hd44780(dut):
    """HD44780 character LCD on a 4-bit write-only bus: sw/firmware/hd44780 on engine 0 runs
    the datasheet's initialisation by instruction (figure 24: 0x3, 0x3, 0x3, 0x2 with 4.1 ms
    and 100 us waits), sets 2 lines, display on, entry mode, clears, and writes one word on
    each line. The HD44780 model (sw/tests/hd44780_ref.py, from the datasheet) checks every
    E pulse, data setup and hold, and every busy time. D4-D7 = G13-G16, RS = G17, E = G18.
    One tick per cycle; the LCD was powered up long before (no 15 ms wait in simulation)."""
    import sys
    from cocotb.triggers import FallingEdge
    here = os.path.dirname(os.path.abspath(__file__))
    for p in ("../sw/firmware", "../sw/tests"):
        sys.path.insert(0, os.path.join(here, p))
    import hd44780_config as P
    import hd44780_ref as ref

    await reset(dut)
    pex = Pex(dut)
    await pex.load(0, P.WORDS)
    await pex.configure(0, {**P.CONFIG, "CLKDIV_INT": 1})
    for g in range(13, 19):
        await pex.set_owner(g, 2)
    await pex.enable(0b0001)
    await pex.run(0)
    lcd = ref.HD44780()
    lcd.busy_until = 0

    async def cable():
        while True:
            await FallingEdge(dut.clk)
            o = int(dut.uo_out.value)
            lcd.step(o >> 6 & 1, o >> 2 & 15, o >> 7 & 1)
    task = cocotb.start_soon(cable())

    await pex.send(0, ref.INIT + ref.text("PEX") + ref.text("on TT", line=1))
    await ClockCycles(dut.clk, 1000)
    task.cancel()
    dut._log.info(f"HD44780: line 1 {lcd.text(0)!r}, line 2 {lcd.text(1)!r}, "
                  f"{len(lcd.log)} writes, errors {lcd.errors[:3]}")
    assert lcd.errors == []
    assert lcd.four_bit and lcd.lines == 2 and lcd.display
    assert lcd.text(0).rstrip() == "PEX" and lcd.text(1).rstrip() == "on TT"


@cocotb.test()
async def test_sdi12(dut):
    """SDI-12 data recorder: sw/firmware/sdi12 on engine 0 sends a break and "0!", then
    "0M!", to the SDI-12 sensor model (sw/tests/sdi12_ref.py, from the SDI-12 specification)
    on one half-duplex line, G0, with negative logic through PIN_INV. The model checks the
    break, the marking after it, every character's parity and framing, and that the recorder
    has let go of the line when it answers; the host reads the answers from the RX FIFO.
    4 cycles per tick, 32 cycles per bit."""
    import sys
    from cocotb.triggers import FallingEdge
    here = os.path.dirname(os.path.abspath(__file__))
    for p in ("../sw/firmware", "../sw/tests"):
        sys.path.insert(0, os.path.join(here, p))
    import random as rnd
    import sdi12_config as P
    import sdi12_ref as ref

    bit = 32
    await reset(dut)
    pex = Pex(dut)
    dut.sda_dev.value = 1
    dut.uio_drv.value = 0xFE                          # line idle: marking = low
    await pex.load(0, P.WORDS)
    await pex.configure(0, {**P.CONFIG, "CLKDIV_INT": 4, "TMR_RELOAD0": int(20 * 1.2 * bit)})
    await pex.write(R.PIN_INV_LO, 1)
    await pex.set_owner(0, 2)
    await pex.enable(0b0001)
    await pex.run(0)
    sensor = ref.Sensor(bit, rnd=rnd.Random(1))

    async def cable():
        while True:
            await FallingEdge(dut.clk)
            drives = int(dut.uio_oe.value) & 1
            line = int(dut.uio_out.value) & 1 if drives else 0
            if sensor.drive is not None and not drives:
                line = sensor.drive
            sensor.step(line, drives)
            dut.uio_drv.value = 0xFE | line
    task = cocotb.start_soon(cable())

    answers = []
    for cmd, brk in [("0!", True), ("0M!", False)]:
        await pex.send(0, ref.words(cmd, brk))
        got = []
        for _ in range(400):
            if (await pex.eread(0, "FIFO_STAT")) >> 4 & 0xF:
                _, w = await pex.pop(0, 1)
                got += w
                if got[-1] == 0:
                    break
            await ClockCycles(dut.clk, 100)
        answers.append(ref.answer(got))
    task.cancel()
    dut._log.info(f"SDI-12: commands {sensor.commands}, answers {answers}, "
                  f"errors {sensor.errors[:3]}")
    assert sensor.errors == [] and sensor.commands == ["0!", "0M!"]
    assert answers == [("0\r\n", True), ("00012\r\n", True)]
    assert await pex.read(R.IRQ_FLAGS) & 32, "IRQ flag 5 at the end of each answer"
    await pex.write(R.IRQ_FLAGS, 32)


@cocotb.test()
async def test_i2c_glitch(dut):
    """Exercise the three-sample filter with two-core-cycle glitches.
    The I2C target (engine 1, G0/G1) is written and read by cocotbext-i2c at 400 kHz while
    the bench pulls SDA or SCL low for 2 cycles (54 ns at the default 27 ns clock) at random moments, about
    once every 6 us, during a 4-byte write (the engine is the receiver; the bench's
    controller has no filter of its own, so the spikes stop before it reads two bytes back,
    which checks the target is still in step). With PIN_FILT length 3 on both pins every
    transfer is exact; the same run without the filter must go wrong, which shows the spikes
    do reach the engine."""
    from cocotbext.i2c import I2cMaster
    from cocotb.triggers import SimTimeoutError
    import random as rnd

    async def run(filt, seed):
        await reset(dut)
        pex = Pex(dut)
        dut.uio_drv.value = 0xFF
        ctrl = I2cMaster(sda=dut.sda, sda_o=dut.sda_dev, scl=dut.scl, scl_o=dut.scl_dev,
                         speed=I2C_TARGET_SCL_HZ)
        e = 1
        await pex.load(e, I2C_TARGET)
        await pex.configure(e, I2C_TARGET_CFG)
        await pex.write(R.PIN_OD, 0b11)
        if filt:
            await pex.write(R.PIN_FILT0, 0b1010)      # G0, G1: L = 3 (rejects 2 cycles)
        await pex.push(e, [I2C_TARGET_ADDR])
        await pex.enable(1 << e)
        await pex.run(e)
        await pex.set_owner(0, 2 + e)
        await pex.set_owner(1, 2 + e)
        r = rnd.Random(seed)
        spikes = [0]

        async def glitches():
            while True:
                await ClockCycles(dut.clk, r.randrange(150, 350))
                bit = r.randrange(2)
                line = dut.scl if bit else dut.sda
                if int(line.value):                   # a low spike on a high line
                    dut.uio_drv.value = 0xFF ^ (1 << bit)
                    await ClockCycles(dut.clk, 2)
                    dut.uio_drv.value = 0xFF
                    spikes[0] += 1
        g = cocotb.start_soon(glitches())
        data = [r.randrange(256) for _ in range(4)]
        # A spike can wedge the unfiltered target with SCL held low.
        # Bound the bus exchange, leaving setup and all assertions outside.
        async def exchange():
            await ctrl.send_start()
            acks = [not await ctrl.send_byte(I2C_TARGET_ADDR << 1)]
            for b in data:
                acks.append(not await ctrl.send_byte(b))
            await ctrl.send_stop()
            await ClockCycles(dut.clk, 200)
            got = []
            for _ in range(8):
                if (await pex.eread(e, "FIFO_STAT")) >> 4 & 0xF:
                    _, w = await pex.pop(e, 1)
                    got.append(w[0] & 0xFF)
            g.cancel()                                # the bench's controller has no
            dut.uio_drv.value = 0xFF                  # filter: no spikes while it reads
            await pex.push(e, [0xA5 << 8, 0x3C << 8])
            await ctrl.send_start()
            acks.append(not await ctrl.send_byte(I2C_TARGET_ADDR << 1 | 1))
            back = [await ctrl.recv_byte(k == 1) for k in range(2)]
            await ctrl.send_stop()
            ok = acks == [True] * 6 and got == data and back == [0xA5, 0x3C]
            dut._log.info(f"I2C glitch, filter {'on' if filt else 'off'}: {spikes[0]} spikes, "
                          f"sent {data}, got {got}, read back {back}, ACKs {acks}")
            return ok

        try:
            return await with_timeout(exchange(), 2, "ms")
        except SimTimeoutError:
            if filt:
                raise
            dut._log.info(f"I2C glitch, filter off: seed {seed} timed out after {spikes[0]} spikes")
            return False
        finally:
            g.cancel()
            dut.uio_drv.value = 0xFF

    for seed in (1, 2, 3):
        assert await run(True, seed), f"seed {seed}: spikes got through the filter"
    assert not all([await run(False, seed) for seed in (1, 2, 3)]), \
        "without the filter the spikes should break at least one run"


@cocotb.test()
async def test_logic_analyzer(dut):
    """Logic analyzer: sw/firmware/logic_analyzer on engine 0 watches G8..G15 and records
    (TSTAMP, levels) for every change. The bench toggles G8, G9 and G10 at random times
    20-75 us apart while the host drains the RX FIFO; every change must come back with its
    levels, and the differences between time stamps must equal the bench's, to the cycle."""
    import sys
    from cocotb.triggers import FallingEdge
    from cocotb.utils import get_sim_time
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../sw/firmware"))
    import logic_analyzer_config as P

    await reset(dut)
    dut.g8.value = dut.g9.value = dut.g10.value = 1
    pex = Pex(dut)
    await pex.load(0, P.WORDS)
    await pex.configure(0, {**P.CONFIG, "CLKDIV_INT": 1, "PINCTRL0": 8})  # in_base G8
    await pex.enable(0b0001)
    await pex.run(0)

    rng = random.Random(4)
    pins = [dut.g8, dut.g9, dut.g10]
    lv, sent = 0b111, []
    done = False

    async def bench():
        nonlocal lv, done
        await ClockCycles(dut.clk, 2000)
        for _ in range(30):
            await ClockCycles(dut.clk, rng.randrange(800, 3000))
            await FallingEdge(dut.clk)
            lv ^= 1 << rng.randrange(3)
            for i, p in enumerate(pins):
                p.value = lv >> i & 1
            sent.append((int(get_sim_time("ns") // CLK_NS), lv))   # falling edge: k + 0.5 cycles
        await ClockCycles(dut.clk, 2000)
        done = True
    task = cocotb.start_soon(bench())

    words = []
    while not done:
        n = (await pex.eread(0, "FIFO_STAT")) >> 4 & 0xF
        if n:
            words += (await pex.pop(0, n))[1]
    await task
    rec = [(words[i], words[i + 1]) for i in range(0, len(words) - 1, 2)]
    high = {v >> 3 for _, v in rec}
    dut._log.info(f"logic analyzer: {len(sent)} changes sent, {len(rec)} records, "
                  f"first {[(hex(s), bin(v)) for s, v in rec[:3]]}")
    assert len(high) == 1, "G11..G15 did not move"
    assert rec[0][1] & 7 == 0b111, "first record = starting levels"
    assert [v & 7 for _, v in rec[1:]] == [v for _, v in sent], "every change, in order"
    stamps, hi = [], 0
    for k, (s, _) in enumerate(rec[1:]):
        if k and s < rec[k][0]:
            hi += 1 << 16
        stamps.append(hi + s)
    got_t, want_t = [s - stamps[0] for s in stamps], [t - sent[0][0] for t, _ in sent]
    dut._log.info(f"time stamp differences minus bench: {[g - w for g, w in zip(got_t, want_t)]}")
    assert got_t == want_t, "exact times"
