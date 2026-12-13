"""Regenerate the offline catalog from local public catalog data, without credentials."""
import argparse
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "src/terminal"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--codex", required=True, type=Path, help="Codex models_cache.json")
parser.add_argument("--anthropic", required=True, type=Path, help="pi-ai providers/data/anthropic.json")
args = parser.parse_args()
codex = json.loads(args.codex.read_bytes())["models"]
anthropic = json.loads(args.anthropic.read_bytes())["anthropic-messages"]
visible = [row for row in codex if row["visibility"] == "list"]
names = {"chatgpt": [row["slug"] for row in visible],
         "anthropic": [row["id"] for key, row in anthropic.items() if key.startswith("chat:")]}
efforts = {row["slug"]: [level["effort"] for level in row["supported_reasoning_levels"]]
           for row in visible if row.get("supported_reasoning_levels")}
for provider, values in names.items():
    if not values or len(values) != len(set(values)) or any(
            not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", name) for name in values):
        raise ValueError(f"Invalid model list for {provider}")
if any(not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", e) for levels in efforts.values() for e in levels):
    raise ValueError("Invalid effort level")
for filename, data in [("model_catalog.json", names), ("model_efforts.json", efforts)]:
    (root / filename).write_text(json.dumps(data, indent=2) + "\n")
