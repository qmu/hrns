"""Known-credential reflection checks, not general secret discovery or DLP."""
import json

from auth import AuthError


def credential_values(account):
    if account is None:
        return ()
    if not isinstance(account, dict):
        raise AuthError('invalid protected credentials')
    values = []
    for field in ('access_token', 'refresh_token', 'id_token'):
        value = account.get(field)
        if value is None:
            continue
        if not isinstance(value, str) or not 1 <= len(value) <= 16384:
            raise AuthError('invalid protected credentials')
        values.append(value)
    return tuple(values)


def contains(value, secrets):
    if isinstance(value, str):
        return any(secret in value for secret in secrets)
    if isinstance(value, (list, tuple)):
        return any(contains(item, secrets) for item in value)
    if isinstance(value, dict):
        return any(contains(key, secrets) or contains(item, secrets) for key, item in value.items())
    return False


def encoded_arguments_reflect(text, secrets):
    try:
        # Preserve duplicate keys for inspection instead of losing earlier values.
        decoded = json.loads(text, object_pairs_hook=lambda pairs: list(pairs))
    except (ValueError, RecursionError):
        return False
    return contains(decoded, secrets)


def reflected(value, secrets):
    if contains(value, secrets):
        return True
    if isinstance(value, (list, tuple)):
        return any(reflected(item, secrets) for item in value)
    if not isinstance(value, dict):
        return False
    arguments = value.get('arguments')
    if isinstance(arguments, str) and encoded_arguments_reflect(arguments, secrets):
        return True
    output = value.get('output')
    if isinstance(output, list):
        texts = []
        for item in output:
            if isinstance(item, dict) and item.get('type') == 'message' and item.get('role') == 'assistant':
                for part in item.get('content', []) if isinstance(item.get('content'), list) else []:
                    if isinstance(part, dict):
                        text = part.get('text') if part.get('type') == 'output_text' else part.get('refusal') if part.get('type') == 'refusal' else None
                        if isinstance(text, str):
                            texts.append(text)
        if contains(''.join(texts), secrets):
            return True
    return any(reflected(item, secrets) for item in value.values())


class StreamGuard:
    def __init__(self, secrets):
        self.secrets = secrets
        self.tail = ''
        self.tail_limit = max((len(s) for s in secrets), default=1) - 1
        self.arguments = {}

    def check(self, event):
        if reflected(event, self.secrets):
            raise AuthError('known credential reflection')
        kind, delta = event.get('type'), event.get('delta')
        if kind in ('response.output_text.delta', 'response.refusal.delta') and isinstance(delta, str):
            combined = self.tail + delta
            if contains(combined, self.secrets):
                raise AuthError('known credential reflection')
            self.tail = combined[-self.tail_limit:] if self.tail_limit else ''
        if kind == 'response.function_call_arguments.delta' and isinstance(delta, str):
            key = event.get('item_id', event.get('output_index'))
            if type(key) not in (str, int) or (isinstance(key, str) and len(key) > 256):
                raise AuthError('invalid credential guard channel')
            self.arguments.setdefault(key, bytearray()).extend(delta.encode('utf8'))
            if len(self.arguments) > 256 or len(self.arguments[key]) > 1024 * 1024:
                raise AuthError('credential guard channel limit')
        if kind == 'response.completed':
            if any(encoded_arguments_reflect(text, self.secrets) for text in self.arguments.values()):
                raise AuthError('known credential reflection')
