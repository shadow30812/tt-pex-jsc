"""Timing conversions for the RTL and gate-level chip benches."""

import os
from decimal import Decimal

# The testbench resolves 1 ps. Require both clock edges to land on that grid.
period_ps = Decimal(os.environ.get("PEX_CLK_NS", "27")) * 1000
if not period_ps.is_finite() or period_ps <= 0 or period_ps % 2:
    raise ValueError("PEX_CLK_NS must be a positive multiple of 2 ps")
CLK_PS = int(period_ps)
CLK_NS = CLK_PS // 1000 if CLK_PS % 1000 == 0 else CLK_PS / 1000
FCLK_HZ = 1e12 / CLK_PS


def tick_divider(tick_hz):
    integer, fraction = divmod(round(256 * FCLK_HZ / tick_hz), 256)
    if not 1 <= integer <= 65535:
        raise ValueError(f"tick rate {tick_hz:g} Hz is outside the engine divider range")
    return {"CLKDIV_INT": integer, "CLKDIV_FRAC": fraction}
