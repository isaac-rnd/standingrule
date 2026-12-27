"""`standingrule lint --reviews`: the name in rules.lock counts only with that person's approval on GitHub."""
import json

import pytest

from standingrule import approvals, setup

from test_branches import git, save

PEOPLE = {"pages": "records", "people": {"Kim Berg": "kimberg", "Mara Lind": ["@mlee", "jroe"]}}


def review(who, state, commit, at="2026-12-27T10:00:00Z"):
    return {"id": 1, "user": {"login": who} if who else None, "state": state, "commit_id": commit, "submitted_at": at, "body": "x"}


@pytest.fixture
def shop(repo):
    """main knows two people; the branch `pr` brings a new text of RET-1 that Kim Berg is said to have confirmed."""
    repo.page("RET-1", "Everybody has 14 days.")
    repo.write("app/web.py", "# rule: RET-1@1\ndef web_days(order):\n    return 14\n")
    repo.sr("init", "--no-workflow")
    repo.write("rules.json", json.dumps(PEOPLE))
    repo.sr("confirm", "RET-1", "--by", "Kim Berg")
    git(repo, "checkout", "-qb", "main")
    save(repo)
    git(repo, "checkout", "-qb", "pr")
    repo.page("RET-1", "Everybody has 30 days.")
    repo.sr("confirm", "RET-1", "--by", "Kim Berg")
    save(repo)
    return repo


def head(repo):
    return git(repo, "rev-parse", "HEAD").strip()


def check(repo, *reviews, text=None):
    """What the check says about approvals; empty when it is content."""
    file = repo.root.parent / f"{repo.root.name}-reviews.json"
    file.write_text(json.dumps(list(reviews)) if text is None else text)
    out = repo.sr("lint", "--format", "json", "--base", "main", "--reviews", str(file))
    file.unlink()
    if out[0] == 2:
        return out[1]
    said = [f["message"] for f in json.loads(out[1])["findings"] if f["code"] == "not-approved"]
    assert bool(said) == (out[0] == 1)
    return " ".join(said)


def test_the_named_person_has_to_approve(shop):
    assert "Kim Berg is said to have confirmed RET-1, but @kimberg has not approved this pull request" in check(shop)
    assert "has not approved" in check(shop, review("somebody", "APPROVED", head(shop)))
    assert check(shop, review("KimBerg", "APPROVED", head(shop))) == ""


@pytest.mark.parametrize("states,content", [(["APPROVED", "COMMENTED"], True), (["APPROVED", "CHANGES_REQUESTED"], False), (["APPROVED", "DISMISSED"], False),
                                            (["CHANGES_REQUESTED", "APPROVED"], True), (["COMMENTED"], False), (["PENDING"], False)])
def test_the_last_word_counts(shop, states, content):
    assert (check(shop, *(review("kimberg", s, head(shop)) for s in states)) == "") is content


def test_an_approval_covers_only_what_was_there(shop):
    given = review("kimberg", "APPROVED", head(shop))
    shop.write("app/web.py", "# rule: RET-1@2\ndef web_days(order):\n    return 30\n")
    save(shop)
    assert check(shop, given) == ""                                                            # the rule is as Kim saw it
    shop.page("RET-1", "Everybody has 90 days.")
    shop.sr("confirm", "RET-1", "--by", "Kim Berg", "--base", "HEAD")
    save(shop)
    assert "approved an earlier state" in check(shop, given) and check(shop, given, review("kimberg", "APPROVED", head(shop))) == ""


def test_the_line_alone_is_not_enough(shop):
    """The page is shown with a harmless text, and the one that fits the digest follows after the approval."""
    real, lock = shop.read("records/RET-1.md"), shop.read("rules.lock")
    git(shop, "reset", "-q", "--hard", "main")
    shop.write("rules.lock", lock)
    save(shop)
    given = review("kimberg", "APPROVED", head(shop))
    shop.write("records/RET-1.md", real)
    shop.sr("sync")
    save(shop)
    assert "approved an earlier state" in check(shop, given)


def test_a_commit_that_is_gone_approves_nothing(shop):
    assert "approved an earlier state" in check(shop, review("kimberg", "APPROVED", "0" * 40))
    assert "does not hold the reviews" in check(shop, review("kimberg", "APPROVED", f"--output={shop.root}/x")) and not (shop.root / "x").exists()


def test_a_pull_request_cannot_name_its_own_people(shop):
    shop.write("rules.json", json.dumps({"pages": "records", "people": {"Kim Berg": "attacker"}}))
    save(shop)
    assert "@kimberg has not approved" in check(shop, review("attacker", "APPROVED", head(shop)))


def test_somebody_can_vouch_for_a_person_without_an_account(shop):
    shop.sr("confirm", "RET-1", "--by", "mara  lind")
    save(shop)
    assert "@mlee or @jroe" in check(shop) and check(shop, review("jroe", "APPROVED", head(shop))) == ""
    shop.sr("confirm", "RET-1", "--by", "Somebody Else")
    save(shop)
    assert 'does not say which account on GitHub belongs to Somebody Else' in check(shop, review("jroe", "APPROVED", head(shop)))


def test_nothing_new_needs_no_approval(shop):
    git(shop, "checkout", "-q", "main")
    git(shop, "checkout", "-qB", "pr")
    shop.write("app/web.py", "# rule: RET-1@1\ndef web_days(order):\n    return 15\n")
    save(shop)
    assert check(shop) == ""


def test_pages_of_reviews_and_nonsense(shop):
    a, b = review("x", "APPROVED", "1" * 40), review("kimberg", "APPROVED", head(shop))
    for text in (json.dumps([a]) + json.dumps([b]), json.dumps([[a], [b]]), json.dumps([a]) + "\n" + json.dumps([b, review(None, "APPROVED", "1" * 40)])):
        assert check(shop, text=text) == ""
    for text in ('{"message": "Not Found"}', "[1]", "[{}]", "nonsense", "["):
        assert "does not hold the reviews" in check(shop, text=text)
    assert "has not approved" in check(shop, text="") and "--reviews needs --base" in shop.sr("lint", "--reviews", "x")[1]
    assert approvals.approved("[]") == {}


@pytest.mark.parametrize("people", [["Kim"], "Kim", {"Kim Berg": None}, {"Kim Berg": [1]}])
def test_people_that_cannot_be_read(shop, people):
    git(shop, "checkout", "-q", "main")
    shop.write("rules.json", json.dumps({"pages": "records", "people": people}))
    save(shop)
    git(shop, "checkout", "-q", "pr")
    git(shop, "merge", "-q", "main")
    assert '"people" in rules.json on the main branch has to look like' in check(shop, review("none", "APPROVED", head(shop)))


def test_the_workflow_with_approvals(repo):
    repo.sr("init", "--approvals")
    text = repo.read(".github/workflows/rules.yml")
    assert text == setup.workflow(True) != setup.workflow() == setup.WORKFLOW
    assert all(new in text and new not in setup.WORKFLOW for _, new in setup.APPROVALS)
    assert "Take over" not in repo.sr("init", "--approvals")[1]
    repo.write(".github/workflows/rules.yml", setup.WORKFLOW)
    assert "Take over" not in repo.sr("init")[1] and "REVIEWS=" in repo.sr("init", "--approvals")[1] and repo.read(".github/workflows/rules.yml") == setup.WORKFLOW
