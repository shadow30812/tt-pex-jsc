"""pex_host_spi through tb_host_spi: every command, aborted frames, errors, SCK speeds."""
import cocotb
from cocotb.triggers import RisingEdge, ReadOnly

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))   # test/ (spi_host)
from common import rng_for, start  # noqa: E402
from spi_host import SpiHost  # noqa: E402


def errbit(status):
    return (status >> 2) & 1


async def setup(dut, half_ns=80):
    dut.halted.value = 0b11
    dut.rx_push.value = 0
    dut.rx_din.value = 0
    dut.tx_pop.value = 0
    await start(dut)
    return SpiHost(dut, half_ns=half_ns)


@cocotb.test()
async def status_and_registers(dut):
    rng = rng_for(dut)
    h = await setup(dut)
    st = await h.status()
    assert st >> 4 == 0b1010, hex(st)            # signature
    assert st & 1 == 1                            # st_irq tied high in the bench
    assert (st >> 1) & 1 == 1                     # any engine halted
    vals = [rng.randrange(1 << 16) for _ in range(6)]
    await h.write(0x20, vals)
    st, back = await h.read(0x20, 6)
    assert back == vals, (back, vals)
    assert errbit(st) == 0
    # wrap-around of the 8-bit address
    await h.write(0xFF, [0x1234, 0x5678])
    _, back = await h.read(0xFF, 2)
    assert back == [0x1234, 0x5678]


@cocotb.test()
async def aborted_write_changes_nothing(dut):
    h = await setup(dut)
    await h.write(0x30, [0xAAAA, 0xBBBB])
    # second word cut after its 12th bit: first word lands, second must not
    await h.frame([0x40, 0x30, 0x11, 0x11, 0x22, 0x22], abort_after_bits=8 * 4 + 12)
    _, back = await h.read(0x30, 2)
    assert back == [0x1111, 0xBBBB], [hex(b) for b in back]


@cocotb.test()
async def program_load(dut):
    rng = rng_for(dut)
    h = await setup(dut)
    words = [rng.randrange(1 << 16) for _ in range(10)]
    await h.prog(1, 5, words)
    for i, w in enumerate(words):
        assert int(dut.prog1[5 + i].value) == w
    assert errbit(await h.status()) == 0
    dut.halted.value = 0b10                       # engine 0 running: load refused
    await h.prog(0, 0, [0xDEAD])
    assert errbit(await h.status()) == 1
    assert errbit(await h.status()) == 0          # err clears after a clean frame
    await h.frame([0xB0, 0])                      # engine 3 does not exist
    assert errbit(await h.status()) == 1


@cocotb.test()
async def fifo_commands(dut):
    rng = rng_for(dut)
    h = await setup(dut)
    words = [rng.randrange(1 << 16) for _ in range(5)]
    await h.fifo_tx(1, words)                     # 5 words into a 4-deep FIFO
    assert errbit(await h.status()) == 1
    got = []
    for _ in range(4):
        await RisingEdge(dut.clk)
        await ReadOnly()
        got.append(int(str(dut.tx_dout.value)[:16], 2))   # engine 1 half; engine 0 half is X
        await RisingEdge(dut.clk)
        dut.tx_pop.value = 0b10
        await RisingEdge(dut.clk)
        dut.tx_pop.value = 0
    assert got == words[:4], (got, words)
    # RX: bench pushes 3 words, host reads level then 4 words (last one underflows)
    rx = [rng.randrange(1 << 16) for _ in range(3)]
    for w in rx:
        await RisingEdge(dut.clk)
        dut.rx_din.value, dut.rx_push.value = w, 0b01
    await RisingEdge(dut.clk)
    dut.rx_push.value = 0
    st, level, back = await h.fifo_rx(0, 4)
    assert level == 3, level
    assert back == rx + [0], (back, rx)
    assert errbit(await h.status()) == 1


@cocotb.test()
async def fifo_rx_pops_only_words_read(dut):
    """regs.yaml fifo_rx: a frame of n words pops exactly n. Read 4 words as frames of 1, 2
    and 1 word: every word comes back once, in order. (The bridge used to pop one extra word
    at the end of each frame, which lost a byte in test_pairs.uart_full with SEED=9.)"""
    rng = rng_for(dut)
    h = await setup(dut)
    rx = [rng.randrange(1 << 16) for _ in range(4)]
    for w in rx:
        await RisingEdge(dut.clk)
        dut.rx_din.value, dut.rx_push.value = w, 0b01
    await RisingEdge(dut.clk)
    dut.rx_push.value = 0
    got = []
    for n in (1, 2, 1):
        st, level, back = await h.fifo_rx(0, n)
        assert level == 4 - len(got), (level, got)
        got += back
    assert got == rx, (got, rx)
    assert errbit(await h.status()) == 0
    st, level, back = await h.fifo_rx(0, 1)          # now empty: 0 and err
    assert level == 0 and back == [0]
    assert errbit(await h.status()) == 1


@cocotb.test()
async def bad_command(dut):
    h = await setup(dut)
    await h.frame([0x01, 0x00, 0x00])
    assert errbit(await h.status()) == 1


@cocotb.test()
async def sck_speeds(dut):
    """fclk/8 is the specified maximum (isa.md D14); also slower and odd ratios."""
    rng = rng_for(dut)
    h = await setup(dut)
    for half in (80, 90, 100, 130, 200, 333):
        h.half = half
        h.phase = rng.randrange(1, 19)
        vals = [rng.randrange(1 << 16) for _ in range(4)]
        a = rng.randrange(0, 250)
        await h.write(a, vals)
        _, back = await h.read(a, 4)
        assert back == vals, (half, back, vals)
