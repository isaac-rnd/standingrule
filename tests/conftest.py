import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TODAY = "2026-12-27"


def plain_env() -> dict[str, str]:
    """The environment without what a build server of ours adds, so that a test looks the same everywhere."""
    return {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "CI", "PYTEST_", "BUILD_", "SYSTEM_PULL"))}


odd_names = pytest.mark.skipif(sys.platform == "win32", reason="Windows does not allow such file names")


class Repo:
    """A small repository in a temporary folder, driven through the real command line."""

    def __init__(self, root: Path):
        self.root = root
        subprocess.run(["git", "init", "-q", str(root)], check=True)

    def write(self, name: str, text: str) -> None:
        f = self.root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def read(self, name: str) -> str:
        return (self.root / name).read_text(encoding="utf-8")

    def page(self, ident: str, body: str = "Everybody has 14 days.", header: str = "Status: approved | Owner: Service") -> None:
        self.write(f"records/{ident}.md", f"# {ident}: Return period\n\n{header}\n\n{body}\n")

    def sr(self, *args: str, today: str = TODAY) -> tuple[int, str]:
        r = subprocess.run([sys.executable, "-m", "standingrule", "--root", str(self.root), "--today", today, *args], cwd=ROOT, capture_output=True, encoding="utf-8")
        assert "Traceback" not in r.stderr, r.stderr
        return r.returncode, r.stdout + r.stderr


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path)
