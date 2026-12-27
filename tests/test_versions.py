"""A changed rule must stay visible until somebody has checked the code against it."""
import pytest

from standingrule import links as L


def start(repo, tag="rule: RET-1"):
    repo.page("RET-1", "Everybody has 14 days.")
    repo.write("app.py", f"# {tag}\ndef days():\n    return 14\n")
    repo.sr("init")
    repo.sr("confirm", "RET-1", "--by", "Kim Berg")


def change(repo, *extra):
    repo.page("RET-1", "Everybody has 21 days.")
    return repo.sr("confirm", "RET-1", "--by", "Kim Berg", *extra)[1]


def test_code_stays_reported_after_the_new_version_is_confirmed(repo):
    start(repo)
    assert "older-version" not in repo.sr("lint")[1]
    assert "app.py:1" in change(repo) and "RET-1@2 " in repo.read("rules.lock")
    status, out = repo.sr("lint")
    assert status == 0 and "confirmed version 2 on 2026-12-27, and no comparison with this code is recorded" in out
    assert "app.py:1  days   not compared with this version" in repo.sr("explain", "RET-1")[1] and "not compared with this version" in repo.sr("report")[1]
    repo.write("app.py", repo.read("app.py").replace("RET-1", "RET-1@1"))
    assert "this code was compared with version 1. Compare" in repo.sr("lint")[1]
    assert "compared with version 1 only" in repo.sr("explain", "RET-1")[1]
    assert "compared with version 1 only" in repo.sr("report")[1]


def test_a_link_without_a_number_is_counted_but_no_finding(repo):
    start(repo)
    status, out = repo.sr("lint", "--strict")
    assert status == 0 and "Not covered: 1 link to rules in effect without a version" in out
    repo.write("app.py", repo.read("app.py").replace("RET-1", "RET-1@1"))
    assert "without a version" not in repo.sr("lint")[1]


def test_agents_are_not_told_to_keep_what_the_old_version_said(repo):
    start(repo)
    assert "may still do what an older version said" not in repo.read(".claude/rules/business-rules/RET-1.md")
    change(repo)
    for name in (".claude/rules/business-rules/RET-1.md", ".github/instructions/business-rules/RET-1.instructions.md"):
        text = repo.read(name)
        assert "21 days" in text and "may still do what an older version said" in text and "Linked files: app.py" in text and "rule: RET-1@2" in text


def test_the_comment_settles_it(repo):
    start(repo)
    change(repo)
    repo.write("app.py", "# rule: RET-1@2\ndef days():\n    return 21\n")
    repo.sr("sync")
    assert "older-version" not in repo.sr("lint")[1] and "agent-files" not in repo.sr("lint")[1]


def test_code_changed_first_is_never_reported(repo):
    start(repo, "rule: RET-1@2")
    assert "has only 1 confirmed version, not 2" in repo.sr("lint")[1]
    assert "older version" not in change(repo) and "version" not in repo.sr("lint")[1].split("Not covered")[0]


def test_new_wording_with_the_same_meaning(repo):
    start(repo)
    assert "version" not in change(repo, "--same-meaning")
    assert "@" not in repo.read("rules.lock") and "older-version" not in repo.sr("lint")[1]


def test_confirming_twice_changes_nothing(repo):
    start(repo)
    change(repo)
    repo.sr("confirm", "RET-1", "--by", "Mara Lind")
    assert "RET-1@2 " in repo.read("rules.lock") and "Mara Lind" in repo.read("rules.lock")


@pytest.mark.parametrize("text,refs", [("RET-1", [("RET-1", 0)]), ("RET-1@3, a.b-2", [("RET-1", 3), ("a.b-2", 0)]), ("RET-1@2.", [("RET-1", 2)])])
def test_references(text, refs):
    assert L.references(text) == refs


def test_version_in_the_map_and_before_other_words(repo):
    repo.write("f.json", '{"a": 1}')
    repo.write("rules.map", "f.json#a RET-1@4\n")
    repo.write("a.js", "// rule: RET-2@3, RET-3 because of the ferry\nfunction f() {}\n")
    assert {(x.rule, x.version) for x in L.scan(repo.root, "records").links} == {("RET-1", 4), ("RET-2", 3), ("RET-3", 0)}
