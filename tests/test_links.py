# SPDX-License-Identifier: Unlicense
"""Links stay in the site where it has the page, lead to GitHub where it doesn't; code and alerts are handled."""

from __future__ import annotations

import unittest

from docsite import links

PAGES = {
    "overpressure": {"README.md", "docs/tool.md", "docs/adding-a-headset.md"},
    "phoenix": {"README.md", "docs/README.md", "docs/install.md"},
}
PATHS = {
    "overpressure": {"README.md", "docs/tool.md", "docs/adding-a-headset.md", "LICENSE", "docs/logo/a.svg", "app/x.ts"},
    "phoenix": {"README.md", "docs/README.md", "docs/install.md", "tooling/install.py", "CLAUDE.md"},
}


def site() -> links.Site:
    """Return the fake site of two repositories."""
    return links.Site({name: links.Repository(name, frozenset(PATHS[name]), frozenset(PAGES[name])) for name in PAGES})


class TargetTests(unittest.TestCase):
    def test_a_page_of_the_same_repository_stays_relative(self):
        self.assertEqual(site().target("overpressure", "README.md", "docs/tool.md#the-app"), "docs/tool.md#the-app")
        self.assertEqual(site().target("phoenix", "docs/README.md", "../README.md"), "../README.md")
        self.assertEqual(site().target("phoenix", "docs/install.md", "#layout"), "#layout")

    def test_another_repositorys_page_becomes_relative(self):
        url = "https://github.com/overpressure/overpressure/blob/main/docs/adding-a-headset.md#the-headset-interface"
        self.assertEqual(
            site().target("phoenix", "docs/install.md", url),
            "../../overpressure/docs/adding-a-headset.md#the-headset-interface",
        )

    def test_what_the_site_has_not_leads_to_github(self):
        s = site()
        self.assertEqual(
            s.target("overpressure", "README.md", "LICENSE"),
            "https://github.com/overpressure/overpressure/blob/main/LICENSE",
        )
        self.assertEqual(
            s.target("overpressure", "README.md", "app"), "https://github.com/overpressure/overpressure/tree/main/app"
        )
        self.assertEqual(
            s.target("phoenix", "docs/install.md", "../tooling/install.py#L3"),
            "https://github.com/overpressure/phoenix/blob/main/tooling/install.py#L3",
        )
        self.assertEqual(
            s.target("phoenix", "docs/install.md", "../"), "https://github.com/overpressure/phoenix/tree/main"
        )
        url = "https://github.com/overpressure/phoenix/blob/main/CLAUDE.md"
        self.assertEqual(s.target("overpressure", "README.md", url), url)  # not a page of the site: as it is

    def test_an_image_is_copied_along(self):
        s = site()
        self.assertEqual(s.target("overpressure", "README.md", "docs/logo/a.svg"), "docs/logo/a.svg")
        self.assertEqual(s.images, {("overpressure", "docs/logo/a.svg")})

    def test_other_addresses_stay(self):
        for url in ("https://matrix.to/#/#overpressure:matrix.org", "mailto:a@example.invalid", "/abs", "#top"):
            self.assertEqual(site().target("overpressure", "README.md", url), url)


class RewriteTests(unittest.TestCase):
    def test_links_in_prose_html_and_references_but_not_in_code(self):
        text = "\n".join(  # noqa: FLY002  # one line per entry reads better
            [
                'See [`tool`](docs/tool.md) and [the license](LICENSE "Unlicense").',
                "Inline `[x](LICENSE)` stays.",
                '<img src="docs/logo/a.svg" alt=""> <a href="LICENSE">l</a>',
                "[ref]: LICENSE",
                "```sh",
                "[x](LICENSE)",
                "```",
            ]
        )
        out = site().rewrite("overpressure", "README.md", text).split("\n")
        blob = "https://github.com/overpressure/overpressure/blob/main/LICENSE"
        self.assertEqual(out[0], f'See [`tool`](docs/tool.md) and [the license]({blob} "Unlicense").')
        self.assertEqual(out[1], "Inline `[x](LICENSE)` stays.")
        self.assertEqual(out[2], f'<img src="docs/logo/a.svg" alt=""> <a href="{blob}">l</a>')
        self.assertEqual(out[3], f"[ref]: {blob}")
        self.assertEqual(out[5], "[x](LICENSE)")

    def test_alerts_become_admonitions(self):
        text = "> [!WARNING]\n> A beta.\n>\n> Keep the backup.\n\nNext."
        self.assertEqual(
            site().rewrite("overpressure", "README.md", text),
            '!!! warning "Warning"\n    A beta.\n\n    Keep the backup.\n\n\nNext.',
        )


class TitleTests(unittest.TestCase):
    def test_the_first_heading_markdown_or_html(self):
        self.assertEqual(links.title("intro\n# The `tool`\n## x", "f"), "The tool")
        self.assertEqual(links.title('<h1 align="center">overpressure</h1>', "f"), "overpressure")
        self.assertEqual(links.title("no heading", "f.md"), "f.md")

    def test_an_index_orders_the_documents(self):
        index = "| [install.md](install.md) | x |\n| [a.md](a.md#x), [install.md](install.md) | [web](https://x/y.md) |"
        self.assertEqual(links.linked_order(index), ["install.md", "a.md"])


if __name__ == "__main__":
    unittest.main()
