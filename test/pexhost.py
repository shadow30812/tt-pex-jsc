"""Host-side driver for PEX over the SPI bridge, used by the cocotb tests.

It mirrors what the demo-board firmware does (docs/regs.yaml):
configure an engine, load its program, give it pins, enable it, move FIFO data."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "sw" / "regs"))
import pex_regs as R  # noqa: E402

from spi_host import SpiHost  # noqa: E402
from chip_timing import CLK_NS  # noqa: E402


class Pex:
    def __init__(self, dut, half_ns=int(4 * CLK_NS) + 1):  # fclk/8 limit, with drifting phase
        self.spi = SpiHost(dut, half_ns=half_ns)
        self.dut = dut

    async def write(self, addr, *words):
        await self.spi.write(addr, list(words))

    async def read(self, addr, n=1):
        status, words = await self.spi.read(addr, n)
        return words if n > 1 else words[0]

    async def ewrite(self, e, name, value):
        await self.write(R.eng(e, getattr(R, "E_" + name)), value)

    async def eread(self, e, name):
        return await self.read(R.eng(e, getattr(R, "E_" + name)))

    async def set_owner(self, pin, code):
        """PIN_OWNER code: 0 nobody, 1 host GPIO, 2 + e engine e."""
        reg = R.PIN_OWNER0 + pin // 5
        cur = await self.read(reg)
        sh = 3 * (pin % 5)
        await self.write(reg, (cur & ~(7 << sh)) | (code << sh))

    async def load(self, e, words, start=0):
        await self.spi.prog(e, start, list(words))

    async def configure(self, e, cfg):
        """cfg: dict register name (engine block) -> value."""
        for name, value in cfg.items():
            await self.ewrite(e, name, value)

    async def enable(self, mask):
        ctrl = await self.read(R.CTRL)
        await self.write(R.CTRL, (ctrl & ~0xF) | mask)

    async def run(self, e):
        await self.ewrite(e, "DBG", 0)            # clear DBG.halt

    async def push(self, e, words):
        return await self.spi.fifo_tx(e, list(words))

    async def send(self, e, words, depth=4):
        """Flow-controlled push: wait for TX FIFO space (FIFO_STAT.tx_level) before each word."""
        for w in words:
            while (await self.eread(e, "FIFO_STAT")) & 0xF >= depth:
                pass
            await self.push(e, [w])

    async def pop(self, e, n):
        status, level, words = await self.spi.fifo_rx(e, n)
        return level, words
