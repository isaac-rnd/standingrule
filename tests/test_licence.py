from pathlib import Path

from standingrule.archive import PROGRAMS, pack

ROOT = Path(__file__).resolve().parents[1]


def test_every_program_carries_the_licence():
    texts = {(ROOT / name / "LICENSE").read_bytes() for name in (".", *PROGRAMS)}
    assert len(texts) == 1 and all(texts.copy().pop() in pack(ROOT / name) for name in PROGRAMS)
