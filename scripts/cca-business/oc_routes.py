"""Explicit registered OC children; no fabricated sessions or quiet defaults."""
from urllib.parse import unquote
from fsm_routes import ContractError, exact, require


def oc_request(f, method, path, query, body):
    exact(query, set())
    exact(body, set())
    if f.host_unavailable:
        raise ContractError('derived host query unavailable', 503)
    if path == '/session/status':
        require(method == 'GET', 'method not allowed', 405)
        require(set(f.statuses) == set(f.actors), 'incomplete host status state', 409)
        require(all(v.get('type') in {'idle', 'busy', 'retry'} for v in f.statuses.values()),
                'unknown host execution state', 409)
        return f.statuses
    fields = path.strip('/').split('/')
    require(len(fields) in (2, 3) and fields[0] == 'session', 'unknown OC route', 404)
    actor = unquote(fields[1])
    require(actor in f.actors, 'unknown OC child', 404)
    if len(fields) == 2:
        require(method == 'GET', 'method not allowed', 405)
        return {'id': actor, 'parentID': 'test-root'}
    require(fields[2] == 'abort', 'unknown OC route', 404)
    require(method == 'POST', 'method not allowed', 405)
    if not f.abort_stuck:
        f.statuses[actor] = {'type': 'idle'}
    return True
