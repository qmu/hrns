"""Offline six-step native integration; real TLS, PDFs and Docker, scripted model.

Python drives this evaluator. The legacy condition uses Python inside its selected
task image; NativeSixStepNoPythonTests uses Lua and native CLI tools instead.
Neither condition imports a legacy Python fleet/controller/broker into the product.
Select installed immutable images with HRNS_NATIVE_PIPELINE_IMAGE or
HRNS_NATIVE_TOOLS_IMAGE respectively.
"""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest

from mockworld import portal, storage
from test_native_secret_broker import certificates
from test_native_web import call, finish

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("HRNS_SECRET_BIN", ROOT / "target/debug/hrns"))
IMAGE = os.environ.get("HRNS_NATIVE_PIPELINE_IMAGE")
DOCKER = os.environ.get("HRNS_NATIVE_DOCKER_PROGRAM", "/usr/local/bin/docker")


class NativeSixStepTests(unittest.TestCase):
    browser = False
    python_free = False
    retained_extractor = False
    retained_csv = False
    product_recipes = False
    image = IMAGE
    def test_portal_pdfs_json_csv_duckdb_and_remote_bytes(self):
        if not self.image:
            self.skipTest('set the class-specific installed immutable task image ID')
        with tempfile.TemporaryDirectory(prefix="hrns-native-six-", dir="/tmp") as temporary:
            base = Path(temporary)
            root, certs = base / "workspace", base / "certs"
            root.mkdir()
            certs.mkdir()
            certificates(certs)
            secrets = {"user": "native-test-alice", "pw": "CANARY-native-six-password",
                       "s3": "CANARY-native-six-s3", "drive": "CANARY-native-six-drive"}
            for name, value in secrets.items():
                (base / name).write_text(value)
                (base / name).chmod(0o600)
            site = portal.serve(0, secrets["user"], secrets["pw"], certs=certs)
            store = storage.serve(0, secrets["s3"], secrets["drive"], tls_certs=certs)
            for server in (site, store):
                threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                self.run_pipeline(base, root, certs, secrets, site, store)
            finally:
                for server in (site, store):
                    server.shutdown()
                    server.server_close()

    def run_pipeline(self, base, root, certs, secrets, site, store):
        portal_url = f"https://127.0.0.1:{site.server_port}"
        storage_url = f"https://127.0.0.1:{store.server_port}"
        policy = {"version": 1, "secrets": {name: {"file": str(base / name)} for name in secrets},
                  "actions": {}}
        policy["secrets"]["cert"] = {"file": str(certs / "client-bundle.pem"), "kind": "client_cert"}
        policy["actions"]["portal"] = {"origins": [portal_url], "secrets": ["user", "pw", "cert"],
            "client_cert": "cert", "ca": str(certs / "ca.pem"), "login": {
                "url": portal_url + "/login", "method": "POST", "form": {"user": "{{user}}", "password": "{{pw}}"}}}
        for name in ("s3", "drive"):
            policy["actions"][name] = {"origins": [storage_url], "secrets": [name], "ca": str(certs / "ca.pem")}
        policy_path = base / "policy.json"
        policy_path.write_text(json.dumps(policy))
        policy_path.chmod(0o600)
        config = base / "config.json"
        docker = {"program": DOCKER, "images": [self.image]}
        if self.browser:
            program = '/usr/bin/chromium' if self.python_free else '/opt/ms-playwright/chromium-1140/chrome-linux/chrome'
            docker['browser'] = dict(image=self.image,program=program)
        config.write_text(json.dumps({"secret_broker": str(policy_path), "file_bytes": 4 * 1024 * 1024,
            "docker": docker}))
        (root / "broker.lua").write_text((ROOT / "recipes/broker_http.lua").read_text())
        if self.browser:
            (root / 'browser.lua').write_text((ROOT / 'recipes/browser.lua').read_text())
        if self.python_free:
            extractor = (ROOT / 'eval/evidence/native-poppler-observed-development-1-sources/round-1.lua'
                         if self.retained_extractor else ROOT / 'recipes/invoice_extract.lua'
                         if self.product_recipes else ROOT / 'eval/fixtures/native_invoice_extract.lua')
            if self.retained_extractor:
                self.assertEqual(hashlib.sha256(extractor.read_bytes()).hexdigest(),
                    '24100ab6b56fcd5307d013a6eee6b88f5f53632f94732a91dc49342a30c5c129')
                self.assertNotIn('python', extractor.read_text().lower())
            (root / 'extract.lua').write_bytes(extractor.read_bytes())
            csv_source = (ROOT / 'eval/evidence/native-csv-recovery-development-1-sources/round-1.lua'
                          if self.retained_csv else ROOT / ('recipes/invoice_csv.lua' if self.product_recipes
                          else 'eval/fixtures/native_invoice_csv.lua'))
            if self.retained_csv:
                self.assertEqual(hashlib.sha256(csv_source.read_bytes()).hexdigest(),
                    '62fe9d2e072fa505b326da29e109b089b89366af7c92f825864316907fab3c03')
                self.assertNotIn('python', csv_source.read_text().lower())
            (root / 'csv.lua').write_bytes(csv_source.read_bytes())
            if self.product_recipes:
                (root / 'database.lua').write_text((ROOT / 'recipes/csv_duckdb.lua').read_text())
        invoices = json.loads((ROOT / "eval/mockworld/invoices.json").read_text())
        fields = (("number", "date", "customer", "net", "tax", "total") if self.python_free
                  else ("number", "date", "total"))
        expected = [{k: row[k] for k in fields} for row in invoices if row["date"].startswith("2026-09")]
        names = [row["number"] for row in expected]
        pdfs, records = [f"pdfs/{n}.pdf" for n in names], [f"json/{n}.json" for n in names]
        def step(name, outputs, after=(), inputs=(), broker=False):
            return {"id": name, "objective": "Execute " + name + " and inspect its results.", "preset": "minimum",
                    "image": self.image, "plugins": ["broker.lua"] if broker else [], "after": list(after),
                    "inputs": list(inputs), "outputs": outputs}
        def inputs(source, files):
            return [{"step": source, "from": file, "to": file} for file in files]
        spec = {"id": "invoices", "output_prefix": "runs", "steps": [
            step("download", pdfs, broker=True),
            step("extract", records, ["download"], inputs("download", pdfs)),
            step("csv", ["invoices.csv"], ["extract"], inputs("extract", records)),
            step("database", ["invoices.duckdb"], ["csv"], inputs("csv", ["invoices.csv"])),
            step("s3", [], ["database"], inputs("database", ["invoices.duckdb"]), broker=True),
            step("drive", [], ["download", "s3"], inputs("download", pdfs), broker=True)]}
        if self.browser: spec['steps'][0]['plugins']=['browser.lua']
        if self.python_free:
            spec['steps'][1]['plugins']=['extract.lua']
            spec['steps'][2]['plugins']=['csv.lua']
            if self.product_recipes: spec['steps'][3]['plugins']=['database.lua']
        (root / "pipeline.json").write_text(json.dumps(spec))
        def http(action, url, **kwargs):
            return call("broker_http", {"action": action, "url": url, **kwargs})
        def command(code):
            return call("exec", {"argv": ["python", "-c", code]})
        messages = [call("run_pipeline", {"specification": "pipeline.json"}),
            http("portal", portal_url + "/reports"),
            http("portal", portal_url + "/reports", method="POST", form={"period": "2026-09"})]
        messages += [http("portal", portal_url + "/pdf/" + n, save_as=f"pdfs/{n}.pdf") for n in names]
        if self.browser:
            steps=[dict(op='navigate',url=portal_url+'/login'),dict(op='fill',selector='#user',value='{{user}}'),
                dict(op='fill',selector='#password',value='{{pw}}'),dict(op='click',selector='#submit'),dict(op='wait',selector='#reports'),
                dict(op='click',selector='#reports'),dict(op='wait',selector='#period'),dict(op='fill',selector='#period',value='2026-09'),
                dict(op='click',selector='#search'),dict(op='wait',selector='#results')]
            steps += [dict(op='download',selector=f'a[href="/pdf/{n}"]',save_as=f'pdfs/{n}.pdf') for n in names]
            messages=[call('run_pipeline',dict(specification='pipeline.json')),call('browser_run',dict(action='portal',steps=steps))]
        messages += [finish()]
        if self.python_free:
            extractor_args = {} if self.retained_extractor else {'pdfs': pdfs}
            csv_args = ({} if self.retained_csv else
                {'records': records, 'output': 'invoices.csv'} if self.product_recipes else {'records': records})
            csv_tool = 'bundle_csv' if self.retained_csv else 'make_invoice_csv'
            database_call = (call('csv_to_duckdb', {'input': 'invoices.csv',
                'output': 'invoices.duckdb', 'table': 'invoices'}) if self.product_recipes else
                call('exec', {'argv': ['duckdb', 'invoices.duckdb', '-c',
                    "CREATE TABLE invoices AS SELECT * FROM read_csv_auto('invoices.csv')"]}))
            messages += [call('extract_invoices', extractor_args), finish(),
                call(csv_tool, csv_args), finish(), database_call, finish()]
        else:
            messages += [command(
                "import pdfplumber,json,glob,os,re\nos.makedirs('json',exist_ok=True)\n"
                "for p in sorted(glob.glob('pdfs/*.pdf')):\n"
                " with pdfplumber.open(p) as pdf: text=pdf.pages[0].extract_text()\n"
                " g=lambda pattern:re.search(pattern,text).group(1)\n"
                " row={'number':g(r'Invoice no. (\\S+)'),'date':g(r'Date (\\S+)'),'total':int(g(r'Total ([\\d,]+)').replace(',',''))}\n"
                " with open('json/'+row['number']+'.json','w') as f: json.dump(row,f)"), finish(), command(
                "import csv,json,glob\nrows=[json.load(open(p)) for p in sorted(glob.glob('json/*.json'))]\n"
                "with open('invoices.csv','w',newline='') as f:\n"
                " w=csv.DictWriter(f,fieldnames=['number','date','total']);w.writeheader();w.writerows(rows)"), finish(), command(
                "import duckdb\ncon=duckdb.connect('invoices.duckdb')\n"
                "con.execute(\"create table invoices as select * from read_csv_auto('invoices.csv')\")\ncon.close()"), finish()]
        messages += [http("s3", storage_url + "/s3/reports/2026-09.duckdb", method="PUT", body_file="invoices.duckdb",
                 headers={"Authorization": "Bearer {{s3}}"}), finish()]
        messages += [http("drive", storage_url + "/drive/invoices/" + n + ".pdf", method="POST", body_file=f"pdfs/{n}.pdf",
                          headers={"Authorization": "Bearer {{drive}}"}) for n in names]
        messages += [finish(), {"role": "assistant", "content": "Pipeline execution returned; verify artifacts independently."}]
        if self.python_free:
            self.assertNotIn('"python"', json.dumps(messages).lower())
        fixture = base / "fixture.json"
        fixture.write_text(json.dumps(messages))
        result = self.execute_pipeline(base, root, certs, config, fixture)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        report_path = getattr(self, 'pipeline_report_path', root / "runs/invoices-main-1/report.json")
        self.assertTrue(report_path.exists(), result.stdout.decode())
        report = json.loads(report_path.read_text())
        self.assertEqual(report["status"], "completed", [(s['id'], s.get('status'), s.get('error'))
            for s in report['steps']])
        self.assertEqual([s["status"] for s in report["steps"]], ["completed"] * 6)
        by_id = {s["id"]: s for s in report["steps"]}
        self.assertTrue(by_id["download"].get("executor_receipts"))
        if self.browser:
            self.assertTrue(any(receipt.get("surface") == "browser" for receipt in
                by_id["download"]["executor_receipts"]))
        def artifact(stage, name):
            receipt = by_id[stage]["manifest"][name]
            data = (root / receipt["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), receipt["sha256"])
            return data
        self.assertEqual([json.loads(artifact("extract", f"json/{n}.json")) for n in names], expected)
        rows = list(csv.DictReader(io.StringIO(artifact("csv", "invoices.csv").decode())))
        numeric = ("net", "tax", "total") if self.python_free else ("total",)
        self.assertEqual([{key: int(value) if key in numeric else value for key, value in row.items()}
                          for row in rows], expected)
        remote_db = store.state["s3"]["reports/2026-09.duckdb"]
        self.assertEqual(remote_db, artifact("database", "invoices.duckdb"))
        # Independently query the *remote* bytes, not just the local receipt or file magic.
        (base / "remote.duckdb").write_bytes(remote_db)
        verifier = (["duckdb", "-csv", "-noheader", "-readonly", "/remote.duckdb", "-c",
            "select number, cast(date as varchar), customer, net, tax, total from invoices order by number"] if self.python_free else
            ["python", "-c", "import duckdb,json; c=duckdb.connect('/remote.duckdb',read_only=True); "
             "print(json.dumps(c.execute('select number, cast(date as varchar), total from invoices order by number').fetchall()))"])
        local_duckdb=shutil.which('duckdb') if self.python_free else None
        if local_duckdb:
            query=subprocess.run([local_duckdb,'-csv','-noheader','-readonly',
                str(base/'remote.duckdb'),'-c',
                'select number, cast(date as varchar), customer, net, tax, total '
                'from invoices order by number'],capture_output=True,timeout=30)
        else:
            query = subprocess.run([DOCKER, "run", "--rm", "--network=none", "--read-only",
                "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user", f"{os.getuid()}:{os.getgid()}",
                "--mount", f"type=bind,src={base / 'remote.duckdb'},dst=/remote.duckdb,readonly", self.image,
                *verifier], capture_output=True, timeout=30)
        self.assertEqual(query.returncode, 0, query.stderr.decode())
        actual_rows = ([[number, date, customer, int(net), int(tax), int(total)]
                        for number, date, customer, net, tax, total in csv.reader(io.StringIO(query.stdout.decode()))]
                       if self.python_free else json.loads(query.stdout))
        self.assertEqual(actual_rows, [[r[key] for key in fields] for r in expected])
        self.assertEqual(sorted(store.state["drive"]["invoices"]), [n + ".pdf" for n in names])
        for n in names:
            original = (ROOT / "eval/mockworld/pdfs" / (n + ".pdf")).read_bytes()
            self.assertEqual(artifact("download", f"pdfs/{n}.pdf"), original)
            self.assertEqual(store.state["drive"]["invoices"][n + ".pdf"], original)
        exposed = result.stdout + result.stderr + b"".join(p.read_bytes() for p in root.rglob("*") if p.is_file())
        for value in [*secrets.values(), *site.state["sessions"], (certs / "client.key").read_text()]:
            self.assertNotIn(value.encode(), exposed)
        record = json.loads((root / ".hrns/native-executor.record").read_text())
        self.assertEqual(record["status"], "removed", record)
        containers = subprocess.run([DOCKER, "--host", record["endpoint"], "ps", "-aq",
            "--filter", "id=" + record["id"]], capture_output=True, timeout=15)
        self.assertEqual(containers.returncode, 0, containers.stderr.decode())
        self.assertEqual(containers.stdout.strip(), b"")

    def execute_pipeline(self, base, root, certs, config, fixture):
        return subprocess.run([str(BIN), "--root", str(root), "--preset", "full", "--config", str(config),
            "--fixture", str(fixture), "--json", "-p", "Run pipeline.json"], capture_output=True, timeout=180,
            env={"PATH": "", "HOME": str(base)})


class NativeSixStepNoPythonTests(NativeSixStepTests):
    browser = True
    python_free = True
    image = os.environ.get("HRNS_NATIVE_TOOLS_IMAGE")


class NativeSixStepRetainedExtractorTests(NativeSixStepNoPythonTests):
    """Use the exact accepted model-generated extractor in an all-native toolchain."""
    retained_extractor = True


class NativeSixStepRetainedProductRecipesTests(NativeSixStepRetainedExtractorTests):
    """Retained generated extractor plus selectable Lua CSV and DuckDB recipes."""
    product_recipes = True


class NativeSixStepProductRecipesTests(NativeSixStepNoPythonTests):
    """The complete six-stage native path uses selectable product Lua recipes."""
    product_recipes = True


class NativeSixStepRetainedGeneratedCsvTests(NativeSixStepRetainedProductRecipesTests):
    """Reuse both accepted model-generated Lua sources with the native CLI database recipe."""
    retained_csv = True


if __name__ == "__main__":
    unittest.main()
