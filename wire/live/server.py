"""Loopback-only browser for the PEX wire compiler and cycle model."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'sw'), str(ROOT/'sw/tests')]
from partition import compile_pair
from partition.wire import integer
from wire.model import Bridge
from wire.peer import Peer


class TimedBridge(Bridge):
    def send(self, byte, start=False):
        super().send(byte, start)
        if start and byte == 0xa5:
            self.origin = self.t  # Bus.bit returns with SCL just lowered.


def simulate(request):
    if type(request) is not dict or set(request) != {'spec','selector','data','fault'}:
        raise ValueError('Expected spec, selector, data and fault')
    spec = request['spec']
    if type(spec) is not dict or spec.get('transaction') != 'wire':
        raise ValueError('Only wire declarations are accepted')
    sources, report = compile_pair(spec)
    selector = integer(request['selector'], 0, 255, 'selector')
    data = integer(request['data'], 0, (1 << spec['width'])-1, 'data')
    fault = request['fault']
    if fault not in ('none','once','busy','timeout','corrupt'):
        raise ValueError('Unknown fault')
    if fault == 'corrupt' and spec['check_xor'] is None:
        raise ValueError('Set check_xor to inject a check error')
    busy = {'once':1, 'busy':2}.get(fault, 0)
    wait = None if fault == 'timeout' else spec['timeout']-5
    peer = Peer(spec, selector, data, busy, int(fault == 'corrupt'), wait)
    bridge = TimedBridge(sources)
    value = bridge.read_peer(peer)
    return dict(sources=sources, report=report, value=value, attempts=peer.attempt,
                edges=[[t-bridge.origin,p,i] for t,p,i in peer.edges])


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('Duplicate JSON key')
    return obj


class Handler(BaseHTTPRequestHandler):
    timeout = 4

    def reply(self, code, data, mime='application/json'):
        if mime == 'application/json':
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        host = '127.0.0.1:%d' % self.server.server_port
        origins = self.headers.get_all('Origin', [])
        return (self.headers.get_all('Host') == [host] and
                (origins == ['http://'+host] or (not origins and self.command == 'GET')))

    def do_GET(self):
        if not self.local():
            return self.reply(403, 'Local browser required')
        pages = {'/':('index.html','text/html; charset=utf-8'),
                 '/live.js':('live.js','text/javascript; charset=utf-8'),
                 '/live.css':('live.css','text/css')}
        if self.path not in pages:
            return self.reply(404, 'Unknown page')
        name, mime = pages[self.path]
        self.reply(200, (HERE/name).read_bytes(), mime)

    def do_POST(self):
        if not self.local():
            return self.reply(403, 'Local browser required')
        if self.path != '/run':
            return self.reply(404, 'Unknown endpoint')
        if self.headers.get_all('Content-Type') != ['application/json']:
            return self.reply(415, 'Expected application/json')
        sizes = self.headers.get_all('Content-Length', [])
        if ('Transfer-Encoding' in self.headers or len(sizes) != 1 or
                not sizes[0].isascii() or not sizes[0].isdigit() or
                len(sizes[0]) > 4 or not 0 < int(sizes[0]) <= 4096):
            return self.reply(413, 'Expected 1–4096 bytes')
        try:
            raw = self.rfile.read(int(sizes[0])).decode('utf-8')
            result = simulate(json.loads(raw, object_pairs_hook=unique))
        except (ValueError, RecursionError) as exc:
            return self.reply(400, str(exc))
        except (AssertionError, RuntimeError) as exc:
            return self.reply(422, 'Cycle model failed verification: '+str(exc))
        self.reply(200, result)


if __name__ == '__main__':
    if not __debug__:
        sys.exit('Run without -O so the peer checks stay enabled')
    with HTTPServer(('127.0.0.1', 0), Handler) as server:
        print(f'Open http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
