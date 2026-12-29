"""Timing conversions for the RTL and gate-level chip benches."""

import json
import os
from pathlib import Path
from decimal import Decimal

# The testbench resolves 1 ps. Require both clock edges to land on that grid.
period = os.environ.get("PEX_CLK_NS")
if period is None:
    config = Path(__file__).resolve().parents[1] / "src" / "config.json"
    period = str(json.loads(config.read_text())["CLOCK_PERIOD"])
period_ps = Decimal(period) * 1000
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
