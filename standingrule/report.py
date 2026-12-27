"""`standingrule report`: the register of all rules as a table, as data, or as one page for people who do not use Git.

The page is a view of the data and nothing else. It works from a mail attachment, loads nothing from anywhere, and shows names of people only when asked to.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import html
import json
import re

from standingrule import __version__, explain, lint
from standingrule import text as T
from standingrule.project import Project

ORDER = {"in effect": 0, "old cases only": 0, "not yet": 1, "not approved": 2, "unlabelled": 3, "ended": 4, "no page": 5}
SOON = 60                           # days before an end that people want to know about
KINDS = {"ended": "Ended, and the program still follows it", "deviates": "The page changed; its owner has not confirmed that", "doubt": "In doubt", "unconfirmed": "Followed by code, confirmed by nobody",
         "behind": "Code not compared with the present version", "ends soon": "Ends soon", "review": "Due for review", "no proof": "Confirmed without a note where the answer can be found"}


def _name(owner: str | None, people: bool) -> str:
    """The owner of a rule. 'Customer service' is a function, 'Kim Berg' a person, whose name needs --people. In doubt it is a person."""
    if not owner:
        return ""
    return owner if people or len(re.findall(r"\b[^\W\d_a-z]\w*", owner)) < 2 else "a person (named on the page)"


def data(p: Project, people: bool = False, everything: bool = False) -> dict:
    """All rules that bind or are linked, what waits for somebody, and what nobody has looked at."""
    rules, work, left_out = [], [], 0
    for page in p.pages.values():
        f = explain.facts(p, page.id)
        word, code = f["standing"]["word"], [x for x in f["code"] if not x["test"]]
        if not (everything or f["code"] or word in ("in effect", "old cases only")):
            left_out += 1
            continue
        f["owner"] = _name(f["owner"], people)
        if f["confirmed"] and not people:
            f["confirmed"]["by"] = None
        if not f["title"]:                                                                     # people see the title also of a page that nobody has confirmed; agents ask `explain`
            f["title"] = page.title
        rules.append(f)
        who = "; ".join(x for x in (f["function"], f"owner: {f['owner']}" if f["owner"] else "") if x) or "nobody named"
        note = lambda kind, text, when="": work.append({"kind": kind, "rule": page.id, "title": page.title, "who": who, "text": text, "date": when or None})
        until = f["until"] or ""
        if word == "ended" and code:
            over = f"Ended on {until}" if f["standing"]["detail"] == f"until {until}" else f["standing"]["detail"].capitalize()
            note("ended", f"{over}. {T.count(len(code), 'place')} in the program still follow{'s' if len(code) == 1 else ''} it.", until)
        if word in ("ended", "not approved"):
            continue
        if f["page_state"] == "changed since":
            note("deviates", "What was confirmed holds until the owner confirms the new page.")
        if page.doubt:
            note("doubt", f"Its owner has had doubts since {page.doubt}. The rule holds until a new text is confirmed.", page.doubt)
        if not f["confirmed"] and code:
            note("unconfirmed", f"{T.count(len(code), 'place')} in the program follow{'s' if len(code) == 1 else ''} a page that no named person has confirmed.")
        if behind := [x for x in code if x["behind"]]:
            note("behind", f"{T.count(len(behind), 'place')} may still do what an older version said.")
        if until and p.today <= until <= (dt.date.fromisoformat(p.today) + dt.timedelta(days=SOON)).isoformat():
            note("ends soon", f"Last day {until}." + (f" {T.count(len(code), 'place')} in the program will have to change." if code else ""), until)
        if page.review and page.review < p.today:
            note("review", f"Was to be looked at by {page.review}.", page.review)
        if f["confirmed"] and not f["confirmed"]["via"]:
            note("no proof", "Somebody recorded a yes. It is not noted where that answer can be found.")
    rules.sort(key=lambda f: (ORDER[f["standing"]["word"]], f["rule"]))
    work.sort(key=lambda w: (list(KINDS).index(w["kind"]), w["date"] or "", w["rule"]))
    return {"format": explain.FORMAT, "repository": p.root.name, "date": p.today, "standingrule": __version__, "rules": rules, "left_out": left_out, "open": work, "coverage": lint.coverage(p)}


def markdown(d: dict) -> str:
    """The register as a table, for the page of a build or a file next to the code."""
    cell = T.plain
    out = ["# Rules and the code that follows them", "", f"{d['date']}. Written by `standingrule report`; do not edit.", "",
           "| Rule | Title | Standing | Function, owner | Code | Tests | Last confirmed |", "|---|---|---|---|---|---|---|"]
    for f in d["rules"]:
        c, word = f["confirmed"], f["standing"]["word"]
        said = "**never**" if not c and word in ("in effect", "old cases only") else "never" if not c else ", ".join(cell(x) for x in (f"version {c['version']}" if c["version"] > 1 else "", c["date"], c["by"], c["via"].replace(":", " ") if c["via"] else "no note where the answer is") if x)
        said += "; **page changed since, not confirmed**" if f["page_state"] == "changed since" else ""
        show = lambda tests: "<br>".join(f"{T.code(x['path'])} {T.path(x['name']) if x['name'] else ''}".strip() + (f" (**compared with version {x['version']} only**)" if x["behind"] and x["version"] else " (**not compared with this version**)" if x["behind"] else "") for x in f["code"] if x["test"] == tests)
        state = cell(f"{f['standing']['text']}: {f['still_governs']}" if word == "old cases only" else f["standing"]["text"]) + (", **still linked in the code**" if word == "ended" and f["code"] else "") + (f", **in doubt since {f['in_doubt_since']}**" if f["in_doubt_since"] else "")
        out.append(f"| {f['rule']} | {cell(f['title'])} | {state} | {cell(', '.join(x for x in (f['function'], f['owner']) if x)) or '-'} | {show(False) or 'no link'} | {show(True) or '-'} | {said} |")
    c = d["coverage"]
    out += ["", f"{c['in_effect_and_linked']} of {c['in_effect']} rules in effect are linked to code. A missing link does not mean missing code, and a link does not prove that the code is right."
            + (f" For {T.count(c['links_without_comparison'], 'link')} to rules in effect nobody has recorded that the code was compared with the rule." if c["links_without_comparison"] else ""), ""]
    return "\n".join(out)


STYLE = """
:root{color-scheme:light dark;--bg:light-dark(#fff,#16110f);--ink:light-dark(#171311,#f4efec);--soft:light-dark(#6a625e,#b3a9a4);--line:light-dark(#dcd6d2,#3b3330);--red:light-dark(#c3200f,#ff6a55);--tint:light-dark(#fbeeec,#2c1713)}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;overflow-wrap:anywhere}
header{background:light-dark(#c3200f,#5f140b);color:#fff;padding:28px max(16px,5vw) 24px}
header p{margin:6px 0 0;max-width:70ch}
main{padding:0 max(16px,5vw) 56px;max-width:1240px}
h1{font-size:34px;line-height:1.1;margin:0}h2{font-size:24px;line-height:1.2;margin:40px 0 6px}h3{font-size:17px;margin:24px 0 4px}
.lead{color:var(--soft);margin:0 0 12px;max-width:70ch}
ul{list-style:none;margin:0;padding:0}
.work li{display:grid;grid-template-columns:minmax(0,11em) minmax(0,1fr) minmax(0,12em);gap:4px 20px;padding:12px 0;border-top:1px solid var(--line)}
.work b,.id{font-weight:650;white-space:nowrap}.late{color:var(--red);font-weight:650}.who,.late .who{color:var(--soft);font-weight:400}
label{display:block;margin:0 0 4px}
input{font:inherit;width:min(100%,34em);min-height:44px;padding:8px 12px;border:1px solid var(--soft);border-radius:4px;background:var(--bg);color:var(--ink)}
input:focus-visible,summary:focus-visible,a:focus-visible{outline:3px solid var(--red);outline-offset:2px}
details{border-top:1px solid var(--line)}summary{cursor:pointer;padding:12px 0;min-height:44px}
summary span{color:var(--soft)}summary .id{color:var(--ink)}details>div{padding:0 0 20px 20px;max-width:75ch}
blockquote{margin:0 0 12px;padding:12px 16px;background:var(--tint);white-space:pre-wrap}
code{font:14px/1.5 ui-monospace,Consolas,monospace}dl{display:grid;grid-template-columns:minmax(0,10em) minmax(0,1fr);gap:4px 16px;margin:0 0 12px}dt{color:var(--soft)}dd{margin:0}
@media(max-width:640px){.work li{grid-template-columns:minmax(0,1fr)}dl{grid-template-columns:minmax(0,1fr)}dd{margin-bottom:8px}h1{font-size:28px}}
@media print{header{background:none;color:inherit;padding-top:0}.find{display:none}details>div{display:block}}
"""
SCRIPT = """
const f=document.getElementById('find'),all=[...document.querySelectorAll('details')],n=document.getElementById('found');
f.addEventListener('input',()=>{const q=f.value.toLowerCase().split(/\\s+/).filter(Boolean);let c=0;for(const d of all){const s=q.every(w=>d.textContent.toLowerCase().includes(w));d.hidden=!s;c+=s}n.textContent=q.length?c+' of '+all.length+' rules':''});
"""


def page(reports: list[dict]) -> str:
    """One HTML page for one or several repositories. Every text from a repository is shown as text."""
    e = lambda s: html.escape(T.clean(s, 5000), quote=True)
    many, today = len(reports) > 1, max(d["date"] for d in reports)
    where = lambda d: f" <span class=who>({e(d['repository'])})</span>" if many else ""
    code_hash = base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()
    work = [(d, w) for d in reports for w in d["open"]]
    out = [f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{code_hash}'; base-uri 'none'; form-action 'none'">
<title>Business rules, {e(today)}</title><style>{STYLE}</style></head><body>
<header><h1>Business rules in {e(', '.join(d['repository'] for d in reports[:3]))}{' and more' if len(reports) > 3 else ''}</h1>
<p>As of {e(today)}. Internal: everybody who has this file can read all rules in it.</p></header><main>
<h2>{f'Waiting for somebody: {len(work)}' if work else 'Nothing waits for anybody'}</h2>"""]
    if work:
        out.append('<p class=lead>The most expensive kind first. A rule that ended keeps acting in the program until somebody changes the program.</p>')
    for kind, title in KINDS.items():
        if some := [(d, w) for d, w in work if w["kind"] == kind]:
            out.append(f"<h3>{e(title)}</h3><ul class=work>" + "".join(
                f"<li><b>{e(w['rule'])}</b><span{' class=late' if kind == 'ended' else ''}>{e(w['text'])}<br><span class=who>{e(w['title'])}{where(d)}</span></span><span class=who>{e(w['who'])}</span></li>" for d, w in some) + "</ul>")
    dates = sorted({(f[k], word, f["rule"], f["title"], i) for i, d in enumerate(reports) for f in d["rules"] for k, word in (("in_effect_from", "starts"), ("until", "last day")) if f[k] and f[k] >= d["date"]})
    out.append("<h2>Coming dates</h2>" + ("<ul class=work>" + "".join(f"<li><b>{e(day)}</b><span>{e(rule)} {e(title)}{where(reports[i])}</span><span class=who>{e(word)}</span></li>" for day, word, rule, title, i in dates[:50]) + "</ul>" if dates else "<p class=lead>No rule starts or ends on a known day in the future.</p>"))
    out.append('<h2>All rules</h2><div class=find><label for=find>Search for a word, a number, a file or a function</label><input id=find type=search autocomplete=off><p class=lead id=found role=status></p></div>')
    if left_out := sum(d["left_out"] for d in reports if type(d.get("left_out")) is int):
        out.append(f"<p class=lead>{T.count(left_out, 'page')} left out, because no code is linked to {'it' if left_out == 1 else 'them'} and {'it does' if left_out == 1 else 'they do'} not bind anybody today: drafts, old rules, pages that nobody has confirmed.</p>")
    for d in reports:
        for f in d["rules"]:
            c, places = f["confirmed"], [x for x in f["code"] if not x["test"]]
            how = "Nobody has confirmed this rule. The title is the one on its page." if not c else f"Version {c['version']}, {c['date']}" + (f", {c['by']}" if c["by"] else "") + (f". The answer: {c['via'].replace(':', ' ')}" if c["via"] else ". It is not noted where the answer can be found")
            rows = [("Today", f["standing"]["text"]), ("From", f["in_effect_from"]), ("Last day", f["until"]), ("Still governs", f["still_governs"]), ("Function", f["function"]), ("Owner", f["owner"]), ("In doubt since", f["in_doubt_since"]), ("Confirmed", how),
                    ("Replaced by", ", ".join(x["rule"] for x in f["replaced_by"])), ("Page", f["page"])]
            out.append(f"<details><summary><span class=id>{e(f['rule'])}</span> {e(f['title'])}{where(d)} <span>{e(f['standing']['word'])}{', ' + e(f['function']) if f['function'] else ''}</span></summary><div>"
                       + (f"<blockquote>{html.escape(chr(10).join(T.clean(x, 5000) for x in f['confirmed_text'].split(chr(10))))}</blockquote>" if f["confirmed_text"] else "")
                       + "<dl>" + "".join(f"<dt>{k}</dt><dd>{e(v)}</dd>" for k, v in rows if v)
                       + "<dt>In the program</dt><dd>" + ("<br>".join(f"<code>{e(x['path'])}{':' + str(x['line']) if x['line'] else ''}</code> {e(x['name'])}{', not compared with this version' if x['behind'] else ''}" for x in places) or "no place is linked; that does not mean that there is none") + "</dd></dl></div></details>")
    out.append("<h2>What this page does not know</h2>")
    for d in reports:
        c = d["coverage"]
        out.append(f"<p>{e(d['repository']) + ': ' if many else ''}{c['in_effect_and_linked']} of {c['in_effect']} rules in effect are linked to the program. For the others nobody has noted whether and where the program follows them"
                   + (f": {e(', '.join(c['in_effect_without_link'][:20]))}" if c["in_effect_without_link"] else "") + ". A link says that somebody connected a place with a rule. It does not prove that the program does what the rule says.</p>")
    return "\n".join(out) + f"\n</main><script>{SCRIPT}</script></body></html>\n"


def read(text: str, name: str) -> dict:
    """The output of `standingrule report --format json` from another repository."""
    try:
        d = json.loads(text)
        ok = d["format"] == explain.FORMAT and all(isinstance(d[k], t) for k, t in (("repository", str), ("date", str), ("rules", list), ("open", list), ("coverage", dict))) and bool(page([d]))
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        ok = False
    if not ok:
        raise ValueError(f"{T.clean(name)} is not the output of `standingrule report --format json`")
    return d
