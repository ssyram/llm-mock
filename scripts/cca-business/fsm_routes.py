"""Strict stateful FSM dependency projection for the real CLI."""
import re


class ContractError(ValueError):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


def require(condition, message, status=422):
    if not condition:
        raise ContractError(message, status)


def exact(value, keys):
    require(isinstance(value, dict) and set(value) == set(keys), 'parameter keys mismatch')


def fsm_request(f, method, path, query, body):
    if method == 'GET':
        require(not body, 'GET body forbidden')
        if path == '/var/committed':
            exact(query, {'session_id', 'agent_id', 'key'})
            require(query['session_id'] == 'test-root', 'unknown root', 404)
            agent, key = query['agent_id'], query['key']
            values = f.constants if agent == 'main' else f.actors.get(agent)
            require(values is not None and key in values, 'unknown committed variable', 404)
            return {'key': key, 'value': values[key]}
        if path == '/dispatch/status':
            exact(query, {'session_id'})
            require(query['session_id'] == 'test-root', 'unknown root', 404)
            return {'count': len(f.queue)}
        if path == '/session/test-root/actors':
            exact(query, set())
            return {'actors': [{'agent_id': key, 'fsm_name': value['fsm']} for key, value in f.actors.items()]}
        raise ContractError('unknown FSM GET route', 404)
    require(method == 'POST', 'method not allowed', 405)
    exact(query, set())
    if path == '/identity/acquire':
        exact(body, {'session_id', 'agent_id', 'tool_name'})
        require(body == {'session_id': 'test-root', 'agent_id': 'main', 'tool_name': 'fsm_dispatch_subagent'},
                'unauthorized identity', 403)
        require(not f.permit, 'identity permit already pending', 409)
        f.permit = True
        return {'status': 'acquired'}
    require(path in {'/dispatch-subagent', '/dispatch/cancel'}, 'unknown FSM POST route', 404)
    require(f.permit, 'identity permit required', 403)
    f.permit = False
    if path == '/dispatch-subagent':
        exact(body, {'fsm', 'vars'})
        require(isinstance(body['vars'], dict), 'vars must be object')
        task_id = body['vars'].get('task_id')
        state = f.state()
        require(task_id in state['tasks'], 'unknown persisted task', 404)
        task = state['tasks'][task_id]
        require(task['state'] == 'active' and task['dispatch'] == 'unknown', 'task is not dispatching', 409)
        require(body['fsm'] == task['fsm'] and body['vars'] == task['launch_item']['const_vars'],
                'dispatch differs from full SQL frozen const_vars', 409)
        require(task_id not in f.delivered, 'duplicate delivery', 409)
        f.queue.append(body)
        f.delivered.add(task_id)
        return {'status': 'queued'}
    exact(body, {'reservation'})
    require(isinstance(body['reservation'], str) and re.fullmatch(r'task-[0-9a-f]{24}', body['reservation']),
            'invalid reservation')
    require(body['reservation'] in f.state()['tasks'], 'unknown reservation', 404)
    before = len(f.queue)
    f.queue[:] = [item for item in f.queue if item['vars']['task_id'] != body['reservation']]
    return {'removed': before - len(f.queue)}
