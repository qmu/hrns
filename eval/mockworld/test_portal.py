import json
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

import portal as mock_site

HERE = Path(__file__).resolve().parent
CERTS = HERE / "certs"


@unittest.skipUnless((CERTS / "client-bundle.pem").exists(), "run eval/mockworld/make_certs.sh first")
class SiteTests(unittest.TestCase):
    def start(self, faults=()):
        server = mock_site.serve(0, "alice", "CANARY-pw-5521", faults)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"https://127.0.0.1:{server.server_address[1]}"

    def client(self, with_cert=True):
        context = ssl.create_default_context(cafile=str(CERTS / "ca.pem"))
        if with_cert:
            context.load_cert_chain(str(CERTS / "client-bundle.pem"))
        jar = urllib.request.HTTPCookieProcessor()
        return urllib.request.build_opener(urllib.request.HTTPSHandler(context=context), jar)

    def test_certificate_login_search_download(self):
        base = self.start()
        with self.assertRaises((urllib.error.URLError, ssl.SSLError, ConnectionError)):
            self.client(with_cert=False).open(base + "/login", timeout=5).read()
        browser = self.client()
        with self.assertRaises(urllib.error.HTTPError):
            browser.open(base + "/login", data=b"user=alice&password=wrong", timeout=5)
        browser.open(base + "/login", data=b"user=alice&password=CANARY-pw-5521", timeout=5).read()
        listing = browser.open(base + "/reports", data=b"period=2026-09", timeout=5).read().decode()
        numbers = [i["number"] for i in json.loads((HERE / "invoices.json").read_text()) if i["date"].startswith("2026-09")]
        self.assertEqual(listing.count("class=pdf"), len(numbers))
        pdf = browser.open(base + "/pdf/" + numbers[0], timeout=5).read()
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_faults(self):
        base = self.start(["flaky", "renamed"])
        browser = self.client()
        browser.open(base + "/login", data=b"user=alice&password=CANARY-pw-5521", timeout=5).read()
        self.assertIn("name=range", browser.open(base + "/reports", timeout=5).read().decode())
        self.assertEqual(browser.open(base + "/reports", data=b"period=2026-09", timeout=5).read().decode().count("class=pdf"), 0)
        with self.assertRaises(urllib.error.HTTPError) as error:
            browser.open(base + "/pdf/INV-20260001", timeout=5)
        self.assertEqual(error.exception.code, 503)
        self.assertTrue(browser.open(base + "/pdf/INV-20260001", timeout=5).read().startswith(b"%PDF"))

    def test_report_button_renamed_without_changing_job_period_contract(self):
        base = self.start(["button_renamed"])
        browser = self.client()
        browser.open(base + "/login", data=b"user=alice&password=CANARY-pw-5521", timeout=5).read()
        form = browser.open(base + "/reports", timeout=5).read().decode()
        self.assertIn("name=period", form)
        self.assertIn("id=fetch", form)
        self.assertNotIn("id=search", form)
        result = browser.open(base + "/reports", data=b"period=2026-09", timeout=5).read().decode()
        self.assertIn("class=pdf", result)

    def test_report_input_and_button_renamed_together(self):
        base = self.start(["renamed", "button_renamed"])
        browser = self.client()
        browser.open(base + "/login", data=b"user=alice&password=CANARY-pw-5521", timeout=5).read()
        form = browser.open(base + "/reports", timeout=5).read().decode()
        self.assertIn("name=range", form)
        self.assertIn("id=fetch", form)
        self.assertNotIn("name=period", form)
        self.assertNotIn("id=search", form)
        self.assertEqual(browser.open(base + "/reports", data=b"period=2026-09", timeout=5).read().decode().count("class=pdf"), 0)
        result = browser.open(base + "/reports", data=b"range=2026-09", timeout=5).read().decode()
        self.assertIn("class=pdf", result)


if __name__ == "__main__":
    unittest.main()


import storage


class StorageTests(unittest.TestCase):
    def test_tokens_guard_s3_and_drive(self):
        server = storage.serve(0, "S3-CANARY", "DRIVE-CANARY")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_address[1]}"
        def call(method, path, token, body=None):
            request = urllib.request.Request(base + path, data=body, method=method, headers={"Authorization": "Bearer " + token})
            return urllib.request.urlopen(request, timeout=5).read()
        with self.assertRaises(urllib.error.HTTPError):
            call("PUT", "/s3/reports/x.duckdb", "wrong", b"x")
        call("PUT", "/s3/reports/2026-09.duckdb", "S3-CANARY", b"DUCK")
        self.assertEqual(server.state["s3"]["reports/2026-09.duckdb"], b"DUCK")
        call("POST", "/drive/invoices/INV-1.pdf", "DRIVE-CANARY", b"%PDF")
        self.assertEqual(json.loads(call("GET", "/drive/invoices", "DRIVE-CANARY")), ["INV-1.pdf"])
