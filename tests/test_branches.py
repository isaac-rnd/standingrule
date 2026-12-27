"""Two branches change the same rule, a merge loses something, or a rule ends while somebody works on something else."""
import json
import random
import subprocess

import pytest

OK = "Status: approved | Owner: Service"
TEXT = {"main": "Everybody has 21 days.", "pr": "Everybody has 30 days."}


def git(repo, *args, ok=True):
    r = subprocess.run(["git", "-C", str(repo.root), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args], capture_output=True, text=True)
    assert r.returncode == 0 or not ok, r.stderr + r.stdout
    return r.stdout


def save(repo, text="x"):
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", text, "--allow-empty")


@pytest.fixture
def shop(repo):
    """One confirmed rule of 14 days with two linked places; `main` and `pr` start at the same commit."""
    repo.page("RET-1", "Everybody has 14 days.")
    for name in ("web", "till"):
        repo.write(f"app/{name}.py", f"# rule: RET-1@1\ndef {name}_days(order):\n    return 14\n")
    repo.sr("init", "--no-workflow")
    repo.sr("confirm", "RET-1", "--by", "Kim Berg")
    git(repo, "checkout", "-qb", "main")
    save(repo)
    git(repo, "branch", "pr")
    return repo


def change(repo, branch, name):
    """On this branch the rule gets a new text, somebody confirms it without having fetched the other branch, and brings one place in line."""
    git(repo, "checkout", "-q", branch)
    repo.page("RET-1", TEXT[branch])
    out = repo.sr("confirm", "RET-1", "--by", f"Owner on {branch}", "--base", "HEAD")[1]
    repo.write(f"app/{name}.py", f"# rule: RET-1@2\ndef {name}_days(order):\n    return {TEXT[branch].split()[2]}\n")
    save(repo, branch)
    return out


def merge(repo, side):
    """Merge main into pr and take one side of everything that conflicts."""
    git(repo, "checkout", "-q", "pr")
    git(repo, "merge", "main", ok=False)
    for name in git(repo, "diff", "--name-only", "--diff-filter=U").split():
        git(repo, "checkout", f"--{side}", name)
    repo.sr("sync")
    save(repo, "merged")


def found(repo, *args, today="2026-12-27"):
    status, out = repo.sr("lint", "--format", "json", *args, today=today)
    return status, sorted({(f["level"], f["code"], f["path"]) for f in json.loads(out)["findings"] if f["level"] != "notice"})


CLASH = ("error", "version-clash", "rules.lock")


def test_our_side_of_the_merge_is_a_second_version_2(shop):
    change(shop, "main", "web")
    assert "version 2" in change(shop, "pr", "till")
    merge(shop, "ours")
    assert found(shop) == (0, [])                                                              # nothing in the files tells it
    assert found(shop, "--base", "main") == (1, [CLASH])
    assert "version 2 of RET-1 is one text here (confirmed by Owner on pr on 2026-12-27) and another one" in shop.sr("lint", "--base", "main")[1]
    assert "(**version 2 was another text before**)" in shop.sr("review")[1] and "other words" not in shop.sr("review")[1]
    out = shop.sr("confirm", "RET-1", "--by", "Kim Berg")[1]                                   # the same text once more
    assert "RET-1 version 3 confirmed by Kim Berg" in out and "app/till.py:1, app/web.py:1" in out
    assert found(shop, "--base", "main") == (0, [("warning", "older-version", "app/till.py"), ("warning", "older-version", "app/web.py")])


def test_their_side_of_the_merge_leaves_code_that_was_compared_with_our_text(shop):
    change(shop, "main", "web")
    change(shop, "pr", "till")
    merge(shop, "theirs")
    assert found(shop) == (0, []) and found(shop, "--base", "main") == (0, [("warning", "version-clash", "app/till.py")])
    assert "this branch once held another text as version 2 of RET-1, and the one of Owner on main" in shop.sr("review")[1]


def test_both_lines_kept_become_version_3(shop):
    change(shop, "main", "web")
    change(shop, "pr", "till")
    git(shop, "merge", "main", ok=False)
    for name in ("rules.lock", "records/RET-1.md"):
        both = shop.read(name).split("\n")
        shop.write(name, "\n".join(x for x in both if not x.startswith(("<<<<<<<", "=======", ">>>>>>>"))))
    shop.page("RET-1", "Everybody has 30 days, on Sundays 21.")
    assert "RET-1 version 3 confirmed" in shop.sr("confirm", "RET-1", "--by", "Kim Berg")[1]
    save(shop)
    assert found(shop, "--base", "main")[0] == 0


def test_confirm_wants_the_other_text_to_be_seen_first(shop):
    change(shop, "main", "web")
    git(shop, "checkout", "-q", "pr")
    shop.page("RET-1", TEXT["pr"])
    before = shop.read("rules.lock")
    status, out = shop.sr("confirm", "RET-1", "--by", "Kim Berg")
    assert status == 2 and "main holds a confirmation of RET-1 that this branch does not know yet (version 2, by Owner on main" in out and shop.read("rules.lock") == before
    save(shop)
    git(shop, "merge", "main", ok=False)                                                       # in the middle of the merge it is known
    shop.page("RET-1", TEXT["pr"])
    git(shop, "checkout", "--ours", "rules.lock")
    assert "RET-1 version 3 confirmed" in shop.sr("confirm", "RET-1", "--by", "Kim Berg")[1]


def test_another_rule_on_main_does_not_get_in_the_way(shop):
    git(shop, "checkout", "-q", "main")
    shop.page("FEE-2", "The fee is 4 EUR.")
    shop.sr("confirm", "FEE-2", "--by", "Kim Berg")
    save(shop)
    assert "RET-1 version 2 confirmed" in change(shop, "pr", "till")
    assert shop.sr("confirm", "RET-1", "--by", "Kim", "--base", "HEAD")[0] == 0 and shop.sr("confirm", "RET-1", "--by", "Kim", "--base", "nowhere")[0] == 2


def test_two_branches_confirm_a_new_rule(shop):
    for branch, days in (("main", 5), ("pr", 6)):
        git(shop, "checkout", "-q", branch)
        shop.page("NEW-1", f"{days} days.")
        shop.sr("confirm", "NEW-1", "--by", branch, *(["--base", "HEAD"] if branch == "pr" else []))
        save(shop)
    merge(shop, "ours")
    assert CLASH in found(shop, "--base", "main")[1]


@pytest.mark.parametrize("both", [False, True])
def test_a_merge_that_loses_a_confirmation(shop, both):
    git(shop, "checkout", "-q", "main")
    shop.page("FEE-2", "The fee is 4 EUR.")
    shop.sr("confirm", "FEE-2", "--by", "Kim Berg")
    save(shop)
    git(shop, "checkout", "-q", "pr")
    git(shop, "merge", "-q", "main")
    shop.write("rules.lock", "".join(x + "\n" for x in shop.read("rules.lock").split("\n") if x and not x.startswith("FEE-2")))
    if both:                                                                                   # a rule that is taken out on purpose; the review shows it
        (shop.root / "records/FEE-2.md").unlink()
    save(shop)
    assert (("error", "confirmation-lost", "rules.lock") in found(shop, "--base", "main")[1]) is not both
    assert "**confirmation removed**" in shop.sr("review")[1]


def test_an_older_confirmation_needs_a_person_too(shop):
    old = shop.read("rules.lock"), shop.read("records/RET-1.md")
    change(shop, "main", "web")
    git(shop, "checkout", "-q", "pr")
    git(shop, "merge", "-q", "main")
    shop.write("rules.lock", old[0])
    shop.write("records/RET-1.md", old[1])
    save(shop)
    assert CLASH in found(shop, "--base", "main")[1] and "RET-1 goes back from version 2" in shop.sr("lint", "--base", "main")[1]
    assert "RET-1 version 3 confirmed" in shop.sr("confirm", "RET-1", "--by", "Kim Berg")[1]


def test_other_words_stay_the_same_version(shop):
    git(shop, "checkout", "-q", "pr")
    for text in ("Everybody has fourteen days.", "All customers have fourteen days.", "Everybody has 14 days."):
        shop.page("RET-1", text)
        shop.sr("confirm", "RET-1", "--by", "Kim Berg", "--same-meaning")
        assert ("=" in shop.read("rules.lock").split("\n")[2]) == ("14" not in text)
        save(shop)
        assert found(shop, "--base", "main") == (0, [])
    shop.sr("confirm", "RET-1", "--by", "Kim Berg", "--same-meaning")
    assert "@" not in shop.read("rules.lock").split("\n")[2]


def test_an_older_format_on_the_base_is_no_clash(shop):
    git(shop, "checkout", "-q", "main")
    old = shop.read("rules.lock")
    from standingrule import pages as P
    page = P.parse(shop.read("records/RET-1.md"), shop.root / "records/RET-1.md")
    shop.write("rules.lock", f"RET-1 {page.whole} 2026-01-01 Kim Berg\n")
    save(shop)
    git(shop, "branch", "-f", "pr")
    git(shop, "checkout", "-q", "pr")
    shop.sr("sync")
    assert shop.read("rules.lock") != old
    save(shop)
    assert found(shop, "--base", "main") == (0, [])
    assert "version" not in shop.sr("confirm", "RET-1", "--by", "Kim Berg")[1]


@pytest.mark.parametrize("seed", range(12))
def test_no_code_passes_as_compared_with_a_text_it_was_never_compared_with(shop, seed):
    r = random.Random(seed)
    seen = {name: "Everybody has 14 days." for name in ("web", "till")}                         # what each place was really compared with
    for branch in r.sample(["main", "pr"], 2):
        git(shop, "checkout", "-q", branch)
        mine = {"main": "web", "pr": "till"}[branch]
        for step in range(r.randint(1, 3)):
            text = f"Everybody has {r.randint(20, 90)} days."
            shop.page("RET-1", text)
            shop.sr("confirm", "RET-1", "--by", branch, "--base", "HEAD")                      # as somebody who has not fetched
            version = shop.read("rules.lock").split("RET-1@")[1].split()[0]
            if r.random() < 0.7:
                shop.write(f"app/{mine}.py", f"# rule: RET-1@{version}\ndef {mine}_days(order):\n    return 0\n")
                seen[mine] = text
            save(shop)
    side = r.choice(["ours", "theirs"])
    merge(shop, side)
    d = json.loads(shop.sr("lint", "--format", "json", "--base", "main")[1])
    status, findings = found(shop, "--base", "main")[0], [(f["level"], f["code"], f["path"]) for f in d["findings"] + d["not_about_this_change"]]
    page = shop.read("records/RET-1.md").split("\n\n")[-1].strip()
    if status == 0:                                                                            # an error asks for a new confirmation, and with it for a new comparison
        for name, text in seen.items():
            assert text == page or any(path == f"app/{name}.py" for _, _, path in findings), (side, name, text, page, findings)


def test_code_does_not_follow_a_page_that_nobody_confirmed(shop):
    git(shop, "checkout", "-q", "pr")
    shop.page("RET-1", "Everybody has 21 days.")
    save(shop)
    assert found(shop, "--base", "main")[0] == 0                                               # a page alone changes nothing yet, an import brings many
    shop.write("tests/test_web.py", "# rule: RET-1@1\ndef test_web():\n    assert True\n")
    save(shop)
    assert found(shop, "--base", "main")[0] == 0
    shop.write("app/web.py", "# rule: RET-1@1\ndef web_days(order):\n    return 21\n")
    save(shop)
    status, findings = found(shop, "--base", "main")
    assert status == 1 and ("error", "unconfirmed-change", "records/RET-1.md") in findings and found(shop)[0] == 0
    assert "Kim Berg confirmed another text on 2026-12-27" in shop.sr("lint", "--base", "main")[1]
    shop.sr("confirm", "RET-1", "--by", "Kim Berg")
    save(shop)
    assert found(shop, "--base", "main")[0] == 0


def test_an_old_difference_does_not_stop_work_on_the_code(shop):
    git(shop, "checkout", "-q", "main")
    shop.page("RET-1", "Everybody has 21 days.")
    save(shop)
    git(shop, "checkout", "-qB", "pr")
    shop.write("app/web.py", "# rule: RET-1@1\ndef web_days(order):\n    return int(14)\n")
    save(shop)
    assert found(shop, "--base", "main")[0] == 0
