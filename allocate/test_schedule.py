"""Run with the same PYTHONPATH as replay.sh."""
import json
from pathlib import Path
import tempfile
import unittest

from place import build, schedule
from verify import audit, inventory
from strict_json import read_json


class Placement(unittest.TestCase):
    def test_edges(self):
        for pairs in range(1, 9):
            data = bytes(range(2*pairs))
            for mark in range(1, pairs+1):
                for count, start, edge, end, *_ in inventory(data, 2*mark):
                    self.assertEqual((edge, end), schedule(pairs, mark, start, count))

    def test_audit_controls(self):
        spec = dict(hex='abcd', checkpoint_bytes=2, checkpoint_deadlines=[100, 1],
                    release_deadline=100)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'out'
            build(spec, root)
            for change in (dict(checkpoint_bytes=0), dict(checkpoint_bytes=2.0),
                           dict(checkpoint_deadlines=[100, True]), dict(release_deadline=100.0),
                           dict(extra=True)):
                bad = dict(spec, **change)
                with self.assertRaises(ValueError):
                    build(bad, root)
                with self.assertRaises(ValueError):
                    audit(bad, root, [])

            folder = root/'rtl'
            folder.mkdir()
            record = root/'frame-0.json'
            model = read_json(record)
            capture = folder/record.name
            capture.write_text(json.dumps(dict(samples=model['samples'], elapsed=model['elapsed'],
                                               management=[])))
            audit(spec, root, [folder])

            def reject(path, text):
                original = path.read_text()
                self.assertNotEqual(original, text)
                path.write_text(text)
                with self.assertRaises(ValueError):
                    audit(spec, root, [folder])
                path.write_text(original)

            reject(record, json.dumps(dict(model, levels=[99])))
            reject(record, record.read_text().replace('10400', '10400.0', 1))
            reject(record, record.read_text().replace('"peak":', '"peak": 0, "peak":'))
            reject(capture, capture.read_text().replace('[2,', '[2.0,', 1))
            summary = root/'summary.json'
            reject(summary, summary.read_text().replace('"within": true', '"within": 1'))
            for path in (root/'frame-1-1.pex', root/'frame-1.json', folder/'frame-1.json'):
                path.write_text(capture.read_text())
                with self.assertRaisesRegex(ValueError, 'refusal'):
                    audit(spec, root, [folder])
                path.unlink()

    def test_decisions(self):
        spec = json.loads(Path(__file__).with_name('frame.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'out'
            build(spec, root)
            audit(spec, root, [])
            summary = root/'summary.json'
            rows = json.loads(summary.read_text())
            self.assertEqual([r.get('count') for r in rows], [0, 5, None])
            original = summary.read_text()
            rows[-1]['earliest'] += 1
            summary.write_text(json.dumps(rows))
            with self.assertRaisesRegex(ValueError, 'refusal'):
                audit(spec, root, [])
            summary.write_text(original)
            record = root/'frame-1.json'
            model = json.loads(record.read_text())
            model['images'][0]['words'][1] ^= 1
            record.write_text(json.dumps(model))
            with self.assertRaisesRegex(ValueError, 'binary'):
                audit(spec, root, [])


if __name__ == '__main__':
    unittest.main()
