# AGENTS.md

**overpressure/docs** builds [docs.overpressure.org](https://docs.overpressure.org): the documents of
[overpressure](https://github.com/overpressure/overpressure)'s repositories as one site. The documents stay in their
repositories; this one only collects them at each repository's newest `main`, rewrites their links for the site
and builds it with Zensical. The Pages workflow deploys it. How it works: [README.md](README.md).

The project's rules for issues, documents, code and changes:
[conventions](https://github.com/overpressure/overpressure/blob/main/docs/develop/conventions.md).

## Setup and commands

Python 3.12 or newer through [uv](https://docs.astral.sh/uv/), from the repository root
([building it](README.md#building-it)):

```sh
uv run python -m docsite                       # read the repositories from GitHub (GH_TOKEN raises the rate limit), build _site/
uv run python -m docsite --from ..             # read ../<repository> checkouts instead, offline
uv run python -m http.server -d _site 8000     # look at it on http://localhost:8000
uv run python -m unittest                      # the tests, against small fake repositories
uv run ruff format --check . && uv run ruff check . && uv run ty check
python OVERPRESSURE/scripts/check-private.py --repo . --history   # OVERPRESSURE: a checkout of overpressure
```

The build is strict: a link to a missing page or heading stops it. That replaces check-docs here, since the home
page links pages that only exist in the assembled site.

## Layout

- `sources.toml`: the repositories and their documents, in the site's order.
- `docsite/`: `build.py` (reads the repositories, writes `content/` and `zensical.toml`, runs Zensical),
  `links.py` (a document's links made right for the site). `tests/`: unittest.
- `home/`: the start page and the look (colours, Inter, the logo copied from
  [overpressure/brand](https://github.com/overpressure/brand)). `zensical.base.toml`: the site's settings.
- Written by the build, ignored: `content/`, `zensical.toml`, `_site/`, `.cache/`. Edit their sources instead.

## Hard rules

- **A mistake in a page is fixed in the repository it comes from;** this one changes only what the site collects
  and how it looks.
- **Never publish a broken link:** keep the build strict; a link the site doesn't hold leads to GitHub.
- A repository's agents' guide (`AGENTS.md`, `CLAUDE.md`) is not a page of the site.

## Changes

A branch and a pull request against `main`, titled as a conventional commit; merged by rebase or squash once `ci`
(tests, lint, private data, a strict build) passes and the code owners approved
([conventions](https://github.com/overpressure/overpressure/blob/main/docs/develop/conventions.md#changes)). A
merge deploys at once; every hour the workflow rebuilds and deploys when a repository moved.
