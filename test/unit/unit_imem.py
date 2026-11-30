"""pex_imem against a Python reference: random writes and reads, rdata checked every cycle.

rdata in cycle c+1 is mem[raddr] as of cycle c. In a write cycle the SRAM (single port)
cannot read, so rdata keeps its previous value; the FF array reads mem[raddr] before
the write. Words never written are X in both and are not checked.
"""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from common import rng_for


@cocotb.test()
async def imem_random(dut):
    rng = rng_for(dut)
    depth = int(dut.DEPTH.value)
    v = dut.IMPL.value                  # bytes, or a 32-bit LogicArray holding the ASCII
    impl = v.decode() if isinstance(v, bytes) else int(v).to_bytes(4, "big").decode(errors="ignore")
    sram = "SRAM" in impl
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.we.value = 0
    dut.raddr.value = dut.waddr.value = dut.wdata.value = 0
    mem = {}
    expect = None                       # rdata expected after the coming edge
    checked = held = 0
    await RisingEdge(dut.clk)
    for n in range(6000):
        await FallingEdge(dut.clk)      # inputs change mid-cycle, sampled at the next edge
        # phase 1 (write-heavy) fills the memory, phase 2 mixes reads and writes
        we = rng.random() < (0.7 if n < 600 else 0.15)
        raddr, waddr, wdata = rng.randrange(depth), rng.randrange(depth), rng.randrange(1 << 16)
        if rng.random() < 0.3:
            waddr = raddr               # write the word being read in the same cycle
        dut.we.value, dut.raddr.value, dut.waddr.value, dut.wdata.value = we, raddr, waddr, wdata
        if we and sram:
            nxt = expect                # SRAM: no read in a write cycle, output holds
            held += 1
        else:
            nxt = mem.get(raddr)        # read before this cycle's write lands
        if we:
            mem[waddr] = wdata
        await RisingEdge(dut.clk)
        await ReadOnly()
        expect = nxt
        if expect is not None:
            assert int(dut.rdata.value) == expect, f"cycle {n}: rdata {int(dut.rdata.value):#06x} expected {expect:#06x}"
            checked += 1
    dut._log.info(f"{'SRAM' if sram else 'FF'} depth {depth}: {checked} reads checked, {held} write-cycle holds")
    assert checked > 4000
