#!/usr/bin/env python
"""Person 3: build the Colab deployment archive for notebooks/p3_final_gpu.ipynb from a COMMITTED tree.

    python scripts/p3_make_deploy.py ../p3_course_final_gpu.zip

The archive is `git archive HEAD` plus DEPLOY_MANIFEST.json (commit, branch, sha256 of every file), so the
notebook can verify what it runs without cloning or pushing anything. Refuses a dirty working tree.
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def git(*a: str) -> bytes:
    return subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True).stdout


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    if git("status", "--porcelain", "--untracked-files=no").strip():
        raise SystemExit("working tree has uncommitted changes: commit first")
    commit = git("rev-parse", "HEAD").decode().strip()
    branch = git("rev-parse", "--abbrev-ref", "HEAD").decode().strip()
    src = zipfile.ZipFile(io.BytesIO(git("archive", "--format=zip", "HEAD")))
    files = {i.filename: src.read(i) for i in src.infolist() if not i.is_dir()}
    manifest = {"commit": commit, "branch": branch,
                "files": {p: hashlib.sha256(b).hexdigest() for p, b in sorted(files.items())}}
    out = Path(sys.argv[1]).resolve()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p, b in sorted(files.items()):
            z.writestr(p, b)
        z.writestr("DEPLOY_MANIFEST.json", json.dumps(manifest, indent=1))
    print(json.dumps({"zip": str(out), "sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "commit": commit,
                      "branch": branch, "n_files": len(files)}, indent=1))


if __name__ == "__main__":
    main()
