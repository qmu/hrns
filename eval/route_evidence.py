"""Declared attempted routes for every charged request; never a serving attestation."""
import re
from receipt_io import read_receipt

ENDPOINT = 'https://api.openai.com/v1/responses'


def attempted_route_evidence(directory, budget, model, effort, verbosity, profile):
    if (not all(isinstance(value, str) and 1 <= len(value) <= 256 for value in (model, effort, profile))
            or verbosity not in (None, 'low', 'medium', 'high')):
        return dict(measured=False, expected_requests=None, all_requests_match=None,
                    reason='invalid_expected_policy')
    count = budget.get('requests') if isinstance(budget, dict) else None
    if type(count) is not int or not 0 <= count <= 10000:
        return dict(measured=False, expected_requests=None, all_requests_match=None,
                    reason='missing_or_invalid_request_count')
    matched = different = unknown = 0
    reasons = dict(missing_receipt=0, invalid_receipt=0)
    for index in range(1, count+1):
        try:
            row = read_receipt(directory/f'request-{index}.json')
            if (not isinstance(row, dict) or type(row.get('request_number')) is not int
                    or row['request_number'] != index
                    or any(not isinstance(row.get(key), str) or not 1 <= len(row[key]) <= 256
                           for key in ('endpoint', 'model', 'effort', 'request_profile'))
                    or 'text_verbosity' not in row
                    or row['text_verbosity'] not in (None, 'low', 'medium', 'high')):
                raise ValueError('invalid route receipt')
            native = 'serialized_payload_sha256' in row
            if native and 'semantic_payload_sha256' in row:
                raise ValueError('ambiguous payload encoding')
            digest = row.get('serialized_payload_sha256' if native else 'semantic_payload_sha256')
            if (not isinstance(digest, str) or re.fullmatch('[a-f0-9]{64}', digest) is None
                    or native and (row.get('request_stage') != 'provider_attempt'
                                   or row.get('payload_encoding') != 'serde_json_compact_v1')):
                raise ValueError('invalid payload digest or attempt stage')
            if (row['endpoint'] == ENDPOINT and row['model'] == model and row['effort'] == effort
                    and row['text_verbosity'] == verbosity and row['request_profile'] == profile):
                matched += 1
            else:
                different += 1
        except FileNotFoundError:
            unknown += 1
            reasons['missing_receipt'] += 1
        except (OSError, ValueError, RecursionError):
            unknown += 1
            reasons['invalid_receipt'] += 1
    return dict(measured=count > 0 and unknown == 0, expected_requests=count,
                matched_requests=matched, different_requests=different, unknown_requests=unknown,
                unknown_reasons=reasons,
                all_requests_match=False if different else True if count > 0 and matched == count else None,
                scope='Controller-declared attempted routing of every charged request; not provider receipt, '
                      'completion, serving/account attestation, payload equality or formal comparability.')
