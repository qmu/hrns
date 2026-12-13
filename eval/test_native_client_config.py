"""Evaluation adapters must not initialize legacy credential/gateway services."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from native_client_config import MCP_NAMES
from native_mcp_client import NativeMcpClient

ROOT=Path(__file__).resolve().parents[1]


class NativeClientDependencyTests(unittest.TestCase):
    def test_actual_readonly_mcp_catalog_stays_within_client_permissions(self):
        binary=Path(os.environ.get('HRNS_MCP_BIN',ROOT/'target/debug/hrns'))
        with tempfile.TemporaryDirectory() as directory:
            client=NativeMcpClient(binary,Path(directory),read_only=True)
            try:
                names={'hrns_eval_'+tool['name'] for tool in client.tools}
                self.assertEqual(names,{'hrns_eval_'+name for name in ('read','list','search','result_read')})
                self.assertTrue(names.issubset(MCP_NAMES))
            finally:client.close()

    def test_native_integration_import_does_not_load_legacy_auth_or_gateway(self):
        source="""import json,sys
import run_native_mcp_http
blocked={'auth','broker','gateway','gateway_processor','http_gateway','native_requests','legacy_executor_server'}
print(json.dumps(sorted(blocked.intersection(sys.modules))))
"""
        result=subprocess.run([sys.executable,'-c',source],env={**os.environ,'PYTHONPATH':os.pathsep.join([str(ROOT/'eval'),str(ROOT/'eval/legacy_control')])},capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout),[])
