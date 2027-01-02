from http.client import HTTPConnection
from threading import Thread
import json
import unittest

from wire.live.server import Handler, HTTPServer, ROOT


class Live(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.spec = json.loads((ROOT/'sw/partition/examples/wire.json').read_text())

    def post(self, fault='none', body=None, **headers):
        port = self.server.server_port
        h = {'Content-Type':'application/json', 'Origin':f'http://127.0.0.1:{port}'}
        h.update(headers)
        if body is None:
            body = json.dumps(dict(spec=self.spec, selector=83, data=42, fault=fault))
        conn = HTTPConnection('127.0.0.1', port, timeout=5)
        self.addCleanup(conn.close)
        conn.request('POST', '/run', body, h)
        res = conn.getresponse()
        return res.status, json.loads(res.read())

    def test_wire(self):
        for mode, byte, count in [('none',57,1), ('once',57,2), ('busy',254,2),
                                  ('timeout',253,1), ('corrupt',255,1)]:
            code, result = self.post(mode)
            self.assertEqual(code, 200)
            self.assertEqual((result['value'],result['attempts']), (byte,count))
            self.assertEqual(len(result['sources']), 2)
            self.assertGreater(result['edges'][0][0], 0)

    def test_invalid(self):
        self.assertEqual(self.post(Origin='https://example.com')[0], 403)
        self.assertEqual(self.post(Host='example.com')[0], 403)
        self.assertEqual(self.post(body='x'*4097)[0], 413)
        self.assertEqual(self.post(body='{"x":1,"x":2}'), (400,'Duplicate JSON key'))
        for change in (dict(transaction='uart'), dict(command='a1b'),
                       dict(retry=True), dict(deadline_cycles=496)):
            original = self.spec
            self.spec = dict(original, **change)
            self.assertEqual(self.post()[0], 400)
            self.spec = original
