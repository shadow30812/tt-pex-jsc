"""pex_csr (generated) against regs.yaml via sw/regs/pex_regs.py: reset values, stored
masks, w1s pulses, external strobes and the read mux, with random accesses."""
import sys
import pathlib

import cocotb

from common import cycle, rng_for, settle, start

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "sw" / "regs"))
import pex_regs as R  # noqa: E402

N_ENG = 2


def addr_of(name, e=None):
    if e is None:
        return getattr(R, name)
    return R.eng(e, getattr(R, "E_" + name))


@cocotb.test()
async def csr_random(dut):
    rng = rng_for(dut)
    dut.wr_en.value = 0
    dut.rd_en.value = 0
    dut.wr_addr.value = 0
    dut.rd_addr.value = 0
    dut.wr_data.value = 0
    # external read values: a distinct pattern per register
    ext = {}
    for name in R.GLOBAL:
        if name not in R.STORAGE:
            ext[(name, None)] = rng.randrange(1 << 16)
            getattr(dut, f"x_{name}_rd").value = ext[(name, None)]
    for name in R.ENGINE:
        if name not in R.STORAGE:
            v = 0
            for e in range(N_ENG):
                ext[(name, e)] = rng.randrange(1 << 16)
                v |= ext[(name, e)] << (16 * e)
            getattr(dut, f"ex_{name}_rd").value = v
    await start(dut)
    model = {}
    for name in R.GLOBAL:
        if name in R.STORAGE:
            model[(name, None)] = R.RESET[name]
    for name in R.ENGINE:
        if name in R.STORAGE:
            for e in range(N_ENG):
                model[(name, e)] = R.RESET[name]
    targets = [(n, None) for n in R.GLOBAL] + [(n, e) for n in R.ENGINE for e in range(N_ENG)]
    for n in range(3000):
        await cycle(dut)
        wname, we = rng.choice(targets)
        rname, re_ = rng.choice(targets)
        do_w, do_r = rng.random() < 0.5, rng.random() < 0.5
        wdata = rng.randrange(1 << 16)
        dut.wr_en.value, dut.wr_addr.value, dut.wr_data.value = do_w, addr_of(wname, we), wdata
        dut.rd_en.value, dut.rd_addr.value = do_r, addr_of(rname, re_)
        await settle()
        # read mux (combinational: shows state before this cycle's write)
        exp = model.get((rname, re_), ext.get((rname, re_)))
        assert int(dut.rd_data.value) == exp, (n, rname, re_, hex(int(dut.rd_data.value)), hex(exp))
        # strobes for external registers
        for (name, e), _ in ext.items():
            sig_we = getattr(dut, f"x_{name}_we" if e is None else f"ex_{name}_we")
            sig_re = getattr(dut, f"x_{name}_re" if e is None else f"ex_{name}_re")
            wv = int(sig_we.value) if e is None else (int(sig_we.value) >> e) & 1
            rv = int(sig_re.value) if e is None else (int(sig_re.value) >> e) & 1
            assert wv == int(do_w and (wname, we) == (name, e)), (n, name, e, "we")
            assert rv == int(do_r and (rname, re_) == (name, e)), (n, name, e, "re")
        # storage outputs
        for (name, e), v in model.items():
            sig = getattr(dut, f"r_{name}" if e is None else f"e_{name}")
            got = int(sig.value) if e is None else (int(sig.value) >> (16 * e)) & 0xFFFF
            assert got == v, (n, name, e, hex(got), hex(v))
        if do_w and (wname, we) in model:
            model[(wname, we)] = wdata & R.STORED_MASK[wname]
        # w1s pulses: combinational, in the cycle of the write (same edge as the write)
        pend = (wname, we, wdata) if do_w else None
        for (reg, fld), (lsb, width) in R.W1S.items():
            if reg not in R.GLOBAL:
                sig = getattr(dut, f"ep_{reg}_{fld}")
                for e in range(N_ENG):
                    expv = int(bool(pend and pend[0] == reg and pend[1] == e and
                                    (pend[2] >> lsb) & ((1 << width) - 1)))
                    assert (int(sig.value) >> e) & 1 == expv, (n, reg, fld, e)
            else:
                sig = getattr(dut, f"p_{reg}_{fld}")
                expv = ((pend[2] >> lsb) & ((1 << width) - 1)) if pend and pend[0] == reg else 0
                assert int(sig.value) == expv, (n, reg, fld)
        await cycle(dut)
        dut.wr_en.value = 0
        dut.rd_en.value = 0
        await settle()
