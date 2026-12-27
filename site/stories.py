"""Runs the real tool through the stories of the website and returns what it said. Nothing on the site is typed by hand."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from standingrule import archive, demo                                                         # noqa: E402

TODAY = "2026-12-27"
FIXED = {"GIT_AUTHOR_DATE": "2026-12-27T09:00:00+0000", "GIT_COMMITTER_DATE": "2026-12-27T09:00:00+0000", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
os.environ |= FIXED


class Shop:
    def __init__(self, folder: Path):
        self.root = folder

    def run(self, *args, today=TODAY):
        """Exit code and output, as somebody sees it who ran `init` and has the file in tools/."""
        r = subprocess.run([sys.executable, "tools/standingrule.pyz", "--today", today, *args], cwd=self.root, capture_output=True, encoding="utf-8")
        assert r.returncode in (0, 1, 2) and "Traceback" not in r.stderr, r.stderr
        return r.returncode, (r.stdout + r.stderr).rstrip("\n").replace("python3 tools/standingrule.pyz", "standingrule")

    def read(self, name):
        return (self.root / name).read_text(encoding="utf-8")

    def change(self, name, *pairs):
        text = self.read(name)
        for old, new in pairs:
            assert text.count(old) == 1, (name, old, text.count(old))
            text = text.replace(old, new)
        (self.root / name).write_text(text, encoding="utf-8", newline="\n")

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8", newline="\n")

    def git(self, *args):
        demo.git(self.root, *args)

    def copy(self, folder):
        shutil.copytree(self.root, folder, symlinks=True)
        return Shop(folder)


def told(shop, rule="RET-2101"):
    """What Claude Code loads when it opens linked code, from the rule on."""
    text = shop.read(f".claude/rules/business-rules/{rule}.md")
    return text.split("-->\n", 1)[1].split("\nLinked files")[0].strip()


def start(folder: Path) -> Shop:
    """The shop, prepared, with all rules confirmed by their owners."""
    shop = Shop(demo.write(folder / "shop"))
    (shop.root / "tools").mkdir()
    (shop.root / "tools/standingrule.pyz").write_bytes(archive.pack(ROOT / "standingrule"))
    shop.run("init", "--no-workflow")
    demo.commit(shop.root, "start")
    fresh = shop.copy(folder / "fresh")
    for rule, by, via in (("RET-2101", "Kim Berg", "mail:2026-02-03"), ("PRI-0310", "Ida Holm", "meeting:2025-01-08"), ("RET-2140", "Jo van Dam", "ticket:SHOP-12"), ("DEL-0412", "Sam Ortiz", "mail:2026-02-04")):
        shop.run("confirm", rule, "--by", by, "--via", via, today="2026-02-04")
    for name in ("app/checkout.py", "sql/returns.sql"):
        text = shop.read(name).replace("rule: RET-2101\n", "rule: RET-2101@1\n").replace("rule: PRI-0310\n", "rule: PRI-0310@1\n")
        shop.write(name, text)
    shop.change("rules.map", ("RET-2140\n", "RET-2140@1\n"))
    shop.run("sync", today="2026-02-04")
    demo.commit(shop.root, "rules confirmed")
    shop.fresh = fresh
    return shop


def days(shop, folder):
    """1. The day a rule ends."""
    out = {}
    for day in ("2026-11-30", "2026-12-01"):
        code, text = shop.run("lint", today=day)
        _, explained = shop.run("explain", "PRI-0310", today=day)
        out[day] = {"exit": code, "lint": text, "explain": explained}
    assert out["2026-11-30"]["exit"] == 0 and out["2026-12-01"]["exit"] == 1
    code = shop.read("app/checkout.py").split("\n")
    first = next(i for i, x in enumerate(code) if "PRI-0310" in x)
    return {"days": out, "code": "\n".join(code[first:first + 5]), "line": first + 1, "page": shop.read("records/PRI-0310.md").strip()}


def owner(shop, folder):
    """2. You decide. Four answers to the same message."""
    _, asked = shop.fresh.run("confirm", "RET-2101")
    question = asked[asked.index("RET-2101: "):asked.index("When the owner has said yes")].rstrip()
    answers = {}
    for key in ("yes", "different", "unsure", "not mine"):
        s = shop.fresh.copy(folder / key.replace(" ", "-"))
        s.run("confirm", "RET-2101", "--by", "Kim Berg", "--via", "mail:2026-02-03", today="2026-02-04")
        if key == "yes":
            s = shop.fresh.copy(folder / "yes2")
            said = s.run("confirm", "RET-2101", "--by", "Kim Berg", "--via", f"mail:{TODAY}")[1]
        elif key == "different":
            s.change("records/RET-2101.md", ("have 16 days", "have 21 days"), ("sent back on 17 March", "sent back on 22 March"))
            said = s.run("confirm", "RET-2101", "--by", "Kim Berg", "--via", f"mail:{TODAY}")[1]
        elif key == "unsure":
            s.change("records/RET-2101.md", ("In effect from: 2026-02-01", f"In effect from: 2026-02-01 | In doubt since: {TODAY}"))
            s.run("sync")
            said = "Written on the page: In doubt since: " + TODAY + "\nThe rule still holds, and everybody sees the doubt."
        else:
            s = shop.fresh.copy(folder / "other")
            s.change("records/RET-2101.md", ("Owner: Customer service", "Owner: Legal"))
            said = s.run("confirm", "RET-2101")[1].split("\n")[0]
        findings = [x for x in s.run("lint")[1].split("\n") if "RET-2101" in x and x.startswith(("error", "warning"))]
        answers[key] = {"said": said, "check": "\n".join(findings), "agent": told(s)}
    return {"question": question, "answers": answers}


def stranger(shop, folder):
    """3. Somebody writes a page that ends another one's rule."""
    s = shop.copy(folder / "stranger")
    page = "# RET-9999: No special cases\n\nStatus: approved | Function: Returns | Owner: Sales | Replaces: RET-2101\n\nEverybody has 14 days. Example: delivered on 1 March, sent back on 17 March: refused.\n"
    out = {"page": page.strip(), "before": {"check": s.run("lint")[1], "agent": told(s)}}
    s.write("records/RET-9999.md", page)
    s.run("sync")
    out["written"] = {"check": s.run("lint")[1], "agent": told(s)}
    s.run("confirm", "RET-9999", "--by", "Kim Berg", "--via", f"mail:{TODAY}")
    s.run("sync")
    out["confirmed"] = {"check": s.run("lint")[1], "agent": told(s)}
    assert "16 days" in out["written"]["agent"]
    return out


def pull_request(shop, folder):
    """4. All sixteen states of a pull request: page, Python, SQL, confirmation."""
    def state(n):
        page, python, sql, confirmed = (bool(n & b) for b in (1, 2, 4, 8))
        s = shop.copy(folder / f"pr{n}")
        s.git("checkout", "-qb", "pr")
        if page:
            s.change("records/RET-2101.md", ("have 16 days", "have 21 days"), ("sent back on 17 March", "sent back on 22 March"))
        if confirmed and page:
            s.run("confirm", "RET-2101", "--by", "Kim Berg", "--via", f"mail:{TODAY}")
        done = "@2" if confirmed and page else "@1"
        if python:
            s.change("app/checkout.py", ('{"7": 16}', '{"7": 21}'), ("rule: RET-2101@1", f"rule: RET-2101{done}"))
        if sql:
            s.change("sql/returns.sql", ("THEN 16", "THEN 21"), ("rule: RET-2101@1", f"rule: RET-2101{done}"))
        s.run("sync")
        s.git("add", "-A")
        s.git("commit", "-q", "--allow-empty", "-m", "pr")
        code, check = s.run("lint", "--base", "main")
        return str(n), {"exit": code, "check": check, "table": s.run("review", "--base", "main")[1]}
    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(state, range(16)))


def sources(shop, folder):
    """5. Pages from an export, a changed export, and an answer."""
    s = shop.copy(folder / "sources")
    export = folder / "export"
    export.mkdir()
    (export / "Gift_cards_4815162.html").write_text('<html><head><title>Gift cards</title></head><body><table><tr><th>Status</th><td>APPROVED</td></tr><tr><th>Owner</th><td>Finance</td></tr></table><p>Gift cards are valid for three years.</p><p>Example: bought on 5 May 2026, valid until 5 May 2029.</p></body></html>', encoding="utf-8")
    (export / "tracker.csv").write_text('Issue key,Summary,Description,Reporter\nSHOP-77,Night delivery,"No deliveries between 22:00 and 6:00.",Somebody\n', encoding="utf-8")
    (export / "RET-2101.md").write_text(s.read("records/RET-2101.md").replace("have 16 days", "have 30 days"), encoding="utf-8")
    preview = s.run("import", str(export))[1].replace(str(export), "export")
    written = s.run("import", str(export), "--yes", "--replace")[1].replace(str(export), "export")
    return {"preview": preview, "written": written, "page": s.read("records/PAGE-4815162.md").strip(), "check": s.run("lint")[1], "agent": told(s),
            "answer": s.run("answer", "--question", "Does the deadline count from delivery or from the order?", "--answer", "From the day of delivery.", "--by", "Mara")[1]}


def report(shop, folder):
    """The page for people without Git."""
    s = shop.copy(folder / "report")
    s.change("records/DEL-0412.md", ("In effect from: 2024-03-01", "In effect from: 2024-03-01 | Until: 2027-01-31"))
    s.run("confirm", "DEL-0412", "--by", "Sam Ortiz", "--via", "mail:2026-12-18", today="2026-12-18")
    s.change("records/RET-2140.md", ("Status: approved", "Status: approved | In doubt since: 2026-12-14"))
    s.write("records/PRI-0402.md", "# PRI-0402: Discount for schools\n\nStatus: approved | Function: Pricing | Owner: Sales | In effect from: 2026-09-01\n\nSchools get 10% on orders from 100 euros. Example: 120 euros cost 108.\n")
    s.write("app/schools.py", "# rule: PRI-0402\ndef school_price(cents: int) -> int:\n    return cents * 90 // 100 if cents >= 10000 else cents\n")
    s.run("sync")
    s.run("report", "--format", "html", "--out", "rules.html")
    return s.read("rules.html").replace("Business rules in report", "Business rules in shop")


def record() -> dict:
    with tempfile.TemporaryDirectory() as t:
        folder = Path(t)
        shop = start(folder)
        out = {}
        for f in (days, owner, stranger, pull_request, sources, report):
            place = folder / f.__name__
            place.mkdir()
            out[f.__name__] = f(shop, place)
        return out


if __name__ == "__main__":
    print(json.dumps(record(), indent=1, ensure_ascii=False))
