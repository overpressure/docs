# SPDX-License-Identifier: Unlicense
"""Build docs.overpressure.org from the documents of overpressure's repositories.

    uv run python -m docsite                 # read each repository at main from GitHub, build into _site
    uv run python -m docsite --from DIR      # read them from DIR/<repository> (local checkouts), offline

sources.toml names the repositories and their documents. Each is read at the newest commit of main, its links
made right for the site (docsite.links), and written into content/<repository>/ in its own layout; home/ adds
the site's own pages and look. The navigation follows sources.toml, and zensical.toml is zensical.base.toml with
it. Zensical builds the site (strict: a link to a missing page or anchor stops the build). The commits read are in
_site/sources.json, so the hourly workflow deploys only when one of them moved.
"""

from __future__ import annotations

import argparse
import fnmatch
import io
import json
import os
import posixpath
import shutil
import subprocess
import sys
import tarfile
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from docsite import links

if TYPE_CHECKING:
    from collections.abc import Callable

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "sources.toml"
HOME = ROOT / "home"
CONTENT = ROOT / "content"
BASE = ROOT / "zensical.base.toml"
CONFIG = ROOT / "zensical.toml"
API = "https://api.github.com"
CODELOAD = "https://codeload.github.com"
FAILED = 1


@dataclass(frozen=True)
class Snapshot:
    """A repository at one commit: its documents and images by path, and the names of all its files."""

    name: str
    commit: str
    files: dict[str, bytes]  #: Markdown and images only
    paths: frozenset[str]


def wanted(path: str) -> bool:
    """Return whether the site may need @p path's content: a document or an image."""
    return path.endswith(".md") or path.lower().endswith(links.IMAGES)


def fetch(name: str, token: str | None) -> Snapshot:
    """Read repository @p name at the newest commit of main from GitHub."""
    headers = {"User-Agent": "docs.overpressure.org-build", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"{API}/repos/{links.ORG}/{name}/commits/main", headers=headers)  # noqa: S310  # https
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310  # the same
        commit = json.load(response)["sha"]
    request = urllib.request.Request(f"{CODELOAD}/{links.ORG}/{name}/tar.gz/{commit}", headers=headers)  # noqa: S310  # https
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310  # the same
        archive = response.read()
    files: dict[str, bytes] = {}
    paths: set[str] = set()
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for member in tar:
            if not member.isfile():
                continue
            path = member.name.split("/", 1)[1]  # without the archive's top folder
            paths.add(path)
            if wanted(path):
                data = tar.extractfile(member)
                if data:
                    files[path] = data.read()
    return Snapshot(name, commit, files, frozenset(paths))


def local(folder: Path, name: str) -> Snapshot:
    """Read repository @p name from a checkout in @p folder (its working tree, tracked or not)."""
    root = folder / name
    commit = subprocess.run(  # noqa: S603  # a fixed command
        ["git", "-C", str(root), "rev-parse", "HEAD"],  # noqa: S607  # git from PATH
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    files: dict[str, bytes] = {}
    paths: set[str] = set()
    for file in root.rglob("*"):
        relative = file.relative_to(root).as_posix()
        if file.is_file() and not relative.startswith((".git/", ".venv/", "node_modules/")):
            paths.add(relative)
            if wanted(relative):
                files[relative] = file.read_bytes()
    return Snapshot(name, commit or "local", files, frozenset(paths))


def matches(path: str, pattern: str) -> bool:
    """Return whether @p path matches the glob @p pattern: * stays within one folder, **/ spans any folders."""
    if "**/" in pattern:
        head, _, tail = pattern.partition("**/")
        if not path.startswith(head):
            return False
        rest = path[len(head) :].split("/")
        return any(matches("/".join(rest[i:]), tail) for i in range(len(rest)))
    return path.count("/") == pattern.count("/") and fnmatch.fnmatchcase(path, pattern)


def pages_of(snapshot: Snapshot, patterns: list[str], exclude: tuple[str, ...] = ()) -> list[str]:
    """Return the documents of @p snapshot that @p patterns name and @p exclude doesn't, in the patterns' order."""
    found: list[str] = []
    for pattern in patterns:
        found += sorted(
            p
            for p in snapshot.files
            if p.endswith(".md") and matches(p, pattern) and p not in found and not any(matches(p, e) for e in exclude)
        )
    return found


#: A navigation entry: a title and a page, or a title and the entries of a section (its index page first).
type Entry = tuple[str, str | list["Entry"]]


def tree(snapshot: Snapshot, pages: list[str], source: dict[str, Any]) -> list[Entry]:
    """Return a repository's navigation: its README, then its documents as their indexes order and nest them.

    The index (`order_from`, docs/README.md) and every folder index it links (use/README.md, ...) list their
    documents in reading order in a table; a linked folder index below it becomes a section of its own. A section
    takes only documents of its own folder. Pages no index lists follow by title; without an index, the pages keep
    the order of `files`.
    """
    titles = source.get("titles", {})
    seen: set[str] = set()

    def title_of(path: str) -> str:
        return titles.get(path) or links.title(snapshot.files[path].decode("utf-8"), path)

    def folder(index: str) -> list[Entry]:
        seen.add(index)
        entries: list[Entry] = [(title_of(index), index)]
        base = posixpath.dirname(index)
        for target in links.linked_order(snapshot.files[index].decode("utf-8"), tables=True):
            path = posixpath.normpath(posixpath.join(base, target))
            if path not in pages or path in seen or not path.startswith(f"{base}/"):
                continue  # a section holds only its own folder's documents
            if posixpath.basename(path) == "README.md" and posixpath.dirname(path) != base:
                entries.append((title_of(path), folder(path)))
            else:
                seen.add(path)
                entries.append((title_of(path), path))
        return entries

    entries: list[Entry] = []
    if "README.md" in pages:
        seen.add("README.md")
        entries.append((source["title"], "README.md"))
    index = source.get("order_from")
    if index in pages:
        entries += folder(index)
    rest = [p for p in pages if p not in seen]
    if index:
        rest.sort(key=lambda p: title_of(p).lower())
    return entries + [(title_of(p), p) for p in rest]


def toml_string(value: str) -> str:
    """Return @p value as a TOML basic string."""
    return json.dumps(value, ensure_ascii=False)


def entry_lines(name: str, entries: list[Entry], depth: int) -> list[str]:
    """Return @p entries of repository @p name as TOML lines, sections nested."""
    pad = "  " * depth
    lines: list[str] = []
    for shown, target in entries:
        if isinstance(target, str):
            lines.append(f"{pad}{{ {toml_string(shown)} = {toml_string(f'{name}/{target}')} }},")
        else:
            lines.append(f"{pad}{{ {toml_string(shown)} = [")
            lines += entry_lines(name, target, depth + 1)
            lines.append(f"{pad}] }},")
    return lines


def navigation(sections: list[tuple[str, str, list[Entry]]]) -> str:
    """Return the TOML of the site's navigation: the home page, then one section per repository."""
    lines = ["nav = [", '  { "Home" = "index.md" },']
    for name, heading, entries in sections:
        lines.append(f"  {{ {toml_string(heading)} = [")
        lines += entry_lines(name, entries, 2)
        lines.append("  ] },")
    lines.append("]")
    return "\n".join(lines) + "\n"


def configure(nav: str) -> None:
    """Write zensical.toml: zensical.base.toml with the navigation in its [project] table."""
    base = BASE.read_text(encoding="utf-8")
    marker = "# The navigation is written here by the build.\n"
    if marker not in base:
        message = f"{BASE.name} has no line '{marker.strip()}'"
        raise ValueError(message)
    CONFIG.write_text(base.replace(marker, marker + nav), encoding="utf-8", newline="\n")


def assemble(snapshots: dict[str, Snapshot], sources: list[dict[str, Any]]) -> dict[str, str]:
    """Write content/ from @p snapshots as @p sources says, and the configuration; return the commits read."""
    if CONTENT.exists():
        shutil.rmtree(CONTENT)
    shutil.copytree(HOME, CONTENT)
    chosen = {s["name"]: pages_of(snapshots[s["name"]], s["files"], tuple(s.get("exclude", ()))) for s in sources}
    site = links.Site(
        {name: links.Repository(name, snapshots[name].paths, frozenset(pages)) for name, pages in chosen.items()}
    )
    sections = []
    for source in sources:
        name = source["name"]
        snapshot = snapshots[name]
        for page in chosen[name]:
            target = CONTENT / name / page
            target.parent.mkdir(parents=True, exist_ok=True)
            text = snapshot.files[page].decode("utf-8")
            target.write_text(site.rewrite(name, page, text), encoding="utf-8", newline="\n")
        sections.append((name, source["title"], tree(snapshot, chosen[name], source)))
    for name, path in sorted(site.images):
        target = CONTENT / name / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(snapshots[name].files[path])
    configure(navigation(sections))
    return {name: snapshot.commit for name, snapshot in snapshots.items()}


def main(argv: list[str] | None = None, *, read: Callable[[str], Snapshot] | None = None, build: bool = True) -> int:
    """Collect the documents and build the site; @p read and @p build are the tests' way in."""
    parser = argparse.ArgumentParser(prog="python -m docsite", description=__doc__.split("\n\n")[0])
    parser.add_argument("--from", dest="source", type=Path, metavar="DIR", help="read DIR/<repository>, not GitHub")
    args = parser.parse_args(argv)
    sources = tomllib.loads(SOURCES.read_text(encoding="utf-8"))["repo"]
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if read is None:
        read = (lambda name: local(args.source, name)) if args.source else (lambda name: fetch(name, token))
    try:
        snapshots = {s["name"]: read(s["name"]) for s in sources}
    except (OSError, urllib.error.URLError, KeyError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return FAILED
    commits = assemble(snapshots, sources)
    if not build:
        return 0
    out = ROOT / "_site"
    if out.exists():
        shutil.rmtree(out)
    done = subprocess.run(  # noqa: S603  # a fixed command
        [sys.executable, "-m", "zensical", "build", "--clean", "--strict", "-f", str(CONFIG)],
        cwd=ROOT,
        check=False,
    )
    if done.returncode:
        return FAILED
    (out / "sources.json").write_text(json.dumps(commits, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{out}: " + ", ".join(f"{name} {commit[:7]}" for name, commit in commits.items()))
    return 0
