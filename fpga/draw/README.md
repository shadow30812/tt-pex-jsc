# Three programs on one Acorn image

On 2 January 2027 UTC the Welland Sycamore Pi captured six transmissions.
The [Acorn bridge](../live/README.md) bitstream was already frozen on
30 December or earlier, before [the draw](../../draw/README.md). Its
[hash](../live/evidence/frozen.sha256) matches the [session manifest](evidence/inputs.sha256).
One volatile load served all three programs. The board returned to its
lab image with PCI ID 10ee:7021 and GPIO3/4 released.

The [generator](build.py) creates separate physical versions after the
blind trial. These are engineering implementations. They use G0 inverted
open drain (H5 to GPIO4) instead of a push-pull dedicated output. The Pi
loads the 16-bit words and one payload over UART at 115200 baud. GPIO3 on
J5 triggers G8 low, then the kernel timestamps both edges on GPIO4. No
management transfer runs during transmission. Raw timestamps are in ns.
The sample records preserve both payloads per program.

| Digital operation | Words | Divider | Observed |
|---|---:|---:|---|
| JVC envelope | 28 | 2635 | A853, 579C |
| HT12E two-word fixture | 29 | 2500 | D32, 6A9 |
| Servo pulse pair | 17 | 500 | 1.13 ms, 1.87 ms targets |

[Measurements](../../draw/rates.md) include Linux event jitter. There is no
optical carrier, radio, motor, calibrated analyzer or inference about
ASIC electrical timing. [The decoder](check.py) checks pulse widths,
payloads and missing final edges. The servo decoder uses a 3% value
tolerance. Other envelope checks use 10%.

Run `make wire-challenge` for offline replay. The captured images are
regenerated from source, the divider-one model is checked with time
scaled by the programmed divider, and raw event records are decoded
separately. The board used the [existing load and restoration script](../live/run-board.sh)
with [this Pi program](probe.py). Restoring the volatile lab image took
longer than the initial log retrieval delay. A subsequent check confirmed
the restore marker, zero exit code and expected PCI device.
