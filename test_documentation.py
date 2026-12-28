"""Check the local Markdown and HTML conventions used by these guides offline."""

from html import unescape
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
PAIRS = (
    ("README.md", "README.pl.md"),
    ("ROADMAP.md", "ROADMAP.pl.md"),
    ("docs/setup.md", "docs/setup.pl.md"),
    ("docs/http.md", "docs/http.pl.md"),
    ("docs/tools.md", "docs/tools.pl.md"),
    ("docs/recipes.md", "RAPORTY.md"),
)


def references(text):
    """Match the inline links, navigation and images used in this repository."""
    prose = re.sub(r"^```.*?^```", "", text, flags=re.MULTILINE | re.DOTALL)
    yield from re.findall(r"\]\(([^)\s]+)\)", prose)
    yield from re.findall(r'<(?:a|img)\b[^>]*?\b(?:src|href)="([^"]+)"', prose)


def heading_ids(text):
    for title in re.findall(r"^#{1,6} (.+)$", text, flags=re.MULTILINE):
        yield re.sub(r"[^\w -]", "", title.strip().lower()).replace(" ", "-")


class DocumentationTests(unittest.TestCase):
    def test_internal_links(self):
        for page in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")]:
            for ref in references(page.read_text(encoding="utf-8")):
                url = urlsplit(unescape(ref))
                if url.scheme or url.netloc:
                    continue
                target = (page.parent / unquote(url.path)).resolve() if url.path else page
                with self.subTest(page=page.name, link=ref):
                    self.assertTrue(target.is_relative_to(ROOT))
                    self.assertTrue(target.is_file())
                    if url.fragment:
                        self.assertIn(unquote(url.fragment), set(heading_ids(target.read_text(encoding="utf-8"))))

    def test_staging_checklist(self):
        template = (ROOT / "scripts/acceptance.md.in").read_text(encoding="utf-8")
        steps = []
        for line in template.splitlines():
            for ref in references(line):
                if not ref.startswith("@SOURCE@/"):
                    continue
                link = urlsplit(ref.removeprefix("@SOURCE@/"))
                with self.subTest(link=ref):
                    self.assertIn(link.fragment, set(heading_ids((ROOT / link.path).read_text(encoding="utf-8"))))
                if line.startswith("- [ ]"):
                    steps.append(link.fragment)
        self.assertIn("GATEWAY.md#clean-up-staging", template.split("## 1.")[0])
        self.assertEqual(steps, [
            "staging-acceptance", "staging-rotation-and-rollback", "compare-reads-on-the-bench",
            "clean-up-staging", "prepare-a-draft-release",
        ])

    def test_language_selector(self):
        for english, polish in PAIRS:
            for current, other, language in ((english, polish, "English"), (polish, english, "Polski")):
                with self.subTest(page=current):
                    path = ROOT / current
                    text = path.read_text(encoding="utf-8")
                    selector = text.split('<p align="center">', 1)[1].split("</p>", 1)[0]
                    self.assertIn(f"<strong>{language}</strong>", selector)
                    self.assertEqual([(path.parent / ref).resolve() for ref in references(selector)], [ROOT / other])

    def test_shared_header_images(self):
        def images(page):
            return re.findall(r'<img src="([^"]+)"', (ROOT / page).read_text(encoding="utf-8"))

        english, polish = PAIRS[0]
        sources = images(english)
        self.assertEqual(sources, images(polish))
        self.assertEqual(sources[0], "docs/assets/satel-integra.webp")
        self.assertTrue(any("ci.yml/badge.svg" in url for url in sources))
        self.assertTrue(any("/license/" in url for url in sources))
