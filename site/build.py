"""Builds the website into _site/: python3 -m pip install -r site/requirements.txt && python3 site/build.py

The outputs in the demos come from the real program, which runs here through every state (stories.py). The documentation pages are the files in docs/.
"""
import datetime as dt
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path

from markdown_it import MarkdownIt

HERE = Path(__file__).resolve().parent
ROOT, OUT = HERE.parent, HERE.parent / "_site"
sys.path[:0] = [str(HERE), str(ROOT)]
import stories                                                                                # noqa: E402

from standingrule import __released__, __version__                                            # noqa: E402

REPO = "https://github.com/isaac-rnd/standingrule"
SITE = "https://isaac-rnd.github.io/standingrule/"
MENU = {
    "Begin": {"need": "Do you need this?", "start": "Set it up", "owners": "For owners of rules", "without-the-tool": "Without the tool"},
    "Work with it": {"daily": "Every day", "check": "The check", "agents": "Coding agents", "commands": "Commands", "connect": "Connectors", "build-servers": "Other build servers", "several-repositories": "Several repositories", "mine": "Unwritten rules"},
    "Look closer": {"results": "What was measured", "architects": "Design and failure modes", "security": "Security", "formats": "Formats"},
}
E = html.escape
MD = MarkdownIt("commonmark", {"html": False}).enable("table")


def slug(text: str, seen: dict) -> str:
    """The anchor that GitHub gives a heading, so that links work in both places."""
    s = re.sub(r"[^\w\- ]", "", re.sub(r"[`*]|\]\([^)]*\)", "", text).lower().strip()).replace(" ", "-")
    seen[s] = seen.get(s, -1) + 1
    return s + (f"-{seen[s]}" if seen[s] else "")


def lines_of_diff(code: str) -> str:
    kind = {"+": "add", "-": "del"}
    return "".join(f'<span class="{kind[x[0]]}">{E(x)}</span>' if x[:1] in kind else E(x) + "\n" for x in code.rstrip("\n").split("\n"))


def markdown(text: str, link=lambda href: href, anchors: bool = False, base: int = 0) -> str:
    """Markdown to HTML: links go through `link`, tables can be read on a phone, headings get the anchors of GitHub."""
    tokens, seen = MD.parse(re.sub(r"<!--.*?-->\n?", "", text, flags=re.S)), {}
    heads: list[str] = []
    cell = 0
    for i, t in enumerate(tokens):
        for c in [t, *(t.children or [])]:
            if c.type == "link_open":
                c.attrSet("href", link(c.attrGet("href")))
        if t.type == "heading_open" and anchors and t.tag != "h1":
            t.attrSet("id", slug(tokens[i + 1].content, seen))
        if t.type in ("heading_open", "heading_close") and base:
            t.tag = f"h{min(6, int(t.tag[1]) + base)}"
        if t.type == "blockquote_open" and (m := re.match(r"\[!(\w+)\]\n", tokens[i + 2].content)):                # > [!NOTE], as GitHub draws it
            t.attrSet("class", "box " + m[1].lower())
            t.attrSet("data-t", {"TIP": "Tip", "WARNING": "Careful", "IMPORTANT": "Important"}.get(m[1], "Good to know"))
            tokens[i + 2].children = tokens[i + 2].children[2:]
        if t.type == "table_open":
            t.attrSet("class", "stack")
            heads = []
        if t.type == "th_open":
            heads.append(re.sub(r"[`*]|\]\([^)]*\)|\[", "", tokens[i + 1].content))
        if t.type == "tr_open":
            cell = 0
        if t.type == "td_open":
            t.attrSet("data-l", heads[cell] if cell < len(heads) else "")
            cell += 1
    out = MD.renderer.render(tokens, MD.options, {}).replace("<pre><code>", '<pre class="wrap"><code>')         # without the name of a language it is text
    out = re.sub(r'<pre><code class="language-diff">(.*?)</code></pre>', lambda m: f"<pre><code>{lines_of_diff(html.unescape(m[1]))}</code></pre>", out, flags=re.S)
    if anchors:
        out = re.sub(r'(<h[23] id="([^"]+)">)(.*?)(</h[23]>)', r'\1\3<a class="at" href="#\2" aria-label="Link to this section">#</a>\4', out)
    return out.replace("<table ", '<div class="wide"><table ').replace("</table>", "</table></div>")


def printed(text: str) -> str:
    """What the program printed, with its own words marked."""
    out = []
    for line in text.split("\n"):
        m = re.match(r"(error|warning|notice)( .*?)(\s*\[[\w-]+\])?$", line)
        quiet = re.match(r"(Not covered|Not shown|This check sees|Compared with|\d+ errors?,)", line)
        out.append(f'<span class="{m[1][0].replace("n", "k")}">{m[1]}</span>{E(m[2])}<span class="q">{E(m[3] or "")}</span>' if m else f'<span class="q">{E(line)}</span>' if quiet else E(line))
    return f'<pre class="out">{chr(10).join(out)}</pre>'


def source(code: str, first: int = 0) -> str:
    rows = [re.sub(r"(rule: [\w@-]+)", r'<span class="rule">\1</span>', E(x)) for x in code.split("\n")]
    return "<pre><code>" + "\n".join((f'<span class="c">{first + i:>3}</span>  ' if first else "") + x for i, x in enumerate(rows)) + "</code></pre>"


def no_links(text: str) -> str:
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)


def only(text: str, word: str) -> str:
    return "\n".join(x for x in text.split("\n") if word in x)


def when(key: str, first: str, body: str) -> str:
    return f'<div data-when="{key}"{"" if key == first else " hidden"}>{body}</div>'


# --- the demos

def calendar(day: str, other: str) -> str:
    d, end = dt.date.fromisoformat(day), dt.date(2026, 11, 30)
    left = (dt.date(d.year, 12, 31) - d).days
    note = "PRI-0310 is <b>over</b>" if d > end else "Last day of PRI-0310"
    torn = f'<div class="torn" aria-hidden="true"><b>{end.day}</b>{end:%A}</div>' if d > end else ""
    return (f'<div class="cal" data-when="{day}"{"" if d > end else " hidden"}><div class="bar"></div><div class="sheet"><div class="m"><span>{d:%B}</span><span>{d.year}</span></div><div class="n">{d.day}</div><div class="w">{d:%A}</div>'
            f'<div class="s"><span>{note}</span><span>Day {d.timetuple().tm_yday}, {left} left</span></div></div>{torn}</div>')


def hero(s: dict) -> dict:
    before, after = "2026-11-30", "2026-12-01"
    day = s["days"]
    first = {k: v["lint"].split("\n")[0] if k == after else re.search(r"0 errors, 0 warnings\.[^.]*\.", v["lint"])[0] for k, v in day.items()}
    return {"calendar": calendar(after, before) + calendar(before, after), "code": source(s["code"], s["line"]),
            "check": "".join(when(k, after, printed(first[k]).replace("pre class", 'pre aria-live="polite" class')) for k in (after, before))}


def owner(s: dict) -> dict:
    picks = {"yes": ("“Yes, this is right.”", ""), "different": ("“No, it is 21 days by now.”", ""), "unsure": ("“I am not sure. I will find out.”", ""), "not-mine": ("“Not my rule. Ask Legal.”", "")}
    means = {"yes": "Your name, the date and where your answer can be found are noted. From now on this text holds until a named person confirms another one.",
             "different": "A colleague changes the page and asks you once more. After your yes it is version 2, as shown here. The check lists every known place that still follows the old one. Nobody has to remember them.",
             "unsure": "The rule goes on as before, and everybody sees the doubt. An agent is told to ask before it builds something new on it.",
             "not-mine": "Nothing is recorded. The question goes to the right people, and until they answer nobody claims that the rule is confirmed."}
    said = {k: printed(s["answers"][k]["said"]) for k in ("yes", "different")} | {"unsure": f"<p>One line on the page: <code>In doubt since: {stories.TODAY}</code></p>", "not mine": "<p>No name. A colleague corrects the owner on the page and sends the question on.</p>"}
    return {"question": E(re.sub(r"(?m)^  ", "", s["question"])), "owner_picks": radios("answer", picks, "yes"),
            "owner_shows": "".join(when(k, "yes", f'<p class="lead" style="margin-top:0">{means[k]}</p><h3>What is recorded</h3>{said[a]}<h3>What the check says about this rule</h3>{printed(v["check"]) if v["check"] else "<p>Nothing.</p>"}'
                                                  f'<h3>What a coding agent reads when it opens the code</h3><div class="paper">{markdown(v["agent"].split(chr(10) + "It governs")[0])}</div>') for k, (a, v) in zip(picks, s["answers"].items()))}


def radios(name: str, picks: dict, first: str) -> str:
    return "".join(f'<label class="pick"><input type="radio" name="{name}" value="{k}"{" checked" if k == first else ""}><span>{E(a)}{f"<small>{E(b)}</small>" if b else ""}</span></label>' for k, (a, b) in picks.items())


def stranger(s: dict) -> dict:
    picks = {"before": ("Before", "Kim Berg has confirmed 16 days for the islands"), "written": ("Somebody in Sales writes a page", "It calls itself approved and ends Kim Berg's rule"), "confirmed": ("Kim Berg confirms that page", "Now a named person has decided")}
    means = {"before": "The rule holds. The agent gets the confirmed text.", "written": "Nothing changes for the agent. It still gets the confirmed text, word for word. The check says that a page wants to end a rule.",
             "confirmed": "Now the old rule is over. The check names each place that still follows it, and the agent is told not to protect that code any longer."}
    return {"stranger_page": E(s["page"]), "stranger_picks": radios("stranger", picks, "written"),
            "stranger_shows": "".join(when(k, "written", f'<p class="lead" style="margin-top:0">{means[k]}</p><h3>What the check says about RET-2101</h3>{printed(said) if (said := only(s[k]["check"], "RET-2101")) else "<p>Nothing.</p>"}'
                                                        f'<h3>What a coding agent reads</h3><div class="paper">{markdown(s[k]["agent"].split(chr(10) + "It governs")[0])}</div>') for k in picks)}


def verdict(state: dict) -> str:
    levels = re.findall(r"(?m)^(error|warning|notice) ", state["check"])
    return ('<p class="verdict bad">The check is red.</p>' if state["exit"] else
            '<p class="verdict">Green, with a warning.</p>' if "warning" in levels else '<p class="verdict">Green, with a note.</p>' if levels else '<p class="verdict">Green.</p>')


def about(n: int) -> str:
    page, python, sql, confirmed = (bool(n & b) for b in (1, 2, 4, 8))
    if not page:
        return ("The code does something new and the rule doesn't. <strong>That stays green.</strong> The check sees that linked code was touched. It does not see what the code does, so it asks the reviewer." if python or sql
                else "There is nothing new to confirm." if confirmed else "Nothing that has to do with a rule was changed.")
    if not confirmed:
        return "Page and code agree with each other, but nobody who may decide has said yes. Until then the old rule holds." if python or sql else "Anybody can edit a page. Until a person confirms it, the old rule holds, for agents too."
    return ("The owner has decided, and every known place follows. This is how it should look." if python and sql
            else "The owner has decided. Now the check names the place that still does the old thing." if python or sql else "The owner has decided, and no code follows yet. The check names both places.")


def pull_request(s: dict) -> dict:
    boxes = {1: ("The page", "16 days become 21"), 2: ("The Python code", "app/checkout.py"), 4: ("The SQL query", "sql/returns.sql"), 8: ("The owner's confirmation", "Kim Berg has said yes")}
    first = "3"
    return {"pr_boxes": "".join(f'<label class="pick"><input type="checkbox" name="pr" value="{k}"{" checked" if int(first) & k else ""}><span>{a}<small>{b}</small></span></label>' for k, (a, b) in boxes.items()),
            "pr_shows": "".join(when(k, first, f'{verdict(v)}<p>{about(int(k))}</p><h3>What the check prints</h3>{printed(v["check"])}<h3>What the reviewer reads</h3><div class="paper">{markdown(no_links(v["table"]))}</div>') for k, v in s.items()),
            "table": markdown(no_links(s["11"]["table"].split("Compared with")[0]))}


def sources(s: dict) -> dict:
    picks = {"preview": ("Look first", "standingrule import export/"), "written": ("Take over", "standingrule import export/ --yes --replace"), "after": ("Afterwards", "What holds now?"), "answer": ("An answer from a chat", "standingrule answer --question … --answer … --by Mara")}
    body = {"preview": f'<p class="lead" style="margin-top:0">Three pages come from a wiki and a tracker. One of them says something else than our confirmed page. Nothing is written yet.</p>{printed(s["preview"])}',
            "written": f'<p class="lead" style="margin-top:0">Pages arrive without their status. “Approved” in a wiki means that somebody typed it there.</p>{printed(s["written"])}<h3>One of the new pages</h3>{source(s["page"])}',
            "after": f'<p class="lead" style="margin-top:0">The wiki now says 30 days. The agent still gets the 16 days that Kim Berg confirmed, and the check says that the page has moved away from them.</p>{printed(only(s["check"], "RET-2101"))}<h3>What a coding agent reads</h3><div class="paper">{markdown(s["agent"].split(chr(10) + "It governs")[0])}</div>',
            "answer": f'<p class="lead" style="margin-top:0">Somebody asked “Does the deadline count from delivery or from the order?” and Mara answered in a chat. Now the answer is a page and no longer lost. It is a draft until its owner confirms it.</p>{printed(s["answer"])}'}
    return {"source_picks": radios("source", picks, "preview"), "source_shows": "".join(when(k, "preview", body[k]) for k in picks)}


def dots(right: int, of: int = 36) -> str:
    return f'<div class="dots" role="img" aria-label="{right} of {of}">{"<i></i>" * right}{"<i class=no></i>" * (of - right)}</div>'


# --- pages

def frame(title: str, about: str, body: str, path: str, up: str = "", bar: bool = True) -> str:
    menu = f'<a class="name" href="{up}index.html">Standing Rule</a><a href="{up}demos.html">Demos</a><a href="{up}write.html">Write a rule</a><a href="{up}docs/start.html">Set it up</a><a href="{up}docs/owners.html">For owners</a><a href="{up}docs/results.html">Measured</a><a href="{REPO}">GitHub</a>'
    head = f'<nav class="top" aria-label="Main">{menu}</nav>'
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(about)}">
<link rel="canonical" href="{SITE}{path}">
<meta property="og:title" content="{E(title)}"><meta property="og:description" content="{E(about)}"><meta property="og:type" content="website"><meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{SITE}preview.jpg"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="A small ferry sails at sunset on a line of code. Beside it stands: Stop deleting ferries. Know why a line of code is there, before somebody deletes it."><meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{up}icon.svg" type="image/svg+xml">
<link rel="preload" href="{up}fonts/title.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{up}style.css">
</head>
<body>
<a class="skip" href="#main">To the text</a>
{f'<header class="bar">{head}</header>' if bar else ''}
{body.replace('{{menu}}', head)}
<footer><div class="in">
<div><p><b>Standing Rule {__version__}</b>, {__released__}</p><p>First public version. No outside person has reviewed it, and no company has used it yet. Please try to break it.</p></div>
<ul><li><a href="{REPO}">Source code</a></li><li><a href="{REPO}/issues/new?template=feature-request.yml">Ask for a feature</a></li><li><a href="{REPO}/issues/new?template=wrong-finding.yml">Tell us what went wrong</a></li><li><a href="{REPO}/security">Report a security hole</a></li><li><a href="{REPO}/blob/main/LICENSE">Licence: Apache 2.0</a></li><li><a href="{up}llms.txt">Text for agents</a></li></ul>
<div><p>Made and maintained by <a href="https://github.com/isaac-rnd">Isaac</a>. Program, tests and most of these texts were written by AI coding agents under Isaac’s direction. Not affiliated with Anthropic, GitHub or OpenAI.</p><p>This site sets no cookies, counts nobody and loads nothing from other hosts. GitHub, which serves it, records the IP addresses of visitors.</p></div>
</div></footer>
<script src="{up}site.js"></script>
</body>
</html>
"""


def fill(name: str, values: dict) -> str:
    text = (HERE / "pages" / name).read_text(encoding="utf-8")
    text = re.sub(r"\{\{(\w+)\}\}", lambda m: m[0] if m[1] == "menu" else values[m[1]], text)
    return text


def doc_link(href: str) -> str:
    """docs/x.md as the reader of the site needs it; files that are no pages are shown on GitHub."""
    path, _, anchor = href.partition("#")
    if "://" in href or not path:
        return href
    if path.startswith("../"):
        return "../index.html" if path == "../README.md" else f"{REPO}/blob/main/{path[3:]}"
    return re.sub(r"\.md$", ".html", path) + (f"#{anchor}" if anchor else "")


def docs() -> dict[str, tuple[str, str]]:
    names = {n: t for group in MENU.values() for n, t in group.items()}
    assert set(names) == {f.stem for f in (ROOT / "docs").glob("*.md") if f.stem != "README"}, "the menu does not name every page in docs/"
    out = {}
    for name, short in names.items():
        text = (ROOT / "docs" / f"{name}.md").read_text(encoding="utf-8")
        title = text.split("\n")[0].removeprefix("# ")
        plain = re.sub(r"\]\([^)]*\)|[\[*`]", "", next(x for x in text.split("\n")[1:] if x and x[0] not in "#|<>" and not x.startswith("```")))
        menu = "".join(f"<b>{group}</b>" + "".join(f'<a href="{n}.html"{" aria-current=page" if n == name else ""}>{t}</a>' for n, t in pages.items()) for group, pages in MENU.items())
        body = f'<div class="book"><aside><details><summary>All pages</summary><nav aria-label="Documentation">{menu}</nav></details></aside><main id="main"><article>{markdown(text, doc_link, anchors=True)}<p class="small"><a href="{REPO}/blob/main/docs/{name}.md">This page on GitHub</a></p></article></main></div>'
        out[f"docs/{name}.html"] = (frame(f"{title} – Standing Rule", plain[:200], body, f"docs/{name}.html", "../"), plain)
    return out


def build() -> dict[str, int]:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    s = stories.record()
    values = {**hero(s["days"]), **owner(s["owner"]), **stranger(s["stranger"]), **pull_request(s["pull_request"]), **sources(s["sources"]), "repo": REPO,
              "links36": dots(36), "history30": dots(30), "pages26": dots(26)}
    write = lambda name, text: ((OUT / name).parent.mkdir(parents=True, exist_ok=True), (OUT / name).write_text(text, encoding="utf-8", newline="\n"))
    write("index.html", frame("Standing Rule: know why a line of code is there", "Ties a line of code to the decision behind it: who owns it, who confirmed it, until when it holds. For coding agents, pull requests and people. One file, no account, free and open source.", fill("index.html", values), "", bar=False))
    write("demos.html", frame("Demos – Standing Rule", "Decide as the owner of a rule, open a pull request, import wiki pages. The check, the tables and the texts for agents were printed by the real program.", fill("demos.html", values), "demos.html"))
    write("write.html", frame("Write down one rule – Standing Rule", "For people who own business rules: three fields make a message to your developers, a calendar entry for the last day and a page for the repository. Nothing leaves your browser.", fill("write.html", values), "write.html"))
    write("404.html", frame("Not found – Standing Rule", "This page does not exist.", '<main id="main" class="band"><div class="in"><h1>This page is not here.</h1><p class="lead">Perhaps it has moved. All pages start from <a href="' + SITE + '">the front page</a>.</p></div></main>', "404.html", SITE.removeprefix("https://isaac-rnd.github.io")))
    pages = docs()
    for name, (text, _) in pages.items():
        write(name, text)
        write(name.replace(".html", ".md"), (ROOT / name.replace(".html", ".md")).read_text(encoding="utf-8"))
    write("report.html", s["report"])
    write("llms.txt", "# Standing Rule\n\n> Connects business rules, the code that follows them and the day they end. One Python file, no network, no model.\n\n## Documentation\n\n" + "".join(f"- [{t}]({SITE}docs/{n}.md): {pages[f'docs/{n}.html'][1]}\n" for g in MENU.values() for n, t in g.items()))
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{SITE}{p}</loc></url>" for p in ("", "demos.html", "write.html", *pages)) + "</urlset>\n")
    write(".nojekyll", "")
    shutil.copy(ROOT / "docs" / "flow.svg", OUT / "docs" / "flow.svg")
    for name in ("style.css", "site.js", "write.js", "icon.svg", "preview.jpg", "film.jpg", "film.mp4"):
        if (HERE / name).exists():
            shutil.copy(HERE / name, OUT / name)
    shutil.copytree(HERE / "fonts", OUT / "fonts")
    return {f.relative_to(OUT).as_posix(): f.stat().st_size for f in sorted(OUT.rglob("*")) if f.is_file()}


def check(made: dict[str, int]) -> list[str]:
    """What would embarrass us: links into nothing, anything loaded from another host, a page that has become heavy."""
    pages = {n: (OUT / n).read_text(encoding="utf-8") for n in made if n.endswith(".html")}
    ids = {n: set(re.findall(r'\bid="([^"]+)"', t)) for n, t in pages.items()}
    wrong = []
    for name, text in pages.items():
        for href in re.findall(r'\b(?:href|src)="([^"]+)"', text):
            path, _, anchor = html.unescape(href).partition("#")
            if re.match(r"https?://|mailto:|/standingrule/|data:", path):
                continue
            to = os.path.normpath(os.path.join(os.path.dirname(name), path)) if path else name
            if to not in made or anchor and to in ids and anchor not in ids[to]:
                wrong.append(f"{name}: {href} leads nowhere")
        wrong += [f"{name}: loads {x}" for x in re.findall(r'<(?:script|img|iframe|source)\b[^>]*\bsrc="(https?:[^"]+)"|<link rel="(?:stylesheet|preload|icon)" href="(https?:[^"]+)"', text)]
        wrong += [f"{name}: a place was left empty: {x}" for x in re.findall(r"\{\{\w*\}\}", text)]
    first = made["index.html"] + made["style.css"] + made["site.js"] + sum(v for n, v in made.items() if n.endswith(".woff2"))
    return wrong + ([f"the front page weighs {first // 1000} KB, more than 120"] if first > 120_000 else [])


if __name__ == "__main__":
    made = build()
    if wrong := check(made):
        sys.exit("\n".join(wrong))
    print(json.dumps(made, indent=1) if "--list" in sys.argv else f"{len(made)} files, {sum(made.values()) // 1000} KB in {OUT}")
