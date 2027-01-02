"""Generate management frames with PYTHONPATH=sw python3 tally/build.py."""
import json
from pathlib import Path
import pexasm
from regs import pex_regs as R


def build():
    program = pexasm.assemble(Path(__file__).with_name('tally.pex').read_text())
    assert len(program.words) <= 64
    assert program.config["CLKDIV_INT"] == 25000 and not program.config.get("CLKDIV_FRAC", 0)
    frames = [b'\x80\0' + b''.join(w.to_bytes(2, 'big') for w in program.words)]

    def write(addr, value):
        frames.append(bytes([64, addr, value >> 8, value & 255]))

    for k, v in program.config.items():
        write(R.eng(0, getattr(R, 'E_' + k)), v)
    write(R.PIN_OD, 1)
    write(R.PIN_INV_LO, 1)
    write(R.PIN_OWNER0, 2)
    write(R.CTRL, 1)
    write(R.eng(0, R.E_DBG), 0)
    return [f.hex() for f in frames]


if __name__ == '__main__':
    print(json.dumps(build(), indent=2))
