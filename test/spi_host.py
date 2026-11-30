"""SPI mode-0 host bus-functional model for the PEX host interface (regs.yaml host_spi).

The SCK edges are deliberately not aligned to the core clock (phase offset), so the
synchronizers in pex_host_spi see realistic asynchronous inputs."""
from cocotb.triggers import Lock, Timer


class SpiHost:
    def __init__(self, dut, half_ns=80, phase_ns=7):
        self.dut = dut
        self.half = half_ns
        self.phase = phase_ns
        self.lock = Lock()       # one frame at a time when several coroutines share the bus
        dut.sck.value = 0
        dut.cs_n.value = 1
        dut.mosi.value = 0

    async def frame(self, out_bytes, abort_after_bits=None):
        """Send bytes, return the bytes read on MISO. abort_after_bits raises CS_N early."""
        async with self.lock:
            return await self._frame(out_bytes, abort_after_bits)

    async def _frame(self, out_bytes, abort_after_bits):
        d = self.dut
        await Timer(self.phase, "ns")
        d.cs_n.value = 0
        await Timer(2 * self.half, "ns")          # CS setup: one SCK period
        got, nbits = [], 0
        for b in out_bytes:
            v = 0
            for i in range(7, -1, -1):
                if abort_after_bits is not None and nbits == abort_after_bits:
                    d.cs_n.value = 1
                    await Timer(4 * self.half, "ns")
                    return got
                d.mosi.value = (b >> i) & 1
                await Timer(self.half, "ns")
                v = (v << 1) | int(d.miso.value)   # sample just before the rising edge
                d.sck.value = 1
                await Timer(self.half, "ns")
                d.sck.value = 0
                nbits += 1
            got.append(v)
        await Timer(self.half, "ns")
        d.cs_n.value = 1
        await Timer(4 * self.half, "ns")          # CS high time
        return got

    # convenience commands (regs.yaml host_spi.commands)
    async def write(self, addr, words):
        out = [0x40, addr]
        for w in words:
            out += [w >> 8, w & 0xFF]
        return await self.frame(out)

    async def read(self, addr, n):
        got = await self.frame([0x00, addr, 0] + [0] * (2 * n))
        return got[0], [(got[3 + 2 * i] << 8) | got[4 + 2 * i] for i in range(n)]

    async def prog(self, eng, start, words):
        out = [0x80 | eng << 4, start]
        for w in words:
            out += [w >> 8, w & 0xFF]
        return await self.frame(out)

    async def fifo_tx(self, eng, words):
        out = [0xC0 | eng << 4]
        for w in words:
            out += [w >> 8, w & 0xFF]
        return await self.frame(out)

    async def fifo_rx(self, eng, n):
        got = await self.frame([0xC8 | eng << 4, 0] + [0] * (2 * n))
        return got[0], got[1], [(got[2 + 2 * i] << 8) | got[3 + 2 * i] for i in range(n)]

    async def status(self):
        return (await self.frame([0x00, 0, 0]))[0]
