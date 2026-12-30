"""No link in the guides, the forms or the window may lead nowhere: files, headings, and pages of our own project."""

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORMS = ROOT / ".github" / "ISSUE_TEMPLATE"
LINK = re.compile(r"\]\(([^)\s]+)\)")
OURS = re.compile(r"https://github\.com/chaosfox26/framey/(?:blob|tree)/(main|experimental)/([^\s)\"'`#]+)(?:#([\w-]+))?")
FORM = re.compile(r"https://github\.com/chaosfox26/framey/issues/new\?template=([\w.-]+)")
FENCE = re.compile(r"^ {0,3}```.*?^ {0,3}```", re.S | re.M)


def headings(text):
    """The names that GitHub gives to the headings of a page."""
    found = set()
    for line in FENCE.sub("", text).splitlines():
        if re.match(r"#{1,6} ", line):
            words = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", line.lstrip("#").strip()).lower()
            name = re.sub(r"[^\w\- ]", "", words).replace(" ", "-")
            number = next(n for n in range(99) if (name if not n else "%s-%d" % (name, n)) not in found)
            found.add(name if not number else "%s-%d" % (name, number))
    return found


def dead(page, text, root=ROOT):
    """[link] for each one on this page that leads nowhere."""
    wrong = []

    def look(link, file, heading):
        if not file.exists() or heading and heading not in headings(file.read_text(encoding="utf-8")):
            wrong.append(link)

    guide = page.suffix == ".md"  # In code, [x](y) is no link.
    for link in LINK.findall(FENCE.sub("", text)) if guide else ():
        if not re.match(r"[a-z][a-z+.-]*:", link):
            name, _, heading = link.partition("#")
            look(link, (page.parent / name).resolve() if name else page, heading)
    for found in OURS.finditer(text):
        look(found[0], root / found[2].rstrip(".,"), found[3])
    for found in FORM.finditer(text):
        look(found[0], root / ".github" / "ISSUE_TEMPLATE" / found[1], None)
    return wrong


def pages():
    listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True)
    names = [ROOT / name for name in listed.stdout.splitlines()]
    shown = [p for p in names if p.suffix in (".md", ".yml") and "tests" not in p.relative_to(ROOT).parts]
    return shown + [p for p in names if p.parent == ROOT and p.suffix in (".py", ".js")]


class Links(unittest.TestCase):
    def test_no_link_leads_nowhere(self):
        found = {}
        for page in pages():
            wrong = dead(page, page.read_text(encoding="utf-8", errors="replace")) if page.is_file() else []
            if wrong:
                found[page.relative_to(ROOT).as_posix()] = wrong
        self.assertEqual(found, {})

    def test_the_check_sees_each_kind(self):
        page = ROOT / "docs" / "made-up.md"
        ours = "https://github.com/chaosfox26/framey/"
        good = ("plugins.md", "plugins.md#companions", "../README.md", "https://example.test/x", ours + "blob/main/docs/plugins.md#companions")
        bad = ("no-such.md", "plugins.md#no-such", "#no-such", ours + "blob/main/no-such.md", ours + "issues/new?template=no-such.yml")
        page_text = "# Made up\n"
        for link in good:
            self.assertEqual(dead(page, "[x](%s)" % link), [], link)
        for link in bad:
            with self.subTest(link=link):
                target = ROOT / "docs" / "using.md" if link.startswith("#") else page
                self.assertEqual(dead(target, page_text + "[x](%s)" % link), [link])
        self.assertEqual(dead(page, "```\n[x](no-such.md)\n```\n"), [])


if __name__ == "__main__":
    unittest.main()
