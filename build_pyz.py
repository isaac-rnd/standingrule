"""Write each program as one file: python3 build_pyz.py, then python3 dist/standingrule.pyz --help"""
import hashlib
from pathlib import Path

from standingrule.archive import PROGRAMS, pack

HERE = Path(__file__).resolve().parent


def build(out: Path | None = None, package: str = "standingrule") -> Path:
    out = out or HERE / "dist" / f"{package.replace('_', '-')}.pyz"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(pack(HERE / package))
    out.chmod(0o755)
    return out


if __name__ == "__main__":
    for name in PROGRAMS:
        if (HERE / name).is_dir():
            path = build(package=name)
            print(path, path.stat().st_size, "bytes, sha256", hashlib.sha256(path.read_bytes()).hexdigest())
