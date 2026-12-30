"""Finds words a person can read that are written in the code instead of Framey's one list, fy-strings-en.js.

By hand, from the repository: python3 tests/loose_words.py [--show FILE] [--write]
It reads text only and runs nothing. It judges by the shape of a text and by what stands before it,
so it is a good guess: a single small word such as "stale" is missed, and a rare technical one is counted.
"""

import ast
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
LISTS = ("fy-strings-en.js", "fy-words-home.js")
KNOWN = "tests/loose-words.json"


class Token(NamedTuple):
    kind: str
    text: str
    line: int


# ---- JavaScript ----

JS = re.compile(
    r"""(?P<space>\s+|//[^\n]*|/\*.*?\*/)
    |(?P<str>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')
    |(?P<name>[A-Za-z_$][\w$]*)
    |(?P<num>\d[\w.]*)
    |(?P<mark>===|!==|==|!=|=>|&&|\|\||\?\?|[^\s\w])""",
    re.S | re.X,
)
REGEX = re.compile(r"/(?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/[a-z]*")
CHUNK = re.compile(r"(?:[^`\\$]|\\.|\$(?!\{))*", re.S)
BEFORE_REGEX = {"return", "typeof", "case", "in", "of", "delete", "void", "throw", "else", "do"}
ESCAPE = re.compile(r"\\(?:u\{([0-9a-fA-F]+)\}|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|(.))", re.S)


def _plain(raw):
    def one(m):
        code = m[1] or m[2] or m[3]
        return chr(int(code, 16)) if code else {"n": "\n", "r": "\r", "t": "\t"}.get(m[4], m[4])

    return ESCAPE.sub(one, raw)


def js_tokens(source):
    """The strings, names and marks of a script. A template gives one "str" for each written piece."""
    out, at, depth, line = [], 0, [], 1

    def put(kind, text, length):
        nonlocal at, line
        if kind != "space":
            out.append(Token(kind, text, line))
        line += source.count("\n", at, at + length)
        at += length

    def template():
        """From just behind ` or } to the next ${ or `."""
        found = CHUNK.match(source, at)
        size = found.end() - at
        put("str", _plain(found[0]), size)
        if source.startswith("${", at):
            depth.append(0)
            put("mark", "${", 2)
        else:
            put("mark", "`", 1)

    while at < len(source):
        char = source[at]
        if char == "`":
            put("mark", "`", 1)
            template()
            continue
        if char == "}" and depth and depth[-1] == 0:
            depth.pop()
            put("mark", "}", 1)
            template()
            continue
        if char == "/" and source[at + 1 : at + 2] not in ("/", "*"):
            last = out[-1] if out else Token("mark", "(", 0)
            value = last.kind in ("str", "num") or (
                last.text in (")", "]", "}")
                if last.kind == "mark"
                else last.text not in BEFORE_REGEX
            )
            found = None if value else REGEX.match(source, at)
            if found:
                put("regex", found[0], len(found[0]))
                continue
        if depth and char in "{}":
            depth[-1] += 1 if char == "{" else -1
        found = JS.match(source, at)
        if not found:
            raise ValueError("cannot read line %d" % line)
        text = found[0]
        put(found.lastgroup, _plain(text[1:-1]) if found.lastgroup == "str" else text, len(text))
    return out


# ---- What is a word for a person? ----

WORD = re.compile(r"[A-Za-z][a-z']+")
CSS = re.compile(
    r",sans-serif$|(^|[;{])\s*-{0,2}[a-z][a-z-]*\s*:\s*[^\s;][^;]*(;|$|\})|^[^A-Z;]*:[^A-Z;]*;[^A-Z]*$"
    r"|\d(px|em|vw|vh|deg|ms|fr)\b|\bpadding-box\b|\blinear$"
)
CODE = re.compile(
    r"^[.#\[@<*:]|[{}<>=]|\w\(\w*\)|https?://\S+$|^[a-z]+/[a-z0-9.+*-]+$|^[~/][\w./-]*$"
    r"|^[A-Z]?[a-z]+[A-Z]\w*$|^use strict$|^[mM][\d. -]|^[0-9a-f]{12} |^[A-Z_]+=|^[\w ]*[a-z]_[a-z][\w ]*$",
    re.M,
)
HOLE = re.compile(r"\{[A-Za-z0-9_]{1,32}\}|%(?:\(\w+\))?[sdrg]")
NAMES = {"Framey", "Decky", "Steam", "SteamOS", "SteamVR", "GitHub", "Linux"}
KEYS = set(
    "Enter Escape Esc Tab Home End Shift Control Alt Meta Backspace Delete Insert Space Spacebar PageUp PageDown "
    "ArrowUp ArrowDown ArrowLeft ArrowRight Error TypeError RangeError AbortError TimeoutError SyntaxError Object "
    "Array Function Map Set Promise String Number Boolean Date Symbol BUTTON INPUT Accept Authorization".split()
)
COMPARED = {"===", "!==", "==", "!="}
NOT_SHOWN = {
    "diagnose",
    "diagnostic",
    "querySelector",
    "querySelectorAll",
    "closest",
    "matches",
    "warn",
    "debug",
    "log",
}
NOT_SHOWN |= {
    "addEventListener",
    "removeEventListener",
    "getElementById",
    "createElement",
    "require",
    "error",
}


def reads_as_words(text):
    """Sentences, parts of sentences, and single words with a capital letter."""
    text = HOLE.sub("", text).strip()
    if (
        text in KEYS
        or text in NAMES
        or CODE.search(text)
        or CSS.search(text)
        or not WORD.search(text)
    ):
        return False
    words = re.findall(r"[A-Za-z][A-Za-z']*", text)
    if len(words) > 1:
        return " " in text and not re.fullmatch(r"[a-z0-9_ -]*(-[a-z0-9_]+)[a-z0-9_ -]*", text)
    return bool(re.fullmatch(r"[^\w]*[A-Z][a-z']+[^\w]*", text))


def js_words(source):
    """[(line, text)] of the loose words in a script, and the same for the texts of thrown errors."""
    tokens = js_tokens(source)
    shown, thrown = [], []
    for i, token in enumerate(tokens):
        if token.kind != "str" or not reads_as_words(token.text):
            continue
        before = [t.text if t.kind != "str" else '"' for t in tokens[max(0, i - 3) : i]]
        after = tokens[i + 1].text if i + 1 < len(tokens) else ""
        if before[-1:] and (before[-1] in COMPARED or before[-1] == "case") or after in COMPARED:
            continue
        if before[-1:] == ["("] and before[-2:-1] and before[-2] in NOT_SHOWN:
            continue
        error = before[-1:] == ["("] and before[-2].endswith("Error") if len(before) > 1 else False
        error = error or before[-2:] == ["error", ":"] and token.text[0].islower()
        (thrown if error else shown).append((token.line, token.text))
    return shown, thrown


# ---- Python ----

QUIET = {
    "log",
    "debug",
    "print",
    "compile",
    "add_argument",
    "getattr",
    "setattr",
    "hasattr",
    "startswith",
    "endswith",
}
QUIET |= {
    "split",
    "replace",
    "strip",
    "encode",
    "partition",
    "execute",
    "run",
    "Popen",
    "open",
    "warning",
    "info",
}


def _called(node):
    return getattr(node, "attr", None) or getattr(node, "id", "")


def py_words(source):
    """The same two lists for a Python file: answers and constants, then the texts of raised errors."""
    shown, thrown = [], []

    def look(node, raised):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            first = node.body[0] if node.body else None
            skip = (
                first
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                else None
            )
            for child in ast.iter_child_nodes(node):
                if child is not skip:
                    look(child, raised)
            return
        if (
            isinstance(node, ast.Call)
            and _called(node.func) in QUIET
            or isinstance(node, ast.Compare)
        ):
            return
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str) and reads_as_words(node.value):
                (thrown if raised else shown).append((node.lineno, node.value))
            return
        for child in ast.iter_child_nodes(node):
            look(child, raised or isinstance(node, ast.Raise))

    look(ast.parse(source), False)
    return shown, thrown


# ---- The whole of Framey ----


def files():
    """What people get to see: the window, the service, Decky support and Fan Control. No examples, tests or tools."""
    found = [
        *ROOT.glob("*.js"),
        *ROOT.glob("fy_*.py"),
        ROOT / "framey.py",
        *ROOT.glob("modules/fan/*.*"),
    ]
    found += (ROOT / "inside_steam").glob("*.*")
    found += (ROOT / "decky_runtime").rglob("*.*")
    names = {p.relative_to(ROOT).as_posix() for p in found if p.suffix in (".js", ".py")}
    return sorted(names - set(LISTS))


def words(name):
    read = py_words if name.endswith(".py") else js_words
    return read((ROOT / name).read_text(encoding="utf-8"))


def listed():
    """{key: English} from the one list, which stands in two files."""
    tokens = [t for name in LISTS for t in js_tokens((ROOT / name).read_text(encoding="utf-8"))]
    pairs = zip(tokens, tokens[1:], tokens[2:])
    return {a.text: c.text for a, b, c in pairs if a.kind == c.kind == "str" and b.text == ":"}


def known():
    return json.loads((ROOT / KNOWN).read_text(encoding="utf-8"))


def window_counts():
    """Only the window's own scripts. The service, Decky support and Fan Control have no way to the list yet."""
    counts = {
        name: len(words(name)[0]) for name in files() if name.endswith(".js") and "/" not in name
    }
    return {name: n for name, n in counts.items() if n}


def main(args):
    if args[:1] == ["--show"] and len(args) == 2:
        shown, thrown = words(args[1])
        for title, found in (("For people", shown), ("In raised errors", thrown)):
            print("%s: %d" % (title, len(found)))
            for line, text in found:
                print("  %d: %s" % (line, json.dumps(text, ensure_ascii=False)))
    elif args == ["--write"]:
        (ROOT / KNOWN).write_text(json.dumps(window_counts(), indent=1) + "\n", encoding="utf-8")
    elif args:
        print(__doc__)
        return 2
    else:
        total = [0, 0]
        for name in files():
            counts = [len(x) for x in words(name)]
            total = [a + b for a, b in zip(total, counts)]
            if any(counts):
                print("%5d %5d  %s" % (*counts, name))
        print("%5d %5d  loose, and in raised errors. In the list: %d" % (*total, len(listed())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
