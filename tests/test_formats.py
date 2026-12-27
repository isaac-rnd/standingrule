"""Every version has to read what earlier versions wrote. The files in tests/formats are frozen: add a new one for a new format, never change an old one."""
import json
import re
from pathlib import Path

import pytest

OLD = sorted((Path(__file__).parent / "formats").glob("*.txt"))


@pytest.fixture(params=OLD, ids=lambda f: f.stem)
def shop(repo, request):
    for name, text in re.findall(r"(?ms)^=== (\S+)\n(.*?)(?=^=== |\Z)", request.param.read_text(encoding="utf-8")):
        repo.write(name, text)
    return repo


def test_an_older_version_is_still_understood(shop):
    d = json.loads(shop.sr("lint", "--format", "json", today="2026-12-27")[1])
    assert d["format"] == 1 and [(f["level"], f["code"], f["rule"], f["path"], f["line"]) for f in d["findings"] if f["code"] not in ("agent-files", "agent-instructions", "old-copy")] == [
        ("error", "ended-rule", "PRI-0310", "app/checkout.py", 16), ("warning", "older-version", "RET-2101", "sql/returns.sql", 1)]
    assert all(f["level"] != "error" for f in d["findings"] if f["code"] == "agent-files")     # other words in a new version, no alarm
    rule = json.loads(shop.sr("explain", "RET-2101", "--format", "json")[1])["rules"][0]
    assert rule["confirmed"] == {"by": "Kim Berg", "date": "2026-12-27", "version": 2, "via": None} and "18 days to return something" in rule["confirmed_text"]
    assert rule["standing"]["word"] == "in effect" and [(c["path"], c["version"]) for c in rule["code"]] == [("app/checkout.py", 2), ("sql/returns.sql", None)]
    assert json.loads(shop.sr("explain", "RET-2140", "--format", "json")[1])["rules"][0]["confirmed"]["via"] == "ticket:SHOP-12"


def test_writing_it_anew_keeps_every_confirmation(shop):
    before = [x for x in shop.read("rules.lock").split("\n") if not x.startswith("#")]
    shop.sr("init")
    shop.sr("sync")
    assert [x for x in shop.read("rules.lock").split("\n") if not x.startswith("#")] == before
    assert not [f for f in json.loads(shop.sr("lint", "--format", "json", today="2026-12-27")[1])["findings"] if f["code"] in ("agent-files", "agent-instructions")]
