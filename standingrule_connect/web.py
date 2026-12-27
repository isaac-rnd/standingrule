"""Ask one server, read only. The token goes to that server and nowhere else: not to another host, not into a message, not into a file."""
from __future__ import annotations

import base64
import http.client
import json
import os
import re
import ssl
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from email.message import Message
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

LOCAL = ("127.0.0.1", "localhost")          # test servers on this computer, the only ones that may be asked without HTTPS
ATTEMPTS = 4
LONGEST_WAIT = 120                          # seconds; whoever asks for more rest gets it, and the person a message
SILENCE = 30                                # seconds without a sign of life
WHOLE_ANSWER = 120                          # seconds for one answer, however it trickles in
LARGEST = 20_000_000                        # bytes of one answer
MANY = 10_000                               # pages of one run
SECRETS: set[str] = set()                   # what `hide` takes out


class Stop(Exception):
    """The run cannot go on. The text is for the person who started it."""

    def __init__(self, text: str, status: int = 0):
        super().__init__(text)
        self.status = status


class Skip(Stop):
    """One page cannot be read; the others can."""


class _Stay(HTTPRedirectHandler):
    """urllib would take the token along to any address a server names. Here every redirect is looked at first, in Web._follow."""

    def redirect_request(self, *_):
        return None


def hide(text: str) -> str:
    """A server can send the token back, in a title or in an address. Everything that is printed or written goes through here."""
    for s in SECRETS:
        text = text.replace(s, "[token]")
    return text.encode("utf-8", "replace").decode()                          # half a character, which JSON allows and a file does not


def one_line(s: object, limit: int = 200) -> str:
    """Text from a server for a message or a title: no line breaks, no control characters, nothing invisible."""
    text = " ".join("".join(c if c.isprintable() else " " if c.isspace() else "" for c in str(s)).split())
    return text if len(text) <= limit else text[:limit] + "..."


ATLASSIAN = re.compile(r"[a-z0-9-]+\.atlassian\.net")                       # hosts that may get a token: nobody else can answer under these names
GITHUB = re.compile(r"api\.github\.com")


def address(text: str, allowed: re.Pattern) -> str:
    """'https://example.atlassian.net' from what a person types. The token goes to this address, so only the hosts of the source itself are accepted; a tricked person or agent could type any other."""
    try:
        url = urlsplit(text if "//" in text else f"https://{text}")
        host, port = url.hostname, url.port
    except ValueError:
        host = port = None
    if not host or "@" in url.netloc or url.query or url.fragment or not re.fullmatch(r"[\x21-\x7e]+", text):
        raise Stop("--site is not an address I can use. It should look like example.atlassian.net, without a name or password in it.")
    if url.scheme != "https" and not (url.scheme == "http" and host in LOCAL):
        raise Stop("--site must start with https://. Over http:// anybody on the way could read the token.")
    if host not in LOCAL and (not allowed.fullmatch(host) or port not in (None, 443)):
        known = "example.atlassian.net" if allowed is ATLASSIAN else "api.github.com"
        raise Stop(f"--site: {one_line(url.netloc, 100)} is not an address like {known}. Nothing was sent there, because your token would have gone along. Servers of your own are not supported.")
    return f"{url.scheme}://{url.netloc.lower()}{url.path.rstrip('/')}"


def secret(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise Stop(f"No token found. Put it into the environment variable {name}, never into the command itself.")
    if not re.fullmatch(r"[\x21-\x7e]{8,}", value):
        raise Stop(f"What stands in {name} cannot be a token: it is too short, or it contains spaces or line breaks.")
    return value


@dataclass
class Web:
    base: str
    variable: str                                                          # the environment variable with the token
    rights: str                                                            # which rights the token needs, for messages
    token: str = field(repr=False)
    user: str = field(default="", repr=False)                              # Atlassian: with a user name the token is a password
    scopes: str = ""                                                       # what the server says the token may do

    def __post_init__(self):
        self.host = urlsplit(self.base).hostname or ""
        pair = base64.b64encode(f"{self.user}:{self.token}".encode()).decode()
        SECRETS.update((self.token, pair))
        self._login = f"Basic {pair}" if self.user else f"Bearer {self.token}"
        self._open = build_opener(_Stay, ProxyHandler({} if self.base.startswith("http:") else None)).open      # a proxy would see an unencrypted token

    def get(self, path: str, query: dict | None = None):
        """The answer as Python data, and its headers. Waits when the server asks for it, but not for ever."""
        url = self.base + path + (f"?{urlencode(query, doseq=True)}" if query else "")
        tries = hops = 0
        while True:
            status, headers, body = self._ask(url)
            if 200 <= status < 300:
                self.scopes = headers.get("X-OAuth-Scopes") or self.scopes
                try:
                    return json.loads(body), headers
                except (ValueError, RecursionError):
                    raise Skip(f"The answer of {self.host} for {path} cannot be read. Is the address right?") from None
            if status in (301, 302, 303, 307, 308) and hops < 5:
                url, hops = self._follow(url, headers.get("Location", "")), hops + 1
                continue
            tries += 1
            wait = _wait(status, headers, tries)
            if wait is None or tries == ATTEMPTS:
                raise self._refusal(status, path, headers, body)
            if wait > LONGEST_WAIT:
                raise Stop(f"{self.host} asks us to wait {wait / 60:.0f} minutes. Run the same command again after that.", status)
            if wait > 5:
                print(f"Waiting {wait:.0f} seconds, as {self.host} asks.", file=sys.stderr)
            time.sleep(wait)

    def every(self, path: str, query: dict, items: Callable, more: Callable) -> list[dict]:
        """All entries of a list that comes in parts. `more` gives the question for the next part; it always goes to the same path, so no server can send us elsewhere."""
        out, asked = [], [query]
        while query:
            data, headers = self.get(path, query)
            out += items(data)
            query = more(data, headers)
            if query in asked or len(asked) >= MANY / 10 or len(out) > MANY:
                raise Stop(f"The list of pages does not end, or it has more than {MANY} entries. Choose fewer pages, for example with a label.")
            asked.append(query)
        return out

    def _ask(self, url: str) -> tuple[int, Message, bytes]:
        try:
            try:
                answer = self._open(Request(url, headers={"Authorization": self._login, "Accept": "application/json", "User-Agent": "standingrule-connect"}), timeout=SILENCE)
            except HTTPError as e:
                answer = e
            with answer:
                return answer.status, answer.headers, b"" if answer.status >= 300 else _read(answer, self.host)
        except (OSError, http.client.HTTPException) as e:                   # no network, or no answer in time
            why = getattr(e, "reason", e)
            text = one_line(str(why) or type(why).__name__)
            if isinstance(why, ssl.SSLError):
                raise Stop(f"No safe connection to {self.host}: {text}") from None
            return 0, Message(), text.encode()

    def _follow(self, url: str, to: str) -> str:
        old, new = urlsplit(url), urlsplit(urljoin(url, to))
        if (old.scheme, old.netloc) != (new.scheme, new.netloc):
            raise Stop(f"{self.host} sends us on to another address, {one_line(new.scheme, 20)}://{one_line(new.hostname, 100)}. Not followed, because the token would go there too. If your site has moved, give its new address.")
        return new.geturl()

    def _refusal(self, status: int, path: str, headers: Message, body: bytes) -> Stop:
        if status == 0:
            return Stop(f"No answer from {self.host}: {body.decode()}.")
        if status == 401:
            return Stop(f"{self.host} does not accept the token (error 401). It may be wrong, expired or without the right it needs. Check {self.variable}. {self.rights}", status)
        if status == 403:
            needed = re.fullmatch(r"[a-z_=,; ]{1,100}", headers.get("X-Accepted-GitHub-Permissions", ""))
            return Stop(f"{self.host} refuses {path}: the token or its account lacks a right (error 403{', needed: ' + needed[0] if needed else ''}). {self.rights}", status)
        if status == 404:
            return Skip(f"{self.host} finds nothing under {path}, or does not let this token see it (error 404). {self.rights}", status)
        if status == 400:
            return Stop(f"{self.host} did not understand the question (error 400). Check the names and the search text in your command.", status)
        if status == 429:
            return Stop(f"{self.host} still asks us to slow down after {ATTEMPTS} attempts. Run the same command again later; pages that are here already are not fetched twice.", status)
        return Stop(f"{self.host} answers {path} with error {status}. Try again later.", status)


def _wait(status: int, headers: Message, tries: int) -> float | None:
    """Seconds until the next attempt; None when asking again would not help. GitHub says 403 as well when it means 'too many requests'."""
    used_up = headers.get("X-RateLimit-Remaining") == "0"
    asked = headers.get("Retry-After", "").strip()
    if status not in (0, 429, 502, 503, 504) and not (status == 403 and (asked or used_up)):
        return None
    if re.fullmatch(r"[0-9]{1,9}", asked):
        return int(asked)
    try:
        if asked:
            return max(0.0, parsedate_to_datetime(asked).timestamp() - time.time())
        if used_up:
            return max(0.0, int(headers.get("X-RateLimit-Reset", "")[:12]) - time.time())
    except (ValueError, OverflowError):
        pass
    return 2.0 ** (tries - 1)


def _read(answer, host: str) -> bytes:
    parts, size, end = [], 0, time.monotonic() + WHOLE_ANSWER
    while part := answer.read1(65536):
        parts.append(part)
        size += len(part)
        if size > LARGEST:
            raise Skip(f"An answer of {host} is larger than {LARGEST // 1_000_000} MB. Not read to the end.")
        if time.monotonic() > end:
            raise Skip(f"An answer of {host} took longer than {WHOLE_ANSWER} seconds. Not read to the end.")
    return b"".join(parts)


def next_query(link: str) -> dict:
    """The question in a link to the next part of a list. Only what stands after the '?' is used, never the host or the path."""
    return dict(parse_qsl(urlsplit(link).query)) if link else {}


def link_header(headers: Message) -> str:
    m = re.search(r'<([^<>]*)>\s*;\s*rel="next"', headers.get("Link", ""))
    return m[1] if m else ""
