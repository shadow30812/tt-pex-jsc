"""Regenerate the game's offline captures from the adjacent PEX checkout."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PEX = HERE.parent
sys.path.insert(0, str(PEX / "playground"))
sys.path.insert(0, str(PEX / "sw/tests"))
import driver
import nec_ref


def changes(wave):
    return [[i, value] for i, value in enumerate(wave) if i == 0 or wave[i - 1] != value]


def capture(program, channels, result, step_us):
    return dict(program=program, samples=len(next(iter(channels.values()))),
                channels={name: changes(values) for name, values in channels.items()},
                result=result, stepUs=step_us)


def infrared():
    # The project's accelerated model bench takes one sample per 114 kHz engine tick.
    c = driver.Chip()
    name = "nec_tx"
    driver.install(c, 0, driver.pexasm.assemble(driver.firmware_text(name)),
                   CLKDIV_INT=1, TMR_RELOAD0=192 * 63)
    driver.owner(c, 14, 2)
    for word in (0xFF00, 0xBA45, 0):
        c.write_reg(driver.R.eng(0, "TXFIFO"), word)
    pad = [driver.uo(c.step(0, 0), 14) for _ in range(2 * 192 * 63)]
    env = nec_ref.demodulate(pad, 3)
    tick_us = 1e6 / (3 * nec_ref.CARRIER_HZ)
    frames = [nec_ref.decode_levels(frame, tick_us, tol=0.02)
              for frame in nec_ref.split_frames(env, 20 * 63)]
    assert frames == [("frame", 0, 0x45), ("repeat",)]
    return capture(name, {"IR envelope": env}, "NEC reference decoded command 0x45 at address 0x00, then a repeat.", tick_us)


def main():
    captures = {}
    for key, program, run, data, cycles in [
        ("spi", "spi_ctrl_m0", driver.run_spi, [0x96, 0x2D], 150),
        ("uart", "uart_tx", driver.run_uart_tx, [0x4B, 0x21], 275),
        ("i2c", "i2c_write", driver.run_i2c, [0xA0, 0x39], 300),
        ("led", "ws2812", driver.run_ws2812, [0x80, 0, 0xFF], 1200),
    ]:
        prog = driver.pexasm.assemble(driver.firmware_text(program))
        _, channels, result, passed = run(prog, data, cycles)
        if not passed:
            raise RuntimeError(result)
        captures[key] = capture(program, channels, result, driver.CLK_NS / 1000)
    captures["ir"] = infrared()
    (HERE / "captures.js").write_text("const captures = " + json.dumps(captures, indent=1) + ";\n")


if __name__ == "__main__":
    main()
