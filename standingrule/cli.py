"""Command line of standingrule. Every command works offline and sends nothing anywhere."""
from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import os
import re
import shutil
import sys
from dataclasses import replace
from pathlib import Path

from standingrule import __version__, archive, confirm, convert, deliver, demo, explain, history, lint, report, review, setup
from standingrule import links as L
from standingrule import pages as P
from standingrule import text as T
from standingrule.project import AGENTS, CONFIG, Project, agents, command, find_root, pages_folder, write_lock


def open_project(a: argparse.Namespace) -> Project:
    """The project, or an error when there are no pages: a check that finds nothing to check must not look like success."""
    p = Project(a.root, a.today)
    if not (p.root / p.pages_dir).is_dir():
        raise ValueError(f"no page folder {p.root / p.pages_dir}. Run `{p.run} init` in the repository, or name it with --root")
    return p


def cmd_init(a: argparse.Namespace) -> int:
    root = a.root
    current = pages_folder((root / CONFIG).read_text(encoding="utf-8")) if (root / CONFIG).exists() else None
    wanted = (a.pages or "").replace("\\", "/").strip("/")
    if wanted and current and wanted != current:
        raise ValueError(f"rules.json names the page folder '{current}'. To move it, change rules.json and the folder first, then run init without --pages")
    if wanted:
        pages_folder(json.dumps({"pages": wanted}))                                            # refuses a folder outside the repository
    pages = wanted or current or "records"
    chosen = agents(json.dumps({"agents": [x.strip() for x in a.agents.split(",") if x.strip()]}) if a.agents else (root / CONFIG).read_text(encoding="utf-8") if (root / CONFIG).exists() else "{}")
    files = setup.plan(root, pages, chosen, checks=not a.no_workflow, approvals=a.approvals)
    copy, program = root / L.VENDORED, archive.own()
    older = copy.exists()
    vendor = not older or copy.read_bytes() != program
    said = [("would write " if a.dry_run else "wrote ") + name + (" (your text is kept, only the marked block changes)" if (root / name).exists() else "") for name in files]
    if vendor:
        said.append(("would copy " if a.dry_run else "copied ") + f"{L.VENDORED}, so that build servers and cloud agents need no installation")
    if not files and not vendor:
        said.append("nothing to do, the repository is prepared already")
    if a.dry_run:
        print("\n".join(said))
        return 0
    for name in [*files, *([L.VENDORED] if vendor else []), *deliver.FOLDERS]:
        T.inside(root, root / name)
    setup.write(root, files)
    if vendor:
        copy.parent.mkdir(exist_ok=True)
        copy.write_bytes(program)
    if (root / pages).is_dir():
        p = Project(root, a.today)
        said += [f"updated {L.LOCK} (the same confirmations in the present format)"] if upgrade(p) else []
        said += [f"updated {len(stale)} files for coding agents"] if (stale := deliver.sync(p)) else []
    print("\n".join(said))
    print(f"\nNext: which number in this code can nobody explain? Write its rule into {pages}/, put `rule: ID` in a comment above the code, then run: {command(root)} lint")
    if vendor and older:
        print(f"The check of a change runs the copy of the branch it goes into. So merge {L.VENDORED} alone first, then the other files.")
    if not a.no_workflow and (hint := setup.old_workflow(root, a.approvals)):
        print("\n" + hint)
    return 0


def cmd_lint(a: argparse.Namespace) -> int:
    p = open_project(a)
    base, compared = history.base_commit(p.root, a.base) if a.base else ("", "")
    if a.reviews and not base:
        raise ValueError("--reviews needs --base, because it looks at the confirmations that a change brings")
    (found, others), cover = lint.lint(p, base, a.reviews.read_text(encoding="utf-8") if a.reviews else None), lint.coverage(p)
    errors, warnings = (sum(f.level == x for f in found) for x in ("error", "warning"))
    if a.format == "json":
        print(json.dumps({"format": 1, "findings": [lint.as_dict(f) for f in found], "not_about_this_change": [lint.as_dict(f) for f in others], "coverage": cover}, indent=1))
    else:
        for f in found:
            print(lint.github(f) if a.format == "github" else f"{f.level:7} {T.clean(f.path)}{':' + str(f.line) if f.line else ''}  {T.clean(f.message, 2000)}  [{f.code}]")
        print(f"{T.count(errors, 'error')}, {T.count(warnings, 'warning')}. {T.count(cover['links'], 'link')}; {cover['in_effect_and_linked']} of {cover['in_effect']} rules in effect are linked to code.")
        if others:
            over = len({f.rule for f in others if f.code == "ended-rule"})
            print(f"Not shown: {T.count(len(others), 'finding')} about rules that this change does not touch" + (f"; code still follows {T.count(over, 'rule')} that ended" if over else "") + f". All of them: {p.run} lint")
        if not cover["links"]:
            print("No code is linked yet. A good first one: which number in this code can nobody explain? Write its rule down, and put `rule: ID` above that line.")
        if cover["in_effect_unconfirmed"]:
            names = cover["in_effect_unconfirmed"]
            print(f"Not covered: nobody has confirmed {len(names)} of the {cover['in_effect']} rules in effect ({', '.join(names[:8])}{' ...' if len(names) > 8 else ''}). They rest on what their pages say.")
        missing = cover["in_effect_without_link"]
        if missing:
            print(f"Not covered: {T.count(len(missing), 'rule')} in effect without a link ({', '.join(missing[:8])}{' ...' if len(missing) > 8 else ''}). The code for them may be somewhere, or nowhere.")
        if cover["unlabelled"]:
            print(f"Not covered: {T.count(cover['unlabelled'], 'page')} without a word on whether they are approved.")
        if cover["files_not_searched"]:
            print(f"Not covered: {len(cover['files_not_searched'])} files that could not be searched, too large or not readable as text ({', '.join(T.clean(x) for x in cover['files_not_searched'][:3])}).")
        if cover["old_cases_only"]:
            print(f"Replaced, but still governing old cases: {', '.join(cover['old_cases_only'])}.")
        if cover["unread_headers"]:
            print(f"Not covered: {cover['unread_headers']} pages with a status or date I cannot read.")
        if cover["links_without_comparison"]:
            print(f"Not covered: {T.count(cover['links_without_comparison'], 'link')} to rules in effect without a version (`rule: ID@1`), so nobody has recorded that this code was compared with its rule.")
        print(*([compared] if compared else []), "This check sees links and pages. It does not test that the code does what the page says.")
    return 1 if errors or (a.strict and warnings) else 0


def cmd_explain(a: argparse.Namespace) -> int:
    p = open_project(a)
    print(json.dumps(explain.as_dict(p, a.target), indent=1) if a.format == "json" else explain.text(p, a.target), end="\n" if a.format == "json" else "")
    return 0


def cmd_review(a: argparse.Namespace) -> int:
    p = open_project(a)
    base, compared = history.base_commit(p.root, a.base)
    print(review.markdown(p, *review.touched(p, base), compared), end="")
    return 0


def upgrade(p: Project) -> bool:
    """Write rules.lock in the present format when all that changes is the format: later changes to the pages can then be told from confirmed ones."""
    if p.lock == p.recorded or p.lock_problems:
        return False
    write_lock(T.inside(p.root, p.root / L.LOCK), p.lock)
    return True


def cmd_sync(a: argparse.Namespace) -> int:
    p = open_project(a)
    touched = deliver.outdated(p) if a.dry_run else [*([L.LOCK + " (the same confirmations in the present format)"] if upgrade(p) else []), *deliver.sync(p)]
    for name in touched:
        there = a.dry_run and name in deliver.wanted(p) or not a.dry_run and (p.root / name.split(" (")[0]).exists()
        print(("would " if a.dry_run else "") + ("update" if there else "remove") + ("" if a.dry_run else "d") + " " + T.clean(name))
    held = sorted(r for r in p.by_rule() if r in p.pages and p.standing(r).binding and not deliver.confirmed_text(p, r))
    print(T.count(len(touched), "file") + (f". Announced without their text until a person confirms them: {', '.join(held)}" if held else ""))
    return 0


def cmd_answer(a: argparse.Namespace) -> int:
    p = Project(a.root, a.today)
    folder = p.root / p.pages_dir
    folder.mkdir(parents=True, exist_ok=True)
    taken = [*p.pages, *(f.stem for f in folder.rglob("ANS-*"))]
    n = 1 + max([int(m[1]) for r in taken if (m := re.fullmatch(r"ANS-(\d+)", r))], default=0)
    ident, one = f"ANS-{n:04d}", lambda s: " ".join(s.split())
    path = folder / f"{ident}.md"
    with open(path, "x", encoding="utf-8") as f:
        f.write(f"# {ident}: {one(a.question)[:100]}\n\nType: answer | Status: draft | Owner: {one(a.by).replace('|', '/')}\nIn effect from: - | Review by: {a.review or '-'}\n\n"
                f"Question: {one(a.question)}\n\nAnswer, in the words of {one(a.by)}, recorded {p.today}:\n\n" + "\n".join("> " + x for x in a.answer.strip().split("\n")) + "\n")
    print(f"saved {path.relative_to(p.root)} as a draft. It binds nobody until {one(a.by)} or another owner has confirmed it. For the question to them: {p.run} confirm {ident}")
    return 0


def cmd_report(a: argparse.Namespace) -> int:
    p = open_project(a)
    if a.also and a.format != "html":
        raise ValueError("--also needs --format html")
    d = report.data(p, a.people, a.all)
    text = report.markdown(d) if a.format == "markdown" else json.dumps(d, indent=1) + "\n" if a.format == "json" else report.page([d, *(report.read(f.read_text(encoding="utf-8"), str(f)) for f in a.also)])
    if a.out:
        T.inside(p.root, p.root / a.out).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {a.out}" + (". Everybody who gets this file can read all rules in it" if a.format != "markdown" else ""))
    else:
        print(text)
    return 0


def cmd_demo(a: argparse.Namespace) -> int:
    root = demo.write(a.folder)
    with contextlib.redirect_stdout(io.StringIO()):
        main(["--root", str(root), "init"])
    demo.commit(root, "The shop and its rules")
    print(f"An invented shop is in {root}. Its check says:\n")
    main(["--root", str(root), *(["--today", a.today] if a.today else []), "lint"])
    run = command(root)
    print(f"""
Nobody touched the code. PRI-0310 ended by its date, and app/checkout.py still charges the fee. Try:

  cd {root}
  {run} explain app/checkout.py         the rules behind a file
  {run} confirm RET-2101                the question to the owner
  {run} report --format html --out rules.html      a page for people without Git

Delete the folder when you are done.""")
    return 0


def cmd_import(a: argparse.Namespace) -> int:
    texts, left = convert.convert(Path(a.source))
    p = Project(a.root, a.today)
    folder = p.root / p.pages_dir
    new, differ, other = {}, {}, []
    at = {g.path: g for g in p.pages.values()}
    claims = {}
    for name, text in texts.items():
        speaks = P.parse(text, folder / name)
        text, claimed = convert.without_claim(text, folder / name)
        page = P.parse(text, folder / name)
        claims |= {page.id: claimed} if claimed else {}
        ours = p.pages.get(page.id) or at.get(folder / name)                                   # somebody may have given it a proper id here
        if not ours and not (folder / name).exists():
            new[folder / name] = text
        elif not ours:
            other.append(name)
        else:                                                                                  # a wiki export often has no header; what it does not say, ours still says
            silent = [f for f in ("status", "start", "until", "replaces", "replaced_by", "kind", "owner", "review", "still") if not getattr(page, f) and getattr(ours, f)]
            lost = [f for f in silent if f in ("start", "until", "replaces", "replaced_by")] if speaks.status or P.terms(speaks) else []      # it speaks about status and dates, so it is asked about all of them
            kept = [f for f in silent if f not in lost]
            title = page.title if page.title != ours.title and page.id == ours.id else ours.title
            page = replace(page, id=ours.id, title=title, path=ours.path, **{f: getattr(ours, f) for f in kept})
            page = P.parse(P.write(page), ours.path)
            if page.digest != ours.digest or P.terms(page) != P.terms(ours):
                names = [", ".join({"start": "in effect from", "replaced_by": "replaced by", "still": "still governs", "review": "review by"}.get(f, f) for f in x) for x in (kept, lost)]
                differ[ours.path] = page, (f", keeping what only our page says ({names[0]})" if kept else "") + (f", **without** what the export no longer says ({names[1]})" if lost else "")
    say = [f"{len(new)} new pages, {len(texts) - len(new)} exist already" + (f", {len(differ)} of them differ from the export" if differ else "")]
    for path, (page, kept) in differ.items():
        say.append(f"  {'replacing' if a.replace else 'differs'}: {page.id} in {path.relative_to(p.root).as_posix()}" + kept)
    if differ and not a.replace:
        say.append("  Pages that differ stay as they are. `--replace` takes the text of the export; confirmed rules then hold as confirmed until a person confirms the change.")
    say += [f"  note: {x}: a file of this name exists and is no page, so it was not compared" for x in other]
    say += [f"  note: {x}" for x in left]
    if claims:
        say.append(f"  note: {T.count(len(claims), 'page')} call{'s itself' if len(claims) == 1 else ' themselves'} approved at the source ({', '.join(list(claims)[:10])}{' ...' if len(claims) > 10 else ''}). Here a page binds once a person has confirmed it")
    if a.yes:
        folder.mkdir(parents=True, exist_ok=True)
        for k, v in [*new.items(), *((k, P.write(g)) for k, (g, _) in differ.items() if a.replace)]:
            T.inside(p.root, k).write_text(v, encoding="utf-8", newline="\n")
        if deliver.is_set_up(p):
            deliver.sync(Project(a.root, a.today))
        say.append(f"written to {p.pages_dir}/. They bind nobody until a person confirms them, one by one: `{p.run} confirm ID` writes the question to the owner.")
    else:
        say.append("Nothing written. Check that nobody who can read this repository would see something they may not, then repeat with --yes.")
    print("\n".join(T.clean(x, 5000) for x in say))
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="standingrule", description="Keep business rules and the code that implements them connected, for people and for coding agents.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--root", type=Path, help="repository; default: the one around the current folder")
    p.add_argument("--today", help=argparse.SUPPRESS)
    s = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND")

    def add(name, fn, text):
        q = s.add_parser(name, help=text, description=text)
        q.set_defaults(fn=fn)
        q.add_argument("--root", type=Path, default=argparse.SUPPRESS, help=argparse.SUPPRESS)      # allowed after the command as well
        return q

    q = add("init", cmd_init, "prepare a repository for Claude Code and GitHub Copilot")
    q.add_argument("--pages", help="folder with the rule pages; default: records")
    q.add_argument("--no-workflow", action="store_true", help="leave out the GitHub Actions check")
    q.add_argument("--agents", help=f"coding agents that work here, with commas between them; default: claude,copilot. Known: {', '.join(AGENTS)}")
    q.add_argument("--approvals", action="store_true", help="the check also wants the approval of whoever is named in a new confirmation; needs \"people\" in rules.json")
    q.add_argument("--dry-run", action="store_true")
    q = add("lint", cmd_lint, "check every link between code and rule pages")
    q.add_argument("--format", choices=["text", "github", "json"], default="text")
    q.add_argument("--strict", action="store_true", help="fail on warnings too")
    q.add_argument("--base", help="for a pull request: compare the confirmations with this branch or commit, and do not fail because of rules that ended without this change")
    q.add_argument("--reviews", type=Path, help="file with the reviews of the pull request as GitHub returns them: whoever is named in a new confirmation must have approved it")
    q = add("explain", cmd_explain, "what holds today for a rule or a file, who confirmed it, and which code follows it")
    q.add_argument("target", metavar="ID or FILE")
    q.add_argument("--format", choices=["text", "json"], default="text")
    q = add("review", cmd_review, "a pull request: which business rules does it touch?")
    q.add_argument("--base", help="compare with this branch or commit; default: the main branch")
    q = add("confirm", lambda a: confirm.confirm(a, open_project(a)), "record that a person read a page and stands behind it")
    q.add_argument("rules", nargs="+", metavar="ID")
    q.add_argument("--by", help="name of the person; without it nothing is recorded, and you get a message for the owner")
    q.add_argument("--via", metavar="KIND:VALUE", help="where the answer can be found: mail:2026-12-20, chat:, call:, meeting:, ticket:SHOP-12 or pull-request:41")
    q.add_argument("--text", metavar="REFERENCE", help="the reference in the question to the owner; nothing is recorded if the page has changed since")
    q.add_argument("--same-meaning", action="store_true", help="only the wording changed, not the rule; linked code needs no new check")
    q.add_argument("--base", help="branch whose confirmations count as given; default: the main branch")
    q = add("sync", cmd_sync, "write the path rules that Claude Code and Copilot load by themselves")
    q.add_argument("--dry-run", action="store_true")
    q = add("answer", cmd_answer, "save the answer to a question as a draft page")
    q.add_argument("--question", required=True)
    q.add_argument("--answer", required=True)
    q.add_argument("--by", required=True, help="who answered")
    q.add_argument("--review", help="date to ask again, YYYY-MM-DD")
    q = add("report", cmd_report, "all rules, what waits for somebody, and coming dates: as a table, as data or as a page for people without Git")
    q.add_argument("--format", choices=["markdown", "json", "html"], default="markdown")
    q.add_argument("--out", help="file to write, for example rules.html")
    q.add_argument("--also", metavar="FILE", type=Path, action="append", default=[], help="for a page about several repositories: what `report --format json` wrote in another one; may be repeated")
    q.add_argument("--people", action="store_true", help="show names of people; without it only functions")
    q.add_argument("--all", action="store_true", help="include pages that neither bind nor are linked")
    q = add("demo", cmd_demo, "write a tiny invented shop into a new folder and check it")
    q.add_argument("folder", nargs="?", type=Path, help="default: a new temporary folder")
    q = add("import", cmd_import, "turn an HTML, Markdown or CSV export into rule pages")
    q.add_argument("source")
    q.add_argument("--yes", action="store_true", help="write the files; without it only a preview")
    q.add_argument("--replace", action="store_true", help="also take over pages that exist already and differ")
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):                                                     # a file name can hold bytes that are no text
        sys.stdout.reconfigure(errors="replace", **({} if sys.stdout.isatty() else {"encoding": "utf-8"}))                     # Windows writes files and build logs in another encoding
    a = parser().parse_args(argv)
    a.root = (a.root or find_root(Path.cwd())).resolve()
    try:
        if not a.root.is_dir():
            raise ValueError(f"no such folder: {a.root}")
        status = a.fn(a)
        sys.stdout.flush()
        return status
    except BrokenPipeError:                      # `standingrule lint | head`
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except (OSError, ValueError, csv.Error, RecursionError) as e:
        lost = isinstance(e, FileNotFoundError) and shutil.which("git") is None                    # Windows does not say which file it missed
        print("standingrule: Git was not found on this computer. This command compares with earlier versions and cannot work without it" if lost else f"standingrule: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
