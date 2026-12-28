"""Run on the idle Welland Pi. Capture two GPIO inputs using the Pi clock."""
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import time

import gpiod
import serial


def observe(port, lines, request):
    # Each event is elapsed ns, clock and data. Keep the largest polling gap.
    assert not port.in_waiting and lines.get_values() == [0, 0]
    start = last = time.monotonic_ns()
    port.write(bytes([request]))
    samples = 0
    gap = 0
    old = [0, 0]
    transitions = [[0, 0, 0]]
    while last - start < 65000000:
        levels = lines.get_values()
        t = time.monotonic_ns()
        if levels != old:
            transitions.append([t-start, *levels])
            old = levels
        gap = max(gap, t-last)
        last = t
        samples += 1
    result = port.read(port.in_waiting)
    print(json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(), request=request,
                          uart=result.hex(), changes=transitions, samples=samples,
                          max_gap_ns=gap, window_ns=last-start)), flush=True)


with ExitStack() as stack:
    port = stack.enter_context(serial.Serial('/dev/ttyAMA0', 115200, timeout=.1, exclusive=True))
    chip = gpiod.Chip('gpiochip0')
    stack.callback(chip.close)
    lines = chip.get_lines([4, 3])
    lines.request(consumer='pex-spi-tap', type=gpiod.LINE_REQ_DIR_IN)
    stack.callback(lines.release)
    time.sleep(.03)
    port.reset_input_buffer()
    for command in (0x9f, 0, 0x9f, 0xff, 0x9f):
        observe(port, lines, command)
        time.sleep(.015)
