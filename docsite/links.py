# SPDX-License-Identifier: Unlicense
"""A document's links, made right for the site: what it holds stays a link in the site, the rest leads to GitHub.

The documents are written for GitHub: relative links inside their repository, and links to another repository's
documents as https://github.com/overpressure/REPO/blob/main/PATH (a link may not leave its repository there). In
the site every repository is a folder of the same layout, so a relative link to a page stays as it is, a link to
another repository's page becomes a relative one, an image is copied along, and a link to anything else (code, a
LICENSE, a folder) becomes its address on GitHub. GitHub's alerts (> [!WARNING]) become admonitions. Code (fenced
blocks and inline spans) is left alone.
"""

from __future__ import annotations

import posixpath
import re
import urllib.parse
from dataclasses import dataclass, field

ORG = "overpressure"
GITHUB = f"https://github.com/{ORG}"
#: A link to a file or folder of one of the organization's repositories, at main.
REPO_LINK = re.compile(rf"^https://github\.com/{ORG}/([\w.-]+)/(blob|tree)/main/([^#?]*)(#.*)?$")
#: What a page may show: copied into the site next to it.
IMAGES = (".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp")
#: An inline link or image: [text](url "title"); the text may hold code and one level of brackets.
INLINE = re.compile(r"(!?\[(?:[^\[\]]|\[[^\]]*\])*\])\(\s*(<[^>]*>|[^)\s]+)((?:\s+\"[^\"]*\")?\s*)\)")
#: A reference definition: [name]: url
REFERENCE = re.compile(r"^(\s{0,3}\[[^\]]+\]:\s*)(<[^>]*>|\S+)(.*)$")
#: An address in HTML: href, src, srcset (one address).
ATTRIBUTE = re.compile(r"\b(href|src|srcset)=\"([^\"]+)\"")
CODE_SPAN = re.compile(r"(`+)(?:.+?)\1")
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
ALERT = re.compile(r"^>\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$")
#: GitHub's alerts as admonitions: (type, title).
ALERTS = {
    "NOTE": ("note", "Note"),
    "TIP": ("tip", "Tip"),
    "IMPORTANT": ("info", "Important"),
    "WARNING": ("warning", "Warning"),
    "CAUTION": ("danger", "Caution"),
}


@dataclass
class Repository:
    """One repository as the site sees it: every path in it, and which of its documents are pages."""

    name: str
    paths: frozenset[str]
    pages: frozenset[str]


@dataclass
class Site:
    """The repositories in the site, and the images their pages show (filled in while rewriting)."""

    repositories: dict[str, Repository]
    images: set[tuple[str, str]] = field(default_factory=set)

    def target(self, repository: str, page: str, url: str) -> str:  # noqa: PLR0911  # one return per kind of link
        """Return @p url as a link on @p page (a path in @p repository) of the site."""
        bracketed = url.startswith("<") and url.endswith(">")
        bare = url[1:-1] if bracketed else url
        found = REPO_LINK.match(bare)
        if found:
            other, _kind, path, fragment = found.groups()
            known = self.repositories.get(other)
            path = urllib.parse.unquote(path).rstrip("/")
            if known and path in known.pages:
                return posixpath.relpath(f"{other}/{path}", posixpath.dirname(f"{repository}/{page}")) + (
                    fragment or ""
                )
            return url
        if not bare or bare.startswith(("#", "/")) or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", bare):
            return url
        address, _, fragment = bare.partition("#")
        path = posixpath.normpath(posixpath.join(posixpath.dirname(page), urllib.parse.unquote(address)))
        own = self.repositories[repository]
        if path.startswith("../"):
            return url  # outside the repository: as written (check-docs refuses these)
        if path in own.pages:
            return url
        if path in own.paths and path.lower().endswith(IMAGES):
            self.images.add((repository, path))
            return url
        kind = "tree" if path == "." or any(p.startswith(path + "/") for p in own.paths) else "blob"
        where = "" if path == "." else "/" + urllib.parse.quote(path)
        return f"{GITHUB}/{repository}/{kind}/main{where}" + (f"#{fragment}" if fragment else "")

    def rewrite(self, repository: str, page: str, text: str) -> str:
        """Return @p text (the document at @p page in @p repository) with its links and alerts made for the site."""
        lines = alerts(text.split("\n"))
        out = []
        fence = ""
        for line in lines:
            opened = FENCE.match(line)
            if fence:
                if (
                    opened
                    and opened[1][0] == fence[0]
                    and len(opened[1]) >= len(fence)
                    and not line.strip()[len(opened[1]) :].strip()
                ):
                    fence = ""
                out.append(line)
                continue
            if opened:
                fence = opened[1]
                out.append(line)
                continue
            out.append(self.line(repository, page, line))
        return "\n".join(out)

    def line(self, repository: str, page: str, line: str) -> str:
        """Return one line of prose with its links rewritten; links inside code spans stay."""
        code = [m.span() for m in CODE_SPAN.finditer(line)]

        def in_code(at: int) -> bool:
            return any(start <= at < end for start, end in code)

        def inline(match: re.Match[str]) -> str:
            if in_code(match.start()):
                return match[0]
            return f"{match[1]}({self.target(repository, page, match[2])}{match[3]})"

        def attribute(match: re.Match[str]) -> str:
            if in_code(match.start()):
                return match[0]
            return f'{match[1]}="{self.target(repository, page, match[2])}"'

        reference = REFERENCE.match(line)
        if reference:
            return reference[1] + self.target(repository, page, reference[2]) + reference[3]
        return ATTRIBUTE.sub(attribute, INLINE.sub(inline, line))


def alerts(lines: list[str]) -> list[str]:
    """Return @p lines with GitHub's alerts (> [!WARNING] and the quote's lines after it) as admonitions."""
    out: list[str] = []
    i = 0
    while i < len(lines):
        found = ALERT.match(lines[i])
        if not found:
            out.append(lines[i])
            i += 1
            continue
        kind, title = ALERTS[found[1]]
        out.append(f'!!! {kind} "{title}"')
        i += 1
        while i < len(lines) and lines[i].startswith(">"):
            body = lines[i][1:]
            body = body.removeprefix(" ")
            out.append(f"    {body}" if body else "")
            i += 1
        out.append("")
    return out


def title(text: str, fallback: str) -> str:
    """Return a document's title: its first heading (Markdown or HTML), without markup."""
    for line in text.split("\n"):
        found = re.match(r"^#\s+(.+?)\s*#*\s*$", line) or re.search(r"<h1[^>]*>(.*?)</h1>", line)
        if found:
            plain = re.sub(r"<[^>]+>", "", found[1])
            return re.sub(r"[`*_]", "", plain).strip() or fallback
    return fallback


def linked_order(text: str, *, tables: bool = False) -> list[str]:
    """Return the relative .md targets of @p text's links, in order, each once (an index's order of documents).

    With @p tables, only links in table rows count: an index's table lists its documents, its prose may point
    elsewhere.
    """
    seen: list[str] = []
    if tables:
        text = "\n".join(line for line in text.split("\n") if line.lstrip().startswith("|"))
    for match in INLINE.finditer(text):
        target = match[2].split("#")[0]
        if target.endswith("/"):
            target += "README.md"  # a folder: its index
        if target.endswith(".md") and "://" not in target and target not in seen:
            seen.append(target)
    return seen
