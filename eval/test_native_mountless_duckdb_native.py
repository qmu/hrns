"""Offline native DuckDB control for the Python-free independent verifier."""
import csv
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from native_mountless_duckdb_grade import remote_database_verifier


IMAGE = 'sha256:a73ed4267b5aef46c40ec69894fad5dbef181937f325ffd330b3c2dc1ef885bd'


@unittest.skipUnless(shutil.which('docker') and shutil.which('duckdb'),
                     'Docker and host DuckDB CLI are required')
class NativeMountlessDuckdbTests(unittest.TestCase):
    def test_python_free_image_queries_uploaded_database_bytes(self):
        with tempfile.TemporaryDirectory(prefix='hrns-duckdb-grade-') as directory:
            path=Path(directory)/'remote.duckdb'
            built=subprocess.run(['duckdb',str(path),
                "create table invoices as select 'INV-1' as number, date '2026-09-01' as date, "
                "'Acme' as customer, 100::integer as net, 10::integer as tax, 110::integer as total"],
                capture_output=True,timeout=15)
            self.assertEqual(built.returncode,0,built.stderr.decode(errors='replace'))
            docker=shutil.which('docker')
            command=[docker,'run','--rm','--network=none','--read-only','--cap-drop=ALL',
                '--security-opt=no-new-privileges','--user','501:20','--mount',
                f'type=bind,src={path},dst=/remote.duckdb,readonly',IMAGE,
                'duckdb','-csv','-noheader','-readonly','/remote.duckdb',
                'select number,cast(date as varchar),customer,net,tax,total from invoices order by number']
            result=remote_database_verifier(subprocess.run,docker,IMAGE)(
                command,capture_output=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
            rows=list(csv.reader(io.StringIO(result.stdout.decode())))
            self.assertEqual(rows,[['INV-1','2026-09-01','Acme','100','10','110']])


if __name__=='__main__':
    unittest.main()
