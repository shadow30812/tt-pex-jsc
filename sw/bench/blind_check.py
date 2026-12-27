"""Verify the committed quicknet selection and the stock decoder output."""
from pathlib import Path
import json
import sys

from bench.sigrok_check import decode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/blind"))
from draw import draw

SPI = "spi:clk=1:mosi=0:miso=3"
CHECKS = {
    "rgb_led_spi": (SPI + ",rgb_led_spi", ["#123456", "#abcdef"]),
    "avr_isp": (SPI + ":cs=2,avr_isp", ["Programming enable"]),
    "cc1101": (SPI + ":cs=2,cc1101", ["Write: FREQ2 (0D) = 21"]),
}


def verify(folder, checks):
    for name, (decoder, expected) in checks.items():
        path = folder / (name + ".bin")
        text = decode(path, decoder, 50_000_000)
        path.with_suffix(".txt").write_text(text)
        lines = [line.partition(": ")[2] for line in text.splitlines() if line.startswith(name + "-")]
        if name == "cc1101":
            lines = [line for line in lines if not line.startswith("Status = ")]
        if lines != expected:
            raise ValueError(f"{name}: expected {expected}, got {lines}")
        print("PASS", name, lines)


if __name__ == "__main__":
    digest, names = draw(json.loads((ROOT / "tools/blind/round.json").read_text()))
    if names != list(CHECKS):
        raise ValueError(f"unexpected selection {names}")
    print(digest, names)
    verify(Path(sys.argv[1]), CHECKS)
