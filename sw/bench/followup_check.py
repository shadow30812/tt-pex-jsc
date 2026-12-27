"""Three further stock decoder checks, excluded from the blind score."""
from pathlib import Path
import sys
from bench.blind_check import verify, SPI

CHECKS = {
    "tdm_audio": ("tdm_audio:clock=1:frame=2:data=0:bps=16:channels=4",
                  ["Channel 1: 8001", "Channel 2: 7ffe", "Channel 3: 5555", "Channel 4: aaaa"]),
    "tlc5620": ("tlc5620:clk=1:data=0:load=2:ldac=3",
                ["DAC select: DACB", "Gain: x1", "DAC value: 90", *"01001011010",
                 "Falling edge on LOAD", "Setting DACB voltage to 1.16V"]),
    "nrf24l01": (SPI + ":cs=2,nrf24l01", ['Reg STATUS = "0E"', 'Cmd W_REGISTER: RF_CH = "2A"']),
}


if __name__ == "__main__":
    verify(Path(sys.argv[1]), CHECKS)
