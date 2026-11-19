"""Isolated loopback/Unix transport with complete request/result audit."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import UnixStreamServer
from urllib.parse import parse_qs, urlsplit
from fsm_routes import ContractError, fsm_request, require
from oc_routes import oc_request
from private_store import put_json


def handler(fixture, transport):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_request(self):
            body, query, result, status = {}, {}, {}, 200
            try:
                parsed = urlsplit(self.path)
                parsed_query = parse_qs(parsed.query, keep_blank_values=True)
                require(all(len(values) == 1 for values in parsed_query.values()), 'duplicate query parameter')
                query = {key: values[0] for key, values in parsed_query.items()}
                size = int(self.headers.get('Content-Length', '0'))
                require(0 <= size <= 1024 * 1024, 'invalid request size')
                body = json.loads(self.rfile.read(size) or b'{}')
                require(isinstance(body, dict), 'request body must be object')
                if transport == 'fsm':
                    require(self.headers.get('X-FSM-Auth') == fixture.token, 'synthetic auth mismatch', 401)
                    result = fsm_request(fixture, self.command, parsed.path, query, body)
                else:
                    result = oc_request(fixture, self.command, parsed.path, query, body)
            except ContractError as error:
                status, result = error.status, {'error': str(error)}
            except (ValueError, TypeError) as error:
                status, result = 422, {'error': type(error).__name__}
            record = {'index': len(fixture.calls), 'transport': transport, 'method': self.command,
                      'path': self.path, 'query': query, 'body': body, 'status': status, 'result': result,
                      'queue_count': len(fixture.queue), 'actor_count': len(fixture.actors)}
            fixture.calls.append(record)
            put_json(fixture.root / 'host' / f'{record["index"]:04d}.json', record)
            encoded = json.dumps(result).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_request
    return Handler


def start_servers(fixture):
    fixture.fsm = UnixStreamServer(str(fixture.data / 'server.sock'), handler(fixture, 'fsm'))
    fixture.oc = HTTPServer(('127.0.0.1', 0), handler(fixture, 'oc'))
    fixture.threads = []
    for server in (fixture.fsm, fixture.oc):
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        fixture.threads.append(thread)
