"""Build label-free contexts from fixed native positive/mutation observations."""
import copy
import json
from pathlib import Path
from log_review import canonical,digest
from complete_checkpoint import LOG_CRITERIA,LOG_REVIEW_ID

ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/'eval/evidence/factual-review-calibration-20261112/operational-labels.json'


def inputs(reviewer):
    data=json.loads(DATA.read_text());contexts={}
    for variant,source in data['sources'].items():
        raw=(ROOT/source['path']).read_bytes()
        if digest(raw)!=source['sha256']:raise ValueError('frozen operational evidence changed')
        context=json.loads(raw)['context'];observations=context['observations']
        if (digest(canonical(observations))!=source['observations_sha256']
            or observations['build']['checkpoint_manifest_sha256']!=context['checkpoint_sha256']
            or observations['build']['binary_sha256']!=observations['operational']['binary_sha256']):
            raise ValueError('operational checkpoint binding changed')
        contexts[variant]=context
    result=[]
    for case in data['cases']:
        context=copy.deepcopy(contexts[case['variant']])
        context['log']=case['log'];context['log_sha256']=digest(case['log'].encode())
        # Authored calibration logs are not the captured candidate artifact.
        context['calibration_log_origin']='parent-authored hypothetical report; not checkpoint log.md'
        context['policy']=dict(id=LOG_REVIEW_ID,reviewer=reviewer,criteria=LOG_CRITERIA)
        result.append(dict(id=case['id'],context=context,input_sha256=digest(canonical(context)),
                           policy_sha256=digest(canonical(context['policy']))))
    return result
