# SPDX-License-Identifier: Apache-2.0
"""Chip-level smoke test, run on RTL and on the hardened netlist (GATES=yes).

Loads the UART transmitter of plan section 7.5 into engine 0 over the host SPI bridge,
sends bytes through the TX FIFO, and checks them with an independent UART receiver
(cocotbext-uart). Uses only the pins, so it works at gate level."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, with_timeout
from cocotbext.uart import UartSink

from pexhost import Pex

CLK_NS = 20                      # 50 MHz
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


def uart_cfg(baud, f_clk=50_000_000):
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
    dut.uio_in.value = 0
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
