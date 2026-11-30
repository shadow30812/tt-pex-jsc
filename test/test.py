# SPDX-License-Identifier: Apache-2.0
"""Chip-level protocol tests, run on RTL and on the hardened netlist (GATES=yes).

test_project: loads the UART transmitter of plan section 7.5 into engine 0 over the host
SPI bridge, sends bytes through the TX FIFO, and checks them with an independent UART
receiver (cocotbext-uart).
test_spi_controller: runs sw/firmware/spi_ctrl_m0 on engine 1 against an independent SPI
target (cocotbext-spi), with chip select from the host GPIO.
test_spi_peripheral: runs sw/firmware/spi_periph_m0 on engine 0 as an SPI peripheral, clocked
by an independent SPI controller (cocotbext-spi SpiMaster), both directions, 3 frames.
test_i2c_write: runs sw/firmware/i2c_write on engine 0 against an independent I2C target
(cocotbext-i2c) on an open-drain bus modelled in tb.v; checks ACK and NACK.
Both use only the pins, so they work at gate level."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, with_timeout
from cocotbext.i2c import I2cDevice
from cocotbext.spi import SpiBus, SpiConfig
from cocotbext.spi.devices.generic import SpiSlaveLoopback
from cocotbext.uart import UartSink

from pexhost import Pex

CLK_NS = 25                      # 40 MHz (src/config.json CLOCK_PERIOD)
BAUD = 1_000_000                 # fast, to keep gate-level runs short

# uart_tx, hand-assembled (isa.md 5): .side_set 1 opt, 4 ticks per bit, TX on G13
UART_TX = [
    0x5CA0,   # 0: pull block       side 1
    0x7B27,   # 1: set  x, 7        side 0 [3]   start bit
    0x4201,   # 2: out  pins, 1            [2]   data bit, LSB first
    0x0082,   # 3: jmp  x--, 2
    0xFF00,   # 4: nop              side 1 [3]   stop bit
]
TX_PIN = 13


def uart_cfg(baud, f_clk=40_000_000):
    div = f_clk / (4 * baud)
    return {
        "CLKDIV_INT": int(div),
        "CLKDIV_FRAC": int(round((div - int(div)) * 256)) & 0xFF,
        "WRAP": (0 << 6) | 4,                         # wrap 4 -> 0
        "EXECCTRL": 0b01010,                          # ss_count 2 (enable + 1 bit), ss_opt
        "SHIFTCTRL": (1 << 11) | (8 << 4),            # out_right, pull_thresh 8
        "PINCTRL0": (1 << 10) | (TX_PIN << 5),        # OUT window: G13, 1 pin
        "PINCTRL1": TX_PIN << 8,                      # side-set base G13
    }


async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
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


@cocotb.test()
async def test_project(dut):
    dut._log.info("Start")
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
    await pex.send(0, msg)
    got = bytearray()
    for _ in msg:                                     # read(n) returns early; read one at a time
        got += await with_timeout(sink.read(1), 50, "us")
    dut._log.info(f"UART received {bytes(got)!r}")
    assert bytes(got) == msg


# spi_ctrl_m0 (sw/firmware/spi_ctrl_m0.pex, built by pexasm), engine 1:
# SCK = G14 (side-set), MOSI = G15 (OUT), MISO = G8 (IN), CS_N = G16 (host GPIO)
SPI_CTRL_M0 = [0x4101, 0xF800, 0x3801]
SCK_PIN, MOSI_PIN, MISO_PIN, CS_PIN = 14, 15, 8, 16
SPI_DIV = 4                      # 4 ticks per SCK: f_sck = 40 MHz / 16 = 2.5 MHz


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
        "CLKDIV_INT": SPI_DIV,
        "WRAP": 2,                                    # wrap 2 -> 0
        "EXECCTRL": 0x0001,                           # 1 side-set bit, no enable
        "SHIFTCTRL": 0x0388,                          # autopull/autopush at 8, shift left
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
    for b in msg:                                     # one byte per chip-select frame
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
    # the loopback target returns the previous frame's MOSI byte (0 first)
    dut._log.info(f"SPI sent {[hex(b) for b in msg]}, received {[hex(b) for b in got]}")
    assert got == [0] + msg[:-1]
    assert await target.get_contents() == msg[-1]


# spi_periph_m0 (sw/firmware/spi_periph_m0.pex, built by pexasm), engine 0, as an SPI
# peripheral: MOSI = G8, SCK = G9, CS_N = G10 driven by an external controller, MISO = G13
SPI_PERIPH_M0 = [0x7027, 0x208A, 0x50C0, 0x6017, 0x1082, 0xD088, 0x2089, 0x10C2, 0x3001,
                 0xD0C0, 0x4061, 0x0090, 0x50C0, 0x7027, 0x2009, 0x6017, 0x2009, 0x6017,
                 0x2089, 0x0008]
SPI_PERIPH_CFG = {"WRAP": 0x014F, "EXECCTRL": 0x0140, "SHIFTCTRL": 0x0188, "PINCTRL0": 0x05A8,
                  "CLKDIV_INT": 1}
SPI_PERIPH_SCK = 2_000_000       # f_clk / 20; the firmware's limit is f_clk / 16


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
    for data, reply in zip(frames, replies):
        await pex.push(e, [b << 8 for b in reply])    # the reply, queued before the frame
        await ctrl.write(data, burst=True)            # one chip-select frame
        got = list(await ctrl.read(len(data)))
        _, words = await pex.pop(e, len(data))
        received = [w & 0xFF for w in words]
        dut._log.info(f"SPI peripheral: controller sent {[hex(b) for b in data]}, engine "
                      f"received {[hex(b) for b in received]}, controller got {[hex(b) for b in got]}")
        assert received == data, "MOSI bytes at the engine"
        assert got == reply, "MISO bytes at the controller"


# i2c_write (sw/firmware/i2c_write.pex, built by pexasm), engine 0:
# SDA = G0 = uio[0], SCL = G1 = uio[1], both open drain; TX words: address byte, data byte
I2C_WRITE = [0x7C01, 0x5CA0, 0x7F00, 0x7B41, 0x7827, 0x4B01, 0xFC00, 0x20A1, 0xF300, 0x0885,
             0x7B01, 0xFC00, 0x20A1, 0x1392, 0x08D0, 0x0815, 0x58A0, 0x0804, 0xC800, 0x1815,
             0x5880, 0x7B00, 0xFF00, 0x7F01]
I2C_CFG = {"WRAP": 0x0057, "EXECCTRL": 0x000A, "SHIFTCTRL": 0x0080,
           "PINCTRL0": 0x0400, "PINCTRL1": 0x0120}
I2C_DIV = 11                     # ~11 ticks per bit: about 300 kHz at 40 MHz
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
    await pex.push(0, [addr_byte << 8, data_byte << 8])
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

    await i2c_transfer(dut, pex, TARGET << 1, 0x5A)   # ACKed address and data
    dut._log.info(f"I2C target received {[hex(b) for b in target.written]}")
    assert target.written == [0x5A]
    assert (await pex.read(0x05)) & 1 == 0, "no NACK expected"

    await i2c_transfer(dut, pex, (TARGET + 1) << 1, 0x77)   # nobody at this address
    assert target.written == [0x5A], "nothing written to a different address"
    assert (await pex.read(0x05)) & 1 == 1, "NACK raises IRQ flag 0"
