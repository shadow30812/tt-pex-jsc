"""Run external protocol decoders on the sampled PEX pads."""
from pathlib import Path
import subprocess
import sys

DECODERS = {
    "uart": "uart:tx=0:baudrate=1000000",
    "spi": "spi:clk=0:mosi=1:cs=2:miso=3",
    "i2c": "i2c:scl=0:sda=1",
    "usb": "usb_signalling:dp=0:dm=1:signalling=low-speed,usb_packet",
    "can": "can:can_rx=0:nominal_bitrate=1000000",
    "ws2812": "rgb_led_ws281x:din=0",
    "jtag": "jtag:tdi=0:tdo=1:tck=2:tms=3",
    "ps2": "ps2:clk=0:data=1",
    "onewire": "onewire_link:owr=0",
    "swd": "swd:swclk=1:swdio=0",
    "mdio": "mdio:mdc=1:mdio=0",
    "i2s": "i2s:sck=1:ws=2:sd=0",
    "lin": "uart:rx=0:baudrate=19200,lin",
    "dmx512": "dmx512:dmx=0",
    "cec": "cec:cec=0",
}

def decode(path, decoder, rate=48003072):
    command = ["sigrok-cli", "-i", str(path), "-I", f"binary:numchannels=8:samplerate={rate}",
               "-P", decoder]
    if path.stem == "spi":
        command.extend(["-A", "spi=mosi-data"])
    return subprocess.run(command, capture_output=True, text=True, check=True, timeout=60).stdout


# These are fixed transaction expectations, independent of the firmware and
# PEX Python decoders. Each label must occur in order as a complete annotation.
EXPECTED = {
    "uart": "50|45|58|21|00|FF|55|Stop bit",
    "spi": "A5|3C|00|FF|81",
    "i2c": "Address write: 50|ACK|Data write: 5A|ACK|Stop|Address write: 51|NACK|Stop",
    "usb": ("SETUP ADDR 0 EP 0|DATA0 [ 80 06 00 01 00 00 12 00 ]|PID: ACK|PID: IN|"
            "PID: NAK|PID: IN|DATA1 [ 12 01 10 01 00 00 00 08 ]|PID: ACK|PID: OUT|"
            "DATA1 [ ]|PID: ACK"),
    "can": ("Identifier: 291 (0x123)|Data byte 0: 0x50|Data byte 1: 0x45|"
            "Data byte 2: 0x58|CRC-15 sequence: 0x6292|End of frame|"
            "Identifier: 0 (0x0)|Data byte 0: 0x00|Data byte 1: 0xff|Data byte 2: 0x00"),
    "ws2812": "#ff0000|#00ff00|#0000ff|#3b36dd|#efca16|#ebc922|#ad4e27|#7ab882|RESET",
    "jtag": ("TEST-LOGIC-RESET|CAPTURE-DR|DR TDI: 01010101010101010101010101010101 (0x55555555), 32 bits|"
             "DR TDO: 01001011101000000000010001110111 (0x4ba00477), 32 bits"),
    "ps2": "Start bit|Data: 1c|Parity OK|Stop bit",
    "onewire": "Reset|Presence: true|" + "|".join("Bit: " + b for b in "0011001100100010"),
    "swd": "LINERESET|JTAG->SWD|LINERESET|IDCODE|OK|0x2ba01477",
    "mdio": "ST (Clause 22)|WRITE: A55A PHYAD: 03 REGAD: 05",
    "i2s": "Left channel: 00008123|Right channel: 00007ffe|Left channel: 000055aa|Right channel: 000000ff",
    "lin": "Break condition|Sync|ID: 12 Parity: 2 (ok)|Data: 0x34|Data: 0xAB|Checksum: 0x8D",
    "dmx512": "Break|MAB|Start code|0 / 0x0|Channel 1|18 / 0x12|Channel 2|231 / 0xe7",
    "cec": "0x44|ACK",
}


def check(name, result):
    # A LIN break deliberately holds the UART line low past the stop bit.
    # Check the stacked decoder, including sync, parity and checksum.
    if name == "lin":
        result = "\n".join(s for s in result.splitlines() if s.startswith("lin-"))
    lines = [s.partition(": ")[2] for s in result.splitlines()]
    for line in lines:
        if any(token in line.lower() for token in ("error", "invalid", "bad parity")):
            raise ValueError(f"{name}: {line}")
    # SPI requests MOSI data only, so every annotation is a payload byte.
    if name == "spi" and lines != EXPECTED[name].split("|"):
        raise ValueError(f"spi: unexpected MOSI sequence: {lines}")
    annotations = iter(lines)
    for label in EXPECTED[name].split("|"):
        if label not in annotations:
            raise ValueError(f"{name}: missing or out of order: {label}")


if __name__ == "__main__":
    if DECODERS.keys() != EXPECTED.keys():
        raise ValueError("Each decoder needs transaction expectations")
    for name, decoder in DECODERS.items():
        path = Path(sys.argv[1]) / (name + ".bin")
        # Archived captures predate rate sidecars and used a 20.832 ns period.
        hz = path.with_suffix(".hz")
        rate = int(hz.read_text()) if hz.exists() else 48_003_072
        result = decode(path, decoder, rate)
        path.with_suffix(".txt").write_text(result)
        check(name, result)
        print("PASS", name)
