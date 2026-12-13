import json
import unittest
from messages_request import validate_messages_request


def fixture():
    return dict(model='fixture-only', stream=True, max_tokens=2048,
                tools=[dict(name='read', input_schema=dict(type='object'))],
                messages=[dict(role='user', content='Read'),
                          dict(role='assistant', content=[
                              dict(type='thinking', thinking='private', signature='OPAQUE +/= 雪'),
                              dict(type='redacted_thinking', data='OPAQUE_DATA'),
                              dict(type='tool_use', id='call1', name='read', input=dict(path='a'))]),
                          dict(role='user', content=[dict(type='tool_result', tool_use_id='call1', content='found')])])


class MessagesRequest(unittest.TestCase):
    def check(self, body, path='/v1/messages?beta=true'):
        raw = json.dumps(body, ensure_ascii=False, indent=3).encode()
        result = validate_messages_request(path, raw, model='fixture-only', max_output=4096, tool_names=['read'])
        self.assertIs(result, raw)
        return result

    def test_original_bytes_and_opaque_context_are_preserved(self):
        self.assertIn('OPAQUE +/= 雪'.encode(), self.check(fixture()))
        self.check(fixture(), '/v1/messages')

    def test_model_limits_routes_and_generation_scope(self):
        for key, value in [('model', 'other'), ('max_tokens', True), ('max_tokens', 4097),
                           ('max_tokens', 0), ('stream', False), ('service_tier', 'auto'),
                           ('container', 'remote'), ('context_management', {}), ('unknown', None),
                           ('thinking', dict(type='enabled', budget_tokens=2048)),
                           ('temperature', True), ('top_k', 1.5)]:
            body = fixture(); body[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError): self.check(body)
        for path in ['/v1/messages/count_tokens', '/v1/messages?beta=false', '/v1/messages?beta=true&x=1']:
            with self.assertRaises(ValueError): self.check(fixture(), path)

    def test_hosted_tools_and_foreign_history_are_refused(self):
        for change in ['hosted', 'foreign', 'duplicate', 'media', 'server_history', 'wrong_result', 'duplicate_result', 'role']:
            body = fixture()
            if change == 'hosted': body['tools'][0]['type'] = 'web_search_20250305'
            if change == 'foreign': body['tools'][0]['name'] = 'shell'
            if change == 'duplicate': body['tools'] *= 2
            if change == 'media': body['messages'][0]['content'] = [dict(type='image', source={})]
            if change == 'server_history': body['messages'][1]['content'][2]['type'] = 'server_tool_use'
            if change == 'wrong_result': body['messages'][2]['content'][0]['tool_use_id'] = 'unknown'
            if change == 'duplicate_result': body['messages'][2]['content'] *= 2
            if change == 'role': body['messages'][1]['role'] = 'user'
            with self.subTest(change=change), self.assertRaises(ValueError): self.check(body)

    def test_cache_order_is_tools_then_system_then_messages(self):
        body = fixture()
        body['tools'][0]['cache_control'] = dict(type='ephemeral', ttl='1h')
        body['system'] = [dict(type='text', text='system', cache_control=dict(type='ephemeral', ttl='5m'))]
        self.check(body)
        body['tools'][0]['cache_control']['ttl'] = '5m'
        body['system'][0]['cache_control']['ttl'] = '1h'
        with self.assertRaises(ValueError): self.check(body)
        body = fixture()
        body['system'] = [dict(type='text', text='x', cache_control=dict(type='ephemeral')) for _ in range(5)]
        with self.assertRaises(ValueError): self.check(body)

    def test_duplicate_nonfinite_and_body_bounds(self):
        for raw in [b'{"model":1,"model":2}', b'{"x":NaN}', b'\xff', b' '*(1024*1024+1)]:
            with self.assertRaises((ValueError, UnicodeError)):
                validate_messages_request('/v1/messages', raw, model='fixture-only', max_output=4096, tool_names=['read'])
        body = fixture(); body['tools'][0]['input_schema']['overflow'] = float('inf')
        with self.assertRaises(ValueError): self.check(body)
        body = fixture(); body['thinking'] = dict(type='enabled', budget_tokens=1024)
        self.check(body)

    def test_pinned_client_effort_and_preserved_thinking_are_parent_selected(self):
        body = fixture()
        body.update(output_config={'effort': 'medium'}, thinking={'type': 'adaptive', 'display': 'updates'},
                    context_management={'edits': [{'type': 'clear_thinking_20251015', 'keep': 'all'}]})
        body['messages'].insert(1, dict(role='system', content=[], output_config={'effort': 'medium'}))
        def check(value, **kw):
            raw = json.dumps(value, indent=2).encode()
            result = validate_messages_request('/v1/messages?beta=true', raw, model='fixture-only',
                max_output=4096, tool_names=['read'], profile='claude-code-2.1.322-v1', **kw)
            self.assertIs(result, raw)
        check(body, effort='medium')
        with self.assertRaises(ValueError): self.check(body)  # Default remains closed.
        with self.assertRaises(ValueError): check(body)  # No implicit effort grant.
        with self.assertRaises(ValueError): check(body, effort='high')
        import copy
        for change in ['history_effort', 'history_prompt', 'history_extra', 'delete_thinking',
                       'delete_context', 'clear_context', 'thinking_budget', 'top_extra']:
            b = copy.deepcopy(body)
            if change == 'history_effort': b['messages'][1]['output_config']['effort'] = 'high'
            if change == 'history_prompt': b['messages'][1]['content'] = 'override'
            if change == 'history_extra': b['messages'][1]['output_config']['format'] = {}
            if change == 'delete_thinking': del b['thinking']
            if change == 'delete_context': del b['context_management']
            if change == 'clear_context': b['context_management']['edits'][0]['keep'] = 1
            if change == 'thinking_budget': b['thinking'] = {'type': 'enabled', 'budget_tokens': 1024}
            if change == 'top_extra': b['output_config']['format'] = {}
            with self.subTest(change=change), self.assertRaises(ValueError): check(b, effort='medium')


if __name__ == '__main__': unittest.main()
