"""pex_clkdiv against the isa.md section 3 algorithm, including en-hold and restart."""
import cocotb

from common import cycle, rng_for, settle, start


class RefDiv:
    def __init__(self):
        self.cnt = 0
        self.acc = 0

    def step(self, en, restart, div_int, frac):
        tick = en and self.cnt == 0
        if restart:
            self.cnt, self.acc = 0, 0
        elif en:
            if self.cnt == 0:
                s = self.acc + frac
                self.acc = s & 0xFF
                self.cnt = max(div_int, 1) - 1 + (s >> 8)
            else:
                self.cnt -= 1
        return tick


@cocotb.test()
async def clkdiv_random(dut):
    rng = rng_for(dut)
    ref = RefDiv()
    dut.en.value = 0
    dut.restart.value = 0
    dut.div_int.value = 1
    dut.div_frac.value = 0
    await start(dut)
    settings = [(1, 0), (2, 0), (0, 0), (3, 128), (108, 128), (1, 255), (5, 1)]
    settings += [(rng.randrange(1, 20), rng.randrange(256)) for _ in range(20)]
    for div_int, frac in settings:
        for n in range(600):
            await cycle(dut)
            if n == 0:
                dut.div_int.value, dut.div_frac.value = div_int, frac
            en = rng.random() > 0.05
            restart = rng.random() < 0.01
            dut.en.value, dut.restart.value = en, restart
            await settle()
            exp = ref.step(en, restart, div_int, frac)
            assert bool(dut.tick.value) == exp, (div_int, frac, n)
        # spacing property with en=1 and no restarts (F-DIV-1, simulation form)
        await cycle(dut)
        dut.en.value, dut.restart.value = 1, 1
        ref.step(True, True, div_int, frac)
        times = []
        for n in range(2000):
            await cycle(dut)
            dut.restart.value = 0
            await settle()
            if ref.step(True, False, div_int, frac):
                times.append(n)
            assert bool(dut.tick.value) == (times[-1:] == [n]), (div_int, frac, n)
        gaps = {b - a for a, b in zip(times, times[1:])}
        d = max(div_int, 1)
        assert gaps <= {d, d + 1}, (div_int, frac, gaps)
        if frac == 0:
            assert gaps == {d}
