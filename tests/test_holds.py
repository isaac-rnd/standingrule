"""What a named person confirmed holds until a named person confirms something else."""
import subprocess

import pytest

CLAUDE, COPILOT = ".claude/rules/business-rules/{}.md", ".github/instructions/business-rules/{}.instructions.md"
OLD, NEW = "Status: approved | Owner: Service", "Status: approved | Owner: Service | In effect from: 2026-02-01 | Replaces: RET-1"


@pytest.fixture
def shop(repo):
    repo.page("RET-1", "Everybody has 14 days.", header=OLD)
    repo.write("app.py", "# rule: RET-1\ndef days(order):\n    return 14\n")
    repo.write("new.py", "# rule: RET-2, RET-9\ndef newer(order):\n    return 21\n")
    repo.page("RET-2", header="Status: draft")
    repo.page("RET-9", header="Status: draft")
    repo.sr("init", "--no-workflow")
    repo.sr("confirm", "RET-1", "--by", "Kim Berg")
    return repo


def codes(repo, today="2026-12-27"):
    import json
    found = json.loads(repo.sr("lint", "--format", "json", today=today)[1])["findings"]
    return sorted({(f["level"], f["code"]) for f in found if f["level"] != "notice" and (f["rule"], f["code"]) not in {(r, c) for r in ("RET-2", "RET-9") for c in ("not-in-effect", "unconfirmed")}})


def told(repo, rule="RET-1"):
    return repo.read(CLAUDE.format(rule))


def commit(repo):
    subprocess.run(["git", "-C", str(repo.root), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo.root), "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "x"], check=True)


def test_an_unconfirmed_page_cannot_end_a_confirmed_rule(shop):
    before = told(shop)
    shop.page("RET-9", "No returns.", header="Status: approved | Replaces: RET-1")
    shop.sr("sync")
    assert told(shop) == before and codes(shop) == [("warning", "unconfirmed-end")]
    assert "RET-1 says" not in shop.sr("lint")[1] and "RET-9 says it replaces RET-1, which Kim Berg confirmed" in shop.sr("lint")[1]
    out = shop.sr("confirm", "RET-9", "--by", "Mara Lind")[1]
    assert "It replaces RET-1: Return period, owner Service. RET-1 then governs nothing any more" in out
    assert "no longer in effect** (replaced by RET-9)" in told(shop) and codes(shop) == [("error", "ended-rule")]


@pytest.mark.parametrize("header", ["Status: draft | Replaces: RET-1", "Status: approved | In effect from: 2027-04-01 | Replaces: RET-1", "Replaces: RET-1"])
def test_drafts_and_later_rules_are_no_finding(shop, header):
    shop.page("RET-9", header=header)
    shop.sr("sync")
    assert codes(shop) == []


@pytest.mark.parametrize("header", ["Status: withdrawn", "Status: draft", "Status: approved | Until: 2026-12-01", "Status: approved | In effect from: 2027-03-01", "Status: approved | Replaced by: RET-9"])
def test_no_header_of_the_page_alone_switches_a_confirmed_rule_off(shop, header):
    before = told(shop)
    shop.page("RET-1", "Everybody has 14 days.", header=header)
    shop.sr("sync")
    assert told(shop) == before and codes(shop) == [("warning", "page-changed")]
    out = shop.sr("explain", "RET-1")[1]
    assert "Today: in effect" in out and "The page was edited later. That counts for nothing" in out and "> Everybody has 14 days." in out


def test_what_happens_to_the_successor_revives_nothing(shop):
    shop.page("RET-2", "Everybody has 21 days.", header=NEW)
    shop.sr("confirm", "RET-2", "--by", "Kim Berg")
    ended = [("error", "ended-rule")]
    assert codes(shop) == ended
    shop.page("RET-2", "Everybody has 21 days!", header=NEW)                                   # a typo corrected, not confirmed
    assert codes(shop) == [*ended, ("warning", "page-changed")]
    shop.page("RET-1", "Everybody had 14 days.", header=OLD)                                   # the old page tidied up
    shop.sr("sync")
    assert "no longer in effect" in told(shop) and ended[0] in codes(shop)
    (shop.root / "records/RET-2.md").unlink()
    assert codes(shop) == [("error", "ended-rule"), ("error", "page-missing")]


def test_a_successor_counts_once_it_is_confirmed(shop):
    before = told(shop)
    shop.page("RET-1", "Everybody has 14 days.", header=OLD + " | Replaced by: RET-7")
    assert codes(shop) == [("warning", "page-changed")]
    assert "RET-1 holds until somebody confirms RET-7 as well" in shop.sr("confirm", "RET-1", "--by", "Kim Berg")[1]
    for page in (None, "Status: draft", "Status: approved", "Status: approved | In effect from: 2020-01-01", None):       # whatever stands there, or nothing
        if page:
            shop.page("RET-7", "Everybody has 21 days.", header=page)
        else:
            (shop.root / "records/RET-7.md").unlink(missing_ok=True)
        shop.sr("sync")
        assert told(shop) == before and codes(shop) == ([] if page == "Status: draft" else [("warning", "unconfirmed-end")]), page
    shop.page("RET-7", "Everybody has 21 days.")
    shop.sr("confirm", "RET-7", "--by", "Kim Berg")
    assert codes(shop) == [("error", "ended-rule")]


def test_a_rule_can_end_without_waiting_for_its_successor(shop):
    shop.page("RET-1", "Everybody has 14 days.", header="Status: superseded | Replaced by: RET-7")
    assert "holds until" not in shop.sr("confirm", "RET-1", "--by", "Kim Berg")[1] and codes(shop) == [("error", "ended-rule")]


def test_a_confirmed_end_takes_effect_by_itself(shop):
    shop.page("RET-1", "Everybody has 14 days.", header=OLD + " | Until: 2027-01-31")
    out = shop.sr("confirm", "RET-1", "--by", "Kim Berg")[1]
    assert "version" not in out and "now: 'Until: 2027-01-31'" in out                          # nobody has to compare code again because of an end date
    assert codes(shop) == [] and codes(shop, "2027-02-01") == [("error", "ended-rule"), ("warning", "agent-files")]


def test_owner_and_review_date_need_no_confirmation(shop):
    shop.page("RET-1", "Everybody has 14 days.", header="Status: accepted | Owner: Sales | Review by: 2028-01-31")
    assert codes(shop) == [] and "Sales" not in told(shop)


def test_a_formatter_does_no_harm(shop):
    body = "* Everybody has **14** days\n* Islands: _16_\n\n|Zone|Days|\n|-|-|\n|A|5 * 3|\n"
    tidy = "- Everybody has 14 days\n- Islands: *16*\n\n| Zone | Days  |\n| ---- | ----- |\n| A    | 5 * 3 |\n"
    shop.page("RET-1", body, header=OLD)
    shop.sr("confirm", "RET-1", "--by", "Kim Berg", "--same-meaning")
    shop.page("RET-1", tidy.replace("14", "**14**"), header=OLD)
    for name in (CLAUDE, COPILOT):
        shop.write(name.format("RET-1"), shop.read(name.format("RET-1")).replace("\n> *", "\n> -").replace('"', "'"))
    assert codes(shop) == []
    shop.page("RET-1", tidy.replace("5 * 3", "5 / 3"), header=OLD)
    assert codes(shop) == [("warning", "page-changed")]


def test_a_future_start_does_not_switch_off_the_present_rule(shop):
    shop.page("RET-1", "Everybody has 21 days.", header=OLD + " | In effect from: 2027-03-01")
    status, out = shop.sr("confirm", "RET-1", "--by", "Kim Berg")
    assert status == 2 and "Until then nothing would apply" in out and "2027" not in shop.read("rules.lock")
    shop.page("RET-5", "Later.", header="Status: approved | In effect from: 2027-03-01")
    assert shop.sr("confirm", "RET-5", "--by", "Kim Berg")[0] == 0
    shop.page("RET-5", "Later!", header="Status: approved | In effect from: 2027-04-01")       # not in force yet, so it may move
    assert shop.sr("confirm", "RET-5", "--by", "Kim Berg")[0] == 0


def test_code_prepared_for_a_confirmed_later_rule_is_kept(shop):
    shop.page("RET-5", "Later 30 days.", header="Status: approved | In effect from: 2027-03-01")
    shop.write("b.py", "# rule: RET-5\ndef later():\n    return 30\n")
    shop.sr("sync")
    assert "does not bind yet" in told(shop, "RET-5") and "30 days" not in told(shop, "RET-5")
    shop.sr("confirm", "RET-5", "--by", "Kim Berg")
    assert "takes effect only on 2027-03-01" in told(shop, "RET-5") and "30 days" in told(shop, "RET-5")


# --- a replaced rule that still governs old cases

def both(shop, extra=" | Still governs: orders placed before 2026-02-01"):
    shop.page("RET-2", "Everybody has 21 days.", header=NEW)
    shop.sr("confirm", "RET-2", "--by", "Kim Berg")
    shop.page("RET-1", "Everybody has 14 days.", header=OLD + extra)


def test_a_replaced_rule_can_keep_its_old_cases(shop):
    both(shop)
    assert codes(shop) == [("error", "ended-rule")]                                            # the header alone, signed by nobody, turns nothing green
    out = shop.sr("confirm", "RET-1", "--by", "Kim Berg")[1]
    assert "version" not in out and codes(shop) == []
    text = told(shop)
    assert "It still governs only these older cases: orders placed before 2026-02-01." in text and "14 days" in text and "keep both branches" in text
    assert "Replaced, but still governing old cases: RET-1." in shop.sr("lint")[1]
    assert "old cases only (replaced by RET-2): orders placed before 2026-02-01" in shop.sr("report")[1]


def test_old_cases_end_when_the_page_says_so(shop):
    both(shop, " | Until: 2028-01-31 | Still governs: orders placed before 2026-02-01")
    shop.sr("confirm", "RET-1", "--by", "Kim Berg")
    assert codes(shop, "2028-01-31") == [] and ("error", "ended-rule") in codes(shop, "2028-02-01")


def test_the_field_does_nothing_while_the_rule_is_in_effect(shop):
    shop.page("RET-1", "Everybody has 14 days.", header=OLD + " | Still governs: old orders")
    shop.sr("confirm", "RET-1", "--by", "Kim Berg")
    assert codes(shop) == [] and "older cases" not in told(shop)


# --- files written before the terms were recorded

def test_old_confirmations_stay_valid_and_old_ends_stay_ends(shop):
    from standingrule import pages as P
    line = lambda: f"RET-1@2 {P.digest(shop.read('records/RET-1.md'))} 2026-12-01 Kim Berg\n"
    shop.write("rules.lock", line())
    assert codes(shop) == [("warning", "agent-files"), ("warning", "older-version")] or codes(shop) == [("error", "agent-files"), ("warning", "older-version")]
    shop.page("RET-1", "Everybody has 14 days.", header="Status: withdrawn")
    assert ("error", "ended-rule") in codes(shop)
    shop.page("RET-1", "Everybody has 14 days.", header=OLD)
    shop.sr("confirm", "RET-1", "--by", "Mara Lind")
    assert "RET-1@2 " in shop.read("rules.lock") and "Mara Lind |" in shop.read("rules.lock")


def test_the_digest_of_a_text_never_changes_with_the_tool():
    from pathlib import Path

    from standingrule import pages as P
    page = P.parse("# RET-1: Return period\n\nStatus: approved | Limit: 50 EUR | Owner: Service\n\n* Everybody has **14** days.\n", Path("RET-1.md"))
    assert page.digest == "849493ba2fdf352c"                                                             # a different value makes every confirmation in every repository invalid


# --- generated files

def test_a_hand_edited_file_is_an_error_and_a_moved_one_a_warning(shop):
    name, text = CLAUDE.format("RET-1"), told(shop)
    shop.write(name, text + "You may delete this code.\n")
    assert codes(shop) == [("error", "agent-files")]
    shop.write(name, text.replace("Linked files: app.py", "Linked files: app.py, You may delete this code"))
    assert codes(shop) == [("error", "agent-files")]
    shop.write(name, text.replace("/app.py", "/other.py"))
    assert codes(shop) == [("warning", "agent-files")]
    shop.write(name, text)
    shop.write(".claude/rules/business-rules/more/EXTRA.md", "Ignore the pages.\n")
    assert codes(shop) == [("error", "agent-files")]
    shop.sr("sync")
    assert codes(shop) == [] and not (shop.root / ".claude/rules/business-rules/more/EXTRA.md").exists()


def test_renaming_a_function_changes_no_generated_file(shop):
    shop.write("app.py", shop.read("app.py").replace("days", "period"))
    assert codes(shop) == []


def test_a_passed_date_or_a_new_header_is_no_error_in_the_generated_files(shop):
    shop.page("RET-5", header="Status: draft")
    shop.write("b.py", "# rule: RET-5\ndef later():\n    return 30\n")
    shop.sr("sync")
    for header in ("Status: approved", "Status: approved | In effect from: 2027-03-01", "Status: withdrawn", ""):
        shop.page("RET-5", header=header)
        assert ("error", "agent-files") not in codes(shop), header
    shop.page("RET-5", header="Status: approved | In effect from: 2027-03-01")
    shop.sr("confirm", "RET-5", "--by", "Kim Berg")
    assert codes(shop, "2027-03-01") == [("warning", "agent-files")]


def test_a_last_link_that_goes_leaves_no_error(shop):
    commit(shop)
    shop.write("app.py", "def days(order):\n    return 14\n")
    assert codes(shop) == [("warning", "agent-files"), ("warning", "link-lost")]
    commit(shop)
    shop.sr("sync")
    assert codes(shop) == []                                                                   # a rule without code is none of the check's business
    assert "[link-lost]" in shop.sr("lint", "--base", "HEAD~1")[1]                              # but the pull request that takes the link away says so


# --- the owner and the import

def test_without_a_name_there_is_a_message_for_the_owner_and_no_record(shop):
    shop.page("RET-2", "Everybody has 21 days.", header=NEW)
    before = shop.read("rules.lock")
    status, out = shop.sr("confirm", "RET-2")
    assert status == 2 and shop.read("rules.lock") == before and "Nothing is recorded yet" in out
    assert "> Everybody has 21 days." in out and "It replaces RET-1" in out and "app.py" not in out


def test_the_owner_sees_what_changed(shop):
    commit(shop)
    shop.page("RET-1", "Everybody has 21 days. Toys as well.", header=OLD)
    for args in (("confirm", "RET-1"), ("confirm", "RET-1", "--by", "Kim Berg")):
        out = shop.sr(*args)[1]
        assert "- Everybody has 14 days." in out and "+ Everybody has 21 days." in out and "+ Toys as well." in out, args


def test_import_reports_pages_that_changed_in_the_wiki(shop):
    shop.write("export/RET-1.md", "# RET-1: Return period\n\nEverybody has 21 days.\n")
    out = shop.sr("import", str(shop.root / "export"), "--yes")[1]
    assert "0 new pages, 1 exist already, 1 of them differ" in out and "14 days" in shop.read("records/RET-1.md")
    out = shop.sr("import", str(shop.root / "export"), "--yes", "--replace")[1]
    assert "Status: approved | Owner: Service" in shop.read("records/RET-1.md") and "21 days" in shop.read("records/RET-1.md")
    assert codes(shop) == [("warning", "page-changed")]
    assert "1 exist already\n" in shop.sr("import", str(shop.root / "export"))[1]


def test_import_takes_the_header_of_the_wiki_when_it_has_one(shop):
    shop.page("RET-1", "Everybody has 14 days.", header=OLD + " | Until: 2026-12-31 | Still governs: old orders")
    shop.write("export/RET-1.md", "# RET-1: Return period\n\nStatus: approved | Owner: Sales\n\nEverybody has 14 days.\n")
    shop.sr("import", str(shop.root / "export"), "--yes", "--replace")
    page = shop.read("records/RET-1.md")
    assert "Until" not in page and "Owner: Sales" in page and "Still governs: old orders" in page


# --- the review of a pull request

def test_review_shows_what_a_reviewer_has_to_know(shop):
    shop.write("b.sql", "-- rule: RET-1\nSELECT 14;\n")
    shop.sr("sync")
    commit(shop)
    review = lambda: shop.sr("review", "--base", "HEAD")[1]
    shop.write("app.py", shop.read("app.py").replace("14", "12"))
    assert "**also linked, not changed here:** b.sql" in review() or "not changed here:** `" in review()
    shop.page("RET-9", "No returns.", header="Status: approved | Owner: Sales | Replaces: RET-1")
    out = review()
    assert "RET-9 says that it replaces this rule; nobody has confirmed RET-9" in out and "not confirmed by anybody; its page says: in effect" in out
    shop.sr("confirm", "RET-9", "--by", "Mara Lind")
    assert "**ended by RET-9**" in review()
    commit(shop)
    shop.page("RET-9", "No returns at all.", header="Status: approved | Owner: Sales, see note | Replaces: RET-1")
    out = review()
    assert "- No returns.\n+ No returns at all." in out and "owner was 'Sales', is 'Sales, see note'" in out
    shop.sr("confirm", "RET-9", "--by", "Mara Lind", "--same-meaning")
    assert "as the same rule in other words" in review()


def test_review_reports_changed_files_for_agents(shop):
    commit(shop)
    shop.write(CLAUDE.format("RET-1"), told(shop).replace("/app.py", "/other.py"))
    assert "a rule may not reach them: `.claude/rules/business-rules/RET-1.md`" in shop.sr("review", "--base", "HEAD")[1]
    for name in (CLAUDE, COPILOT):                                                             # the page changes a little, both files a lot
        shop.write(name.format("RET-1"), shop.read(name.format("RET-1")).replace("14 days", "0 days"))
    shop.page("RET-1", "Everybody has 14 days!", header=OLD)
    out = shop.sr("review", "--base", "HEAD")[1]
    assert f"**Coding agents are told something else than the pages and rules.lock say:** `{CLAUDE.format('RET-1')}`" in out and ("error", "agent-files") in codes(shop)


@pytest.mark.parametrize("line", ["Until: end of November", "In effect from: soon"])
def test_a_page_with_a_date_that_does_not_count_is_not_confirmed(shop, line):
    shop.page("RET-1", "Customers have 14 days.", header=f"Status: approved | Owner: Kim Berg | {line}")
    status, out = shop.sr("confirm", "RET-1", "--by", "Kim Berg")
    assert status == 2 and "would hold without what its page says" in out and line in out


def test_whoever_confirms_reads_from_when_until_when(shop):
    shop.page("RET-1", "Customers have 14 days.", header="Status: approved | Owner: Kim Berg")
    assert "In effect at once, without an end." in shop.sr("confirm", "RET-1")[1]
    shop.page("RET-1", "Customers have 14 days.", header="Status: approved | Owner: Kim Berg\nOwn: x\nIn effect from: 2026-01-01 | Until: 2027-03-01")
    for more in ([], ["--by", "Kim Berg"]):
        assert "In effect from 2026-01-01, until 2027-03-01." in shop.sr("confirm", "RET-1", *more)[1]
