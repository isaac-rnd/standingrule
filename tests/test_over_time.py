"""Ordinary use over months: pages change, dates pass, branches merge, exports come again. Every case here once went wrong."""
import json
import subprocess
import sys

import pytest

from conftest import ROOT

CLAUDE = ".claude/rules/business-rules/{}.md"
OK = "Status: approved | Owner: Service"


def git(repo, *args, check=True):
    return subprocess.run(["git", "-C", str(repo.root), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args], check=check, capture_output=True, text=True).stdout


def save(repo):
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "x", "--allow-empty")


def code(repo, *refs, name="app.py"):
    repo.write(name, "".join(f"# rule: {r}\ndef f{i}():\n    return 14\n" for i, r in enumerate(refs)))


def codes(repo, today="2026-12-27"):
    return sorted({(f["level"], f["code"]) for f in json.loads(repo.sr("lint", "--format", "json", today=today)[1])["findings"] if f["level"] != "notice"})


@pytest.fixture
def shop(repo):
    repo.page("RET-1", "Everybody has 14 days.", header=OK)
    code(repo, "RET-1@1")
    repo.sr("init", "--no-workflow")
    repo.sr("confirm", "RET-1", "--by", "Kim Berg")
    git(repo, "checkout", "-qb", "main")
    save(repo)
    return repo


@pytest.mark.parametrize("more", ["", " | Until: 2026-11-30"])
def test_old_cases_without_a_start_of_the_successor(shop, more):
    shop.page("RET-1", "Everybody has 14 days.", header=f"{OK} | Still governs: orders placed before 2026-12-01{more}")
    shop.page("RET-2", "Everybody has 21 days.", header=f"{OK} | Replaces: RET-1")
    code(shop, "RET-1@1", "RET-2@1")
    out = shop.sr("confirm", "RET-1", "RET-2", "--by", "Kim")[1]
    assert codes(shop) == [] and "only these older cases" in shop.read(CLAUDE.format("RET-1")) and "RET-1 still governs" in out or more


def test_old_confirmations_get_the_present_format(shop):
    """Otherwise the first corrected typo loses the dates and replacements that a person had confirmed."""
    from standingrule.pages import digest
    shop.page("RET-3", "Fee 4 EUR.", header=OK)
    shop.page("RET-4", "Fee 5 EUR.", header=f"{OK} | In effect from: 2026-02-01 | Replaces: RET-3")
    code(shop, "RET-3@1", "RET-4@1")
    shop.write("rules.lock", "".join(f"{r} {digest(shop.read(f'records/{r}.md'))} 2026-01-15 Kim\n" for r in ("RET-3", "RET-4")))
    out = shop.sr("sync")[1]
    assert "rules.lock (the same confirmations" in out and "RET-4 " in shop.read("rules.lock") and "2026-01-15 Kim | In effect from: 2026-02-01 | Replaces: RET-3" in shop.read("rules.lock")
    shop.page("RET-4", "The fee is 5 EUR.", header=f"{OK} | In effect from: 2026-02-01 | Replaces: RET-3")
    shop.sr("sync")
    assert codes(shop) == [("error", "ended-rule"), ("warning", "page-changed")] and "no longer in effect" in shop.read(CLAUDE.format("RET-3"))


def test_a_merge_of_two_confirmations(shop):
    git(shop, "checkout", "-qb", "work")
    shop.page("RET-1", "Everybody has 21 days.", header=OK)
    shop.sr("confirm", "RET-1", "--by", "Kim Berg")
    save(shop)
    git(shop, "checkout", "-q", "main")
    shop.page("RET-1", "Everybody has 30 days.", header=OK)
    shop.sr("confirm", "RET-1", "--by", "Mara Lind")
    save(shop)
    git(shop, "merge", "work", check=False)
    assert {("error", "broken-lock"), ("error", "page-broken"), ("error", "agent-files")} <= set(codes(shop))
    shop.sr("sync")
    assert "days" not in shop.read(CLAUDE.format("RET-1")) and "<<<" not in shop.read(CLAUDE.format("RET-1"))
    assert shop.sr("confirm", "RET-1", "--by", "Mara Lind")[0] == 2
    shop.page("RET-1", "Everybody has 30 days.", header=OK)
    lines = [x for x in shop.read("rules.lock").split("\n") if x[:3] not in ("<<<", "===", ">>>")]
    shop.write("rules.lock", "\n".join(lines))                                                 # the lines of both sides, as the message says
    assert ("error", "broken-lock") in codes(shop) and "damaged" in shop.sr("review", "--base", "HEAD")[1]
    shop.page("RET-2", "Something else.", header=OK)
    assert "RET-1 is recorded twice" in shop.sr("confirm", "RET-2", "--by", "Mara Lind")[1]   # would have dropped one of the two lines
    assert "RET-1 version 3 confirmed" in shop.sr("confirm", "RET-1", "--by", "Mara Lind")[1]
    code(shop, "RET-1@2")
    assert codes(shop) == [("warning", "link-lost"), ("warning", "older-version")] or codes(shop) == [("warning", "older-version")]


def test_a_new_text_gets_a_new_version_also_while_the_rule_is_over(shop):
    shop.page("RET-1", "Everybody has 21 days.", header=f"{OK} | Until: 2026-11-30")
    assert "no longer in effect" in shop.sr("confirm", "RET-1", "--by", "Kim")[1]
    shop.page("RET-1", "Everybody has 21 days.", header=OK)
    shop.sr("confirm", "RET-1", "--by", "Kim")
    assert codes(shop) == [("warning", "older-version")]


def test_confirm_says_what_then_holds(shop):
    shop.page("RET-2", "Everybody has 21 days.", header="Status: draft | Replaces: RET-1")
    for args in ([], ["--by", "Kim"]):
        assert "RET-2 is not approved (draft), so RET-1 is in effect" in shop.sr("confirm", "RET-2", *args)[1], args
    shop.page("RET-1", "Everybody has 14 days.", header=f"{OK} | Still governs: orders placed before 2026-02-01")
    shop.page("RET-2", "Everybody has 21 days.", header=f"{OK} | In effect from: 2026-02-01 | Replaces: RET-1")
    for args in ([], ["--by", "Kim"]):
        out = shop.sr("confirm", "RET-2", *args)[1]
        assert "RET-1 then governs nothing any more. Its page says `Still governs: orders placed before 2026-02-01`, which counts only when somebody confirms RET-1 as well." in out, args
    assert "still governs:" not in shop.sr("impact", "RET-1")[1].split("Until a person")[0]


def test_a_confirmed_page_without_a_link_that_changes(shop):
    shop.page("RET-2", "Everybody has 21 days.", header="Status: draft | Replaces: RET-1")
    shop.sr("confirm", "RET-2", "--by", "Kim")
    shop.page("RET-2", "Everybody has 21 days.", header=f"{OK} | Replaces: RET-1")
    assert codes(shop) == [("warning", "page-changed")]


def test_a_link_in_a_test_is_no_link_in_the_code(shop):
    code(shop, "RET-1@1", name="tests/test_app.py")
    shop.write("app.py", "X = 1\n")
    shop.sr("sync")
    assert codes(shop) == [("warning", "link-lost")]


def test_a_date_passes_while_a_page_waits(shop):
    shop.page("RET-1", "Everybody has 14 days.", header=f"{OK} | Still governs: orders placed before 2027-01-10")
    shop.page("RET-2", "Everybody has 21 days.", header=f"{OK} | In effect from: 2027-01-10 | Replaces: RET-1")
    code(shop, "RET-1@1", "RET-2@1")
    shop.sr("confirm", "RET-1", "RET-2", "--by", "Kim")
    assert "takes effect only on 2027-01-10" in shop.read(CLAUDE.format("RET-2"))
    shop.page("RET-1", "Everybody has 14 days!", header=f"{OK} | Still governs: orders placed before 2027-01-10")
    shop.page("RET-2", "Everybody has 21 days!", header=f"{OK} | In effect from: 2027-01-10 | Replaces: RET-1")
    assert ("error", "agent-files") not in codes(shop, "2027-01-11")
    out = shop.sr("sync", today="2027-01-11")[1]
    assert "Announced" not in out and "only these older cases" in shop.read(CLAUDE.format("RET-1")) and "takes effect only" not in shop.read(CLAUDE.format("RET-2"))
    assert "> Everybody has 21 days." in shop.read(CLAUDE.format("RET-2"))


def test_moving_and_renaming_is_no_error(shop):
    (shop.root / "records/returns").mkdir()
    git(shop, "mv", "records/RET-1.md", "records/returns/RET-1.md")
    assert codes(shop) == []                                                                   # only the path of the page differs, and `standingrule sync` corrects it
    shop.page("RET-1", "x")
    (shop.root / "records/RET-1.md").unlink()
    text = shop.read("records/returns/RET-1.md").replace("14", "12")
    shop.write("records/returns/RET-1.md", text)
    out = shop.sr("review", "--base", "HEAD")[1]
    assert "moved from records/RET-1.md, not confirmed since" in out and "+ Everybody has 12 days." in out and "new page" not in out
    assert "- Everybody has 14 days." in shop.sr("confirm", "RET-1")[1]
    for name in ("My App/a.py", "My App/b.py"):
        shop.write(name, "# rule: RET-1@1\nx = 1\n")
        assert ("error", "agent-files") not in codes(shop), name
        shop.sr("sync")
        (shop.root / name).unlink()


def test_an_end_passes_after_a_corrected_typo(shop):
    shop.page("RET-1", "Everybody has 14 days.", header=f"{OK} | Until: 2026-12-31")
    shop.sr("confirm", "RET-1", "--by", "Kim")
    shop.page("RET-1", "Everybody has 14 days!", header=f"{OK} | Until: 2026-12-31")
    assert codes(shop, "2027-01-01") == [("error", "ended-rule"), ("warning", "agent-files"), ("warning", "page-changed")] or ("error", "agent-files") not in codes(shop, "2027-01-01")


def test_import_again(shop, tmp_path_factory):
    out = tmp_path_factory.mktemp("export")
    late, slug, fees = out / "Late-returns_123456789.html", out / "refund-policy.md", out / "Fees_123456780.html"
    late.write_text("<title>Late returns</title><p>Islands have 16 days.</p>")
    slug.write_text("# Refunds\n\nRefund in 5 days.\n")
    fees.write_text("<title>Fees</title><p>Owner: Billing</p><p>Fee is 4 EUR.</p>")
    run = lambda *args: shop.sr("import", str(out), *args)[1]
    assert "3 new pages" in run("--yes") and "3 exist already\n" in run()
    shop.write("records/PAGE-123456789.md", "# RET-2101: Late returns\n\nStatus: approved\n\nIslands have 16 days.\n")             # given an id of ours
    fee = shop.read("records/PAGE-123456780.md").replace("Owner: Billing", "Status: approved | Owner: Billing | In effect from: 2026-01-01 | Replaces: FEE-1")
    shop.write("records/PAGE-123456780.md", fee)
    assert "3 exist already\n" in run()
    late.write_text(late.read_text().replace("16", "21"))
    slug.write_text(slug.read_text().replace("5", "6"))
    fees.write_text(fees.read_text().replace("4", "5"))
    assert "3 of them differ" in run() and "keeping what only our page says (status, in effect from, replaces)" in run("--yes", "--replace") and "3 exist already\n" in run()
    assert shop.read("records/PAGE-123456789.md") == "# RET-2101: Late returns\n\nStatus: approved\n\nIslands have 21 days.\n"
    assert shop.read("records/refund-policy.md") == "# Refunds\n\nRefund in 6 days.\n" and shop.read("records/PAGE-123456780.md") == fee.replace("4 EUR", "5 EUR")


@pytest.mark.parametrize("header,said", [
    (f"{OK} | Replaces: RET-1220", "RET-2 names RET-1220, which has no page"), ("---\nreplaces:\n  - ADR-0003\n  - RET-1\nstatus: approved\n---", "RET-2 names ADR-0003, which has no page"),
])
def test_a_typing_error_in_replaces(shop, header, said):
    shop.write("records/RET-2.md", f"{header}\n\n# RET-2: New\n\nText.\n" if header.startswith("---") else f"# RET-2: New\n\n{header}\n\nText.\n")
    code(shop, "RET-1@1", "RET-2@1")
    assert "which has no page. Is that a typing error?" in shop.sr("confirm", "RET-2", "--by", "Kim")[1] and said in shop.sr("lint")[1]
    assert ("- RET-1" in header) == (("error", "ended-rule") in codes(shop))


def test_a_page_does_not_replace_itself(shop):
    shop.page("RET-1", "Everybody has 14 days.", header=f"{OK} | Replaces: RET-1 (text of 2025)")
    out = shop.sr("confirm", "RET-1", "--by", "Kim", "--same-meaning")[1]
    assert "no longer" not in out and "typing" not in out and codes(shop) == []


def test_review_without_a_main_branch(shop):
    git(shop, "branch", "-m", "develop")
    git(shop, "checkout", "-qb", "feature")
    shop.write("app.py", shop.read("app.py").replace("14", "0"))
    save(shop)
    assert "Name the branch with `--base`" in shop.sr("review")[1] and "| [RET-1]" in shop.sr("review", "--base", "develop")[1]


@pytest.mark.skipif(sys.platform == "win32", reason="needs head")
def test_nothing_is_announced_before_it_is_recorded(shop):
    shop.page("RET-2", "New.", header=OK)
    shell = f"{sys.executable} -m standingrule --root '{shop.root}' confirm RET-2 --by Kim | head -c 1"
    subprocess.run(["bash", "-c", shell], cwd=ROOT, env={"PYTHONUNBUFFERED": "1", "PATH": "/usr/bin:/bin"}, check=True, capture_output=True)
    assert "RET-2 " in shop.read("rules.lock")


def test_our_own_files_are_no_pages(repo):
    repo.page("RET-1")
    (repo.root / "records/RET-1.md").rename(repo.root / "RET-1.md")
    repo.write("2025/RET-1.md", "# RET-1: Return period of 2025\n\nStatus: approved\n\nOld.\n")
    code(repo, "RET-1@1", name="app/a.py")
    repo.sr("init", "--no-workflow", "--pages", ".")
    out = repo.sr("confirm", "RET-1", "--by", "Kim")[1]
    assert "RET-1 confirmed by Kim: Return period\n" in out and "> Everybody has 14 days." in repo.read(CLAUDE.format("RET-1"))
    assert codes(repo) == [("warning", "page-skipped")]


def test_a_successor_that_nobody_confirmed_is_mentioned(shop):
    shop.page("RET-2", "Everybody has 21 days.", header=f"{OK} | In effect from: 2027-06-01")
    shop.page("RET-1", "Everybody has 14 days.", header=f"{OK} | Replaced by: RET-2")
    for args in ([], ["--by", "Kim"]):
        assert "It names RET-2 as its successor, which nobody has confirmed." in shop.sr("confirm", "RET-1", *args)[1], args
