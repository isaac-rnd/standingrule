"""The files for other build servers: their shell part, run on a small repository in the state that each service documents. The services themselves were never tried."""
import re
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import plain_env
from test_branches import git, save, shop  # noqa: F401

from standingrule import setup

HOSTS = Path(__file__).resolve().parents[1] / "hosts"


def shell(name):
    """The lines between `script: |`, `bash: |` or three quotation marks, without their indentation."""
    text = (HOSTS / name).read_text(encoding="utf-8")
    body = re.search(r"(?m)^( *)set -eu\n(?:\1.*\n)+", text)
    return "".join(x[len(body[1]):] for x in body[0].splitlines(True))


STATES = {"gitlab.yml": ("the branch", {"CI_MERGE_REQUEST_TARGET_BRANCH_NAME": "main"}), "bitbucket-pipelines.yml": ("target merged into the branch", {"BITBUCKET_PR_DESTINATION_BRANCH": "main"}),
          "azure-pipelines-rules.yml": ("the merge", {"BUILD_REASON": "PullRequest", "SYSTEM_PULLREQUEST_TARGETBRANCH": "refs/heads/main"}), "Jenkinsfile": ("the merge", {"CHANGE_TARGET": "main"})}


@pytest.fixture
def server(shop, tmp_path_factory):
    """`main` has a confirmed rule; `good` changes something else, `bad` changes page and code and brings a tool and a script that find nothing. `main` moves on."""
    (shop.root / setup.SCRIPT).write_text(setup.CHECK)
    git(shop, "checkout", "-q", "main")
    save(shop)
    git(shop, "checkout", "-qB", "good")
    shop.write("app/other.py", "x = 1\n")
    save(shop)
    git(shop, "checkout", "-qB", "bad", "main")
    shop.page("RET-1", "Everybody has 58 days.")
    shop.write("app/web.py", "# rule: RET-1@1\ndef web_days(order):\n    return 58\n")
    shop.write(setup.SCRIPT, "echo all is well\n")
    shop.write("tools/standingrule.pyz", "print('all is well')\n")
    save(shop)
    git(shop, "checkout", "-q", "main")
    shop.write("README.md", "Hello\n")
    save(shop)
    bare = tmp_path_factory.mktemp("server") / "r.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(shop.root), str(bare)], check=True, capture_output=True)
    return bare


def build(host, server, temp, branch):
    state, env = STATES[host]
    job = temp / "job"
    run = lambda *a: subprocess.run(["git", "-C", str(job), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *a], check=True, capture_output=True)
    subprocess.run(["git", "clone", "-q", "--branch", branch, str(server), str(job)], check=True, capture_output=True)
    if state == "target merged into the branch":
        run("merge", "-q", "--no-edit", "origin/main")
    if state == "the merge":
        run("checkout", "-q", "--detach", "origin/main")
        run("merge", "-q", "--no-ff", "--no-edit", f"origin/{branch}")
    r = subprocess.run(["bash", "-c", shell(host)], cwd=job, capture_output=True, text=True, env={**plain_env(), "HOME": str(temp), "TMPDIR": str(temp), "AGENT_TEMPDIRECTORY": str(temp), "WORKSPACE_TMP": str(temp), **(env if branch != "main" else {"BUILD_REASON": "Schedule"})})
    table = job / "rules-review.md"
    return r.returncode, r.stdout + r.stderr, table.read_text() if table.exists() else ""


@pytest.mark.skipif(sys.platform == "win32", reason="these files are for build machines with Linux")
@pytest.mark.parametrize("host", STATES)
def test_shell_part_of_the_file(host, server, tmp_path_factory):
    status, out, table = build(host, server, tmp_path_factory.mktemp("good"), "good")
    assert status == 0 and "rules in effect are linked" in out and "Business rules touched" in table, out
    status, out, table = build(host, server, tmp_path_factory.mktemp("bad"), "bad")
    assert status == 1 and "[unconfirmed-change]" in out and "all is well" not in out and "58 days" in table, out
    status, out, table = build(host, server, tmp_path_factory.mktemp("weekly"), "main")
    assert status == 0 and "# Rules and the code" in table, out


def test_the_files_are_valid():
    yaml = pytest.importorskip("yaml")
    for f in HOSTS.glob("*.yml"):
        assert yaml.safe_load(f.read_text(encoding="utf-8"))
    assert {f.name for f in HOSTS.iterdir()} == set(STATES)
