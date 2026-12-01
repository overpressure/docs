# docs.overpressure.org

**TL;DR.** The documents of [overpressure](https://github.com/overpressure/overpressure)'s repositories as one
site: the installer and the tool, each headset, the packages. The documents stay where they are; this repository
only collects them ([docsite/](docsite/)), at the newest commit of each repository's main, and builds the site with
[Zensical](https://zensical.org) in the app's look. [The Pages workflow](.github/workflows/pages.yml) deploys it.

## How it works

- **What is in it.** [sources.toml](sources.toml) names the repositories and their documents, in the site's order:
  one section each, its README first. A repository's index of documents (`docs/README.md`) gives the order of the
  rest, and each folder index it links (`docs/use/README.md`, ...) becomes a section in the order of its own table.
- **Links.** A document's relative links stay as they are, since each repository keeps its layout in the site. A
  link to another repository's document (`https://github.com/overpressure/REPO/blob/main/...`) becomes a link in the
  site; a link to anything the site doesn't hold (code, a LICENSE, a folder) leads to it on GitHub. Images a page
  shows are copied along. GitHub's alerts (`> [!WARNING]`) become admonitions. Anchors are GitHub's, so a link to a
  heading works in both places.
- **Strict.** A link to a page or a heading that doesn't exist stops the build: the site never goes out with a broken
  link, and a pull request here shows it first.
- **Deploying.** A change on main deploys at once. Every hour the workflow builds from the repositories again and
  deploys only when one of them moved (`sources.json`, next to the site, names the commits read).
- **The home page and the look** are [home/](home/): the start page, the colours of the app, its Inter (under the
  [SIL Open Font License](home/assets/fonts/OFL.txt)) and the logo, a copy from
  [overpressure/brand](https://github.com/overpressure/brand).

A mistake in a page is fixed in the repository the page comes from; this one changes what the site collects and how
it looks.

## Building it

With [uv](https://docs.astral.sh/uv/), from the repository root:

```sh
uv run python -m docsite                       # read the repositories from GitHub (GH_TOKEN raises the rate limit), build _site/
uv run python -m docsite --from ..             # read ../<repository> checkouts instead, offline
uv run python -m http.server -d _site 8000     # look at it on http://localhost:8000
uv run python -m unittest                      # the tests, against small fake repositories
uv run ruff format --check . && uv run ruff check . && uv run ty check
```

`zensical.toml` and `content/` are written by the build from [zensical.base.toml](zensical.base.toml) and the
repositories: edit those.

## License

The code is in the public domain ([the Unlicense](LICENSE)); each document keeps its repository's license. The logo
is CC BY-SA 4.0, from overpressure/brand.
