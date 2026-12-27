"""Pack one stereo pair, V/U/C clear. The engine performs biphase coding."""


def stereo(left, right):
    def channel(sample):
        if not -(1 << 23) <= sample < (1 << 23):
            raise ValueError("expected a signed 24-bit sample")
        bits = sample & 0xffffff
        return bits | ((bits.bit_count() & 1) << 27)
    pair = channel(left) | (channel(right) << 28)
    return [(pair >> n) & 0xffff for n in range(0, 56, 16)]
