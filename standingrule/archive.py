"""Pack a program into one file that runs anywhere with Python 3.10 or newer. The same sources always give the same bytes, so everybody can rebuild and compare."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

PROGRAMS = {"standingrule": "standingrule.cli", "standingrule_mine": "standingrule_mine.__main__", "standingrule_connect": "standingrule_connect.__main__"}      # package: module with main()


def pack(folder: Path) -> bytes:
    """The program in `folder`, a package from PROGRAMS, as the content of a .pyz file."""
    files = [f for f in folder.rglob("*") if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc"]
    out = io.BytesIO(b"#!/usr/bin/env python3\n")
    out.seek(0, io.SEEK_END)
    with zipfile.ZipFile(out, "a", zipfile.ZIP_STORED) as z:
        def add(name: str, data: bytes) -> None:
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3                                                             # Windows would write another number here
            z.writestr(info, data, zipfile.ZIP_STORED)
        for f in sorted(files, key=lambda f: f.relative_to(folder).as_posix()):
            add(f"{folder.name}/{f.relative_to(folder).as_posix()}", f.read_bytes().replace(b"\r\n", b"\n"))
        add("__main__.py", f"import sys\nfrom {PROGRAMS[folder.name]} import main\nsys.exit(main())\n".encode())
    return out.getvalue()


def own() -> bytes:
    """This very program as one file, whether it runs from such a file or was installed with pip."""
    here = Path(__file__).resolve().parent
    return here.parent.read_bytes() if here.parent.is_file() else pack(here)
