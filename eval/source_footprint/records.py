"""Read plain or losslessly compressed evidence with a bounded expansion."""
import gzip,json
from pathlib import Path


def read_json(path,limit=64*1024*1024):
    path=Path(path)
    if not path.exists():path=Path(str(path)+'.gz')
    opener=gzip.open if path.suffix=='.gz' else open
    with opener(path,'rb') as stream:raw=stream.read(limit+1)
    if len(raw)>limit:raise ValueError('evidence expansion bound exceeded')
    return json.loads(raw)
