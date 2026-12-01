"""Host side of sw/firmware/jtag.pex: turns JTAG operations into (TMS, TDI) pairs, packs them
into TX words, and picks the scanned-out bits back out of the RX words.

The firmware runs one TCK per pair and returns TDO for every TCK, so all protocol knowledge
(TAP states, IR lengths, chains) lives here, in software; the engine is a fast,
cycle-exact bit pump, like an FTDI MPSSE.

    j = Jtag()
    j.reset()                       # Test-Logic-Reset, then Run-Test/Idle
    j.shift_dr(0, 32)               # IDCODE (selected by reset)
    tx = j.words()                  # write these to the engine's TX FIFO
    ...                             # read len(tx) RX words back
    idcode, = j.results(rx)
"""

PAIRS_PER_WORD = 8          # TX word: pair k in bits [2k+1:2k], TMS = bit 2k, TDI = bit 2k+1


class Jtag:
    def __init__(self):
        self.pairs = []             # (tms, tdi) per TCK
        self.scans = []             # (first TCK index, bit count) of each value to read back

    def clock(self, tms, tdi=0, n=1):
        self.pairs += [(tms, tdi)] * n

    def reset(self):
        """Five TCKs with TMS = 1 reach Test-Logic-Reset from any state; one more with TMS = 0
        goes to Run-Test/Idle, where every other operation starts and ends."""
        self.clock(1, n=5)
        self.clock(0)

    def idle(self, n):
        self.clock(0, n=n)

    def _shift(self, path, value, n):
        for tms in path:
            self.clock(tms)
        self.scans.append((len(self.pairs), n))
        for i in range(n):
            self.clock(int(i == n - 1), (value >> i) & 1)      # TMS = 1 on the last bit: Exit1
        self.clock(1)                                           # Update
        self.clock(0)                                           # Run-Test/Idle

    def shift_ir(self, value, n):
        """Run-Test/Idle -> Shift-IR, shift n bits of `value` LSB first, update, back to idle."""
        self._shift((1, 1, 0, 0), value, n)

    def shift_dr(self, value, n):
        """Run-Test/Idle -> Shift-DR, shift n bits of `value` LSB first, update, back to idle."""
        self._shift((1, 0, 0), value, n)

    def words(self):
        """TX words for everything queued, padded with idle TCKs (TMS = 0 keeps Run-Test/Idle)."""
        p = self.pairs + [(0, 0)] * (-len(self.pairs) % PAIRS_PER_WORD)
        return [sum((tms | tdi << 1) << 2 * k for k, (tms, tdi) in enumerate(p[i:i + PAIRS_PER_WORD]))
                for i in range(0, len(p), PAIRS_PER_WORD)]

    def results(self, rx_words):
        """The value scanned out by each shift_ir/shift_dr, from the RX words (TDO of TCK k of
        each word in bit 8 + k)."""
        tdo = [(w >> (8 + k)) & 1 for w in rx_words for k in range(PAIRS_PER_WORD)]
        return [sum(tdo[a + i] << i for i in range(n)) for a, n in self.scans]
