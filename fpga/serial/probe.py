"""Receive PEX G0 via K2 on the Pi. Mark Linux line errors in the raw capture."""
import datetime
import json
import serial
import termios
import time


def capture(port, name, baud, pulse, expected):
    port.baudrate = baud
    port.stopbits = 1 if name == "lin" else 2
    attrs = termios.tcgetattr(port)
    attrs[0] &= ~(termios.IGNBRK | termios.BRKINT | termios.IGNPAR | termios.ISTRIP)
    attrs[0] |= termios.PARMRK | termios.INPCK
    termios.tcsetattr(port, termios.TCSANOW, attrs)
    stray = port.read(port.in_waiting)
    port.break_condition = True
    try:
        time.sleep(pulse)
    finally:
        port.break_condition = False
    raw = port.read(64)
    # A 00 following FF 00 marks a break or a framing error on a zero.
    # Require the entire payload after that indication, including DMX slot zero.
    prefix = bytes.fromhex("ff0000")
    passed = not stray and raw == prefix + expected
    print(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                          case=name, baud=baud, trigger_ms=round(pulse*1000),
                          stray=stray.hex(), raw=raw.hex(), expected=expected.hex(),
                          passed=passed)), flush=True)
    return passed


with serial.Serial('/dev/ttyAMA0', 19200, timeout=.12, exclusive=True) as port:
    good = True
    for i in range(8):
        good &= capture(port, 'lin', 19200, .004, bytes.fromhex('559234ab8d'))
        good &= capture(port, 'dmx512', 250000, .025, bytes.fromhex('0012e7'))
    raise SystemExit(0 if good else 1)
