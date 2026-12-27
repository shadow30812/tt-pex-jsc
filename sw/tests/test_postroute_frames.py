import pytest

from host.pex_dcc import packet
from host.pex_spdif import stereo


def test_all_dcc_commands():
    for address in range(1, 128):
        for command in range(0x40, 0x80):
            bits = ''.join(f'{word:016b}' for word in packet(address, command))
            assert bits == f'{"1"*16}0{address:08b}0{command:08b}0{address ^ command:08b}10000'
    assert packet(255, 0) == [0xffff, 0x7f80, 0x1ff0]
    for invalid in [(0, 0x41), (128, 0x41), (1, 0x80), (255, 1)]:
        with pytest.raises(ValueError):
            packet(*invalid)


def test_stereo_boundaries():
    for sample in [-8388608, -1, 0, 1, 8388607]:
        bits = sum(word << (i*16) for i, word in enumerate(stereo(sample, ~sample)))
        assert bits >> 56 == 0
        for expected in sample, ~sample:
            channel = bits & 0xfffffff
            assert channel.bit_count() % 2 == 0
            assert channel & 0x7ffffff == expected & 0xffffff
            bits >>= 28
    for invalid in [-8388609, 8388608]:
        with pytest.raises(ValueError):
            stereo(0, invalid)
