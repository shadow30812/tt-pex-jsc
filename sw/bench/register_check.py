"""Independent decoding of observed SCL/SDA. Check exact bus event order."""
from pathlib import Path
import sys
from bench.sigrok_check import decode

# Stock sigrok labels, separate from the simulated target.
DEVICES = {
    "lm75": ["Temperature: 25.5 °C"],
    "ds1307": ["Read date/time: Sunday, 27.12.2026 12:34:56"],
    "rtc8564": ["Read date/time: 27.12.26 12:34:56"],
    "eeprom24xx": ["Sequential random read (addr=24, 8 bytes): 50 45 58 21 00 AA 55 FF"],
    "tca6408a": ["State of inputs: A5"],
    "mxc6225xu": ["XOUT: 18", "YOUT: 251"],
    "nunchuk": ["Analog stick: 129/100, accelerometer: 512/547/563, Z: not pressed, C: not pressed"],
}
READS = {
    "lm75": ("48", None, "1980"),
    "ds1307": ("68", "00", "56341201271226"),
    "rtc8564": ("51", "02", "56341227001226"),
    "eeprom24xx": ("50", "24", "5045582100AA55FF"),
    "tca6408a": ("20", "00", "A5"),
    "mxc6225xu": ("15", "00", "12FB"),
    "nunchuk": ("52", None, "816480888CF3"),
    "smbus": ("5A", "07", "983AE9"),
    "bad_pec": ("5A", "07", "983AE8"),
    "absent": ("48", "00", ""),
}


def verify(folder):
    for name, (addr, pointer, data) in READS.items():
        decoder = "i2c:scl=0:sda=1" + ("," + name if name in DEVICES else "")
        path = folder / (name + ".bin")
        text = decode(path, decoder, 50_000_000)
        path.with_suffix(".txt").write_text(text)
        bus = [s.partition(": ")[2] for s in text.splitlines() if s.startswith("i2c-")]
        bus = [s for s in bus if s not in {"0", "1", "Write", "Read"}]
        expected = ["Start"]
        if pointer is not None:
            expected += ["Address write: " + addr]
            if data:
                expected += ["ACK", "Data write: " + pointer, "ACK", "Start repeat"]
        if data:
            expected += ["Address read: " + addr, "ACK"]
            for b in bytes.fromhex(data):
                expected += [f"Data read: {b:02X}", "ACK"]
            expected.pop()
        expected += ["NACK", "Stop"]
        if bus != expected:
            raise ValueError(f"{name}: got {bus}, expected {expected}")
        labels = (s.partition(": ")[2] for s in text.splitlines() if s.startswith(name + "-"))
        for label in DEVICES.get(name, []):
            if label not in labels:
                raise ValueError(f"{name}: missing {label}")
        print("PASS", name)


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
