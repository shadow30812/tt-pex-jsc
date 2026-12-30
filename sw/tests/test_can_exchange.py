"""The post-stuffing limit depends on the response bits, not just its DLC."""
import pytest

from can_ref import wire_bits
from host.pex_can_exchange import images
from host.pex_can_contender import stuffed_frame


def test_exact_response_capacity():
    for ident, payload, length in [(0, b'\x01', 48), (16, b'\xee', 49)]:
        raw, _ = stuffed_frame(ident, payload)
        assert len(raw) == length
        assert list(map(int, raw)) == wire_bits(ident, payload)[:-10]
    a, b = images(0, b'\x01')
    assert [len(a.words), len(b.words)] == [64, 63]
    assert b.config['CDC_BITP'] == 800
    with pytest.raises(ValueError, match='49 bits'):
        images(16, b'\xee')


@pytest.mark.parametrize('ident,payload', [(-1, b''), (2048, b''), (True, b''),
                                           (1, [0]), (1, b'12'), (1, bytes(9))])
def test_reject_invalid_or_oversize_response(ident, payload):
    with pytest.raises(ValueError):
        images(ident, payload)
