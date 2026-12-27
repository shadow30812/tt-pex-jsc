"""Check line coding and elapsed cycles at the pads, including idle."""
import cocotb
from bench.rtl_field import output, now


@cocotb.test(timeout_time=2, timeout_unit="ms")
@cocotb.parametrize(command=[0x1c21, 0x1421])
async def mil1553(dut, command):
    parity = 1 ^ (command.bit_count() & 1)
    edges = await output(dut, "mil1553", 2, 5, [command, parity << 15], 2400)
    start = edges[0][0]
    assert edges[0][1] == 1 and edges[1] == (start+75, 2), edges
    assert edges[-1] == (start+1000, 0), edges
    assert all((t-start) % 25 == 0 for t, _ in edges)
    def sample(tick):
        return [v for t, v in edges if t <= start+tick][-1]
    assert [sample(i*25) for i in range(6)] == [1]*3 + [2]*3
    word = 0
    for i in range(17):
        t = 150 + 50*i
        pair = sample(t), sample(t+25)
        assert pair in ((1, 2), (2, 1))
        word = (word << 1) | (pair[0] == 1)
    assert word >> 1 == command and word.bit_count() % 2 == 1
    assert now() - edges[-1][0] >= 200


@cocotb.test(timeout_time=2, timeout_unit="ms")
@cocotb.parametrize(data=[0x0000, 0xFFFF, 0x2395, 0x514d])
async def mfm(dut, data):
    edges = await output(dut, "mfm", 1, 10, [data], 5000)
    assert edges[0][1] == 1
    falls = [t for t, v in edges if not v]
    assert all((t+10, 1) in edges for t in falls)
    start = edges[0][0] + 60
    assert all(0 <= t-start < 3200 and (t-start)%100 == 0 for t in falls), edges
    word = 0
    for i in range(16):
        t = start + 200*i
        bit = t+100 in falls
        assert (t in falls) == (not (word & 1 or bit))
        word = (word << 1) | bit
    assert word == data
