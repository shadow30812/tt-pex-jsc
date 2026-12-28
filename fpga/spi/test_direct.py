"""Synthetic decoder regression only. No samples are from hardware."""
import unittest
from direct import decode


def samples(word=0x9f010219):
    rows = []
    for i in range(6501):
        j = i - 100
        active = word is not None and -10 <= j < 3210
        bit = (word >> (31 - j//100)) & 1 if active and 0 <= j < 3200 else 0
        rows.append([i*10000, int(not active), int(active and j % 100 >= 50 and j >= 0),
                     bit if j < 800 else 0, bit if j >= 800 else 0])
    return rows


class Direct(unittest.TestCase):
    def test_accept(self):
        self.assertEqual(decode(samples(), True), "010219")
        self.assertEqual(decode(samples(None), False), "")

    def test_reject(self):
        for word in (0x9e010219, 0x9f010218, None):
            with self.assertRaises(ValueError):
                decode(samples(word), True)
        with self.assertRaises(ValueError):
            decode(samples(), False)
        for i, channel in [(150, 1), (170, 2), (150, 3), (950, 4), (5000, 2)]:
            rows = samples()
            rows[i][channel] ^= 1
            with self.assertRaises(ValueError):
                decode(rows, True)
        rows = samples()
        del rows[30]
        with self.assertRaises(ValueError):
            decode(rows, True)


if __name__ == "__main__":
    unittest.main()
