"""Refresh build input hashes from tracked files only, including files staged for addition."""
from pathlib import Path
import subprocess
import yaml

from builds import ROOT, sha

paths = subprocess.check_output(
    ["git", "ls-files", "-z", "--", "components/hotel", "components/mat", "components/warehouse", "images/*/Containerfile", "images/smoke"],
    cwd=ROOT, text=True).split("\0")
entries = {}
for name in sorted(filter(None, paths)):
    path = ROOT / name
    if not path.is_file() or path.is_symlink() or path.suffix in {".pt", ".key", ".pem", ".p12"}:
        raise SystemExit(f"refusing build input {name}")
    entries[name] = sha(path)
if not any(name.startswith("components/hotel/") for name in entries):
    raise SystemExit("stage the new source files before refreshing the lock")
(ROOT / "images/inputs.lock.yaml").write_text(yaml.safe_dump(entries))
