"""Check the compiler's input boundaries and all possible payload lengths."""
import pytest
from host.pex_eth import compile_packet
from host.pex_packets import DST, SRC, examples


def test_packet_budget():
    for size in range(55):
        programs, fifo = compile_packet(DST, SRC, 0x88B6, bytes(range(size)))
        assert len(fifo) == 4 and max(len(p.words) for p in programs) <= 64
    for args in examples().values():
        compile_packet(*args)


def test_invalid_packet():
    for args in [(DST, SRC, 0x8800, bytes(55)), (DST, SRC, 0x500, b""),
                 (DST, b"\xff"*6, 0x800, b""), (DST[:-1], SRC, 0x800, b"")]:
        with pytest.raises(ValueError):
            compile_packet(*args)
