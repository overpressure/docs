# SPDX-License-Identifier: Unlicense
"""The content and the navigation the build writes from the repositories, without Zensical or the network."""

from __future__ import annotations

import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from docsite import build

FILES = {
    "overpressure": {
        "README.md": b'<h1 align="center">overpressure</h1>\n\nSee [the PICO 4](https://github.com/overpressure/phoenix/blob/main/README.md).\n',
        "docs/tool.md": b"# The tool\n\n[License](../LICENSE)\n",
        "docs/runtime.md": b"# Runtime\n",
        "docs/adding-a-headset.md": b"# Adding a headset\n",
        "docs/reference/headset-readme-template.md": b"# {{Headset name}}\n",
        "docs/api.md": b"# API\n",
        "docs/releasing.md": b"# Releasing\n",
        "CONTRIBUTING.md": b"# Contributing\n",
        "SECURITY.md": b"# Security\n",
        "THIRD-PARTY.md": b"# Third party\n",
        "CLAUDE.md": b"# Not in the site\n",
    },
    "phoenix": {
        "README.md": b"# PICO 4\n",
        "docs/README.md": (
            b"# Documents\n\nSee also [zeta.md](zeta.md), in prose: not an entry.\n\n"
            b"| [install.md](install.md) | x |\n| [kernel.md](kernel.md) | y |\n| [up](../README.md) | outside |\n"
        ),
        "docs/kernel.md": b"# Kernel\n",
        "docs/install.md": b"# Install\n",
        "docs/zeta.md": b"# Also here\n",
        "docs/alpha.md": b"# Zulu last by title\n",
        "THIRD-PARTY.md": b"# Third party\n",
    },
    "hollywood": {
        "README.md": b"# Meta Quest 2\n",
        "docs/README.md": b"# Documents\n\n| [Develop](develop/) | releasing |\n",
        "docs/develop/README.md": b"# Develop\n\n| [releasing.md](releasing.md) | x |\n",
        "docs/develop/releasing.md": b"# Releasing\n",
    },
    "packages": {"README.md": b"# Packages\n", "THIRD-PARTY.md": b"# Third party\n"},
}


def read(name: str) -> build.Snapshot:
    """Return the fake repository @p name."""
    files = FILES[name]
    return build.Snapshot(name, f"{name}-commit", files, frozenset({*files, "LICENSE"}))


class AssembleTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root / "home").mkdir()
        (root / "home" / "index.md").write_text("# Home\n", encoding="utf-8")
        for name, value in (("CONTENT", root / "content"), ("HOME", root / "home"), ("CONFIG", root / "zensical.toml")):
            self.enterContext(patch.object(build, name, value))
        self.root = root

    def test_pages_navigation_and_links(self):
        self.assertEqual(build.main([], read=read, build=False), 0)
        content = self.root / "content"
        self.assertTrue((content / "index.md").is_file())
        self.assertFalse((content / "overpressure" / "CLAUDE.md").exists())
        readme = (content / "overpressure" / "README.md").read_text(encoding="utf-8")
        self.assertIn("[the PICO 4](../phoenix/README.md)", readme)
        tool = (content / "overpressure" / "docs" / "tool.md").read_text(encoding="utf-8")
        self.assertIn("(https://github.com/overpressure/overpressure/blob/main/LICENSE)", tool)
        nav = tomllib.loads((self.root / "zensical.toml").read_text(encoding="utf-8"))["project"]["nav"]
        self.assertEqual(nav[0], {"Home": "index.md"})
        overpressure = nav[1]["overpressure"]
        self.assertEqual(overpressure[0], {"overpressure": "overpressure/README.md"})
        template = {"Headset README template": "overpressure/docs/reference/headset-readme-template.md"}
        self.assertIn(template, overpressure)
        phoenix = [next(iter(entry.values())) for entry in nav[2]["PICO 4"]]
        self.assertEqual(
            phoenix,
            [
                "phoenix/README.md",
                "phoenix/docs/README.md",
                "phoenix/docs/install.md",
                "phoenix/docs/kernel.md",
                "phoenix/docs/zeta.md",
                "phoenix/THIRD-PARTY.md",
                "phoenix/docs/alpha.md",
            ],
        )

    def test_a_folder_index_becomes_a_section(self):
        self.assertEqual(build.main([], read=read, build=False), 0)
        nav = tomllib.loads((self.root / "zensical.toml").read_text(encoding="utf-8"))["project"]["nav"]
        self.assertEqual(
            nav[3]["Meta Quest 2"],
            [
                {"Meta Quest 2": "hollywood/README.md"},
                {"Documents": "hollywood/docs/README.md"},
                {
                    "Develop": [
                        {"Develop": "hollywood/docs/develop/README.md"},
                        {"Releasing": "hollywood/docs/develop/releasing.md"},
                    ]
                },
            ],
        )

    def test_globs_stay_in_their_folder_unless_double_starred(self):
        self.assertTrue(build.matches("docs/a.md", "docs/*.md"))
        self.assertFalse(build.matches("docs/sub/a.md", "docs/*.md"))
        self.assertFalse(build.matches("x/docs/a.md", "docs/*.md"))
        self.assertTrue(build.matches("docs/a.md", "docs/**/*.md"))
        self.assertTrue(build.matches("docs/use/deep/a.md", "docs/**/*.md"))
        self.assertFalse(build.matches("src/a.md", "docs/**/*.md"))


if __name__ == "__main__":
    unittest.main()
