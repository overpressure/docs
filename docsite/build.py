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
    """Return whether @p path matches the glob @p pattern, where * stays within one folder."""
    return path.count("/") == pattern.count("/") and fnmatch.fnmatchcase(path, pattern)


def pages_of(snapshot: Snapshot, patterns: list[str]) -> list[str]:
    """Return the documents of @p snapshot that @p patterns name, in the patterns' order."""
    found: list[str] = []
    for pattern in patterns:
        found += sorted(p for p in snapshot.files if p.endswith(".md") and matches(p, pattern) and p not in found)
    return found


def order(snapshot: Snapshot, pages: list[str], index: str | None) -> list[str]:
    """Return @p pages in the site's order: README first, then as @p index links them, then by title."""
    first = [p for p in pages if p == "README.md"]
    by_index: list[str] = []
    if index and index in snapshot.files:
        folder = index.rsplit("/", 1)[0] if "/" in index else ""
        by_index = [index] if index in pages else []
        for target in links.linked_order(snapshot.files[index].decode("utf-8")):
            path = posixpath.normpath(posixpath.join(folder, target))
            if path in pages and path not in first + by_index:
                by_index.append(path)
    rest = [p for p in pages if p not in first + by_index]
    if index is None:
        return first + rest
    rest.sort(key=lambda p: links.title(snapshot.files[p].decode("utf-8"), p).lower())
    return first + by_index + rest


def toml_string(value: str) -> str:
    """Return @p value as a TOML basic string."""
    return json.dumps(value, ensure_ascii=False)


def navigation(sections: list[tuple[str, str, list[tuple[str, str]]]]) -> str:
    """Return the TOML of the site's navigation: the home page, then one section per repository."""
    lines = ["nav = [", '  { "Home" = "index.md" },']
    for name, heading, entries in sections:
        lines.append(f"  {{ {toml_string(heading)} = [")
        for page_title, page in entries:
            shown = heading if page == "README.md" else page_title
            lines.append(f"    {{ {toml_string(shown)} = {toml_string(f'{name}/{page}')} }},")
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
    chosen = {s["name"]: pages_of(snapshots[s["name"]], s["files"]) for s in sources}
    site = links.Site(
        {name: links.Repository(name, snapshots[name].paths, frozenset(pages)) for name, pages in chosen.items()}
    )
    sections = []
    for source in sources:
        name = source["name"]
        snapshot = snapshots[name]
        entries = []
        for page in order(snapshot, chosen[name], source.get("order_from")):
            text = snapshot.files[page].decode("utf-8")
            target = CONTENT / name / page
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(site.rewrite(name, page, text), encoding="utf-8", newline="\n")
            entries.append((source.get("titles", {}).get(page) or links.title(text, page), page))
        sections.append((name, source["title"], entries))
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
