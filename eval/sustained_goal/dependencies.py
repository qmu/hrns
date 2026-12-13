"""Public, frozen offline vendor source. Never inherit parent Cargo configuration."""
import json
from pathlib import Path


def configure(cargo_home, mirror):
    cargo_home,mirror=Path(cargo_home),Path(mirror).resolve(strict=True)
    if not mirror.is_dir() or not any(mirror.glob('*/.cargo-checksum.json')):
        raise ValueError('registered Cargo vendor directory required')
    text='[source.crates-io]\nreplace-with="sustained-vendor"\n[source.sustained-vendor]\ndirectory='+json.dumps(str(mirror))+'\n[net]\noffline=true\n'
    path=cargo_home/'config.toml'
    with path.open('x') as stream:stream.write(text)
    return path
