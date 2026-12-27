import pytest

from host.register_read import pec, request, smbus_word, unpack


def test_word():
    assert request(0x5a, 7, 3) == [1, 0xb407, 0xb505]
    assert request(0x48, None, 2) == [0, 0x9102]
    assert pec(b'123456789') == 0xf4
    assert smbus_word(0x5a, 7, bytes.fromhex('983ae9')) == 15000
    for value in ('983ae8', '983a', '983ae900'):
        with pytest.raises(ValueError):
            smbus_word(0x5a, 7, bytes.fromhex(value))


@pytest.mark.parametrize('count', range(1, 9))
def test_lengths(count):
    data = bytes(range(1, count + 1))
    words = [int.from_bytes(data[i:i+2], 'big') for i in range(0, count, 2)]
    assert unpack(words, count) == data
    assert request(8, 255, count)[-1] == 0x1100 + 2*(count-1) + count%2
    with pytest.raises(ValueError):
        unpack(words[:-1], count)


@pytest.mark.parametrize('args', [(7, 0, 1), (120, 0, 1), (8, -1, 2),
                                  (8, 256, 2), (8, None, 0), (8, None, 9)])
def test_bad_request(args):
    with pytest.raises(ValueError):
        request(*args)
