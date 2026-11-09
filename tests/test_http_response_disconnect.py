"""Exercise the actual response method without importing or starting the server."""
import ast
import json
from pathlib import Path
import unittest


SOURCE = Path(__file__).resolve().parents[1] / '서버' / 'start_server.py'
tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
handler = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'ClassroomHTTPHandler')
method = next(node for node in handler.body if isinstance(node, ast.FunctionDef) and node.name == 'json_response')
module = ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[]))
namespace = {'json': json}
exec(compile(module, str(SOURCE), 'exec'), namespace)


class FakeHandler:
    json_response = namespace['json_response']

    def __init__(self, fail_at=None, error=None):
        self.fail_at, self.error = fail_at, error
        self.close_connection = False
        self.calls = []
        self.wfile = self

    def record(self, phase, *args):
        if self.fail_at == phase:
            raise self.error
        self.calls.append((phase, *args))

    def send_response(self, status):
        self.record('status', status)

    def send_header(self, name, value):
        self.record('header', name, value)

    def end_headers(self):
        self.record('end_headers')

    def write(self, data):
        self.record('body', data)


class ResponseDisconnectTests(unittest.TestCase):
    def test_normal_response_preserves_headers_and_utf8_length(self):
        handler = FakeHandler()
        handler.json_response(201, {'message': '합성'}, [('X-Test', 'yes')])
        body = json.dumps({'message': '합성'}, ensure_ascii=False).encode('utf-8')
        self.assertEqual(handler.calls, [
            ('status', 201), ('header', 'Content-Type', 'application/json; charset=utf-8'),
            ('header', 'X-Test', 'yes'), ('header', 'Content-Length', str(len(body))),
            ('end_headers',), ('body', body),
        ])
        self.assertFalse(handler.close_connection)

    def test_disconnected_during_headers_or_body_closes_connection(self):
        for phase in ('status', 'header', 'end_headers', 'body'):
            for kind in (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                with self.subTest(phase=phase, error=kind.__name__):
                    handler = FakeHandler(phase, kind('closed'))
                    handler.json_response(200, {'synthetic': True})
                    self.assertTrue(handler.close_connection)

    def test_other_errors_propagate(self):
        handler = FakeHandler('body', OSError('unexpected'))
        with self.assertRaisesRegex(OSError, 'unexpected'):
            handler.json_response(200, {})
        self.assertFalse(handler.close_connection)
        handler = FakeHandler()
        with self.assertRaises(TypeError):
            handler.json_response(200, {'invalid': object()})
        self.assertEqual(handler.calls, [])
        self.assertFalse(handler.close_connection)


if __name__ == '__main__':
    unittest.main()
