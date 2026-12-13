"""Integrated stock imports must coexist with the older goal grader."""
import subprocess
import sys
import unittest
from pathlib import Path

class NamespaceIsolation(unittest.TestCase):
 def test_legacy_and_stock_graders_coexist(self):
  root=Path(__file__).resolve().parents[1]
  code="import grade; from stock_task_v1.grade import grade_live; from stock_task_v1.grade_submission import assess; from stock_task_v1.qualify_native import Script; assert grade.__file__.endswith('/sustained_goal/grade.py'); assert callable(grade_live) and callable(assess); assert len(Script().tape)==22"
  result=subprocess.run([sys.executable,'-c',code],cwd=root,capture_output=True,text=True,timeout=10)
  self.assertEqual(result.returncode,0,result.stderr)
