"""Finite orchestration only; caller supplies registered verification and execution.
No CLI, credentials, model selection, retries or implicit inference entry point.
"""
import json
from pathlib import Path
from repeated_comparison import key,summarize

def run(order, output, *, verify, execute, admit=None, qualification_prefix=0):
    # Validate all identities before creating an output or invoking any executor.
    order=json.loads(json.dumps(order))
    if not isinstance(order,list) or len(order)>10000:
        raise ValueError('finite schedule required')
    if type(qualification_prefix) is not int or not 0<=qualification_prefix<=len(order):
        raise ValueError("bounded qualification prefix required")
    summarize(order,[])
    output=Path(output);output.mkdir(mode=0o700)
    (output/'schedule.json').write_text(json.dumps(order,indent=2)+'\n')
    records=[];stop=None
    def save():
        report=summarize(order,records)
        report.update(stopped=stop is not None,stop=stop,executed_slots=len(records))
        (output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
        return report
    save()
    for index,slot in enumerate(order):
        try:
            if verify() is not True:raise ValueError('registration verification not affirmative')
        except Exception as error:
            stop=dict(index=index,phase='before_execution',error_type=type(error).__name__)
            break
        if admit is not None:
            try:
                if admit(dict(slot)) is not True:raise ValueError('admission preflight refused')
            except Exception as error:
                stop=dict(index=index,phase='before_admission',error_type=type(error).__name__)
                break
        directory=output/f'cell-{index:03d}';directory.mkdir(mode=0o700)
        try:
            raw=execute(dict(slot),directory)
            # Keep the raw outcome before validation or a later identity failure.
            (directory/'outcome.json').write_text(json.dumps(raw,indent=2)+'\n')
            if key(raw)!=key(slot) or raw.get('status')=='unexercised':
                raise ValueError('executed slot identity/status differs')
            record=dict(raw)
            if record['status'] in ('accepted','rejected') and (record.get('known_tokens') is None
                or record.get('unresolved_reserved_tokens')!=0):
                record.update(status='inconclusive',reason='usage_unsettled_or_unknown')
            summarize([slot],[record])
        except Exception as error:
            record=dict(slot,status='inconclusive',known_tokens=None,unresolved_reserved_tokens=None,
                reason='execution_or_record_invalid',error_type=type(error).__name__)
        try:
            if verify() is not True:raise ValueError('registration verification not affirmative')
        except Exception as error:
            record.update(status='inconclusive',reason='registration_changed_after_execution',error_type=type(error).__name__)
        records.append(record)
        (directory/'adjudicated.json').write_text(json.dumps(record,indent=2)+'\n')
        if record['status']=='inconclusive':
            stop=dict(index=index,phase='qualification' if index<qualification_prefix else 'after_execution',reason=record.get('reason','inconclusive_outcome'))
        elif index+1==qualification_prefix and any(row['status']!='accepted' for row in records):
            stop=dict(index=index,phase='qualification',reason='qualification_not_accepted')
        save()
        if stop is not None:break
    return save()
