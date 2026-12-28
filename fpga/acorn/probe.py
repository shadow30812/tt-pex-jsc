"""External Pi UART probe. Capture every received byte, including timeouts."""
import datetime
import json
import serial
import time


def record(**fields):
    print(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), **fields)),flush=True)


with serial.Serial('/dev/ttyAMA0',115200,timeout=.25,write_timeout=1,exclusive=True) as port:
    def check(label, data):
        start=time.monotonic_ns()
        port.write(data)
        port.flush()
        reply=port.read(len(data))
        elapsed=time.monotonic_ns()-start
        time.sleep(.025)
        reply+=port.read(port.in_waiting)
        want=bytes(b ^ 0xa5 for b in data)
        record(case=label,sent=data.hex(),received=reply.hex(),expected=want.hex(),
               elapsed_ns=elapsed,passed=reply==want)
        return reply==want

    time.sleep(.1)
    idle=port.read(port.in_waiting)
    record(case='idle',received=idle.hex())
    passed=not idle
    for label,data in [('pattern',bytes.fromhex('0055a5ff813c')),('all_bytes',bytes(range(256))),
                       ('burst',bytes((i*73+35)&255 for i in range(512)))]:
        passed=check(label,data) and passed
    for i in range(3):
        passed=check('burst_repeat_'+str(i),bytes((j*73+35)&255 for j in range(512))) and passed
    passed=check('long_burst',bytes((j*29+13)&255 for j in range(1024))) and passed
    for ms in (2,20,50):
        port.break_condition=True
        try:
            time.sleep(ms/1000)
        finally:
            port.break_condition=False
        time.sleep(.025)
        stray=port.read(port.in_waiting)
        record(case='break',duration_ms=ms,received=stray.hex(),passed=not stray)
        passed=check('recovery_'+str(ms),bytes([0x5a,ms,0xc1])) and passed and not stray
    record(case='summary',passed=passed)
    raise SystemExit(0 if passed else 1)
