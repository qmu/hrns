"""Build immutable offline/live dogfood images; never starts model inference."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from container_worker import Docker, build_worker_image, pinned

ROOT = Path(__file__).resolve().parents[1]


def prepare(worker, helper_image, directory, docker, *, validator_kind='workflow'):
    validators = {'workflow': ('workflow-validator.js', 'workflow-check'),
                  'inspection': ('inspection-validator.js', 'inspection-check'),
                  'inspection_v3': ('inspection-validator.js', 'inspection-check-v3')}
    if validator_kind not in validators:
        raise ValueError('unknown fixed validator')
    source_name, executable_name = validators[validator_kind]
    directory.mkdir(mode=0o700)
    helper = docker.inspect(pinned(helper_image))
    if helper.get('Config', {}).get('Volumes'):
        raise ValueError('helper must not declare writable volumes')
    subject = build_worker_image(worker, docker, directory/'worker')
    build = directory/'validator'
    build.mkdir(mode=0o700)
    shutil.copyfile(worker, build/'hrns')
    shutil.copyfile(ROOT/'examples'/source_name, build/executable_name)
    for file in build.iterdir():
        file.chmod(0o555)
    # BuildKit accepts a local image tag rather than an image-ID FROM operand.
    # The tag names the full frozen ID and is verified before building.
    base_tag = 'hrns-workflow-validator-base:' + helper_image.removeprefix('sha256:')
    docker.run(['tag', helper_image, base_tag])
    if json.loads(docker.run(['image', 'inspect', base_tag]))[0]['Id'] != helper_image:
        raise ValueError('validator base image identity changed')
    (build/'Dockerfile').write_text(
        f'FROM {base_tag}\nCOPY hrns {executable_name} /hrns-validator/\n')
    iid = build/'image-id'
    docker.run(['build', '--network=none', '--pull=false', '--platform=linux/arm64',
                '--iidfile', str(iid), str(build)], timeout=120)
    validator_image = pinned(iid.read_text().strip())
    metadata = docker.inspect(validator_image)
    if metadata.get('Config', {}).get('Volumes'):
        raise ValueError('validator image must not declare writable volumes')
    return dict(worker=subject, helper_image=helper_image, validator_image=validator_image,
                validator_sha256=hashlib.sha256((build/executable_name).read_bytes()).hexdigest(),
                validator_kind=validator_kind, validator_path='/hrns-validator/'+executable_name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', type=Path, required=True)
    parser.add_argument('--helper-image', required=True)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--validator-kind', choices=['workflow', 'inspection', 'inspection_v3'], default='workflow')
    args = parser.parse_args()
    result = prepare(args.worker.resolve(strict=True), args.helper_image, args.directory.resolve(), Docker(),
                     validator_kind=args.validator_kind)
    (args.directory/'images.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
