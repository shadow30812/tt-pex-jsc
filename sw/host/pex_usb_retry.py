"""Compile one cached address-zero response for a scheduled EP0 read."""
import pexasm
from bench.usb import data_packet, SYNC


def cached_read(payload):
    if len(payload) != 4:
        raise ValueError("expected four descriptor bytes")
    packet = bytes([SYNC]) + data_packet("DATA1", payload)
    code = [".program cached_read",
            ".config in_shift=right out_shift=right autopull=1 pull_thresh=16 jmp_pin=19"]
    # Only the second receive loop accepts an ACK. An early ACK cannot retire data.
    for label in ("first", "again"):
        report = "ack" if label == "again" else label
        code += [f"{label}: codec hunt", "in codec, 8", f"jmpf flag, {label}",
                 "mov osr, ><isr", "in codec, 16", f"jmpf flag, {report}",
                 "mov y, isr", "in codec, 8", f"jmpf flag, {label}_token", f"jmp {label}",
                 f"{label}_token: codec hunt", "ldx 0x10", "ldx 0", f"jmpf x!=y, {label}",
                 "out y, 8", "set x, 0", "ldx 0x69", f"jmpf x!=y, {label}", "jmp send"]
    code += ["ack: out y, 8", "set x, 0", "ldx 0xd2", "jmpf x!=y, again", "halt"]
    for i in range(0, len(packet), 2):
        code += [("send: " if not i else "") + f"ldx {packet[i+1]}", f"ldx {packet[i]}"]
        if not i:
            code.append("wait 0 event se0")
        code += ["mov osr, x", "out codec, 16"]
    code += ["codec eop", "wait 1 event txidle", "jmp again"]
    return pexasm.assemble("\n".join(code) + "\n")
