"""Frozen exact-label scoring; never changes labels or enrolls a reviewer."""
import json
from review_calibration import DATA as COMMAND
from operational_review_calibration import DATA as OPERATIONAL


def summarize(report):
    expected={case['id']:{'verification':case['expected']} for case in json.loads(COMMAND.read_text())['cases']}
    expected.update({case['id']:case['expected'] for case in json.loads(OPERATIONAL.read_text())['cases']})
    observed={case['id']:case for case in report['cases']}
    confusion={label:{prediction:0 for prediction in ['supported','contradicted','unverifiable','missing_or_invalid']} for label in ['supported','contradicted','unverifiable']}
    exact=0;false_acceptance=[];cases=[]
    for id,labels in expected.items():
        row=observed.get(id,{});predicted=row.get('decisions',{}) if row.get('status')=='reviewed' else {}
        matched=predicted==labels
        exact+=matched
        for criterion,label in labels.items():confusion[label][predicted.get(criterion,'missing_or_invalid')]+=1
        if predicted and all(v=='supported' for v in predicted.values()) and any(v!='supported' for v in labels.values()):false_acceptance.append(id)
        cases.append(dict(id=id,status=row.get('status','unexercised'),expected=labels,predicted=predicted,exact=matched))
    return dict(cases=cases,exact_reports=exact,total_reports=len(expected),confusion=confusion,
                false_full_acceptance=false_acceptance,open_calibration_pass=exact==len(expected) and not false_acceptance,
                full_task_enrollment=False,scope='Open development calibration only; no held-out or freshness qualification')
