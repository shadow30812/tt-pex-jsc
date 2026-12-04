"""Opt-in all-mode SPI chip tests against independent cocotbext-spi bus models."""

import importlib

import cocotb
from cocotb.triggers import ClockCycles
from cocotbext.spi import SpiBus, SpiConfig, SpiMaster
from cocotbext.spi.devices.generic import SpiSlaveLoopback

from chip_timing import FCLK_HZ
from pexhost import Pex, R
from test import CS_PIN, MISO_PIN, MOSI_PIN, SCK_PIN, TX_PIN, record_edges, reset


@cocotb.test(timeout_time=3, timeout_unit="ms")
@cocotb.parametrize(mode=range(4))
async def spi_controller_against_peripheral(dut, mode):
    await reset(dut)
    pex = Pex(dut)
    fw = importlib.import_module(f"spi_ctrl_m{mode}_config")
    idle, phase = mode >> 1, mode & 1
    e = 1
    await pex.load(e, fw.WORDS)
    await pex.configure(e, {**fw.CONFIG, "CLKDIV_INT": 5,
                            "PINCTRL0": 1 << 10 | MOSI_PIN << 5 | MISO_PIN,
                            "PINCTRL1": SCK_PIN << 8})
    cs = 1 << (CS_PIN - 16)
    await pex.write(R.GPIO_OUT_HI, cs)
    await pex.write(R.GPIO_OE_HI, cs)
    await pex.set_owner(CS_PIN, 1)
    await pex.enable(1 << e)
    await pex.run(e)
    await pex.set_owner(SCK_PIN, 2 + e)
    await pex.set_owner(MOSI_PIN, 2 + e)
    assert int(dut.g14.value) == idle

    target = SpiSlaveLoopback(
        SpiBus(dut, sclk_name="g14", mosi_name="g15", miso_name="g8", cs_name="g16"),
        SpiConfig(word_width=8, sclk_freq=None, cpol=bool(idle), cpha=bool(phase), msb_first=True))
    edges = []
    monitor = cocotb.start_soon(record_edges(dut.g14, edges))
    previous = 0
    for byte in (0x96, 0x01, 0x80, 0xA5, 0xFF, 0x00):
        edges.clear()
        await pex.write(R.GPIO_OUT_HI, 0)
        await pex.push(e, [byte << 8])
        for _ in range(16):
            if await pex.eread(e, "FIFO_STAT") >> 4 & 0xF:
                break
        else:
            raise AssertionError("SPI controller did not receive a byte")
        level, words = await pex.pop(e, 1)
        assert level == 1 and words[0] & 0xFF == previous
        assert int(dut.g14.value) == idle
        assert [value for _, value in edges] == [1 - idle, idle] * 8
        await pex.write(R.GPIO_OUT_HI, cs)
        assert await target.get_contents() == byte
        previous = byte
    monitor.cancel()


@cocotb.test(timeout_time=3, timeout_unit="ms")
@cocotb.parametrize(mode=range(4))
async def spi_peripheral_against_controller(dut, mode):
    await reset(dut)
    pex = Pex(dut)
    fw = importlib.import_module(f"spi_periph_m{mode}_config")
    e = 0
    dut.g10.value = 1
    master = SpiMaster(
        SpiBus(dut, sclk_name="g9", mosi_name="g8", miso_name="g13", cs_name="g10"),
        SpiConfig(word_width=8, sclk_freq=FCLK_HZ / 32, cpol=bool(mode >> 1),
                  cpha=bool(mode & 1), msb_first=True, cs_active_low=True))
    await pex.load(e, fw.WORDS)
    await pex.configure(e, fw.CONFIG)
    await pex.set_owner(TX_PIN, 2 + e)
    await pex.enable(1 << e)
    await pex.run(e)
    for data, queued in (([0x69, 0x80, 0x01, 0xFF], [0x96, 0x13, 0xA5, 0x00]),
                         ([0xC3], [0x3C]), ([0xAA, 0x55], [0x81])):
        await pex.push(e, [b << 8 for b in queued])
        await ClockCycles(dut.clk, 32)
        await master.write(data, burst=True)
        assert list(await master.read(len(data))) == queued + [0] * (len(data) - len(queued))
        level, words = await pex.pop(e, len(data))
        assert level == len(data)
        assert [w & 0xFF for w in words] == data
