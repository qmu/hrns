"""Derive an explicitly labeled standard-Responses compatibility catalog.

Keeps model identity, instructions and context limits; records every metadata edit.
This is a compatibility configuration, not unchanged native product behavior.
"""
import copy
import hashlib
import json
import os
import subprocess


EDITS = {"use_responses_lite": False, "tool_mode": None, "multi_agent_version": "v1",
         "supports_search_tool": False, "additional_speed_tiers": [], "service_tiers": [],
         "default_service_tier": None}


def derive(catalog, model):
    models = catalog.get("models") if isinstance(catalog, dict) else None
    if not isinstance(models, list):
        raise ValueError("bundled model catalog must contain a models array")
    matches = [entry for entry in models if isinstance(entry, dict) and entry.get("slug") == model]
    if len(matches) != 1:
        raise ValueError("requested model is missing or duplicated; no substitution allowed")
    entry = copy.deepcopy(matches[0])
    changes = {}
    for key, value in EDITS.items():
        if key not in entry:
            if key == "default_service_tier":
                continue  # newer entries omit it; absent already means no default tier
            raise ValueError("catalog revision is incompatible with this explicit edit profile")
        if entry[key] != value:
            changes[key] = {"before": entry[key], "after": value}
        entry[key] = copy.deepcopy(value)
    return {"models": [entry]}, changes


def prepare(binary, model, root, environment, directory):
    result = subprocess.run([str(binary), "--no-daemon", "debug", "models", "--bundled"],
                            cwd=root, env=environment, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=10, check=True)
    if len(result.stdout) > 8 * 1024 * 1024:
        raise ValueError("bundled catalog exceeds capture bound")
    catalog, changes = derive(json.loads(result.stdout), model)
    encoded = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).encode()
    if len(encoded) > 1024 * 1024:
        raise ValueError("derived model catalog exceeds client bound")
    path = directory / "codex-compat-models.json"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(encoded)
    return path, {"profile": "codex-standard-responses-compat-v1", "model": model, "changes": changes,
                  "bundled_catalog_sha256": hashlib.sha256(result.stdout).hexdigest(),
                  "derived_catalog_sha256": hashlib.sha256(encoded).hexdigest(),
                  "unchanged_native_product": False}
