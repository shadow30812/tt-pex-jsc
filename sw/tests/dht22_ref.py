"""DHT22 / AM2302 reference, written from the sensor's datasheet (Aosong AM2302), not from the
firmware: the data format (humidity and temperature x 10, bit 15 of the temperature = below
zero, checksum = low byte of the sum of the four bytes) and a sensor model with the
datasheet's timing windows, one sample per microsecond."""


def frame(rh, t):
    """40 bits, first bit first, for humidity rh (%RH x 10) and temperature t (degC x 10)."""
    tw = (-t | 0x8000) if t < 0 else t
    data = [rh >> 8, rh & 0xFF, tw >> 8, tw & 0xFF]
    data.append(sum(data) & 0xFF)
    return [(b >> (7 - i)) & 1 for b in data for i in range(8)]


def parse(words):
    """The host's view of the firmware's three RX words: (rh, t, checksum ok)."""
    rh, tw, ck = words
    t = -(tw & 0x7FFF) if tw & 0x8000 else tw
    return rh, t, ((rh >> 8) + (rh & 0xFF) + (tw >> 8) + (tw & 0xFF)) & 0xFF == ck & 0xFF


# Datasheet timing windows, us: (min, max)
T_BE = (800, 20000)      # host start signal low
T_GO = (20, 200)         # sensor waits after the host lets go
T_REL, T_REH = (75, 85), (75, 85)
T_LOW = (48, 55)         # low before each bit
T_H0, T_H1 = (22, 30), (68, 75)
T_EN = (45, 55)          # final low


class Sensor:
    """Watches the line (one sample per us) and returns its own drive (1 = released). A start
    signal is the line low for at least T_BE[0], then high. pick(lo, hi) chooses each
    duration, so a test can use the minimum, the maximum or random values."""

    def __init__(self, bits, pick):
        self.bits, self.pick = bits, pick
        self.low, self.out, self.starts = 0, [], 0

    def step(self, line):
        if self.out:
            return self.out.pop(0)
        if line == 0:
            self.low += 1
        else:
            if self.low >= T_BE[0] and self.bits is not None:
                self.starts += 1
                o = [1] * self.pick(*T_GO) + [0] * self.pick(*T_REL) + [1] * self.pick(*T_REH)
                for b in self.bits:
                    o += [0] * self.pick(*T_LOW) + [1] * self.pick(*(T_H1 if b else T_H0))
                o += [0] * self.pick(*T_EN)
                self.out = o
            self.low = 0
        return 1
