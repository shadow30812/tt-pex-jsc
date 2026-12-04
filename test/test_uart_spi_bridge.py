"""Opt-in UART-to-SPI bridge checks for the modes beyond test_pairs' mode 0."""

import cocotb

from test_pairs import check_uart_spi_bridge


@cocotb.test(timeout_time=3, timeout_unit="ms")
@cocotb.parametrize(mode=range(1, 4))
async def uart_spi_bridge(dut, mode):
    await check_uart_spi_bridge(dut, mode)
