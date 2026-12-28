"""SPI-side control endpoint for a scheduled full-speed enumeration demo.

The USB peer supplies bus idle time between transactions. These lab IDs are
simulation placeholders. No VID/PID allocation or hardware claim is implied.
"""
import struct

from bench.usb import PID, crc5, data_packet
from regs import pex_regs as R

DEVICE = bytes.fromhex("12 01 00 02 00 00 00 08 ff ff 01 00 00 01 00 00 00 01")
CONFIG = bytes.fromhex("09 02 12 00 01 01 00 80 32 09 04 00 00 00 ff 00 00 00")


class EndpointZero:
    def __init__(self, pex, program):
        self.pex = pex
        self.addr = self.config = 0
        self.stalled = False
        self.pending = None
        self.packets = []
        if program[19:21] != [0x805A, 0x8080]:
            raise ValueError("unexpected IN handshake program")
        # Two LDX immediates hold the complete endpoint-zero token and CRC5.
        if program[12:14] != [0x8010, 0x8000]:
            raise ValueError("unexpected token comparison program")

    async def _handshake(self, stall):
        # In the scheduled fixture the line is idle between SETUP and IN.
        # Swap only the fallback PID. SETUP ACK uses a different instruction.
        if self.stalled == stall:
            return
        if (await self.pex.eread(1, "FIFO_STAT")) & 15:
            raise ValueError("cannot replace a queued IN reply")
        await self.pex.ewrite(1, "DBG", 1)
        await self.pex.load(1, [0x801E if stall else 0x805A], start=19)
        await self.pex.ewrite(1, "PC", 0)
        await self.pex.run(1)
        self.stalled = stall

    async def setup(self):
        if ((await self.pex.eread(0, "FIFO_STAT") >> 4) & 15) != 4:
            raise ValueError("incomplete SETUP")
        _, words = await self.pex.pop(0, 4)
        if not (await self.pex.read(R.GPIO_IN_HI) & (1 << 3)):
            raise ValueError("SETUP validation failed")
        kind, req, value, index, length = struct.unpack("<BBHHH", struct.pack("<4H", *words))
        self.pending = None
        self.packets = []
        if (kind, req, value, index, length) == (0x80, 0, 0, 0, 2) and self.addr:
            reply = bytes(2)  # bus powered, remote wakeup disabled
        elif self.config and (kind, req, value, index, length) == (0x81, 0, 0, 0, 2):
            reply = bytes(2)
        elif self.config and (kind, req, value, index, length) == (0x81, 10, 0, 0, 1):
            reply = bytes(1)  # interface zero has only alternate setting zero
        elif self.config and (kind, req, value, index, length) == (1, 11, 0, 0, 0):
            reply = b""
        elif kind == 0x80 and req == 6 and length and not index and value in (0x100, 0x200):
            reply = (DEVICE if value == 0x100 else CONFIG)[:length]
        elif kind == 0x80 and req == 8 and (value, index, length) == (0, 0, 1):
            reply = bytes([self.config])
        elif (kind, index, length) == (0, 0, 0) and (
                (req == 5 and value < 128 and not self.config) or
                (req == 9 and value <= 1 and self.addr)):
            self.pending = req, value
            reply = b""
        else:
            await self._handshake(True)
            return False
        await self._handshake(False)
        self.packets = [reply[i:i+8] for i in range(0, len(reply), 8)]
        if not reply or (len(reply) < length and len(reply) % 8 == 0):
            self.packets.append(b"")
        self.toggle = 1
        return True

    async def queue(self):
        pkt = data_packet("DATA%d" % self.toggle, self.packets[0])
        body = pkt[1:]
        words = [pkt[0] | ((len(body)-1) << 8)] + [
            int.from_bytes(body[i:i+2], "little") for i in range(0, len(body), 2)]
        await self.pex.push(1, words[:4])
        if len(words) > 4:
            await self.pex.push(0, [len(words)-5, *words[4:]])

    async def acknowledge(self):
        if not (await self.pex.eread(1, "FIFO_STAT") & 0xF0):
            return False
        _, words = await self.pex.pop(1, 1)
        if words[0] >> 8 != PID["ACK"]:
            return False
        self.packets.pop(0)
        self.toggle ^= 1
        if self.pending:
            req, value = self.pending
            if req == 5:
                field = value | (crc5(value) << 11)
                await self.pex.ewrite(1, "DBG", 1)
                await self.pex.load(1, [0x8000 | (field >> 8), 0x8000 | (field & 255)], start=12)
                await self.pex.ewrite(1, "PC", 0)
                await self.pex.run(1)
                self.addr = value
            else:
                self.config = value
            self.pending = None
        return True

    async def recover_reset(self, crc_image, device_image):
        """Caller has qualified prolonged SE0. Keep the bus quiet until return.

        Restart leaves both FIFOs intact. Halt both engines before
        draining. Run only pull/block and jump-to-zero, then
        restore the original entry points and the two SPI-patched fields.
        """
        cold = EndpointZero(self.pex, device_image)
        if len(crc_image) != 44 or len(device_image) != 64:
            raise ValueError("expected the full EP0 firmware pair")
        pex = self.pex
        for e in (1, 0):
            await pex.ewrite(e, "DBG", 1)
        levels = []
        for e in (0, 1):
            stat = await pex.eread(e, "FIFO_STAT")
            levels.append(stat & 255)
            rx = stat >> 4 & 15
            if rx:
                await pex.pop(e, rx)
            if stat & 15:
                await pex.load(e, [0x50a0, 0x0000])  # pull block / jmp 0
                await pex.ewrite(e, "PC", 0)
                await pex.run(e)
                await pex.ewrite(e, "DBG", 1)
                await pex.load(e, (crc_image, device_image)[e][:2])
            if await pex.eread(e, "FIFO_STAT") & 255:
                raise RuntimeError("EP0 FIFO drain failed")
            await pex.ewrite(e, "PC", 0)
        await pex.load(1, device_image[12:14], start=12)
        await pex.load(1, device_image[19:21], start=19)
        await pex.write(R.IRQ_FLAGS, 1 << 4)
        await pex.write(R.CTRL, (await pex.read(R.CTRL)) | 0x30)
        self.addr, self.config = cold.addr, cold.config
        self.stalled, self.pending, self.packets = False, None, []
        self.toggle = 1
        await pex.run(0)
        await pex.run(1)
        return levels
