"""Framey's other languages: what a file in words/ still needs, and a made-up language for the tests.

    python3 tools/words.py                 check every file in words/
    python3 tools/words.py missing de      print the texts that words/de.json does not have, in English
    python3 tools/words.py pretend FILE    write the made-up language "en-XA": longer, with accents, in brackets

In the made-up language every text looks like [Tûrn ôff ~~~]. A text without brackets was forgotten in the code,
and one that is cut off would be cut off in German too.

A text under "said" is found by its English words. When those change in the code, it would silently be English again, so
the check looks for each of them in the code.
"""

import ast
import json
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
sys.dont_write_bytecode = True

import fy_language  # noqa: E402
import loose_words  # noqa: E402

GAP = re.compile(r"\{[A-Za-z0-9_]{1,32}\}")
FORM = re.compile(r"_(zero|one|two|few|many|other)$")
ACCENTS = str.maketrans("aeiouAEIOUcny", "âéîôûÂÉÎÔÛçñý")
LONGER = 0.4


def english():
    return loose_words.listed()


def base(key):
    return FORM.sub("", key)


def forms(texts):
    """{key without its form: [the texts of all its forms]}, only for texts that have forms for numbers."""
    found = {}
    for key, text in texts.items():
        if FORM.search(key):
            found.setdefault(base(key), []).append(text)
    return found


def problems(texts, known):
    """What would show wrong or not at all, one sentence each."""
    counted, wrong = forms(known), []
    for key, text in texts.items():
        many = FORM.search(key) and counted.get(base(key))
        if key not in known and not many:
            wrong.append("%s: not in the English list" % key)
            continue
        if not fy_language.seen(text):
            wrong.append("%s: there is nothing to read" % key)
            continue
        there = set(GAP.findall(text))
        allowed = set(GAP.findall(" ".join(many) if many else known[key]))
        # "One plugin" needs no number.
        needed = allowed - {"{count}"} if key.endswith(("_zero", "_one", "_two")) else allowed
        wrong += ["%s: %s is missing" % (key, gap) for gap in sorted(needed - there)]
        wrong += [
            "%s: %s is not in the English text" % (key, gap) for gap in sorted(there - allowed)
        ]
    return wrong


def missing(texts, known):
    there = {base(key) for key in texts}
    return {key: text for key, text in known.items() if base(key) not in there}


def pretend(text):
    gaps = GAP.findall(text)
    parts = [part.translate(ACCENTS) for part in GAP.split(text)]
    whole = "".join(part + gap for part, gap in zip(parts, [*gaps, ""]))
    return "[%s %s]" % (whole, "~" * max(1, math.ceil(len(text) * LONGER) - 3))


def written():
    """All that Framey's code says: each text of the Python files, and the JavaScript as it stands."""
    found = []
    for file in [
        *ROOT.glob("*.py"),
        *ROOT.glob("*.js"),
        *(ROOT / "decky_runtime/frontend").glob("*.js"),
        *(ROOT / "inside_steam").glob("*.py"),
        *(ROOT / "decky_runtime").glob("*.py"),
        ROOT / "decky_runtime/compat/decky_flags.py",
        ROOT / "decky_runtime/programs.json",
    ]:
        text = file.read_text(encoding="utf-8")
        if file.suffix == ".js":
            found.append(text.replace('\\"', '"'))
            continue
        if file.suffix == ".json":
            found.append(text)
            continue
        nodes = ast.walk(ast.parse(text))
        found += [
            n.value for n in nodes if isinstance(n, ast.Constant) and isinstance(n.value, str)
        ]
    return "\n".join(found)


def unsaid(said, code):
    """The texts under "said" that nothing in the code says any more, and those whose gaps do not fit."""
    wrong = []
    for text, chosen in said.items():
        if set(GAP.findall(text)) != set(GAP.findall(chosen)):
            wrong.append("%s: its gaps differ" % text)
        for part in GAP.split(text):
            for sentence in re.split(r"(?<=[.!?]) ", part):
                if not _is_there(sentence.strip().rstrip("."), code):
                    wrong.append("%s: the code does not say it" % text)
                    break
            else:
                continue
            break
    return wrong


def _is_there(words, code, joins=2):
    """Whole, or put together from up to three texts of the code."""
    cuts = [i for i, letter in enumerate(words) if letter == " "] if joins else []
    return words in code or any(
        words[:i] in code and _is_there(words[i + 1 :], code, joins - 1) for i in cuts
    )


def write_pretend(path):
    words = {key: pretend(text) for key, text in english().items()}
    value = {"name": pretend("Made up"), "read_by": "", "words": words}
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def check():
    known, code, bad = english(), written(), False
    for file in sorted((ROOT / "words").glob("*.json")):
        found = fy_language.read(file)
        wrong = problems(found["words"], known) + unsaid(found["said"], code)
        left = len(missing(found["words"], known))
        print("%s, %s: %d texts missing, %d wrong" % (file.name, found["name"], left, len(wrong)))
        print("".join("  %s\n" % line for line in wrong), end="")
        bad = bad or bool(wrong)
    return 1 if bad else 0


def main(args):
    if not args:
        return check()
    if len(args) == 2 and args[0] == "missing" and fy_language.CODE.fullmatch(args[1]):
        file = ROOT / "words" / (args[1] + ".json")
        texts = fy_language.read(file)["words"] if file.exists() else {}
        print(json.dumps(missing(texts, english()), ensure_ascii=False, indent=1))
        return 0
    if len(args) == 2 and args[0] == "pretend":
        write_pretend(pathlib.Path(args[1]))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
