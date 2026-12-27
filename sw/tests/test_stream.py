import pytest
from bench.stream_pins import check
from helpers import firmware, install, owner
from host.pex_stream import STREAMS, words, modbus, dynamixel_ping, crsf_battery
from pexsim import Chip, regs as R


@pytest.mark.parametrize("name", STREAMS)
def test_stream(name):
    rate, levels = STREAMS[name]
    queue = words(levels)
    chip = Chip()
    install(chip, 0, firmware("pin_stream"), CLKDIV_INT=4)
    owner(chip, 0, 2)
    edges = []
    last = 1
    for cycle in range(16*(len(levels)+24)):
        if queue and len(chip.engines[0].txfifo) < 4:
            chip.write_reg(R.eng(0, "TXFIFO"), queue.pop(0))
        pins = chip.step(0, 255)
        level = (pins["uio_out"] | ~pins["uio_oe"]) & 1
        if level != last:
            edges.append((cycle, level))
            last = level
    assert not queue and not chip.engines[0].trapped
    check(name, edges, rate*16, cycle)
    with pytest.raises(AssertionError):
        check(name, edges[:-1], rate*16, cycle)


def test_invalid_fields():
    with pytest.raises(ValueError):
        modbus(1, 65535, 2)
    with pytest.raises(ValueError):
        dynamixel_ping(254)
    with pytest.raises(ValueError):
        crsf_battery(50, 50, 50, 101)
    with pytest.raises(ValueError):
        words([2])
