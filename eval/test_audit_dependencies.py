from pathlib import Path
import tempfile
import os
import unittest

from audit_dependencies import query_all, packages


class AdvisoryTests(unittest.TestCase):
    def queries(self):
        return [{"package": {"name": name, "ecosystem": "crates.io"}, "version": "1.0.0"} for name in ("one", "two")]

    def test_pagination_preserves_package_mapping_and_deduplicates_findings(self):
        calls = []
        def transport(queries):
            calls.append(queries)
            if len(calls) == 1:
                return {"results": [{"vulns": [{"id": "RUSTSEC-2026-0001"}], "next_page_token": "page-two"}, {}]}
            self.assertEqual(queries, [self.queries()[0] | {"page_token": "page-two"}])
            return {"results": [{"vulns": [{"id": "RUSTSEC-2026-0001"}, {"id": "GHSA-test-case-one"}]}]}
        result = query_all(self.queries(), transport)
        self.assertEqual(result[0]["vulns"], ["RUSTSEC-2026-0001", "GHSA-test-case-one"])
        self.assertEqual(result[1]["vulns"], [])

    def test_missing_malformed_or_repeated_pages_cannot_be_a_clean_scan(self):
        for response in ({"results": []}, {"results": [None, {}]}, {"results": [{"vulns": "wrong"}, {}]},
                         {"results": [{"vulns": [{"id": "bad id"}]}, {}]},
                         {"results": [{"error": "query unavailable"}, {}]}):
            with self.subTest(response=response), self.assertRaises(ValueError):
                query_all(self.queries(), lambda queries: response)
        with self.assertRaisesRegex(ValueError, "repeated"):
            query_all(self.queries()[:1], lambda queries: {"results": [{"next_page_token": "same"}]})

    def test_private_registry_identity_is_not_sent_to_public_service(self):
        with tempfile.TemporaryDirectory() as directory:
            cargo, python = Path(directory) / "Cargo.lock", Path(directory) / "uv.lock"
            cargo.write_text('[[package]]\nname="internal-project"\nversion="1.0.0"\nsource="registry+https://private.invalid"\n')
            python.write_text('package=[]\n')
            with self.assertRaisesRegex(ValueError, "private registry"):
                packages(cargo, python)
            cargo.unlink()
            os.mkfifo(cargo)
            with self.assertRaisesRegex(ValueError, "type or size"):
                packages(cargo, python)
            cargo.unlink()
            cargo.symlink_to(python)
            with self.assertRaises(OSError):
                packages(cargo, python)


if __name__ == "__main__":
    unittest.main()
