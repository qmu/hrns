import unittest
from email.message import Message
from probe_claude_headers import public_headers


class HeaderPrivacy(unittest.TestCase):
    def test_only_public_allowlist_and_synthetic_auth_boolean_are_retained(self):
        headers = Message()
        for key, value in [('x-api-key', 'PRIVATE_KEY'), ('authorization', 'PRIVATE_AUTH'),
                           ('cookie', 'PRIVATE_COOKIE'), ('x-request-id', 'PRIVATE_ID'),
                           ('anthropic-version', '2023-06-01'), ('anthropic-beta', 'a,b')]:
            headers[key] = value
        result = public_headers(headers)
        self.assertFalse(result['synthetic_key_only'])
        self.assertFalse(result['authorization_absent'])
        self.assertNotIn('PRIVATE', str(result))
        self.assertEqual(result['anthropic-beta'], ['a,b'])

    def test_duplicate_header_values_are_not_collapsed(self):
        headers = Message()
        headers['anthropic-version'] = 'one'; headers['anthropic-version'] = 'two'
        headers['x-api-key'] = 'synthetic-local-only'
        result = public_headers(headers)
        self.assertEqual(result['anthropic-version'], ['one', 'two'])
        self.assertTrue(result['synthetic_key_only'])
        headers['x-api-key'] = 'synthetic-local-only'
        self.assertFalse(public_headers(headers)['synthetic_key_only'])


if __name__ == '__main__': unittest.main()
