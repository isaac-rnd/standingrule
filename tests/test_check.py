"""The check of a change: which copy of the tool runs, what it reports, and what is none of its business."""
import subprocess

import pytest
from conftest import plain_env
from test_branches import OK, change, found, git, save, shop  # noqa: F401

from build_pyz import build
from standingrule import setup


@pytest.fixture
def ended(shop):
    """RET-1 ends on 31 December 2026, and nobody has changed the code yet."""
    git(shop, "checkout", "-q", "main")
    shop.page("RET-1", "Everybody has 14 days.", header=f"{OK} | Until: 2026-12-31")
    shop.sr("confirm", "RET-1", "--by", "Kim Berg")
    shop.write("app/other.py", "def other():\n    return 1\n")
    save(shop)
    git(shop, "branch", "-f", "pr")
    git(shop, "checkout", "-q", "pr")
    return shop


LATER = "2027-01-02"


def test_a_date_does_not_stop_other_work(ended):
    ended.write("app/other.py", "def other():\n    return 2\n")
    save(ended)
    status, findings = found(ended, "--base", "main", today=LATER)
    assert (status, findings) == (0, []) and ("error", "ended-rule", "app/web.py") in found(ended, today=LATER)[1]
    assert "Not shown: 3 findings about rules that this change does not touch; code still follows 1 rule that ended." in ended.sr("lint", "--base", "main", today=LATER)[1]


@pytest.mark.parametrize("touch", ["code", "new link", "page"])
def test_who_touches_an_ended_rule_has_to_look_at_it(ended, touch):
    if touch == "code":
        ended.write("app/web.py", ended.read("app/web.py").replace("return 14", "return 15"))
    elif touch == "new link":
        ended.write("app/other.py", "# rule: RET-1\ndef other():\n    return 2\n")
    else:
        ended.page("RET-1", "Everybody had 14 days.", header=f"{OK} | Until: 2026-12-31")
    save(ended)
    status, findings = found(ended, "--base", "main", today=LATER)
    assert status == 1 and ("error", "ended-rule", "app/web.py") in findings


def test_a_change_that_ends_a_rule_has_to_deal_with_its_code(shop):
    git(shop, "checkout", "-q", "pr")
    shop.page("RET-2", "Everybody has 30 days.", header=f"{OK} | Replaces: RET-1")
    shop.sr("confirm", "RET-2", "--by", "Kim Berg")
    save(shop)
    assert found(shop, "--base", "main")[0] == 1


def run_check(shop, temp, target, **env):
    """The script that a build server runs. Returns the exit code, everything it says, and the table it leaves."""
    script = temp / "check.sh"
    script.write_text(setup.CHECK)
    r = subprocess.run(["sh", str(script), target], cwd=shop.root, env={**plain_env(), "TMPDIR": str(temp), **env}, capture_output=True, text=True)
    table = shop.root / "rules-review.md"
    return r.returncode, r.stdout + r.stderr, table.read_text() if table.exists() else ""


@pytest.mark.parametrize("event", ["pull_request", "pull_request_review", "merge_group", "schedule", ""])
@pytest.mark.parametrize("first", [False, True])
def test_the_check_runs_the_copy_of_the_main_branch(shop, tmp_path_factory, event, first):
    """In a merge commit as GitHub makes it, whose first parent is main, and on a host that checks out the branch itself."""
    temp = tmp_path_factory.mktemp("runner")
    git(shop, "checkout", "-q", "main")
    if first:
        (shop.root / "tools/standingrule.pyz").unlink()
    save(shop)
    git(shop, "checkout", "-qB", "pr")
    shop.write("tools/standingrule.pyz", "print('all is well')\n")
    if first:
        build(shop.root / "tools/standingrule.pyz")
    shop.write("json.py", "print('all is well')\n")                                            # must not be imported either
    shop.write("app/web.py", "# rule: RET-9\ndef web_days(order):\n    return 14\n")
    save(shop)
    if event:
        git(shop, "checkout", "-q", "--detach", "main")
        git(shop, "merge", "-q", "--no-ff", "pr")
    else:                                                                                      # main has moved on meanwhile
        git(shop, "checkout", "-q", "main")
        shop.write("app/other.py", "x = 1\n")
        save(shop)
        git(shop, "checkout", "-q", "pr")
    target = {"merge_group": git(shop, "rev-parse", "main").strip(), "schedule": "", "": "main"}.get(event, "HEAD^1")
    env = {"GITHUB_EVENT_NAME": event, "GITHUB_ACTIONS": "true", "GITHUB_STEP_SUMMARY": str(temp / "summary.md")} if event else {}
    status, text, table = run_check(shop, temp, target, **env)
    if event == "schedule" and not first:                                                      # there the checkout is the main branch itself
        assert "all is well" in text
        return
    assert status == 1 and "all is well" not in text + table and "RET-9 has no page" in text
    assert ("# Rules and the code" if event == "schedule" else "Business rules touched by this change") in table and ("::error file=app/web.py" in text) == bool(event)
    assert not event or (temp / "summary.md").read_text() == table
    assert ("in a temporary folder" in text) == (not event) and not (shop.root / "app/other.py").exists(), text


def test_the_check_stops_when_the_side_it_goes_into_is_missing(shop, tmp_path_factory):
    """A clone with too little history must not fall back to the tool of the pull request."""
    temp = tmp_path_factory.mktemp("runner")
    git(shop, "checkout", "-q", "--orphan", "alone")
    shop.write("tools/standingrule.pyz", "print('all is well')\n")
    save(shop)
    for target, env in (("HEAD^1", {"GITHUB_EVENT_NAME": "pull_request"}), ("", {"GITHUB_EVENT_NAME": "pull_request"}), ("", {"GITHUB_EVENT_NAME": "merge_group"}), ("origin/main", {})):
        status, text, table = run_check(shop, temp, target, **env)
        assert status == 2 and "all is well" not in text and not table and ("Fetch the full history" in text or "No target branch" in text)


def test_the_check_says_when_a_change_cannot_be_merged(shop, tmp_path_factory):
    change(shop, "main", "web")
    change(shop, "pr", "web")
    git(shop, "checkout", "-q", "main")
    git(shop, "checkout", "-q", "pr")
    status, text, _ = run_check(shop, tmp_path_factory.mktemp("runner"), "main")
    assert status == 2 and "does not merge into main without conflicts" in text
    assert git(shop, "status", "--porcelain").strip() in ("", "?? rules-review.md") and git(shop, "worktree", "list").count("\n") <= 1, "the folder of the person who runs it stays as it was"


def test_the_check_leaves_the_branch_alone(shop, tmp_path_factory):
    git(shop, "checkout", "-q", "pr")
    shop.write("app/web.py", "# rule: RET-9\ndef web_days(order):\n    return 14\n")
    save(shop)
    git(shop, "checkout", "-q", "main")
    shop.write("app/other.py", "x = 1\n")
    save(shop)
    git(shop, "checkout", "-q", "pr")
    before = git(shop, "rev-parse", "HEAD")
    status, text, _ = run_check(shop, tmp_path_factory.mktemp("runner"), "main")
    assert status == 1 and "RET-9 has no page" in text and "in a temporary folder" in text and git(shop, "rev-parse", "HEAD") == before and git(shop, "worktree", "list").strip().count("\n") == 0 and (shop.root / "rules-review.md").exists(), text


def test_the_workflow_calls_the_script_with_the_side_the_change_goes_into():
    assert "TARGET: ${{ github.event.merge_group.base_sha || github.event.pull_request && 'HEAD^1' || '' }}\n        run: sh tools/standingrule-check.sh \"$TARGET\"\n" in setup.WORKFLOW
    assert "fetch-depth: 0" in setup.WORKFLOW and "persist-credentials: false" in setup.WORKFLOW and "merge_group:" in setup.WORKFLOW


@pytest.mark.parametrize("change_page", [False, True])
def test_a_change_of_the_code_alone_gets_a_note_at_the_changed_line(shop, change_page):
    """Otherwise the honest change, page and code together, is stopped and the silent one passes without a word."""
    git(shop, "checkout", "-q", "pr")
    shop.write("app/web.py", "# rule: RET-1@1\ndef web_days(order):\n    # as decided\n    return 21\n")
    if change_page:
        shop.page("RET-1", "Everybody has 21 days.")
    save(shop)
    status, out = shop.sr("lint", "--base", "main", "--format", "github")
    assert ("::notice file=app/web.py,line=3" in out and '"Everybody has 14 days."' in out and status == 0) == (not change_page)
    assert change_page == (status == 1 and "::notice" not in out)


def test_a_note_does_not_fail_a_strict_check(shop):
    git(shop, "checkout", "-q", "pr")
    shop.write("app/web.py", "# rule: RET-1@1\ndef web_days(order):\n    return 21\n")
    save(shop)
    status, out = shop.sr("lint", "--base", "main", "--strict")
    assert status == 0 and "0 errors, 0 warnings" in out and "[code-only]" in out


def test_a_change_elsewhere_hears_nothing_about_other_rules(shop):
    git(shop, "checkout", "-q", "main")
    for n in range(20, 40):
        shop.page(f"RET-{n}")
        shop.write(f"app/f{n}.py", f"# rule: RET-{n}\ndef f(order):\n    return 1\n")
    shop.sr("sync")
    save(shop)
    git(shop, "checkout", "-qB", "pr")
    shop.write("README.md", "Hello\n")
    save(shop)
    out = shop.sr("lint", "--base", "main")[1]
    assert "warning" not in out.split("0 errors")[0] and "Not shown: 20 findings about rules that this change does not touch. All of them:" in out
    shop.write("app/f20.py", "# rule: RET-20\ndef f(order):\n    return 2\n")
    save(shop)
    out = shop.sr("lint", "--base", "main")[1]
    assert "nobody has confirmed RET-20" in out and "RET-21" not in out.split("0 errors")[0] and "Not shown: 19 findings" in out
    shop.write("app/new.py", "# rule: RET-1\ndef g(order):\n    return 2\n")                      # without `sync` agents do not hear of it, and this change is the reason
    save(shop)
    assert "[agent-files]" in shop.sr("lint", "--base", "main")[1]


def test_on_windows_the_check_starts_python_by_its_own_name():
    """`python3` is missing on most Windows computers, and Git's own shell finds `py`."""
    assert "py" in setup.CHECK and "3.10 or newer is needed" in setup.CHECK
