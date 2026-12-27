"""External interpretation of the 50 MHz peripheral captures."""
from pathlib import Path
import sys
from bench.sigrok_check import decode

SPI = "spi:clk=1:mosi=0:cs=2:miso=3,"
CHECKS = {
    # The NES decoder labels the first serial bit as A (its most significant bit).
    "nes_pad": ("spi:clk=1:miso=3,nes_gamepad", ["A + Start + South + West"]),
    "microwire": ("microwire:cs=2:sk=1:si=0:so=3,eeprom93xx:addresssize=6",
                  ["Read word", "Address: 0x0025", "Data: 0xa35c"]),
    "max7219": ("spi:clk=1:mosi=0:cs=2,max7219", ["Intensity: 7"]),
    "sd_idle": (SPI + "sdcard_spi",
                ["Command: CMD0 (GO_IDLE_STATE)", "CRC7: 0x4a", "R1: 0x01", "Card is in idle state"]),
    "flash_id": (SPI + "spiflash:chip=winbond_w25q80dv",
                 ["Command: Read identification (RDID)", "Manufacturer ID: 0xef",
                  "Memory type: 0x40", "Device ID: 0x14"]),
}


def verify(folder):
    for name, (decoder, expected) in CHECKS.items():
        path = folder / (name + ".bin")
        result = decode(path, decoder, 50000000)
        path.with_suffix(".txt").write_text(result)
        annotations = (line.partition(": ")[2] for line in result.splitlines())
        for label in expected:
            if label not in annotations:
                raise ValueError(f"{name}: missing or out of order: {label}")
        print("PASS", name)


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
