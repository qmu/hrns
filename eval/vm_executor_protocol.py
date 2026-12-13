"""Fail-closed translation from readonly development VM receipts to worker wire results."""
from arm64_vm_probe import validate_node_argv


def validate_request(request):
    if not isinstance(request, dict) or set(request) != {'argv', 'timeout_secs', 'output_limit'}:
        raise ValueError('unsupported VM executor fields')
    validate_node_argv(request['argv'])
    # The current guest has fixed limits. Reject unsupported policies explicitly.
    if type(request['timeout_secs']) is not int or request['timeout_secs'] != 10:
        raise ValueError('development VM requires timeout_secs=10')
    if type(request['output_limit']) is not int or not 1 <= request['output_limit'] <= 65536:
        raise ValueError('development VM requires output_limit in 1..65536 per channel')


def response(report, output_limit=65536):
    if type(output_limit) is not int or not 1 <= output_limit <= 65536:
        raise ValueError('invalid VM response output limit')
    if (not isinstance(report, dict) or report.get('probe_passed') is not True
            or type(report.get('qemu_exit_code')) is not int or report.get('qemu_exit_code') != 0
            or report.get('capture_cleanup_confirmed') is not True
            or report.get('error_kind') is not None or report.get('report_phase') != 'complete'):
        raise ValueError('VM execution or cleanup was not confirmed')
    result = report.get('execution')
    if not isinstance(result, dict) or result.get('measured') is not True:
        raise ValueError('missing VM execution receipt')
    for key in ('truncated', 'timed_out', 'pipes_eof', 'complete_output'):
        if type(result.get(key)) is not bool:
            raise ValueError('invalid VM execution flags')
    for key in ('stdout', 'stderr'):
        value = result.get(key)
        # UTF-8 replacement can expand original guest bytes up to threefold.
        if not isinstance(value, str) or len(value.encode('utf8')) > 3 * 65536:
            raise ValueError('invalid VM output')
    code = result.get('exit_code')
    if type(code) is not int or not -1 <= code <= 255:
        raise ValueError('invalid VM exit code')
    complete = not result['truncated'] and not result['timed_out'] and result['pipes_eof']
    if result['complete_output'] != complete:
        raise ValueError('inconsistent VM completion flags')
    if not result['pipes_eof'] and not (result['truncated'] or result['timed_out']):
        raise ValueError('VM command left incomplete output pipes')
    if code == -1 and not result['timed_out']:
        raise ValueError('VM command terminated without an exit status')
    outputs = {key: result[key].encode('utf8')[:output_limit].decode('utf8', 'ignore')
               for key in ('stdout', 'stderr')}
    clipped = any(len(result[key].encode('utf8')) > output_limit for key in outputs)
    return {'exit_code': None if code == -1 else code, **outputs,
            'truncated': result['truncated'] or clipped, 'timed_out': result['timed_out'],
            'cleanup_confirmed': True}
