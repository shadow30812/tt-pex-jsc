"""pex_pins against a Python reference of isa.md section 10 (owners, inversion, open drain,
output register, loopback, 2-flop synchronizers, glitch filters), every cycle."""
import cocotb

from common import cycle, rng_for, settle, start

N_ENG = 2
FLEN = {1: 2, 2: 3, 3: 7}


class RefPins:
    def __init__(self):
        self.val_q = 0
        self.uio_out_q = 0
        self.uio_oe_q = 0
        self.s1 = 0
        self.s2 = 0
        self.fq = 0
        self.fcnt = [0] * 24

    def outputs(self, cfg):
        pin_in = 0
        for p in range(24):
            code = (cfg["filt"] >> (2 * p)) & 3
            src = self.fq if code else self.s2
            pin_in |= ((src >> p) & 1) << p
        return dict(uo_pins=(self.val_q >> 13) & 0x3F, uio_out=self.uio_out_q,
                    uio_oe=self.uio_oe_q, gpio_in=self.s2, pin_in=pin_in)

    def step(self, cfg, ins):
        val, dirv, owned = 0, 0, 0
        for p in range(24):
            o = (cfg["owner"] >> (3 * p)) & 7
            if o == 1:
                v, d, w = (cfg["gpio_out"] >> p) & 1, (cfg["gpio_oe"] >> p) & 1, 1
            elif 2 <= o < 2 + N_ENG:
                e = o - 2
                v, d, w = (ins["eng_out"] >> (24 * e + p)) & 1, (ins["eng_dir"] >> (24 * e + p)) & 1, 1
            else:
                v, d, w = 0, 0, 0
            if w:
                v ^= (cfg["inv"] >> p) & 1
            val |= v << p
            dirv |= d << p
            owned |= w << p
        raw = 0
        for p in range(8):
            if cfg["loopback"]:
                r = ((self.uio_out_q >> p) & 1) if (self.uio_oe_q >> p) & 1 else 1
            else:
                r = (ins["uio_in"] >> p) & 1
            raw |= r << p
        for p in range(5):
            r = ((self.val_q >> (14 + p)) & 1) if cfg["loopback"] else (ins["ui_pins"] >> p) & 1
            raw |= r << (8 + p)
        raw |= self.val_q & (((1 << 11) - 1) << 13)
        # filter (uses current s2)
        fq = self.fq
        for p in range(24):
            code = (cfg["filt"] >> (2 * p)) & 3
            s, f = (self.s2 >> p) & 1, (self.fq >> p) & 1
            if code == 0 or s == f:
                fq = (fq & ~(1 << p)) | (s << p)
                self.fcnt[p] = 0
            elif self.fcnt[p] + 1 >= FLEN[code]:
                fq = (fq & ~(1 << p)) | (s << p)
                self.fcnt[p] = 0
            else:
                self.fcnt[p] += 1
        self.fq = fq
        uo, oe = 0, 0
        for p in range(8):
            v, d = (val >> p) & 1, (dirv >> p) & 1
            if not (owned >> p) & 1:
                o_, e_ = 0, 0
            elif (cfg["od"] >> p) & 1:
                o_, e_ = 0, 1 - v
            else:
                o_, e_ = v, d
            uo |= o_ << p
            oe |= e_ << p
        self.uio_out_q, self.uio_oe_q, self.val_q = uo, oe, val
        self.s2, self.s1 = self.s1, raw


def rand_cfg(rng):
    owner = 0
    for p in range(24):
        owner |= rng.choice([0, 1, 2, 3, 2, 3, 4, 7]) << (3 * p)
    filt = 0
    for p in range(24):
        filt |= (rng.choice([0, 0, 1, 2, 3])) << (2 * p)
    return dict(owner=owner, od=rng.randrange(256), inv=rng.randrange(1 << 24), filt=filt,
                gpio_out=rng.randrange(1 << 24), gpio_oe=rng.randrange(1 << 24),
                loopback=int(rng.random() < 0.3))


def drive_cfg(dut, cfg):
    for k, v in cfg.items():
        getattr(dut, k).value = v


@cocotb.test()
async def pins_random(dut):
    rng = rng_for(dut)
    ref = RefPins()
    cfg = dict(owner=0, od=0, inv=0, filt=0, gpio_out=0, gpio_oe=0, loopback=0)
    drive_cfg(dut, cfg)
    ins = dict(eng_out=0, eng_dir=0, ui_pins=0, uio_in=0)
    for k, v in ins.items():
        getattr(dut, k).value = v
    await start(dut)
    seen_od_low = 0
    for n in range(6000):
        await cycle(dut)
        if rng.random() < 0.01:
            cfg = rand_cfg(rng)
            drive_cfg(dut, cfg)
        # slow-moving inputs with occasional 1-cycle glitches, to exercise the filters
        if rng.random() < 0.2:
            ins["ui_pins"] ^= 1 << rng.randrange(5)
        if rng.random() < 0.2:
            ins["uio_in"] ^= 1 << rng.randrange(8)
        if rng.random() < 0.3:
            ins["eng_out"] = rng.randrange(1 << (24 * N_ENG))
            ins["eng_dir"] = rng.randrange(1 << (24 * N_ENG))
        for k, v in ins.items():
            getattr(dut, k).value = v
        await settle()
        exp = ref.outputs(cfg)
        for k, v in exp.items():
            assert int(getattr(dut, k).value) == v, (n, k, hex(int(getattr(dut, k).value)), hex(v))
        seen_od_low += any(((cfg["od"] >> p) & 1) and ((exp["uio_oe"] >> p) & 1) for p in range(8))
        ref.step(cfg, ins)
    assert seen_od_low > 0

