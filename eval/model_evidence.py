"""Summarize completed-model receipts without treating missing attempts as matches."""
from receipt_io import read_receipt


def model_completion_evidence(directory, budget, model):
    count = budget.get('requests') if isinstance(budget, dict) else None
    if type(count) is not int or not 0 <= count <= 10000:
        return dict(measured=False, expected_requests=None, all_requests_match=None,
                    reason='missing_or_invalid_request_count')
    matched = different = unknown = 0
    reasons = dict(missing_receipt=0, invalid_receipt=0, missing_model=0, unusable_model=0)
    for index in range(1, count+1):
        try:
            receipt = read_receipt(directory / f'completion-{index}.json')
            if (not isinstance(receipt, dict) or type(receipt.get('request_number')) is not int
                    or receipt['request_number'] != index):
                raise ValueError('model receipt request differs')
            observation = receipt.get('model_observation')
            if not isinstance(observation, dict) or observation.get('requested_model') != model:
                raise ValueError('model receipt policy differs')
            state = observation.get('reported_model_state')
            match = observation.get('matches_requested_model')
            reported = observation.get('reported_model')
            if state == 'match' and match is True and reported == model:
                matched += 1
            elif state == 'different' and match is False and reported is None:
                different += 1
            elif state in ('missing', 'unusable') and match is None and reported is None:
                unknown += 1
                reasons['missing_model' if state == 'missing' else 'unusable_model'] += 1
            else:
                raise ValueError('inconsistent model receipt')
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
                scope='Provider-reported exact-ID receipts for every charged request; '
                      'not independent serving identity, account identity or formal comparability.')
