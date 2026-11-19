"""Exercise the actual isolated transports' fail-closed boundary."""
import http.client
import json
from cca_runtime.fsm_transport import UnixConnection


def run(f):
    probes = [('fsm', 'GET', '/unknown', None, 404),
              ('fsm', 'GET', '/dispatch/status', None, 422),
              ('fsm', 'GET', '/dispatch/status?session_id=wrong-root', None, 404),
              ('fsm', 'GET', '/dispatch/status?session_id=test-root&extra=1', None, 422),
              ('fsm', 'GET', '/dispatch/status?session_id=test-root&session_id=test-root', None, 422),
              ('fsm', 'POST', '/dispatch-subagent', {'fsm': 'x', 'vars': {}}, 403),
              ('fsm', 'POST', '/identity/acquire', {'session_id': 'test-root', 'agent_id': 'not-main', 'tool_name': 'fsm_dispatch_subagent'}, 403),
              ('oc', 'GET', '/session/unregistered-child', None, 404),
              ('oc', 'POST', '/session/status', {}, 405),
              ('oc', 'GET', '/session/status?extra=1', None, 422),
              ('oc', 'GET', '/unknown', None, 404)]
    for transport, method, path, body, expected in probes:
        connection = UnixConnection(f.data / 'server.sock') if transport == 'fsm' else http.client.HTTPConnection('127.0.0.1', f.oc.server_port)
        encoded = json.dumps(body) if body is not None else None
        headers = {'X-FSM-Auth': f.token} if transport == 'fsm' else {}
        before = (len(f.queue), dict(f.actors), f.permit)
        connection.request(method, path, body=encoded, headers=headers)
        response = connection.getresponse()
        result = json.loads(response.read())
        f.check('transport rejects invalid request: ' + method + ' ' + path, response.status == expected and 'error' in result)
        f.check('invalid dependency request does not mutate host state', before == (len(f.queue), dict(f.actors), f.permit))
        connection.close()
    return len(probes)
