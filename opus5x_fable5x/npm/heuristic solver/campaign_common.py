"""Helpers shared by the campaign drivers: atomic JSON records, resumption and protocol manifests.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

REQUIRED_FIELDS = ("format", "instance", "run", "makespan")


def atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    """Write a JSON record through a temporary file and an atomic rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def load_valid_json(path: Path,
                    required: Sequence[str] = REQUIRED_FIELDS
                    ) -> Optional[Dict[str, Any]]:
    """Return a JSON record if it parses and has the required fields, otherwise None."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    if not isinstance(data, dict) or any(k not in data for k in required):
        return None
    return data


def completed_runs(out_dir: Path, pattern: str = "*.json") -> Dict[str, dict]:
    """Return the valid run records of a folder and report the damaged ones."""
    good: Dict[str, dict] = {}
    damaged = []
    for path in sorted(out_dir.glob(pattern)):
        if path.name.endswith(".tmp") or path.name.startswith("protocol"):
            continue
        data = load_valid_json(path)
        if data is None:
            damaged.append(path.name)
        else:
            good[path.name] = data
    if damaged:
        print(f"  {len(damaged)} damaged result file(s) will be recomputed: "
              f"{', '.join(damaged[:5])}{' ...' if len(damaged) > 5 else ''}",
              flush=True)
    return good


def _file_hash(path: Path) -> str:
    """Return the SHA-256 prefix of a file."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    except OSError:
        return "missing"


def _git_revision(root: Path) -> str:
    """Return the git revision of the repository, if available."""
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip()[:12] or "uncommitted"
    except Exception:
        return "unavailable"


def protocol_manifest(root: Path, method: str, sources: Sequence[Path],
                      **fields: Any) -> Dict[str, Any]:
    """Build the protocol manifest of a campaign: method, parameters, machine and source hashes."""
    manifest = {
        "method": method,
        "fields": {k: (str(v) if isinstance(v, Path) else v)
                   for k, v in sorted(fields.items())},
        "code": {p.name: _file_hash(p) for p in sources},
        "git": _git_revision(root),
        "python": sys.version.split()[0],
        "platform": f"{platform.system()} {platform.machine()}",
    }
    manifest["hash"] = hashlib.sha256(
        json.dumps({k: manifest[k] for k in ("method", "fields", "code")},
                   sort_keys=True).encode()).hexdigest()[:16]
    return manifest


def bind_protocol(out_dir: Path, manifest: Dict[str, Any],
                  filename: str = "protocol.json") -> str:
    """Write the manifest into the output folder, or refuse to continue a folder written under a
    different protocol.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / filename
    if path.exists():
        stored = json.loads(path.read_text(encoding="utf-8"))
        if stored.get("hash") != manifest["hash"]:
            differing = [k for k in ("method", "fields", "code")
                         if stored.get(k) != manifest.get(k)]
            raise SystemExit(
                f"protocol mismatch in {out_dir}\n"
                f"  stored hash {stored.get('hash')}, this run {manifest['hash']}\n"
                f"  differing: {', '.join(differing)}\n"
                f"Use a different --out, or delete the directory to start over.")
        return stored["hash"]
    atomic_write_json(path, manifest)
    print(f"  protocol {manifest['hash']} frozen in {out_dir.name}/", flush=True)
    return manifest["hash"]


def deadline_from(budget: float) -> float:
    """Return the deadline of a budget on the performance counter."""
    return time.perf_counter() + budget


def overrun_pct(requested: float, elapsed: float) -> float:
    """Percentage by which an elapsed time exceeds the requested budget."""
    return 100.0 * (elapsed - requested) / requested if requested > 0 else 0.0
