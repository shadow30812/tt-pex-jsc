"""Timing conversions for the RTL and gate-level chip benches."""

import os

# The submitted sign-off period is 27 ns (37.037... MHz). The nominal
# 37,000,000 Hz board clock in info.yaml has a period of about 27.027 ns.
CLK_NS = int(os.environ.get("PEX_CLK_NS", "27"))
if CLK_NS <= 0:
    raise ValueError("PEX_CLK_NS must be a positive integer period in ns")
FCLK_HZ = 1e9 / CLK_NS


def tick_divider(tick_hz):
    integer, fraction = divmod(round(256 * FCLK_HZ / tick_hz), 256)
    if not 1 <= integer <= 65535:
        raise ValueError(f"tick rate {tick_hz:g} Hz is outside the engine divider range")
    return {"CLKDIV_INT": integer, "CLKDIV_FRAC": fraction}
