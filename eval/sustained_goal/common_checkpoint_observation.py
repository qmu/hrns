"""Future live comparison checkpoint evidence. Never supplies grader feedback."""
import json
from pathlib import Path
import shutil
from checkpoint import verify
from complete_checkpoint import evaluate
from log_review import digest,evidence


def observe(checkpoint,output,command_snapshot,command_records,*,dependency_mirror,invoices,refunds):
    checkpoint=Path(checkpoint);command_snapshot=Path(command_snapshot);command_records=Path(command_records)
    manifest=verify(checkpoint)
    if command_snapshot.resolve().is_relative_to(checkpoint.resolve()):raise ValueError('command snapshot must be outside checkpoint')
    # Caller holds the registered executor/server/wallet quiescence guard throughout.
    shutil.copytree(command_records,command_snapshot)
    before=evidence(command_records) if any(command_records.iterdir()) else []
    copied=evidence(command_snapshot) if any(command_snapshot.iterdir()) else []
    if copied!=before:raise ValueError('command evidence changed during checkpoint snapshot')
    association=dict(kind='checkpoint_command_association_v1',checkpoint_manifest_sha256=digest((checkpoint/'manifest.json').read_bytes()),
                     commands=[dict(id=r['id'],sequence=r['receipt']['sequence']) for r in copied],
                     status='observed' if copied else 'unexercised',
                     scope='Parent-protected same-service snapshot under caller quiescence; hashes are not authentication')
    # Keep metadata beside, never inside, the exact native receipt sequence.
    association_path=command_snapshot.with_name(command_snapshot.name+'-association.json')
    with association_path.open('x') as stream:stream.write(json.dumps(association,indent=2)+'\n')
    result=evaluate(checkpoint,output,dependency_mirror=dependency_mirror,invoices=invoices,refunds=refunds)
    if verify(checkpoint)!=manifest:raise ValueError('checkpoint changed across composite observation')
    after=evidence(command_records) if any(command_records.iterdir()) else []
    if after!=before:raise ValueError('command evidence changed across composite observation')
    return result
