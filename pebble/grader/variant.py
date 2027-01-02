"""Engineering extension after scoring. Reverse bit order within each reply byte."""
from unittest.mock import patch
from peer import Peer
import score


def reverse(b):
    return int(f'{b:08b}'[::-1], 2)


class Little(Peer):
    def step(self, t, pads, pulse):
        opening = pads & 1 and not self.frame
        pins = super().step(t, pads, pulse)
        if opening and self.kind != 'silent':
            self.reply = (reverse(self.reply >> 8) << 8) | reverse(self.reply & 255)
        return pins


def replay(folder, cases=score.CASES):
    with patch.object(score, 'Peer', Little):
        return score.run(folder, cases)


if __name__ == '__main__':
    import json
    import sys
    from pathlib import Path
    data = replay(sys.argv[1])
    Path(sys.argv[2]).write_text(json.dumps(data, separators=(',', ':'))+'\n')
