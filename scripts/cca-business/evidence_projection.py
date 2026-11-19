"""Observe real native OC parts without inventing assistant/tool exchanges."""
import json
import re

ROOT = 'ses_e629f39a1ffeH5fNF9zbG3v5Mt'
CHILD = 'ses_e628e1193ffejez18CxrLK8S0C'


def native_projection(documents):
    if documents[CHILD]['session']['parent_id'] != ROOT:
        raise ValueError('real child is not a direct child of the selected Root')
    observations, variables, cli, incidents = [], {}, [], []
    for sid, document in documents.items():
        if document['session']['id'] != sid:
            raise ValueError('native ownership mismatch')
        for row in document['part_rows']:
            part = json.loads(row['data']) if isinstance(row['data'], str) else row['data']
            if part.get('type') != 'tool':
                continue
            state = part.get('state', {})
            inputs, output = state.get('input', {}), state.get('output', '')
            item = {'session': sid, 'part': row['id'], 'call_id': part.get('callID'),
                    'tool': part['tool'], 'status': state.get('status'),
                    'input_keys': sorted(inputs), 'state_keys': sorted(state)}
            observations.append(item)
            if part['tool'] == 'fsm_fsm_get_var_committed' and sid == ROOT:
                value = json.loads(output)
                if set(value) != {'key', 'value'} or value['key'] != inputs['key']:
                    raise ValueError('real committed variable wrapper mismatch')
                variables[inputs['key']] = {'request': inputs, 'response': value, 'part': row['id']}
            if part['tool'] == 'bash':
                names = re.findall(r'cca_state\.py[\s\\]+([a-z-]+)', inputs.get('command', ''))
                if len(names) == 1:
                    cli.append({**item, 'command': names[0], 'output': json.loads(output),
                                'raw_output': output, 'raw_command': inputs['command']})
            if state.get('status') == 'error' or part['tool'] in {'write', 'edit', 'agent_send'}:
                incidents.append({**item, 'state': state})
    init = next(row for row in cli if row['command'] == 'init')
    failure = next(row for row in cli if row['command'] == 'update' and row['output'].get('status') == 'error')
    if len(init['output']['nodes']) != 2 or not init['output']['raw_edges']:
        raise ValueError('real init evidence unexpected')
    if variables['parallel_worker_capacity']['response']['value'] != '2':
        raise ValueError('real capacity mismatch')
    if failure['output']['error'] != 'ValueError: changing a raw edge requires replaces_reason':
        raise ValueError('real negative anchor mismatch')
    return {'provenance': 'real OC native tool interfaces and failure trace, not successful CCA',
            'variables': variables, 'cli': cli, 'observations': observations,
            'incidents': incidents, 'real_init': init['output'], 'real_update_failure': failure['output']}


def public_shapes(projection):
    return {'replayable': False, 'purpose': 'structure audit only; executable corpus remains private',
            'tools': sorted({row['tool'] for row in projection['observations']}),
            'observations': [{k: v for k, v in row.items() if k not in {'session', 'part', 'call_id'}}
                             for row in projection['observations']],
            'cli_commands_observed': sorted({row['command'] for row in projection['cli']}),
            'committed_variable_keys': sorted(projection['variables']),
            'real_successful_cca_seed': False,
            'boundary': 'real MCP tool wrappers; internal HTTP routes derived from current SUT transport'}
