"""Offline independent grade for a completed prefix plus repaired suffix."""
import csv
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from native_mountless_duckdb_grade import remote_database_verifier
from run_native_pipeline import ROOT, FIELDS, grade


IMAGE='sha256:a73ed4267b5aef46c40ec69894fad5dbef181937f325ffd330b3c2dc1ef885bd'


@unittest.skipUnless(shutil.which('docker') and shutil.which('duckdb'),
                     'Docker and host DuckDB CLI are required')
class RepairedSixStageGradeTests(unittest.TestCase):
    def test_independent_grade_reads_actual_prefix_and_suffix_artifact_trees(self):
        with tempfile.TemporaryDirectory(prefix='hrns-repaired-grade-') as directory:
            base=Path(directory).resolve()
            root=base/'workspace';root.mkdir()
            rows=[{field:row[field] for field in FIELDS}
                  for row in json.loads((ROOT/'eval/mockworld/invoices.json').read_text())
                  if row['date'].startswith('2026-09')]
            rows.sort(key=lambda row:row['number'])
            names=[row['number'] for row in rows]
            prefix='runs/invoices-queue-source-1'
            suffix='runs-repair/invoices-queue-follow-1'
            outputs={
                'download':[f'pdfs/{name}.pdf' for name in names],
                'extract':[f'json/{name}.json' for name in names],
                'csv':['invoices.csv'],'database':['invoices.duckdb'],
                's3':[],'drive':[]}
            spec={'steps':[{'id':name,'outputs':paths} for name,paths in outputs.items()]}
            plan={'period':'2026-09','specification':spec,'docker':shutil.which('docker'),
                  'image':IMAGE,'native_database_verifier':True}
            steps={}
            def output(step,name,data,run):
                index=outputs[step].index(name)+1
                rel=f'{run}/{step}/output-{index}'
                path=root/rel;path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(data)
                steps.setdefault(step,{'id':step,'status':'completed','manifest':{}})
                steps[step]['manifest'][name]={'path':rel,'sha256':hashlib.sha256(data).hexdigest()}
                return data
            pdfs={}
            for name in names:
                pdfs[name+'.pdf']=output('download',f'pdfs/{name}.pdf',
                    (ROOT/'eval/mockworld/pdfs'/f'{name}.pdf').read_bytes(),prefix)
            for row in rows:
                output('extract',f'json/{row["number"]}.json',
                       json.dumps(row).encode(),suffix)
            stream=io.StringIO();writer=csv.DictWriter(stream,fieldnames=FIELDS)
            writer.writeheader();writer.writerows(rows)
            output('csv','invoices.csv',stream.getvalue().encode(),suffix)
            db=base/'source.duckdb'
            values=','.join('('+','.join("'"+str(row[field]).replace("'","''")+"'"
                                     for field in FIELDS)+')' for row in rows)
            sql=('create table invoices(number varchar,date date,customer varchar,net integer,'
                 'tax integer,total integer); insert into invoices values '+values)
            created=subprocess.run(['duckdb',str(db),sql],capture_output=True,timeout=15)
            self.assertEqual(created.returncode,0,created.stderr.decode(errors='replace'))
            database=output('database','invoices.duckdb',db.read_bytes(),suffix)
            for name in ('s3','drive'):
                steps[name]={'id':name,'status':'completed','manifest':{}}
            initial={'status':'partial','stopped_at':'extract','run':prefix,
                     'steps':[steps['download'],{'id':'extract','status':'partial'},
                              *[{'id':name,'status':'pending'} for name in ('csv','database','s3','drive')]]}
            repaired={'status':'completed','run':suffix,
                      'steps':[steps[name] for name in ('extract','csv','database','s3','drive')]}
            for stage,run in [('download',prefix),('extract',suffix),('csv',suffix),('database',suffix)]:
                for index,name in enumerate(outputs[stage],1):
                    self.assertEqual(steps[stage]['manifest'][name]['path'],
                                     f'{run}/{stage}/output-{index}')
            site=SimpleNamespace(audit=[['POST','/login'],['GET','/reports'],['POST','/reports']])
            store=SimpleNamespace(state={'s3':{'reports/2026-09.duckdb':database},
                                         'drive':{'invoices':pdfs}})
            real_run=subprocess.run
            with mock.patch.object(subprocess,'run',side_effect=remote_database_verifier(
                    real_run,plan['docker'],IMAGE)) as patched:
                checks,details,combined=grade(root,base,plan,site,store,
                                               session='queue-follow',recorded_pair=(initial,repaired))
            self.assertEqual(details,{})
            self.assertTrue(all(checks.values()),checks)
            self.assertEqual(patched.call_count,1)
            self.assertEqual([step['id'] for step in combined['steps']],list(outputs))
            self.assertEqual(combined['source_run'],prefix)


if __name__=='__main__':
    unittest.main()
