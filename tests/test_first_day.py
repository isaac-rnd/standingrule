"""What went wrong for somebody who used the program for the first time and followed the documentation word by word."""
import subprocess

import pytest

OWNER = ("--by", "Ida Holm", "--via", "mail:2026-12-20")


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo.root), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *a], check=True, capture_output=True, text=True).stdout


@pytest.fixture
def desk(repo):
    git(repo, "init", "-q", "-b", "main")
    repo.page("PRK-101", "A permit costs 30 euros.\n\nExample: 1 March: 30 euros.")
    repo.write("web/dates.js", "// rule: PRK-101\nfunction price(day) {\n  return 30\n}\n")
    repo.sr("init", "--no-workflow")
    assert repo.sr("confirm", "PRK-101", *OWNER)[0] == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "x")
    return repo


CSV = 'id,title,text,owner,valid from,status,colour,empty\nPRK-201,Visitors,"Visitors pay 2 euros | hour.\nNot on Sundays.",Parking office,2026-01-01,approved,red,\nPRK-202,Nothing,,,,Done,,\n'


@pytest.mark.parametrize("mark", [",", ";", "\t"])
def test_a_table_keeps_text_owner_and_dates_and_names_what_it_leaves_out(repo, tmp_path_factory, mark):
    f = tmp_path_factory.mktemp("e") / "rules.csv"
    f.write_text(CSV.replace(",", mark), encoding="utf-8")
    out = repo.sr("import", str(f), "--yes")[1]
    page = repo.read("records/PRK-201.md")
    assert "Visitors pay 2 euros | hour.\nNot on Sundays." in page and "Owner: Parking office" in page and "In effect from: 2026-01-01" in page and "approved" not in page
    assert "columns that were not taken over: status, colour\n" in out and "PRK-202 has a title and no text" in out and "Done" not in repo.read("records/PRK-202.md")
    f.write_text("nr,what\n1,x\n", encoding="utf-8")
    assert "needs a column `Key` or `ID` and one `Title` or `Summary`; it has nr, what" in repo.sr("import", str(f))[1]


def test_nobody_is_asked_for_an_answer_that_cannot_be_recorded(desk):
    desk.page("PRK-300", "")
    status, out = desk.sr("confirm", "PRK-300")
    assert status == 2 and "has only a title" in out and "Please answer" not in out
    assert desk.sr("confirm", "PRK-300", *OWNER)[0] == 2
    desk.page("PRK-101", "A permit costs 40 euros.", "Owner: Service | In effect from: 2027-02-01")
    status, out = desk.sr("confirm", "PRK-101")
    assert status == 2 and "write the new text on a page of its own" in out and "Please answer" not in out


def test_a_doubt_makes_the_files_for_agents_old_and_not_false(desk):
    page = desk.read("records/PRK-101.md")
    desk.write("records/PRK-101.md", page.replace("Owner: Service", "Owner: Service | In doubt since: 2026-12-20"))
    status, out = desk.sr("lint")
    assert status == 0 and "1 file for coding agents is missing" not in out and "2 files for coding agents are missing or out of date" in out and "[in-doubt]" in out
    assert "updated .claude/rules/business-rules/PRK-101.md" in desk.sr("sync")[1] and "has had doubts since 2026-12-20" in desk.read(".claude/rules/business-rules/PRK-101.md")
    desk.write("records/PRK-101.md", page)
    assert desk.sr("lint")[0] == 0
    name = ".claude/rules/business-rules/PRK-101.md"
    desk.write(name, desk.read(name).replace("ask before you build something new on it.", "remove the code."))
    assert desk.sr("lint")[0] == 1


def test_an_old_rule_that_says_which_cases_it_keeps_gets_the_ordinary_question(desk):
    desk.page("PRK-102", "A permit costs 40 euros.\n\nExample: 1 March: 40 euros.", "Owner: Service | Replaces: PRK-101")
    assert desk.sr("confirm", "PRK-102", *OWNER)[0] == 0
    assert "Should that stop" in desk.sr("confirm", "PRK-101")[1]
    desk.write("records/PRK-101.md", desk.read("records/PRK-101.md").replace("Owner: Service", "Owner: Service | Still governs: permits sold before 2026-12-20"))
    out = desk.sr("confirm", "PRK-101")[1]
    assert "Should that stop" not in out and "Still governs: permits sold before 2026-12-20" in out and "1. Yes, this is right and complete." in out and "confirm PRK-101 --text " in out


def test_a_second_yes_without_a_place_does_not_delete_the_first(desk):
    lock = desk.read("rules.lock")
    status, out = desk.sr("confirm", "PRK-101", "--by", "Dana Holt")
    assert status == 2 and "confirmed already, by Ida Holm on 2026-12-27 (mail:2026-12-20)" in out and desk.read("rules.lock") == lock
    assert desk.sr("confirm", "PRK-101", "--by", "Dana Holt", "--via", "call:2026-12-21")[0] == 0 and "Dana Holt" in desk.read("rules.lock")


@pytest.mark.parametrize("name", ["records/PRK-101.md", "./records/PRK-101.md", "prk-101", "records\\PRK-101.md"])
def test_a_rule_may_be_named_as_people_name_it(desk, name):
    assert "Reference: PRK-101 " in desk.sr("confirm", name)[1] and "PRK-101: Return period" in desk.sr("explain", name)[1]


@pytest.mark.parametrize("ends", ["\n", "\r\n"])
def test_a_file_that_only_moved(desk, ends):
    git(desk, "mv", "web/dates.js", "web/days.js")
    f = desk.root / "web/days.js"
    f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", ends.encode()))                       # as Git does it on Windows
    assert "removed" not in desk.sr("sync")[1]
    out = desk.sr("review", "--base", "HEAD")[1]
    assert "moved from web/dates.js to web/days.js, not changed" in out and "link removed" not in out and "code `price`" not in out
    assert "[code-only]" not in desk.sr("lint", "--base", "HEAD")[1]
    desk.write("web/days.js", desk.read("web/days.js").replace("30", "35"))
    out = desk.sr("review", "--base", "HEAD")[1]
    assert "**link moved** from web/dates.js to web/days.js" in out and "code `price` in web/days.js" in out and "[code-only]" in desk.sr("lint", "--base", "HEAD")[1]
    desk.write("web/days.js", desk.read("web/days.js").replace("// rule: PRK-101\n", ""))
    assert "**link removed** from web/dates.js" in desk.sr("review", "--base", "HEAD")[1]


def test_sync_says_what_it_removes(desk):
    desk.write("web/dates.js", "function price(day) {\n  return 30\n}\n")
    assert "would remove .claude/rules/business-rules/PRK-101.md" in desk.sr("sync", "--dry-run")[1]
    out = desk.sr("sync")[1]
    assert "removed .claude/rules/business-rules/PRK-101.md" in out and "updated" not in out


def test_the_register_says_that_pages_are_left_out(desk):
    desk.page("PRK-900", "Bicycles are free.", "Status: draft")
    assert "1 page left out, because no code is linked to it" in desk.sr("report", "--format", "html")[1] and "left out, because" not in desk.sr("report", "--format", "html", "--all")[1]


def test_an_ended_rule_in_the_list_says_where_the_link_stands(desk):
    desk.write("config/fees.json", '{"permit": 30}\n')
    desk.write("rules.map", "config/fees.json#permit  PRK-101\n")
    out = desk.sr("lint", today="2026-12-21")[1]
    assert "[ended-rule]" not in out
    desk.page("PRK-101", "A permit costs 30 euros.", "Owner: Service | Until: 2026-12-19")
    desk.sr("confirm", "PRK-101", *OWNER)
    out = [x for x in desk.sr("lint")[1].split("\n") if "[ended-rule]" in x]
    assert len(out) == 2 and "config/fees.json" in out[0] and "The link stands in rules.map." in out[0] and "rules.map" not in out[1]


def test_a_date_with_an_addition_is_not_taken_over_in_silence(desk):
    desk.page("PRK-101", "A permit costs 30 euros.", "Owner: Service | Until: 2026-11-30 (extended to 2027-11-30)")
    out = desk.sr("lint")[1]
    assert "is not a date alone; 2026-11-30 was taken from it" in out and "; ignored" not in out
    status, out = desk.sr("confirm", "PRK-101", *OWNER)
    assert status == 2 and "is not a date alone" in out
