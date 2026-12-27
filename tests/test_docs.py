"""What the documentation shows has to be true: links, commands, options, findings, files and output."""
import re
import subprocess
from pathlib import Path

import pytest

from standingrule import cli, demo, setup
from standingrule import pages as P

ROOT = Path(__file__).resolve().parents[1]
PAGES = sorted([*ROOT.glob("*.md"), *ROOT.glob("docs/*.md")])
TEXT = {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in PAGES}


def anchors(text):
    text = re.sub(r"(?ms)^(`{3,}).*?^\1$", "", text)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"(?m)^#+ (.+?)\s*$", text)}


@pytest.mark.parametrize("name", TEXT)
def test_links_lead_somewhere(name):
    for target in re.findall(r"\]\(([^)\s]+)\)", TEXT[name]):
        if target.startswith("http"):
            assert target.startswith("https://"), target
            continue
        path, _, anchor = target.partition("#")
        file = (ROOT / name).parent / path if path else ROOT / name
        assert file.exists(), (name, target)
        assert not anchor or anchor in anchors(file.read_text(encoding="utf-8")), (name, target)


def test_every_page_can_be_reached_from_the_readme():
    seen, todo = set(), ["README.md"]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        todo += [p for t in re.findall(r"\]\(([^)#\s]+\.md)", TEXT[name]) if (p := ((ROOT / name).parent / t).resolve().relative_to(ROOT).as_posix()) in TEXT]
    assert seen >= {n for n in TEXT if n.startswith("docs/")}


def options():
    parser = cli.parser()
    sub = next(a for a in parser._actions if a.choices and "lint" in a.choices)
    return {name: {o for a in p._actions for o in a.option_strings} for name, p in sub.choices.items()}


@pytest.mark.parametrize("name", TEXT)
def test_commands_and_options_exist(name):
    known = options()
    code = "\n".join([*re.findall(r"(?ms)^`{3,}.*?^`{3,}$", TEXT[name]), *re.findall(r"`([^`\n]+)`", TEXT[name])])
    for command, rest in re.findall(r"(?<![\w-])standingrule(?:\.pyz)? ([a-z]+)\b([^`\n#|]*)", code):
        assert command in known, (name, command)
        for option in re.findall(r"(?<!\S)(--[a-z-]+)", rest):
            assert option in known[command], (name, command, option)


def test_all_commands_and_findings_are_described():
    for command, opts in options().items():
        row = next((x for x in TEXT["docs/commands.md"].split("\n") if x.startswith(f"| `{command}")), "")
        assert row, command
        missing = {o for o in opts if o.startswith("--")} - set(re.findall(r"--[a-z-]+", row)) - {"--help", "--root", "--reviews"}
        assert not missing, (command, missing)
    source = "".join(f.read_text(encoding="utf-8") for f in (ROOT / "standingrule").glob("*.py") if f.stem not in ("report", "review", "convert"))
    codes = set(re.findall(r'(?:error|warning|notice)"(?: if [^,]*)?,\s*"([a-z]+(?:-[a-z]+)*)"', source)) - {"warning"}
    described = set(re.findall(r"(?m)^\| `([a-z-]+)`(?:, `([a-z-]+)`)? \| (?:error|warning|notice)", TEXT["docs/check.md"]))
    assert codes == {c for pair in described for c in pair if c} and len(codes) > 25


def test_shown_files_are_what_the_tool_writes(repo, tmp_path_factory):
    repo.root = demo.write(tmp_path_factory.mktemp("d") / "shop")
    repo.sr("init")
    repo.sr("confirm", "RET-2101", "--by", "Kim Berg", "--via", "mail:2026-12-20")
    shown = [(n, *m) for n, t in TEXT.items() for m in re.findall(r"(?ms)<!-- shown: (\S+) -->\n(`{3,})\w*\n(.*?)\n\2$", t)]
    assert shown
    for name, file, _, text in shown:
        assert text == repo.read(file).rstrip(), (name, file)


def test_shown_messages_are_what_the_tool_says(repo, tmp_path_factory):
    repo.root = demo.write(tmp_path_factory.mktemp("d") / "shop")
    repo.sr("init")
    asked = repo.sr("confirm", "RET-2101")[1]
    for name in ("docs/owners.md",):
        block = re.search(r"(?ms)^```\n(You are asked .*?)\n```", TEXT[name])[1]
        for line in block.split("\n"):
            assert line.rstrip() in {x.strip() for x in asked.split("\n")} | {">"} or line.startswith("> Customers on the islands have 16 days"), (name, line)
    page = re.search(r"(?ms)^```markdown\n(# RET-2101: .*?)```", TEXT["docs/start.md"])[1]                       # a reader copies the page and then the command
    assert f"confirm RET-2101 --text {P.reference(P.parse(page, Path('RET-2101.md')))} " in TEXT["docs/start.md"] and "ended-rule" in TEXT["README.md"] + TEXT["docs/check.md"]
    first = next(x for x in repo.sr("lint")[1].split("\n") if x.startswith("error"))
    assert re.search(r"(?m)^error   app/checkout.py.*$", TEXT["README.md"])[0] in first


def test_the_files_that_init_writes_are_named(repo):
    out = repo.sr("init", "--dry-run")[1]
    for file in re.findall(r"would (?:write|copy) ([^\s,]+)", out):
        assert file in TEXT["docs/start.md"], file
    tracked = subprocess.run(["git", "-C", str(repo.root), "status", "--short"], capture_output=True, text=True).stdout
    assert tracked == "" and setup.CHECK
