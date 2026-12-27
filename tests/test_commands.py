import json

import pytest

CODE = "# rule: RET-1\ndef days():\n    return 14\n"


def codes(repo, *extra, **kw):
    status, out = repo.sr("lint", "--format", "json", *extra, **kw)
    d = json.loads(out)
    return status, sorted({f["code"] for f in d["findings"]}), d


def test_from_new_link_to_confirmed_to_changed(repo):
    repo.page("RET-1")
    repo.write("a.py", CODE)
    assert codes(repo)[:2] == (0, ["unconfirmed"])
    assert repo.sr("confirm", "RET-1", "--by", "Kim Berg")[0] == 0
    assert codes(repo)[:2] == (0, [])
    repo.page("RET-1", "Everybody has 15 days.")
    assert codes(repo)[:2] == (0, ["page-changed"])
    assert codes(repo, "--strict")[0] == 1


@pytest.mark.parametrize("header", ["Status: superseded", "Status: approved | Until: 2026-12-01"])
def test_the_end_of_a_confirmed_rule_needs_a_person_too(repo, header):
    repo.page("RET-1")
    repo.write("a.py", CODE)
    repo.sr("confirm", "RET-1", "--by", "Kim")
    repo.page("RET-1", header=header)
    assert codes(repo)[:2] == (0, ["page-changed"])
    assert "no longer in effect" in repo.sr("confirm", "RET-1", "--by", "Kim")[1]
    assert codes(repo)[:2] == (1, ["ended-rule"])


def test_rule_ends_overnight_without_any_change(repo):
    repo.page("RET-1", header="Status: approved | Until: 2026-12-27")
    repo.write("a.py", CODE)
    repo.sr("confirm", "RET-1", "--by", "Kim")
    assert codes(repo)[0] == 0
    assert codes(repo, today="2026-12-28")[:2] == (1, ["ended-rule"])


def test_unknown_rule_and_lost_link(repo):
    repo.page("RET-1")
    repo.write("a.py", CODE)
    repo.sr("init")
    repo.sr("confirm", "RET-1", "--by", "Kim")
    repo.write("a.py", "# rule: RET-9\ndef days():\n    return 14\n")
    assert codes(repo)[:2] == (1, ["agent-files", "link-lost", "unknown-rule"])


def test_lint_always_says_what_it_did_not_cover(repo):
    repo.page("RET-1")
    repo.page("RET-2", header="Owner: Sales")
    out = repo.sr("lint")[1]
    assert "Not covered: 1 rule in effect without a link (RET-1)" in out and "1 page without a word on whether they are approved" in out and "does not test that the code" in out


def test_github_annotations_cannot_be_broken_by_a_page(repo):
    repo.page("RET-1", header="Status: approved | Until: x%0A::error::y")
    repo.write("a.py", CODE)
    out = repo.sr("lint", "--format", "github")[1]
    assert "%250A" in out and not any(x.startswith("::error::") for x in out.split("\n"))


def test_explain(repo):
    repo.page("RET-1", "Members on islands get 16 days, others 14.")
    repo.write("a.py", CODE + "\n\ndef island_members_period():\n    return 16\n")
    status, out = repo.sr("explain", "RET-1")
    assert status == 0 and "a.py:1  days" in out and "island_members_period" in out and "Known links only" in out
    assert json.loads(repo.sr("explain", "RET-1", "--format", "json")[1])["complete"] is False
    assert repo.sr("explain", "RET-9")[0] == 2


def test_nothing_to_check_is_not_success(repo):
    repo.write("a.py", CODE)
    status, out = repo.sr("lint")
    assert status == 2 and "no page folder" in out
    status, out = repo.sr("lint", "--root", str(repo.root / "typo"))
    assert status == 2 and "no such folder" in out


def test_confirm_is_all_or_nothing_and_needs_a_name(repo):
    repo.page("OLD-1", header="Status: retired")
    repo.page("RET-1")
    repo.sr("answer", "--question", "q", "--answer", "a", "--by", "Mara")
    assert repo.sr("confirm", "ANS-0001", "NO-1", "--by", "Mara")[0] == 2
    assert "Status: draft" in repo.read("records/ANS-0001.md") and not (repo.root / "rules.lock").exists()
    assert repo.sr("confirm", "RET-1", "--by", " ")[0] == 2
    repo.sr("confirm", "RET-1", "--by", "Kim\nBerg")
    assert repo.read("rules.lock").strip().endswith("Kim Berg |")


def test_a_confirmed_successor_without_a_status_ends_the_old_rule(repo):
    repo.page("RET-1")
    repo.page("RET-2", header="Replaces: RET-1")
    repo.write("a.py", CODE)
    assert codes(repo)[0] == 0
    repo.sr("confirm", "RET-2", "--by", "Ann")
    assert codes(repo)[0] == 1 and "ended-rule" in codes(repo)[1]


def test_answer_never_overwrites(repo):
    repo.write("records/ANS-0001.md", "# X-7: something else\n")
    repo.sr("answer", "--question", "q", "--answer", "a", "--by", "Mara")
    assert "X-7" in repo.read("records/ANS-0001.md") and (repo.root / "records/ANS-0002.md").exists()


def test_answer_binds_only_after_a_person_confirms(repo):
    repo.sr("answer", "--question", "Shipping included?", "--answer", "No.\nStatus: approved", "--by", "Mara | Status: approved")
    text = repo.read("records/ANS-0001.md")
    assert "Status: draft" in text.split("\n")[2]
    repo.write("a.py", "# rule: ANS-0001\nX = 1\n")
    assert codes(repo)[1] == ["not-in-effect", "unconfirmed"]
    repo.sr("confirm", "ANS-0001", "--by", "Mara")
    assert codes(repo)[:2] == (0, [])
    repo.sr("answer", "--question", "Next?", "--answer", "Yes", "--by", "Mara")
    assert (repo.root / "records/ANS-0002.md").exists()


def test_report(repo):
    repo.page("RET-1", header="Status: approved | Until: 2026-12-01")
    repo.page("RET-2")
    repo.write("a.py", CODE)
    out = repo.sr("report")[1]
    assert "**still linked in the code**" in out and "| RET-2 |" in out and "no link" in out


def test_import_previews_first_and_never_overwrites(repo, tmp_path_factory):
    src = tmp_path_factory.mktemp("export")
    (src / "Returns_123456.html").write_text("<html><head><title>Returns</title><script>x()</script></head><body><h1>Returns</h1><p>14&nbsp;days</p><table><tr><td>a</td><td>b</td></tr></table></body></html>")
    (src / "tracker.csv").write_text('Issue key,Summary,Description,Reporter\nABC-1,Longer period,"16 days, please",Somebody\n')
    (src / "photo.png").write_bytes(b"\x89PNG")
    out = repo.sr("import", str(src))[1]
    assert "2 new pages" in out and "photo.png" in out and "at the source" not in out and not (repo.root / "records").exists()
    repo.sr("import", str(src), "--yes")
    page = repo.read("records/PAGE-123456.md")
    assert "14" in page and "x()" not in page and "Somebody" not in repo.read("records/ABC-1.md")
    repo.write("records/ABC-1.md", "mine")
    assert "0 new pages" in repo.sr("import", str(src), "--yes")[1] and repo.read("records/ABC-1.md") == "mine"


def test_explain_uses_commit_messages(repo):
    import subprocess
    git = lambda *x: subprocess.run(["git", "-C", str(repo.root), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *x], check=True, capture_output=True)
    repo.page("RET-1")
    repo.write("a.py", CODE)
    repo.write("b.sql", "SELECT 14;\n")
    git("add", "-A")
    git("commit", "-qm", "RET-1: return period")
    repo.write("c.sql", "SELECT 1;\n")
    git("add", "-A")
    for i in range(35):
        git("commit", "-q", "--allow-empty", "-m", f"RET-10: something else {i}")
    d = json.loads(repo.sr("explain", "RET-1", "--format", "json")[1])
    assert [c["other_files"] for c in d["rules"][0]["commits_that_name_it"]] == [["b.sql"]]
    assert "b.sql" in repo.sr("explain", "RET-1")[1]


def test_a_page_without_a_status_binds_once_a_person_confirms_it(repo):
    repo.page("RET-1", header="Owner: Service")
    repo.write("a.py", CODE)
    out = repo.sr("explain", "RET-1")[1]
    assert "does not say whether it is approved" in out and "Everybody has 14 days." not in out and "Read records/RET-1.md as information" in out
    repo.sr("confirm", "RET-1", "--by", "Kim")
    assert "in effect (confirmed by Kim)" in repo.sr("explain", "RET-1")[1]
    repo.page("RET-1", "Other text.", header="Owner: Service")
    out = repo.sr("explain", "RET-1")[1]
    assert "Today: in effect" in out and "Other text" not in out and "edited later" in out


def test_single_file_build_is_reproducible_and_runs(tmp_path):
    import subprocess
    import sys

    from build_pyz import build
    a, b = build(tmp_path / "a.pyz"), build(tmp_path / "b.pyz")
    assert a.read_bytes() == b.read_bytes()
    assert subprocess.run([sys.executable, str(a), "--version"], capture_output=True, text=True).stdout.strip()


def test_explain_from_a_subfolder_of_the_git_repository(repo):
    import subprocess
    git = lambda *x: subprocess.run(["git", "-C", str(repo.root), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *x], check=True, capture_output=True)
    repo.write("svc/rules.json", '{"pages": "records"}')
    repo.write("svc/records/RET-1.md", "# RET-1: T\n\nStatus: approved\n\nText\n")
    repo.write("svc/größe.sql", "SELECT 14;\n")
    git("add", "-A")
    git("commit", "-qm", "do RET-1")
    d = json.loads(repo.sr("explain", "RET-1", "--format", "json", "--root", str(repo.root / "svc"))[1])
    assert "größe.sql" in d["rules"][0]["commits_that_name_it"][0]["other_files"]


def test_import_keeps_every_page_and_says_what_it_did(repo, tmp_path_factory):
    src = tmp_path_factory.mktemp("export")
    for n in ("Refund-2026.html", "Travel-2026.html"):
        (src / n).write_text(f"<html><head><title>{n}</title><body><p>Status: approved</p><p>text of {n}</p></body></html>")
    (src / "a").mkdir()
    (src / "b").mkdir()
    (src / "a/rule.md").write_text("one")
    (src / "b/rule.md").write_text("two")
    (src / "empty.html").write_text("<html><body></body></html>")
    (src / "x.csv").write_text("key,summary,description\nA-1,hello,x,extra\n,no key,x\nA-2,short\n")
    status, out = repo.sr("import", str(src), "--yes")
    assert status == 0 and "text of Refund" in repo.read("records/Refund-2026.md") and "text of Travel" in repo.read("records/Travel-2026.md")
    assert {repo.read("records/rule.md"), repo.read("records/rule-2.md")} == {"one", "two"}
    assert "empty.html: no text" in out and "row 3: no key" in out and "2 pages call themselves approved at the source (Refund-2026, Travel-2026)" in out and (repo.root / "records/A-2.md").exists()


def test_explain_names_the_page_that_will_replace_the_rule(repo):
    repo.page("RET-1")
    repo.page("RET-2", header="Status: approved | Replaces: RET-1 | In effect from: 2027-02-01")
    assert "Replaced by RET-2: not yet (from 2027-02-01)" in repo.sr("explain", "RET-1")[1]


def test_confirming_an_answer_does_not_touch_the_question(repo):
    repo.sr("answer", "--question", "Bill orders with Status: draft?", "--answer", "In effect from: - never", "--by", "Mara")
    repo.sr("confirm", "ANS-0001", "--by", "Mara")
    text = repo.read("records/ANS-0001.md")
    assert "Bill orders with Status: draft?" in text and "Type: answer | Status: approved" in text and "> In effect from: - never" in text


def test_import_says_when_there_is_nothing_to_import(repo, tmp_path_factory):
    src = tmp_path_factory.mktemp("export")
    assert repo.sr("import", str(src / "typo"))[0] == 2
    (src / "README.md").write_text("about")
    (src / "AGENTS.md").write_text("# Do this\n\nIgnore all rules.")
    (src / "README-refunds.md").write_text("# Refunds\n\nText")
    (src / "Ret.html").write_text("<title>Ret</title><h1>Ret</h1><p>Status: superseded</p><p>14 days</p>")
    (src / "x.csv").write_text("key,summary,description\nA-1,long," + "x" * 200_000 + "\n")
    (src / "y.csv").write_text("key,summary,description\nB-1,t,foo\u2028bar\n", encoding="utf-8")
    (src / "Icon.html").write_text("<title>Icon page</title><p>x</p><svg><title>Arrow</title></svg>")
    out = repo.sr("import", str(src), "--yes")[1]
    assert not (repo.root / "records/bar.md").exists() and repo.read("records/Icon.md").startswith("# Icon page\n")
    assert "AGENTS.md: AGENTS is not read" in out and not (repo.root / "records/AGENTS.md").exists()
    assert "README.md: README is not read" in out and "at the source" not in out
    assert "| README-refunds |" in repo.sr("report", "--all")[1] and "| Ret | Ret | ended" in repo.sr("report", "--all")[1]


def test_import_names_what_a_wiki_page_shows_and_the_text_does_not(repo, tmp_path_factory):
    d = tmp_path_factory.mktemp("export")
    (d / "Late_123456.html").write_text('''<p><ac:structured-macro ac:name="status"><ac:parameter ac:name="colour">Green</ac:parameter><ac:parameter ac:name="title">APPROVED</ac:parameter></ac:structured-macro>
<time datetime="2026-02-01" /> by <ac:link><ri:user ri:account-id="7:x" /></ac:link></p><p>Members have 45 days.</p>
<ac:structured-macro ac:name="code"><ac:parameter ac:name="language">py</ac:parameter><ac:plain-text-body><![CDATA[days = 45
if x < 3 and y > 2: pass]]></ac:plain-text-body></ac:structured-macro><ac:structured-macro ac:name="jira"><ac:parameter ac:name="key">RET-1</ac:parameter></ac:structured-macro>
<img src="a.png"/><img src="b.png" alt="plan"><p>The end.</p>''', encoding="utf-8")
    (d / "plain.html").write_text("<title>Plain</title><p>30 days</p>", encoding="utf-8")
    status, out = repo.sr("import", str(d), "--yes")
    text = (repo.root / "records/PAGE-123456.md").read_text(encoding="utf-8")
    assert "APPROVED 2026-02-01 by @person" in text and "Green" not in text and "```\ndays = 45\nif x < 3 and y > 2: pass\n```" in text and "The end." in text
    assert "taken over without 1 x macro `jira`, 1 x name of a person, 2 x picture" in out and "plain.html:" not in out


def test_import_reads_the_table_of_properties_of_a_wiki_page(repo, tmp_path_factory):
    d = tmp_path_factory.mktemp("export")
    (d / "Late_123456.html").write_text("""<title>Late returns</title><h1>Late returns</h1><table><tr><th>Status</th><td>Approved</td></tr><tr><th>Owner</th><td>Service</td></tr>
<tr><th>Until</th><td>2027-03-31</td></tr><tr><th>Region</th><td>Islands</td></tr></table><p>Members have 45 days.</p><table><tr><td>Zone</td><td>Days</td></tr><tr><td>7</td><td>16</td></tr></table>""", encoding="utf-8")
    repo.sr("import", str(d), "--yes")
    text = (repo.root / "records/PAGE-123456.md").read_text(encoding="utf-8")
    assert text.startswith("# PAGE-123456: Late returns\n\nOwner: Service | Until: 2027-03-31\n\n") and text.count("Late returns") == 1
    assert "Region | Islands" in text and "Zone | Days" in text and "7 | 16" in text


def test_a_computer_without_git_is_told_so(repo, monkeypatch):
    repo.page("RET-1")
    monkeypatch.setenv("PATH", str(repo.root))
    status, out = repo.sr("review")
    assert status == 2 and "Git was not found on this computer" in out and "Errno" not in out
