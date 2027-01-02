# Measured waveforms

Each row combines both 50 MHz digital fixtures. Intervals use the first
and last output change and exclude initial and trailing idle. Clock ranges
use successive rising edges on G13 inside a shift, excluding initial
chip-select setup. Data-dependent gaps are included. Single strobes and
encoded pulse trains do not have a single serial clock.

| Exercise | Output edges per case | Active span (µs) | Adjacent pad changes (ns) | Clock (MHz) |
|---|---|---|---|---|
| CD4094 | 24 | 2.16–2.24 | 80–180 | 3.846 |
| DAC7512 | 40–43 | 4.34 | 80–180 | 3.846 |
| WS2801 | 60 | 6.18–6.2 | 80–180 | 3.333–3.846 |
| JVC-IR | 36 | 73.84–78 | 1040–1.664e+04 | — |
| HT12E | 52 | 88 | 800–2.88e+04 | — |
| servo-PWM | 4 | 42.26–43.74 | 2260–3.774e+04 | — |
| PSX-pad | 83 | 83.84 | 960–1280 | 0.4464–0.5208 |
| CD4021 | 16 | 5.1 | 320–360 | 1.471 |
| MCP3201 | 35 | 21.76 | 640 | 0.7812 |
| ADS7883 | 35 | 21.76 | 640 | 0.7812 |
| 6800-write | 4 | 1.92 | 640 | — |
| Centronics | 5 | 2.56 | 640 | — |

The JVC, HT12E and servo simulations use accelerated units. Below are
separate physical Pi GPIO measurements from the Acorn bitstream. They
include kernel timestamp jitter. The JVC value is the median active mark
after the header, HT12E the initial sync mark and servo the pulse period.

| Program | Input | Measured duration (µs) |
|---|---|---|
| jvc | 43091 | 527.37 |
| jvc | 22428 | 527.41 |
| ht | 3378 | 398.00 |
| ht | 1705 | 397.72 |
| servo | 113 | 19999.04 |
| servo | 187 | 20007.13 |
