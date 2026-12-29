"""Checks the shape of the repository: file lengths, the download, shared copies, the core list,
and that every test file is one that runs.

    python3 tools/structure.py            report every problem
    python3 tools/structure.py --shrink   lower the recorded lengths after a split

Code files may hold 1000 lines. Files that are still longer are recorded in
tools/oversized.txt with their length. They may shrink but never grow, no file
may be added to the first list, and an entry must go once its file is short enough.
"""

import argparse
import ast
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
sys.dont_write_bytecode = True

import download  # noqa: E402
from discover import NOT_RUN, source_files, strays  # noqa: E402
from fy_core_layout import generate_manifest  # noqa: E402

MAX_LINES = 1000
CODE = (
    *(".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".css", ".html", ".sh"),
    *(".c", ".h", ".cc", ".cpp", ".hpp", ".mm", ".m", ".rs", ".go", ".qml", ".glsl", ".comp"),
)
OVERSIZED = "tools/oversized.txt"
# Files that exist twice on purpose. Every path in a group must hold the same bytes.
SHARED_COPIES = ()


def is_code(root, name):
    if pathlib.PurePath(name).suffix:
        return name.endswith(CODE)
    with (root / name).open("rb") as file:  # A program without an extension says how to run it.
        return file.read(2) == b"#!"


def line_counts(root, files):
    code = [name for name in files if is_code(root, name)]
    return {name: len((root / name).read_bytes().splitlines()) for name in code}


def read_oversized(root, text=None):
    rows = ((root / OVERSIZED).read_text() if text is None else text).splitlines()
    return {name: int(lines) for lines, name in (row.split(None, 1) for row in rows)}


def write_oversized(root, allowed):
    rows = ["%d %s\n" % (lines, name) for name, lines in sorted(allowed.items())]
    (root / OVERSIZED).write_text("".join(rows))


def length_problems(counts, allowed):
    for name, lines in counts.items():
        limit = allowed.get(name, MAX_LINES)
        if lines > limit:
            yield "%s has %d lines; %d is the most it may have" % (name, lines, limit)
    for name in allowed:
        if counts.get(name, 0) <= MAX_LINES:
            yield "%s is no longer too long: run python3 tools/structure.py --shrink" % name


def excuse_problems(root, allowed):
    """The list may not be widened by hand. It is compared with how it was first committed."""
    added = ["log", "--diff-filter=A", "--format=%H", "--", OVERSIZED]
    commits = download.git(root, *added).decode().split() if has_commits(root) else []
    if not commits:
        return
    first = read_oversized(root, download.git(root, "show", commits[-1] + ":" + OVERSIZED).decode())
    for name, lines in allowed.items():
        if name not in first:
            yield "%s excuses %s, which was not in the first list" % (OVERSIZED, name)
        elif lines > first[name]:
            yield "%s allows %s more than when the list was made" % (OVERSIZED, name)


def has_commits(root):
    found = subprocess.run(
        ["git", "rev-parse", "-q", "--verify", "HEAD"], cwd=root, capture_output=True
    )
    return found.returncode == 0


def literal(tree, name):
    return next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == name
    )


def core_problems(root, files):
    """Every loader module must ship, and the shipped list must be current."""
    source = (root / "framey.py").read_bytes()
    if generate_manifest(source) != (root / "core-files.txt").read_bytes():
        yield "core-files.txt is out of date: run python3 tools/pack_core.py --write-manifest"
    tree = ast.parse(source)
    shipped = set(literal(tree, "MANIFEST"))
    for name in shipped - set(files):
        yield "MANIFEST names %s, which does not exist" % name
    window = ast.parse((root / "fy_frontend.py").read_bytes())
    for name in set(literal(window, "PANEL_JS")) - shipped:
        yield "PANEL_JS loads %s, which MANIFEST does not ship" % name
    for name in files:
        if (
            name.startswith(("fy_", "fy-"))
            and name.endswith((".py", ".js"))
            and name not in shipped
        ):
            yield "MANIFEST does not ship the module %s" % name


def copy_problems(root, groups):
    for group in groups:
        if len({(root / name).read_bytes() for name in group}) != 1:
            yield "these copies must be identical: " + ", ".join(group)


def download_problems(root, files):
    names = download.entries(download.zip_of(root))
    for name in (root / "core-files.txt").read_text().splitlines()[1:]:
        if name in files and name not in names:
            yield "the download has no %s, which Framey needs: see .gitattributes" % name


def test_problems(root, files, not_run):
    for name in strays(root):
        yield "%s looks like a test but nothing runs it: see tools/discover.py" % name
    for name in not_run:
        if name not in files:
            yield "%s no longer exists: remove it from NOT_RUN in tools/discover.py" % name


def problems(root=ROOT, not_run=NOT_RUN):
    files = source_files(root)
    yield from download_problems(root, files)
    allowed = read_oversized(root)
    yield from excuse_problems(root, allowed)
    yield from length_problems(line_counts(root, files), allowed)
    yield from core_problems(root, files)
    yield from test_problems(root, files, not_run)
    yield from copy_problems(root, SHARED_COPIES)


def shrink(root=ROOT):
    counts = line_counts(root, source_files(root))
    allowed = {
        name: min(lines, counts[name])
        for name, lines in read_oversized(root).items()
        if counts.get(name, 0) > MAX_LINES
    }
    write_oversized(root, allowed)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--shrink", action="store_true")
    if parser.parse_args().shrink:
        shrink()
    found = sorted(problems())
    for problem in found:
        print("ERROR: " + problem)
    print(
        "The download has %d files and folders; version 1.0.2 refuses more than %d. "
        "%d code files are still too long."
        % (
            len(download.entries(download.zip_of(ROOT))),
            download.REFUSED_ABOVE,
            len(read_oversized(ROOT)),
        )
    )
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
