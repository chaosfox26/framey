"""Checks that CODE_MAP.md and API_MAP.md match the code, and says which rows are missing.

    python3 tools/maps.py            say what is missing, gone or out of date
    python3 tools/maps.py --write    add missing rows, drop gone ones, refresh the lists

People write what each file and call is for; this tool keeps their words. It never starts
Framey. It runs only the three files that hold Framey's tables, and reads all others.
"""

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

TODO = "**Nobody has described this yet.**"
NEW = "## New files"
CODE = {".py", ".pyi", ".js", ".mjs", ".ts", ".sh"}
# Made by tools, wherever they are.
MADE = {"node_modules", "__pycache__"}
# In the top folder: tests are described by their own names; the rest is made by tools, or a
# person's own plugins.
TOP_NOT_LISTED = {
    "starters",
    "tests",
    "plugins",
    "store",
    "dist",
    "test-results",
    "playwright-report",
}
FILE_CELL = re.compile(r"`([\w./-]+\.(?:pyi?|m?js|ts|sh))`")
CALL_CELL = re.compile(r"`(?:await )?([\w.]*\w).*`")
DATA_TITLE = ["What", "Owner", "Where"]
CODE_SPAN = re.compile(r"`([^`\n]+)`")
FILE_NAME = re.compile(r"(?<![\w./*<>~-])[\w./-]+\.(?:pyi?|m?js|ts|sh)(?![\w.])")
COMMAND = re.compile(r"`python3 [\w./-]+\.py([^`\n]*)`")
LINK = re.compile(r"\]\((?!https?:)([^)#\s]*)(?:#([^)\s]+))?\)")
READ_TABLES = """
import json, sys
sys.path.insert(0, ".")
import fy_access, fy_calls, fy_names
from types import SimpleNamespace as Pretend

# Asks the real rule for every call, as Framey's own page, as a plugin and as a stranger.
host = Pretend(CORE_TOK="framey", TOKS={"plugin": "lamp"}, enabled=lambda pid: pid == "lamp")
host.use = lambda name: host

def may_ask(call):
    who = [
        name
        for name, token in (("Framey", "framey"), ("plugins", "plugin"), ("anyone", "wrong"))
        if fy_access.authorize(host, {"method": call, "t": token})[0]
    ]
    unsigned = fy_access.authorize(host, {"method": call})[0]
    return "anyone" if unsigned or "anyone" in who else ", ".join(who) or "nobody"

jobs = {call: fy_names.LENT.get(job, "framey") for call, job in fy_calls.JOBS.items()}
here = dict.fromkeys(fy_calls.HERE, "fy_calls")
owner = {**here, **jobs, **fy_calls.OWNER}
print(json.dumps([owner, {call: may_ask(call) for call in owner}, fy_names.LENT]))
"""


class Tables:
    """What Framey itself says: who answers and who may ask each call, and who lends each name."""

    def __init__(self, root):
        done = subprocess.run(
            [sys.executable, "-I", "-B", "-c", READ_TABLES],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode:
            raise SystemExit("Framey no longer has the tables this tool reads:\n" + done.stderr)
        self.owner, self.may_ask, self.lent = json.loads(done.stdout)
        self.panel = panel_scripts(root)


def panel_scripts(root):
    for node in parse(root / "fy_frontend.py").body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "PANEL_JS":
            return ast.literal_eval(node.value)
    raise SystemExit("fy_frontend.py no longer has the list PANEL_JS")


def parse(path):
    try:
        return ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError as error:
        said = "%s, line %s, cannot be read as Python. Is a join still unfinished?"
        raise SystemExit(said % (path.name, error.lineno)) from None


def left_out(folder, top):
    """Folders without a row on the map. A module's own tests are left out like Framey's."""
    name = folder.name
    if top and (name in TOP_NOT_LISTED or (name.startswith(".") and name != ".github")):
        return True
    return name in MADE or (name == "tests" and folder.parent.parent.name == "modules")


def code_files(root):
    found = []
    for folder, inside, names in os.walk(root):
        top = Path(folder) == root
        inside[:] = [name for name in inside if not left_out(Path(folder, name), top)]
        found += [Path(folder, name) for name in names if Path(name).suffix in CODE]
    return sorted(path.relative_to(root).as_posix() for path in found)


# The code map: one row for each file.


def python_uses(path, lent):
    """Framey modules that a file imports, loads with use(), or reaches through the host."""
    names = set()
    for node in ast.walk(parse(path)):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level:
            beside = [node.module] if node.module else [a.name for a in node.names]
            names |= {"%s/%s" % (path.parent.name, n) for n in beside}
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
        elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            called = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if called in ("use", "import_module"):
                names.add(str(node.args[0].value))
        elif isinstance(node, ast.Attribute) and node.attr in lent:
            holder = getattr(node.value, "attr", getattr(node.value, "id", ""))
            if holder.strip("_") == "host":
                names.add(lent[node.attr])
    return {n for n in names if n.startswith("fy_") or "/" in n} - {path.stem}


def uses(root, name, tables):
    if name in tables.panel:
        return "panel"
    if name.endswith(".py"):
        found = python_uses(root / name, tables.lent)
        if name == "fy_calls.py":
            found |= set(tables.owner.values()) - {"fy_calls"}
        return ", ".join("`%s`" % n for n in sorted(found)) or "-"
    if name.endswith(".js") and "/" not in name:
        loaded = (p.read_text(encoding="utf-8") for p in root.glob("fy_*.py"))
        if any('"%s"' % name in text for text in loaded):
            return "loaded on its own"
    return "-"


def first_words(path):
    """A new file's own opening sentence, if it has one, is its first description."""
    text = path.read_text(encoding="utf-8")
    if path.suffix in (".py", ".pyi"):
        said = ast.get_docstring(ast.parse(text)) or ""
    elif path.suffix == ".sh":
        said = "\n".join(re.findall(r"^# (.*)$", text.split("\n\n")[0], re.M))
    else:
        comment = re.match(r"\s*/\*+\s*(.*?)\s*\*/", text, re.S)
        said = re.sub(r"\n\s*\* ?", "\n", comment[1]) if comment else ""
    said = " ".join(said.split("\n\n")[0].split()).replace("|", "/")
    return re.split(r"(?<=[.!?]) ", said, maxsplit=1)[0] or TODO


def cells(line):
    """The cells of a table row. A bar inside a cell is written as \\| there."""
    if not line.startswith("|"):
        return []
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]]


def sentence(row, after):
    """What a person wrote in the second cell, and what is wrong with it. `after` cells follow."""
    parts = row[1 : max(len(row) - after, 2)]
    said = r" \| ".join(parts)
    if not said or TODO in said:
        return TODO, "needs a sentence"
    return said, 'has a "|" in its sentence' if len(parts) > 1 else ""


def refresh_code_map(root, text, tables):
    files, seen, notes, out = code_files(root), set(), [], []
    new = data = False
    kept = set()
    for line in text.splitlines():
        row = cells(line)
        name = FILE_CELL.fullmatch(row[0]) if row else None
        new = line == NEW or (new and not line.startswith("## "))
        data = bool(row) and (data or row == DATA_TITLE)
        if name and name[1] not in files:
            notes.append("CODE_MAP.md: %s is gone from the code" % name[1])
            continue
        if name:
            if name[1] in seen:
                notes.append("CODE_MAP.md: %s has two rows" % name[1])
            seen.add(name[1])
            said, wrong = sentence(row, 1)
            if wrong:
                wrong += " about its job" if said == TODO else ""
                notes.append("CODE_MAP.md: %s %s" % (name[1], wrong))
            if new:
                notes.append('CODE_MAP.md: move %s from "New files" to its section' % name[1])
            line = "| `%s` | %s | %s |" % (name[1], said, uses(root, name[1], tables))
        elif data and row != DATA_TITLE and not row[0].startswith("---"):
            notes += check_data(root, row, kept)
        out.append(line)
    missing = [f for f in files if f not in seen]
    if missing:
        notes += ["CODE_MAP.md: %s is missing" % f for f in missing]
        if NEW not in out:
            out += ["", NEW, "", "Move each row to its section, then delete this heading.", ""]
            out += ["| File | Job | Uses |", "|---|---|---|"]
        start = out.index(NEW)
        at = next(i for i in range(start, len(out)) if out[i].startswith("|---"))
        while at + 1 < len(out) and out[at + 1].startswith("|"):
            at += 1
        out[at + 1 : at + 1] = [
            "| `%s` | %s | %s |" % (f, first_words(root / f), uses(root, f, tables))
            for f in missing
        ]
    return "\n".join(out) + "\n", notes


def check_data(root, row, kept):
    """A row about saved data: one file owns it, and names it."""
    what, owner = row[0], FILE_CELL.fullmatch(row[1]) if len(row) == 3 else None
    if not owner:
        return ['CODE_MAP.md: "%s" needs exactly one owner' % what]
    twice = ['CODE_MAP.md: "%s" has two rows' % what] if row[2] in kept else []
    kept.add(row[2])
    path = root / owner[1]
    if not path.is_file():
        return [*twice, "CODE_MAP.md: %s owns data but is gone from the code" % owner[1]]
    source = path.read_text(encoding="utf-8")
    names = [n.rstrip("/").rsplit("/", 1)[-1] for n in CODE_SPAN.findall(row[2])]
    lost = [n for n in names if n not in source]
    return twice + ["CODE_MAP.md: %s never mentions %s" % (owner[1], n) for n in lost]


# The API map: one row for each call.


def split_top(text, mark):
    """Split at a mark that is not inside brackets."""
    depth, parts = 0, [""]
    for char in text.replace("=>", "\0"):
        depth += (char in "<{([") - (char in ">})]")
        if char == mark and depth == 0:
            parts.append("")
        else:
            parts[-1] += char
    return [" ".join(p.replace("\0", "=>").split()) for p in parts if p.strip()]


def members(text, interface):
    body, depth = text.split("interface %s {" % interface, 1)[1], 0
    for at, char in enumerate(body):
        depth += (char == "{") - (char == "}")
        if depth < 0:
            return [m.removeprefix("readonly ") for m in split_top(body[:at], ";")]
    raise SystemExit("types/framey.d.ts: %s has no end" % interface)


def page_form(member):
    """`call<T>(method: string, arg?: unknown): Reply` becomes ("call", "call(method, arg?)")."""
    name = re.match(r"\w+", member)[0]
    rest = member[len(name) :].lstrip("?")
    if rest.startswith("<"):
        rest = rest[rest.index(">(") + 1 :]
    if not rest.startswith("("):
        return name, name
    depth = 0
    for at, char in enumerate(rest):
        depth += (char == "(") - (char == ")")
        if depth == 0:
            break
    given = [part.split(":")[0].strip() for part in split_top(rest[1:at], ",")]
    return name, "%s(%s)" % (name, ", ".join(given))


def page_calls(root):
    """The members of FrameyApi, with groups such as api.ui opened up."""
    text = (root / "types/framey.d.ts").read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    found = {}
    for member in members(text, "FrameyApi"):
        group = re.fullmatch(r"(\w+): (Framey\w+)", member)
        if group and "interface %s {" % group[2] in text:
            for inner in members(text, group[2]):
                name, form = page_form(inner)
                found["%s.%s" % (group[1], name)] = "%s.%s" % (group[1], form)
        else:
            name, form = page_form(member)
            found[name] = form
    return found


def python_form(node, name):
    spec = node.args
    need = len(spec.args) - len(spec.defaults)
    given = [a.arg + "?" * (i >= need) for i, a in enumerate(spec.args) if a.arg != "self"]
    given += ["*" + spec.vararg.arg] if spec.vararg else ["*"] if spec.kwonlyargs else []
    given += [a.arg + "?" * bool(d) for a, d in zip(spec.kwonlyargs, spec.kw_defaults, strict=True)]
    lead = "await " if isinstance(node, ast.AsyncFunctionDef) else ""
    return "%s%s(%s)" % (lead, name, ", ".join(given))


def backend_calls(root):
    tree, found = parse(root / "types/framey_api.pyi"), {}
    classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    for node in tree.body:
        if isinstance(node, functions):
            found[node.name] = python_form(node, node.name)
        elif isinstance(node, ast.AnnAssign):
            name, kind = node.target.id, ast.unparse(node.annotation)
            for member in classes[kind].body if kind in classes else ():
                if isinstance(member, functions):
                    full = "%s.%s" % (name, member.name)
                    found[full] = python_form(member, full)
                elif isinstance(member, ast.AnnAssign):
                    full = "%s.%s" % (name, member.target.id)
                    found[full] = full
            if kind not in classes:
                found[name] = name
    return found


def refresh_calls(text, block, title, forms, ending=lambda name: ""):
    """Rewrite the table between two markers, and say which rows were missing or gone."""
    found = re.search(r"(<!-- maps:%s -->\n)(.*?)(<!-- /maps -->)" % block, text, re.S)
    if not found:
        raise SystemExit("API_MAP.md lost its maps:%s block" % block)
    told, notes, after = {}, [], title.count("|") - 3
    for row in map(cells, found[2].splitlines()):
        call = CALL_CELL.fullmatch(row[0]) if row else None
        if call and row[0] != cells(title)[0]:
            if call[1] in told:
                notes.append("API_MAP.md: %s has two rows (%s)" % (call[1], block))
            told.setdefault(call[1], sentence(row, after))
    rows = [title, "|" + "---|" * (title.count("|") - 1)]
    for name, form in forms.items():
        if name not in told:
            notes.append("API_MAP.md: %s is missing (%s)" % (name, block))
        said, wrong = told.get(name, (TODO, ""))
        if wrong:
            notes.append("API_MAP.md: %s %s (%s)" % (name, wrong, block))
        rows.append("| `%s` | %s |%s" % (form, said, ending(name)))
    notes += [
        "API_MAP.md: %s is gone from the code (%s)" % (name, block)
        for name in told
        if name not in forms
    ]
    return text[: found.end(1)] + "\n".join(rows) + "\n" + text[found.start(3) :], notes


def refresh_api_map(root, text, tables):
    page, backend = page_calls(root), backend_calls(root)
    text, notes = refresh_calls(text, "page", "| `api.` | What it does |", page)
    text, more = refresh_calls(text, "backend", "| `fy.` | What it does |", backend)
    notes += more
    asked = sorted(tables.owner, key=lambda call: (tables.owner[call], call))

    def ending(call):
        return " `%s` | %s |" % (tables.owner[call], tables.may_ask[call])

    title = "| Request | What it does | Answered by | Who may ask |"
    text, more = refresh_calls(text, "methods", title, {n: n for n in asked}, ending)
    notes += more
    kinds = [
        n.name for n in parse(root / "types/framey_api.pyi").body if isinstance(n, ast.ClassDef)
    ]
    for lead, known in (("api", page), ("fy", [*backend, *kinds])):
        for name in sorted(set(re.findall(r"`%s\.([\w.]+)" % lead, text))):
            if not any(name == k or k.startswith(name + ".") for k in known):
                notes.append("API_MAP.md: it names %s.%s, which is gone" % (lead, name))
    return text, notes


def gone_names(root, page, text):
    """Files named in the words around the tables. A name without a folder may be anywhere."""
    files = code_files(root)
    known = {*files, *(f.rsplit("/", 1)[-1] for f in files)}
    rows = (line for line in text.splitlines() if not FILE_CELL.fullmatch((cells(line) or [""])[0]))
    words = "\n".join(rows)
    named = {name for span in CODE_SPAN.findall(words) for name in FILE_NAME.findall(span)}
    gone = sorted(name for name in named - known if not (root / name).exists())
    return ["%s: it names %s, which is gone" % (page, name) for name in gone]


def headings(text):
    """The names that links use for the headings of a page."""
    titles = re.findall(r"^#+ (.+)$", text, re.M)
    return {re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-") for title in titles}


def dead_ends(root, page, text):
    """Links that lead nowhere, and commands with an option that no program of ours has."""
    notes = []
    for name, heading in LINK.findall(text):
        target = root / (name or page)
        there = target.exists()
        if there and heading:
            there = heading in headings(target.read_text(encoding="utf-8"))
        if not there:
            link = name + "#" * bool(heading) + heading
            notes.append("%s: its link %s leads nowhere" % (page, link))
    options = {o for words in COMMAND.findall(text) for o in re.findall(r"--[a-z][\w-]*", words)}
    for name in code_files(root) if options else ():
        source = (root / name).read_text(encoding="utf-8")
        options = {option for option in options if '"%s"' % option not in source}
    return notes + ["%s: no program has the option %s" % (page, o) for o in sorted(options)]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check or refresh the two code maps.")
    parser.add_argument("--write", action="store_true", help="update the maps, then check them")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    options = parser.parse_args(argv)
    root, tables = options.root, Tables(options.root)
    notes = []
    for page, refresh in (("CODE_MAP.md", refresh_code_map), ("API_MAP.md", refresh_api_map)):
        path = root / page
        old = path.read_text(encoding="utf-8")
        new, found = refresh(root, old, tables)
        if options.write:
            path.write_text(new, encoding="utf-8")
            old = new
            found = refresh(root, new, tables)[1]
        if old != new and not found:
            found = [page + ": a list is out of date"]
        notes += found + gone_names(root, page, new) + dead_ends(root, page, new)
    if not notes:
        print("Maps are up to date.")
        return 0
    print("\n".join(notes))
    print(
        "%d to fix. `python3 tools/maps.py --write` does what it can; the words are yours."
        % len(notes)
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
