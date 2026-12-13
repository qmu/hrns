"""Capture public native-client API headers on the isolated synthetic Linux route."""
import argparse
import json
from pathlib import Path
from probe_linux_claude import LinuxFixture, run
from probe_missing_harnesses import Handler

PUBLIC = ('anthropic-version', 'anthropic-beta', 'content-type', 'content-length')


def public_headers(headers):
    # Never retain authorization, API keys, cookies, identifiers or arbitrary
    # headers. This control's fake key is checked only as a boolean.
    result = {name: headers.get_all(name, []) for name in PUBLIC}
    result['synthetic_key_only'] = headers.get_all('x-api-key', []) == ['synthetic-local-only']
    result['authorization_absent'] = not headers.get_all('authorization', [])
    return result


class HeaderHandler(Handler):
    def do_POST(self):
        if self.path.split('?', 1)[0] == '/v1/messages':
            self.server.header_records.append(dict(path=self.path, headers=public_headers(self.headers)))
        super().do_POST()


class HeaderFixture(LinuxFixture):
    def __init__(self):
        super().__init__()
        self.header_records = []
        self.RequestHandlerClass = HeaderHandler


def main(output):
    fixtures = []
    def factory():
        fixture = HeaderFixture(); fixtures.append(fixture); return fixture
    result = run(output, fixture_factory=factory)
    (output/'header-driver.py').write_bytes(Path(__file__).read_bytes())
    records = fixtures[0].header_records if fixtures else []
    report = dict(status='inconclusive', external_model_calls=0, credentials_read=False,
                  client_control_status=result['status'], requests=records)
    report['status'] = 'qualified' if (result['status'] == 'qualified' and len(records) == 4
        and all(r['headers']['synthetic_key_only'] and r['headers']['authorization_absent']
                and len(r['headers']['anthropic-version']) == 1
                and len(r['headers']['anthropic-beta']) == 1 for r in records)) else 'inconclusive'
    (output/'headers.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(status=report['status'], requests=len(records), client_status=result['status'])))
    return report['status'] == 'qualified'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    raise SystemExit(not main(args.output.resolve()))
