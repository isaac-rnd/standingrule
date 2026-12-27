"""The three places that rule pages come from. Each one lists pages, says who may see them, and reads one page. Only GET requests."""
from __future__ import annotations

import base64
import os
import re
from argparse import Namespace
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import PurePosixPath
from urllib.parse import quote

from standingrule_connect import convert
from standingrule_connect.web import ATLASSIAN, GITHUB, Skip, Stop, Web, address, link_header, next_query, one_line, secret

LONGEST = 2_000_000                         # characters of one page
FOR_AGENTS = {"readme", "agents", "claude", "gemini", "skill", "copilot-instructions"}      # files with a meaning of their own; as a rule page they would instruct an agent
UNKNOWN = "we could not find out who may see it"


@dataclass(frozen=True)
class Page:
    id: str                                 # at the source
    name: str                               # wish for the file name; made safe before anything is written
    title: str
    version: str
    link: str
    state: str = ""                         # what the system around the page says: archived, Done, closed
    restricted: str = ""                    # why not everybody there may see it
    text: str = ""
    lost: str = ""                          # what the page shows and the text does not
    labels: tuple[str, ...] = ()
    blob: str = ""                          # GitHub's own name for the text of a file


def _page_text(title: str, text: str) -> str:
    return f"# {convert.escape(one_line(title, 300))}\n\n{text}".strip()


def _short(text: object) -> str:
    if len(str(text)) > LONGEST:
        raise Skip(f"longer than {LONGEST // 1_000_000} million characters")
    return str(text)


class Confluence:
    """Confluence Cloud: search with CQL, then the pages through version 2 of the REST API."""
    KINDS = {"page": "pages", "folder": "folders", "whiteboard": "whiteboards", "database": "databases"}

    def __init__(self, a: Namespace) -> None:
        self.site = address(a.site, ATLASSIAN).removesuffix("/wiki")
        self.web = _atlassian(a, self.site, "confluence", "It needs the rights search:confluence, read:page:confluence and read:content.metadata:confluence, and its account must be allowed to see the space.")
        self.cql = " and ".join(["type = page", *(f'{k} = "{_quoted(v)}"' for k, v in (("space", a.space), ("label", a.label)) if v), *([f"(ancestor = {a.tree} or id = {a.tree})"] if a.tree else [])])
        self.name = f"Confluence {self.site}, {self.cql}"
        self.notes: list[str] = []
        self._states: dict[str, str] = {}
        self._refused: set[str] = set()

    def _pages(self, **query) -> list[dict]:
        return self.web.every("/wiki/api/v2/pages", {**query, "limit": 100}, lambda d: d["results"], lambda d, h: next_query((d.get("_links") or {}).get("next") or link_header(h)))

    def find(self) -> list[Page]:
        hits = self.web.every("/wiki/rest/api/search", {"cql": self.cql, "limit": 100, "excerpt": "none"}, lambda d: d["results"], lambda d, h: next_query((d.get("_links") or {}).get("next")))
        ids = list(dict.fromkeys(i for r in hits if re.fullmatch(r"[0-9]{1,19}", i := str((r.get("content") or {}).get("id")))))
        rows = [r for n in range(0, len(ids), 100) for r in self._pages(id=",".join(ids[n:n + 100]))]
        rows = [r for r in rows if r["id"] in ids]
        if len(rows) < len(ids):
            self.notes.append(f"The search names {len(ids) - len(rows)} pages that Confluence then does not hand out.")
        return [Page(r["id"], f"CONF-{r['id']}", r["title"], str(int(r["version"]["number"])), f"{self.site}/wiki/pages/viewpage.action?pageId={r['id']}", "" if r["status"] == "current" else r["status"],
                     self._restricted(r["id"])) for r in rows]

    def _restricted(self, ident: str) -> str:
        """Why not everybody in the space may see this page. A restriction also holds for the pages below, and Confluence does not say so there."""
        above = self._ask_once("ancestors", lambda: self.web.get(f"/wiki/api/v2/pages/{ident}/ancestors", {"limit": 250})[0]["results"])
        states = [self._state("page", ident), *(self._state(str(r["type"]), str(r["id"])) for r in above or [])]
        if above is None or not set(states) <= {"OPEN", "EDIT_RESTRICTED", "VIEW_RESTRICTED"}:
            return UNKNOWN
        return "only some people may see it" if states[0] == "VIEW_RESTRICTED" else "it stands below a page that only some people may see" if "VIEW_RESTRICTED" in states else ""

    def _state(self, kind: str, ident: str) -> str:
        if ident not in self._states:
            known = kind in self.KINDS and re.fullmatch(r"[0-9]{1,19}", ident)
            self._states[ident] = str(known and self._ask_once(kind, lambda: self.web.get(f"/wiki/api/v2/{self.KINDS[kind]}/{ident}/restriction-state")[0]["state"]))
        return self._states[ident]

    def _ask_once(self, what: str, ask: Callable):
        """None when we may not know. Without the right to ask, the next hundred questions of this kind would fail in the same way."""
        if what in self._refused:
            return None
        try:
            return ask()
        except Stop as e:
            if e.status not in (401, 403, 404):
                raise
            if e.status != 404:
                self._refused.add(what)
                self.notes.append(f"Confluence did not tell us who may see some of the pages, so they are held back. {e}")
            return None

    def read(self, page: Page) -> Page:
        r = self.web.get(f"/wiki/api/v2/pages/{page.id}", {"body-format": "storage"})[0]
        text, lost, labels = convert.storage(_short(r["body"]["storage"]["value"]))
        return replace(page, title=r["title"], version=str(int(r["version"]["number"])), text=_page_text(r["title"], text), lost=lost, labels=tuple(labels))

    def gone(self, ids: list[str]) -> dict[str, str]:
        """What became of pages that the search no longer finds."""
        words = {"archived": "archived", "trashed": "in the bin", "current": "still there, but no longer among the pages you chose"}
        ids = [i for i in ids if re.fullmatch(r"[0-9]{1,19}", i)]
        return {r["id"]: words.get(r["status"], "") for n in range(0, len(ids), 100) for r in self._pages(id=",".join(ids[n:n + 100]), status=["current", "archived", "trashed"])}


class Jira:
    """Jira Cloud: issues by JQL, with the description as text."""

    def __init__(self, a: Namespace) -> None:
        self.site, self.jql = address(a.site, ATLASSIAN), a.jql
        self.web = _atlassian(a, self.site, "jira", "It needs the right read:jira-work, and its account must be allowed to see the project.")
        self.name = f"Jira {self.site}, {one_line(self.jql)}"
        self.notes: list[str] = []

    def find(self) -> list[Page]:
        query = {"jql": self.jql, "fields": "summary,status,resolution,updated,security", "maxResults": 100}

        def more(data: dict, _) -> dict:
            if data.get("warnings"):
                raise Stop("Jira says that it could not search everything. Make the search text (--jql) narrower.")
            return {**query, "nextPageToken": data["nextPageToken"]} if data.get("nextPageToken") else {}

        out = []
        for r in self.web.every("/rest/api/3/search/jql", query, lambda d: d["issues"], more):
            f, key = r["fields"], r["key"]
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,50}-[0-9]{1,12}", key):
                self.notes.append(f"An issue with the strange key {one_line(key, 40)!r} was left out.")
                continue
            state = " ".join(x for x in ((f.get("status") or {}).get("name"), f"({f['resolution']['name']})" if f.get("resolution") else "") if x)
            out.append(Page(key, key, f["summary"], one_line(f["updated"], 40), f"{self.site}/browse/{key}", state, "it has a security level, so only some people may see it" if f.get("security") else ""))
        return out

    def read(self, page: Page) -> Page:
        f = self.web.get(f"/rest/api/3/issue/{page.id}", {"fields": "summary,description,updated"})[0]["fields"]
        text, lost, labels = convert.adf(f.get("description"))
        return replace(page, title=f["summary"], version=one_line(f["updated"], 40), text=_page_text(f"{page.id}: {f['summary']}", _short(text)), lost=lost, labels=tuple(labels))

    def gone(self, ids: list[str]) -> dict[str, str]:
        return {}


class GitHub:
    """Markdown files of one folder, or issues with a label."""

    def __init__(self, a: Namespace) -> None:
        if not re.fullmatch(r"[\w-][\w.-]*/[\w-][\w.-]*", a.repo, re.ASCII):
            raise Stop("--repo should look like owner/name.")
        self.web = Web(address(a.site, GITHUB), "GITHUB_TOKEN", f"It needs read access to {'Issues' if a.label else 'Contents'} of {a.repo}, and nothing else.", secret("GITHUB_TOKEN"))
        self.repo, self.label, self.ref, self.folder = f"/repos/{a.repo}", a.label, a.ref, [x for x in (a.folder or "").split("/") if x not in ("", ".")]
        self.pages_at = ("https://github.com" if self.web.host == "api.github.com" else self.web.base) + f"/{a.repo}"
        self.name = f"GitHub {self.pages_at}, " + (f"issues with the label {one_line(a.label)}" if a.label else f"folder {'/'.join(self.folder) or '/'} at {a.ref}")
        self.notes: list[str] = []
        self._issues: dict[str, str] = {}

    def find(self) -> list[Page]:
        return self._find_issues() if self.label else self._find_files()

    def _find_issues(self) -> list[Page]:
        rows = self.web.every(f"{self.repo}/issues", {"labels": self.label, "state": "all", "per_page": 100}, list, lambda d, h: next_query(link_header(h)))
        rows = [r for r in rows if "pull_request" not in r]
        self._issues = {str(int(r["number"])): r.get("body") or "" for r in rows}
        name = self.repo.rpartition("/")[2]
        return [Page(n := str(int(r["number"])), f"{name}-{n}", r["title"], one_line(r["updated_at"], 40), f"{self.pages_at}/issues/{n}", " ".join(x for x in (r["state"], f"({r['state_reason']})" if r.get("state_reason") else "") if x)) for r in rows]

    def _find_files(self) -> list[Page]:
        tree = self.ref
        for part in self.folder:                                                              # step by step, so that a large repository does not have to be listed as a whole
            entries = self.web.get(f"{self.repo}/git/trees/{quote(tree, safe='')}")[0]["tree"]
            tree = next((e["sha"] for e in entries if e["path"] == part and e["type"] == "tree"), "")
            if not tree:
                raise Stop(f"There is no folder {'/'.join(self.folder)} in this repository at {self.ref}.")
        listing = self.web.get(f"{self.repo}/git/trees/{quote(tree, safe='')}", {"recursive": 1})[0]
        if listing["truncated"]:
            raise Stop("This folder is so large that GitHub does not list all of it. Choose a smaller one with --folder.")
        out, others = [], 0
        for e in listing["tree"]:
            path, stem = PurePosixPath(e["path"]), PurePosixPath(e["path"]).stem
            if e["type"] != "blob":
                continue
            if path.suffix.lower() not in (".md", ".markdown", ".txt") or stem.lower() in FOR_AGENTS or e["mode"] == "120000" or any(x.startswith(".") for x in path.parts):
                others += 1
                continue
            whole = "/".join([*self.folder, e["path"]])
            out.append(Page(whole, stem, whole, e["sha"][:12], f"{self.pages_at}/blob/{quote(self.ref)}/{quote(whole)}", blob=e["sha"]))
        if others:
            self.notes.append(f"{others} files are no rule pages and were left out: other formats, links, hidden files, and files with a meaning of their own such as README and AGENTS.")
        return out

    def read(self, page: Page) -> Page:
        if self.label:
            return replace(page, text=_page_text(page.title, _short(self._issues[page.id])))
        if not re.fullmatch(r"[0-9a-f]{40,64}", page.blob):
            raise Skip("GitHub gives no proper version for it")
        blob = self.web.get(f"{self.repo}/git/blobs/{page.blob}")[0]
        try:
            return replace(page, text=_short(base64.b64decode(blob["content"]).decode("utf-8-sig")).strip())
        except UnicodeDecodeError:
            raise Skip("it is not UTF-8 text") from None

    def gone(self, ids: list[str]) -> dict[str, str]:
        return {}


def _atlassian(a: Namespace, site: str, product: str, rights: str) -> Web:
    """Tokens with limited rights work only through Atlassian's common address, and need the number of the site there."""
    if a.cloud_id and not re.fullmatch(r"[0-9a-fA-F-]{8,64}", a.cloud_id):
        raise Stop(f"--cloud-id is not right. Open {site}/_edge/tenant_info in a browser and copy the value of cloudId.")
    base = f"https://api.atlassian.com/ex/{product}/{a.cloud_id}" if a.cloud_id else site
    name = product.upper()
    user = one_line(os.environ.get(f"{name}_USER", ""))
    return Web(base, f"{name}_TOKEN", rights + ("" if user else f" If the token belongs to a person, put that person's e-mail address into {name}_USER."), secret(f"{name}_TOKEN"), user)


def _quoted(text: str) -> str:
    if '"' in text or "\\" in text:
        raise Stop("A space or label cannot contain quotation marks.")
    return text
