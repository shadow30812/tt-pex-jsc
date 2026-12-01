"""TM1637 reference, written from the Titan Micro TM1637 datasheet, not from the firmware: a
model of the chip on the two open-drain wires (START, STOP, bytes LSB first sampled on CLK
rising edges, ACK by pulling DIO low from the eighth clock's falling edge to the ninth's) and
its command set (data command 0x40/0x44, address command 0xC0-0xC5, display control
0x80-0x8F), plus the 7-segment font."""

FONT = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F]   # 0-9, segments gfedcba


class TM1637:
    def __init__(self):
        self.ram = [0] * 6
        self.on, self.brightness = False, 0
        self.prev = (1, 1)
        self.active, self.bits, self.n, self.ack = False, 0, 0, 0
        self.tx = []                 # bytes of the current transaction
        self.log = []                # every finished transaction
        self.errors = []
        self.auto, self.addr = True, 0

    @property
    def drive(self):
        """The TM1637's DIO output: 0 = pulling low (ACK), 1 = released."""
        return 0 if self.ack else 1

    def step(self, clk, dio):
        """One sample of the wires, after the wired-AND with self.drive; the new drive applies
        from the next sample."""
        pclk, pdio = self.prev
        self.prev = (clk, dio)
        if clk and pclk and pdio != dio:                    # DIO moved while CLK was high
            # the clock before a STOP (or a repeated START) is a rising edge too: n = 1 is normal
            if not dio:
                if self.active and self.n > 1:
                    self.errors.append("START inside a byte")
                self.active, self.n, self.bits, self.tx = True, 0, 0, []
            else:
                if self.active and self.n > 1:
                    self.errors.append("STOP inside a byte")
                self.active = False
                if self.tx:
                    self.log.append(self.tx)
                    self.command(self.tx)
            return
        if not self.active:
            return
        if clk and not pclk:                                # rising edge: sample
            if self.n < 8:
                self.bits |= dio << self.n
            self.n += 1
        if not clk and pclk:                                # falling edge
            if self.n == 8:
                self.ack = 1                                # pull DIO low for the ACK
                self.tx.append(self.bits)
            elif self.n == 9:
                self.ack, self.n, self.bits = 0, 0, 0

    def command(self, tx):
        c = tx[0]
        if c & 0xC0 == 0x40:                                # data command
            if c & 0x03:
                self.errors.append(f"read or unknown data command {c:#x}")
            self.auto = not (c & 0x04)
        elif c & 0xC0 == 0xC0:                              # address command + data
            a = c & 0x07
            for d in tx[1:]:
                if a < 6:
                    self.ram[a] = d
                a += 1 if self.auto else 0
        elif c & 0xF0 == 0x80:                              # display control
            self.on, self.brightness = bool(c & 0x08), c & 0x07
        else:
            self.errors.append(f"unknown command {c:#x}")


def words(transactions):
    """Firmware TX words for a list of byte lists (one transaction each)."""
    out = []
    for t in transactions:
        for i, b in enumerate(t):
            out.append(b | (i == 0) << 8 | (i == len(t) - 1) << 9)
    return out
