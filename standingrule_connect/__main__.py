"""Command line: python3 -m standingrule_connect pull confluence|jira|github ... It reads a source and writes only into the folder you name."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shlex
import sys
from dataclasses import dataclass, field
from pathlib import Path

from standingrule_connect import __version__, convert
from standingrule_connect.sources import FOR_AGENTS, Confluence, GitHub, Jira, Page
from standingrule_connect.web import Skip, Stop, hide, one_line

STATE = ".connect.json"                     # what was fetched, in which version
REPORT = "README.md"                        # the one name for a Markdown file that `standingrule import` leaves alone
SOURCES = {"confluence": Confluence, "jira": Jira, "github": GitHub}
BROKEN = (LookupError, TypeError, AttributeError, ValueError, RecursionError, OverflowError)          # an answer that is not built as documented


@dataclass
class Run:
    """What happened to each page, in words for the report."""
    new: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    same: list[str] = field(default_factory=list)
    held: list[str] = field(default_factory=list)
    gone: list[str] = field(default_factory=list)
    ended: list[str] = field(default_factory=list)                 # the source calls them ended, archived or not approved
    says: list[str] = field(default_factory=list)                  # it says something else about their status
    lost: list[str] = field(default_factory=list)
    stopped: str = ""


class Folder:
    """The export folder. Everything that is written goes through `write`, and every name through `path`."""

    def __init__(self, root: Path, source: str) -> None:
        self.root, self.source = root, source
        self.pages: dict[str, dict] = {}
        if "records" in root.resolve().parts:
            raise Stop("Do not fetch into records/. Name another folder; `standingrule import` then takes the pages over.")
        if root.exists() and any(root.iterdir()):
            try:
                old = json.loads(self.path(STATE).read_text(encoding="utf-8"))
                before = str(old["source"])
                self.pages = {str(k): {"file": str(v["file"]), "version": str(v["version"]), "title": str(v["title"]), "digest": str(v["digest"]), "contact": bool(v["contact"]), "says": str(v["says"])} for k, v in old["pages"].items()}
            except FileNotFoundError:
                raise Stop(f"{root} is not empty, and this program did not make it. Name a new folder.") from None
            except BROKEN:
                raise Stop(f"{root / STATE} cannot be read. Delete the folder and fetch again.") from None
            if before != source:
                raise Stop(f"{root} holds pages of another source or another choice: {one_line(before)}. Name a new folder.")

    def path(self, name: str) -> Path:
        """The file, if it really lies in this folder. A link, or a state file that somebody changed, could point elsewhere."""
        path = self.root / name
        if path.resolve().parent != self.root.resolve():
            raise Stop(f"{one_line(name)} leads out of {self.root}. Nothing was written there. Delete the folder and fetch again.")
        return path

    def file(self, page: Page) -> str:
        """A name of our own making. The same page keeps its name, two pages never share one."""
        if page.id in self.pages:
            return self.pages[page.id]["file"]
        name = re.sub(r"[^\w.-]+", "-", page.name).strip("-.")[:80] or "page"
        if name.lower() in FOR_AGENTS | {v["file"].lower().removesuffix(".md") for v in self.pages.values()}:
            name += "-" + _digest(page.id)[:8]
        return f"{name}.md"

    def write(self, name: str, text: str) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.path(name).write_text(hide(text), encoding="utf-8", newline="\n")

    def save(self) -> None:
        self.write(STATE, json.dumps({"source": self.source, "pages": self.pages}, indent=1, ensure_ascii=False))


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def pull(a: argparse.Namespace) -> int:
    source = SOURCES[a.source](a)
    folder, run = Folder(a.out, source.name), Run()
    found = list({p.id: p for p in source.find()}.values())
    if not found and not folder.pages:
        raise Stop(f"No page found. Check the names in your command. {source.web.rights}")
    if not a.dry_run:
        folder.save()                                                       # a run that is cut off can then go on in this folder
    try:
        for page in found:
            try:
                _take(a, source, folder, run, page)
            except (Skip, *BROKEN) as e:
                why = str(e) if isinstance(e, Skip) else "its data is not built as documented"
                run.held.append(f"{_name(page)}: could not be read: {_plain(why)}.{' The file of an earlier run stays.' if page.id in folder.pages else ''}")
        _look_for_gone(source, folder, run, {p.id for p in found})
    except Stop as e:
        run.stopped = str(e)
    finally:
        if not a.dry_run:
            folder.save()
    report = _report(a, source, run, len(found))
    if not a.dry_run:
        folder.write(REPORT, report)
    print(hide(report))
    if run.stopped:
        return 2
    print("Dry run: nothing was written. Repeat without --dry-run." if a.dry_run else f"Next step, in your repository:\n\n  standingrule import {shlex.quote(str(a.out.resolve()))}")
    return 0


def _take(a: argparse.Namespace, source, folder: Folder, run: Run, page: Page) -> None:
    """One page: hold it back, leave it as it is, or write it."""
    known, file = folder.pages.get(page.id), folder.path(folder.file(page))
    here = known is not None and file.is_file()

    def hold(why: str) -> None:
        if here and not a.dry_run:
            file.unlink()
        run.held.append(f"{_name(page)}: {why}{' Its file of an earlier run is removed.' if here else ''}")

    if page.restricted and not a.include_restricted:
        folder.pages.pop(page.id, None)
        return hold(f"{page.restricted}. `--include-restricted` takes it.")
    entry = known
    if not known or known["version"] != page.version or not here and (a.include_contacts or not known["contact"]):
        page = source.read(page)
        text, said = convert.without_status(page.text)
        entry = {"file": file.name, "version": page.version, "title": _title(page.title), "digest": _digest(text), "contact": convert.has_contact(f"{page.title}\n{text}"),
                 "says": "; ".join(said or page.labels[:3])}
    if entry["contact"] and not a.include_contacts:
        folder.pages[page.id] = entry
        return hold("it holds an e-mail address or a phone number. `--include-contacts` takes it.")
    if says := "; ".join(x for x in (page.state, entry["says"]) if x):
        (run.ended if convert.NOT_IN_FORCE.search(says) else run.says).append(f"{_name(page)}: {_plain(convert.without_contact(says))}")
    if page.restricted:
        run.held.append(f"{_name(page)}: **taken over** as you asked, although: {page.restricted}.")
    if entry is known or here and known["digest"] == entry["digest"]:       # only the number of the version is new: nobody should have to confirm the same text again
        run.same.append(_name(page))
    else:
        if not a.dry_run:
            folder.write(file.name, f"{text}\n\nSource: {page.link} (version {page.version})\n")
        (run.changed if here else run.new).append(_name(page))
        if page.lost:
            run.lost.append(f"{_name(page)}: {_plain(page.lost)}")
    folder.pages[page.id] = entry                                           # last, so that a page whose file could not be written is fetched again


def _look_for_gone(source, folder: Folder, run: Run, found: set[str]) -> None:
    """Pages of earlier runs that the source no longer names. That never deletes a file: a rule does not end because a page is gone."""
    missing = [i for i in folder.pages if i not in found]
    try:
        why = source.gone(missing) if missing else {}
    except Stop:
        why = {}
    for i in missing:
        v = folder.pages[i]
        if folder.path(v["file"]).is_file():
            run.gone.append(f"{_plain(v['title'])}, file {_plain(v['file'])}: {why.get(i) or 'not found; it may be deleted, moved, without its label, or no longer open to this token'}.")
        else:                                                               # a person has seen the message and deleted the file
            del folder.pages[i]


def _plain(text: str) -> str:
    """Text from the source stays text in the report: no links, no formatting, no HTML."""
    return re.sub(r"([\\`*\[\]|])", r"\\\1", one_line(text, 500).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _title(title: str) -> str:
    return one_line(convert.without_contact(str(title)))


def _name(page: Page) -> str:
    return _plain(_title(page.title)) + (f" ({page.link})" if "%40" not in page.link else "")                    # a file name can hold an address too


def _report(a: argparse.Namespace, source, run: Run, found: int) -> str:
    scopes = [x.strip() for x in source.web.scopes.split(",") if x.strip()]
    can_write = [x for x in scopes if not x.startswith("read:") and x != "user:email"]
    out = ["# Report of the last run", "", "This file is no rule page. `standingrule import` leaves it out.", "", f"* Source: {_plain(source.name)}",
           f"* {dt.date.today()}: {found} pages found. {len(run.new)} new, {len(run.changed)} changed, {len(run.same)} unchanged, {found - len(run.new + run.changed + run.same)} held back or not read. {len(run.gone)} no longer found.",
           "* No page counts as approved because it is here. A person has to confirm it after the import.",
           f"* **Warning: this token can do more than read** ({_plain(', '.join(can_write))}). Use one that can only read." if can_write else
           "* This token can only read." if scopes else f"* {a.source.capitalize().replace('Github', 'GitHub')} does not tell us whether this token can also write. Look at the place where you made it.",
           *(f"* {_plain(x)}" for x in source.notes)]
    if run.stopped:
        out += ["", f"**The run was cut short.** {_plain(run.stopped)} Pages that are not named below were not looked at."]
    for head, text, lines in (
        ("Held back or not read", "These pages are not in the folder, unless it says so.", run.held),
        ("No longer found at the source", "Nothing was deleted here. Ask the owner what holds now. To end this message, delete the file.", run.gone),
        ("Ended, archived or not approved, says the source", "Look at these before you confirm them.", run.ended),
        ("What the source says about the status of other pages", "Nobody has confirmed this here. On the page itself the line now reads 'Status at the source'.", run.says),
        ("On the page, but not in the text", "", run.lost), ("New", "", run.new), ("Changed", "", run.changed),
    ):
        if lines:
            out += ["", f"## {head}", "", *([text, ""] if text else []), *(f"* {x}" for x in lines)]
    return "\n".join(out) + "\n"


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="standingrule-connect", description="Fetch rule pages into a folder. Reads only. `standingrule import` then takes the folder over.")
    p.add_argument("--version", action="version", version=__version__)
    kinds = p.add_subparsers(dest="cmd", required=True, metavar="pull").add_parser("pull", help="fetch pages into a folder").add_subparsers(dest="source", required=True, metavar="SOURCE")
    for name, text in (("confluence", "pages of a Confluence Cloud site; token in CONFLUENCE_TOKEN, your user name in CONFLUENCE_USER"),
                       ("jira", "issues of a Jira Cloud site; token in JIRA_TOKEN, your user name in JIRA_USER"),
                       ("github", "Markdown files or issues of a repository; token in GITHUB_TOKEN")):
        q = kinds.add_parser(name, help=text, description=text[0].upper() + text[1:] + ".", allow_abbrev=False)
        if name == "github":
            q.add_argument("--repo", required=True, help="owner/name")
            what = q.add_mutually_exclusive_group(required=True)
            what.add_argument("--folder", help="folder with Markdown files, such as docs/rules")
            what.add_argument("--label", help="issues with this label")
            q.add_argument("--ref", default="HEAD", help="branch, tag or commit; default: the main branch")
            q.add_argument("--site", default="https://api.github.com", help=argparse.SUPPRESS)          # for tests
        else:
            q.add_argument("--site", required=True, help="such as example.atlassian.net")
            q.add_argument("--cloud-id", help="number of the site; needed for a token with limited rights. Shown at https://SITE/_edge/tenant_info")
        if name == "confluence":
            q.add_argument("--space", help="key of the space, such as RET")
            q.add_argument("--label", help="only pages with this label")
            q.add_argument("--tree", type=int, metavar="PAGE_ID", help="only this page and the pages below it")
        if name == "jira":
            q.add_argument("--jql", required=True, help="search text, such as 'project = RET AND labels = decision'")
        q.add_argument("--out", type=Path, required=True, help="folder for the pages; new, or made by this program")
        q.add_argument("--dry-run", action="store_true", help="read and report, but write nothing")
        q.add_argument("--include-restricted", action="store_true", help="also take pages that not everybody at the source may see")
        q.add_argument("--include-contacts", action="store_true", help="also take pages with e-mail addresses or phone numbers")
    return p


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):                                  # a terminal that cannot show every letter
            stream.reconfigure(errors="replace")
    if any(x.startswith("--token") for x in argv):
        print("standingrule-connect: never put a token into a command: others can see it in the list of running programs and in the history. Make a new token, and put it into an environment variable.", file=sys.stderr)
        return 2
    a = parser().parse_args(argv)
    if a.source == "confluence" and not (a.space or a.label or a.tree):
        parser().error("name at least one of --space, --label and --tree")
    try:
        return pull(a)
    except Stop as e:
        why = str(e)
    except OSError as e:
        why = f"{e.strerror or type(e).__name__}: {e.filename}"
    except KeyboardInterrupt:
        why = "Stopped. The same command goes on from here."
    except BROKEN:
        why = "The server's answer is not built as its documentation says, so nothing could be read from it."
    print(f"standingrule-connect: {one_line(hide(why), 1000)}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
