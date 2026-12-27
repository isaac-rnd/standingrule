"""`standingrule demo`: a tiny invented shop to try things out, written into a folder of its own."""
from __future__ import annotations

import subprocess
import tempfile
from importlib import resources
from pathlib import Path

GIT = ["git", "-c", "user.name=Demo", "-c", "user.email=demo@example.invalid", "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main"]


def files(folder=None, name: str = ""):
    """Relative name and content of every file of the shop, also when this program is one packed file."""
    folder = folder or resources.files("standingrule") / "shop"
    for x in sorted(folder.iterdir(), key=lambda x: x.name):
        if x.is_dir() and x.name != "__pycache__":
            yield from files(x, f"{name}{x.name}/")
        elif x.is_file():
            yield name + x.name, x.read_bytes()


def write(target: Path | None) -> Path:
    """The shop in `target` or in a new temporary folder, as a Git repository."""
    if target and target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise ValueError(f"{target} exists and is not empty. Name a new folder")
    root = (target or Path(tempfile.mkdtemp(prefix="standingrule-demo-"))).resolve()
    for name, data in files():
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    git(root, "init", "-q")
    return root


def git(root: Path, *args: str) -> None:
    subprocess.run([*GIT, "-C", str(root), *args], check=True, capture_output=True)


def commit(root: Path, message: str) -> None:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)
