"""Decode measured G0 transitions from four host-framed streams at 50 MHz."""
from pathlib import Path
import sys
from bench.sigrok_check import decode

CHECKS = {
    "midi": ("uart:rx=0:baudrate=31250,midi",
             ["Channel 1: control change 'channel volume MSB (formerly main volume)' (param = 0x40)"]),
    "modbus": ("uart:tx=0:baudrate=19200:stop_bits=2.0,modbus",
               ["Slave ID: 1", "Function 3: Read Holding Registers", "Start at address 0x0 / 30001",
                "Read 10 units of data", "CRC correct"]),
    "dali": ("dali:dali=0", ["Raw data: FE", "Raw data: 80", "BROADCAST", "Arc Power Level: 128"]),
    "rc5": ("ir_rc5:ir=0", ["Startbit1: 1", "Startbit2: 1", "Togglebit: 1",
                            "Address: 5 (Video cassette recorder 1)", "Command: 17 (Unknown)"]),
}


def verify(folder):
    for name, (decoder, expected) in CHECKS.items():
        path = folder / (name + ".bin")
        text = decode(path, decoder, 50_000_000)
        path.with_suffix(".txt").write_text(text)
        annotations = (line.partition(": ")[2] for line in text.splitlines())
        for label in expected:
            if label not in annotations:
                raise ValueError(f"{name}: missing or out of order: {label}")
        print("PASS", name)


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
