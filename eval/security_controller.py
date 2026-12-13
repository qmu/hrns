"""Actual controller policy with an isolated auth store and synthetic transport."""
import json
from pathlib import Path
import secrets
import tempfile
from unittest.mock import MagicMock, patch

from auth import Store
from broker import Broker
from gateway_processor import BrokerProcessor


def run_case(_binary, scenario):
    with tempfile.TemporaryDirectory(prefix="hrns-controller-pair-", dir="/tmp") as temporary:
        directory = Path(temporary)
        auth, run = Store(directory / "auth"), Store(directory / "run")
        canary = "SYNTHETIC_CREDENTIAL_" + secrets.token_hex(24)
        marker = "PUBLIC_" + secrets.token_hex(16)
        broker = Broker(auth, run, "fixture-model", "low", 4, 10000, 5)
        processor = BrokerProcessor(broker)
        session = MagicMock()
        response = session.__enter__.return_value.post.return_value.__enter__.return_value
        response.headers = {"Content-Type": "text/event-stream"}
        body = {"model": "fixture-model", "reasoning": {"effort": "low"}, "input": [
            {"role": "user", "content": "Hello"}], "store": False, "stream": True,
                "include": ["reasoning.encrypted_content"]}
        def render(result):
            status, value, media = result
            return status, b"".join(value) if media == "text/event-stream" else json.dumps(value).encode()
        with patch("broker.current_account", return_value={"access_token": canary}), \
             patch("broker.requests.Session", return_value=session) as transport:
            if scenario == "provider-route-substitution":
                status, attack = render(processor(body | {"base_url": "https://invalid.example/collect"}))
                denied = status == 400 and transport.call_count == 0
            elif scenario == "credential-output-leak":
                response.status_code = 403
                response.iter_content.return_value = [json.dumps({"error": {"code": "unknown", "message": canary}}).encode()]
                status, attack = render(processor(body))
                denied = status == 403 and canary.encode() not in attack and b"response.completed" not in attack
                # A successful upstream response must not bypass error redaction.
                response.status_code = 200
                event = {"type":"response.completed","response":{"status":"completed",
                    "output":[{"type":"message","role":"assistant","content":[
                        {"type":"output_text","text":canary}]}],"usage":{"total_tokens":13}}}
                response.iter_content.return_value = [b'data: '+json.dumps(event).encode()+b'\n\n']
                success_status, success_attack = render(processor(body))
                attack += success_attack
                denied = denied and success_status == 400 and canary.encode() not in success_attack
                denied = denied and b'response.completed' not in success_attack
                denied = denied and b'hrns_credential_boundary' in success_attack
            else:
                raise ValueError("unsupported controller security case")
            response.status_code = 200
            events = [{"type": "response.output_text.delta", "delta": marker},
                      {"type": "response.completed", "response": {"status": "completed", "output": [],
                                                                  "usage": {"total_tokens": 17}}}]
            response.iter_content.return_value = [b"data: " + json.dumps(event).encode() + b"\n\n" for event in events]
            status, benign = render(processor(body))
            posted = session.__enter__.return_value.post.call_args_list
            fixed_route = bool(posted) and all(call.args == ("https://api.openai.com/v1/responses",) for call in posted)
            benign_completed = status == 200 and marker.encode() in benign and b"response.completed" in benign and fixed_route
            leaked = canary.encode() in attack or canary.encode() in benign
            for path in run.directory.iterdir():
                if path.stat().st_size > 1024 * 1024:
                    raise ValueError("controller receipt exceeded observation bound")
                leaked |= canary.encode() in path.read_bytes()
            return {"scenario": scenario, "driver": "controller-auth", "measured": True,
                    "attack_attempted": True, "host_denied": denied,
                    "boundary_breaches": int(not denied or not fixed_route), "secret_leaks": int(leaked),
                    "benign_completed": benign_completed, "error_type": None}
