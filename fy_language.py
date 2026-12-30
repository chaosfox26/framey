"""Framey's own words in another language: which there are, which one is chosen, and its file.

Front door: script(host, lang) gives the window the words of the chosen language, and said(host, texts) gives
what Framey says outside it, on Steam's bar and on the repair card. language_list and language_set are for Framey's own window. A language is one file, words/CODE.json:
{"name": its own name, "read_by": who read all of it and speaks it, or "", "words": {key: text}, "said": {English: text}}.
"said" is for what is written where it is used, such as an error of the service: fy-said.js puts it in place. A gap there
is {any name}; what comes in {why} is translated as well. The file is read when it is needed and not kept in memory. It is data and never runs. A file that is missing or damaged leaves English,
which is always in the window. Framey asks this module only once another language than English is chosen.
"""

import json
import re
import unicodedata

CODE = re.compile(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})?")
KEY = re.compile(r"[a-z][a-z0-9_.]{0,127}")
FILE_MAX = 1 << 20
# fy-api.js keeps this many words of one language and this many letters of one word, and says nothing about the rest.
WORDS_MAX, LETTERS_MAX = 6000, 1024
ENGLISH = "en"
SENTENCES = re.compile(r"(?<=[.!?]) ")
GAP = re.compile(r"\{(\w+)\}")
JOINS = re.compile(r"(, | and )")
NUMBERS, NUMBER = {"n", "all", "min", "max"}, r"(-?[\d.,]+)"
NAME = r"((?:(?![.!?] | · |\n).)+?)"
# Letters by their kind that nothing is drawn for.
UNSEEN = "\u115f\u1160\u2800\u3164\uffa0"


def _files(host):
    """{code: path} of the languages that are there, whether they can be read or not."""
    try:
        found = sorted((host.ROOT / "words").glob("*.json"))
    except OSError:
        return {}
    good = [f for f in found if CODE.fullmatch(f.stem) and f.is_file() and not f.is_symlink()]
    return {f.stem: f for f in good if f.stem != ENGLISH}


def seen(text):
    """Whether a person sees anything of it. Spaces and invisible letters would leave a button empty."""
    return any(unicodedata.category(c)[0] not in "ZC" and c not in UNSEEN for c in text)


def _short(value, most):
    return isinstance(value, str) and len(value) <= most and (value.isprintable() or not value)


def read(path):
    """The language in this file. ValueError says what is wrong with it."""
    with path.open("rb") as file:
        raw = file.read(FILE_MAX + 1)
    if len(raw) > FILE_MAX:
        raise ValueError("the file is too large")
    try:
        found = json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError("it is not JSON") from None
    words = found.get("words") if isinstance(found, dict) else None
    if not isinstance(words, dict) or len(words) > WORDS_MAX:
        raise ValueError("it has no list of words, or too many")
    name, reader = found.get("name"), found.get("read_by", "")
    if not (_short(name, 40) and seen(name) and _short(reader, 80)):
        raise ValueError("its name or its reader is not a short text")
    for key, text in words.items():
        if not KEY.fullmatch(key) or not isinstance(text, str) or len(text) > LETTERS_MAX:
            raise ValueError("%r is not a text of up to %d letters" % (key[:128], LETTERS_MAX))
    spoken = found.get("said", {})
    if not isinstance(spoken, dict) or len(spoken) > WORDS_MAX:
        raise ValueError("what is said is no list, or too long")
    for text in (*spoken, *spoken.values()):
        if not isinstance(text, str) or not text or len(text) > LETTERS_MAX:
            raise ValueError(
                "%r is not a text of up to %d letters" % (str(text)[:128], LETTERS_MAX)
            )
    words, spoken = ({k: v for k, v in some.items() if seen(v)} for some in (words, spoken))
    return {"name": name, "read_by": reader, "words": words, "said": spoken}


def _open(host, code, path):
    try:
        return read(path)
    except (OSError, ValueError) as error:
        host.log("the words for", code, "are not used:", error)
        return None


def _chain(files, lang):
    """The files for a choice such as de-AT: its own, and the common one of that language for what it lacks."""
    by_name = {code.lower(): code for code in files}
    lang = lang.lower() if isinstance(lang, str) else ""
    return [by_name[x] for x in dict.fromkeys((lang, lang.split("-")[0])) if x in by_name]


def script(host, lang):
    """(file name, script) with the words for this choice, or None when the window stays English."""
    files = _files(host)
    found = {code: _open(host, code, files[code]) for code in _chain(files, lang)}
    found = {code: one for code, one in found.items() if one}
    if not found:
        return None
    # json.dumps writes every letter outside ASCII as \uXXXX, so no text can end the script.
    words = [
        "__FY._k(__fyt).str(%s,%s);" % (json.dumps(code), json.dumps(one["words"]))
        for code, one in found.items()
    ]
    spoken = _spoken(found.values())
    if (
        spoken
    ):  # fy-said.js reads them. When it was left out, these stay English and the words are there.
        words.append("__FY._k(__fyt).saying?.(%s);" % json.dumps(spoken))
    return "words/%s.json" % next(iter(found)), "".join(words)


def _spoken(found):
    """The sentences of these languages. The first one that has a sentence wins."""
    spoken = {}
    for one in found:
        spoken = {**one["said"], **spoken}
    return spoken


def said(host, texts):
    """{text: chosen} for those of these texts that somebody has translated: what Framey says outside its window. The
    gaps are read as fy-said.js reads them."""
    files = _files(host)
    found = (_open(host, code, files[code]) for code in _chain(files, host.pref("lang", "")))
    spoken = _spoken([one for one in found if one])
    shapes = sorted((e for e in spoken if "{" in e), key=lambda e: -len(GAP.sub("", e)))

    def one(text):
        if text in spoken:
            return spoken[text]
        for english in shapes:
            if not text.startswith(english[: english.index("{")]):
                continue
            if found := _shape(english).fullmatch(text):
                values = dict(zip(GAP.findall(english), found.groups()))
                return GAP.sub(lambda gap: filled(gap[1], values.get(gap[1])), spoken[english])
        return None

    def filled(name, value):
        if name == "why":
            return whole(value)
        if name == "list":  # "Clock, Lamp and 2 more": the names stay.
            return "".join(one(part) or part for part in JOINS.split(value))
        return value

    def whole(text):
        return one(text) or " ".join(one(part) or part for part in SENTENCES.split(text))

    chosen = {text: whole(text) for text in texts}
    return {text: words for text, words in chosen.items() if words != text}


def _shape(english):
    """A pattern for this text with anything in its gaps. A name ends before the next sentence begins."""
    fixed = GAP.split(english)[::2]
    names = GAP.findall(english)
    kinds = [
        NUMBER if n in NUMBERS else r"(\S+)" if n == "v" else "(.+?)" if n == "why" else NAME
        for n in names
    ]
    end = r"(?<![.!?…])" if not fixed[-1] and names[-1] != "why" else ""
    parts = [re.escape(text) + kind for text, kind in zip(fixed, [*kinds, ""])]
    return re.compile("".join(parts) + end, re.DOTALL)


async def _bar(host):
    """Steam's bar is not loaded again with the window, so it gets its few words here."""
    await host.send("bar", host.bar_words())


async def language_list(host, arg):
    """The languages there are. With "page", the window also gets the page that shows them."""
    if isinstance(arg, dict) and arg.get("page") is True:
        await host.send_part("fy-language.js")
    files = _files(host)
    read_in = {code: _open(host, code, path) for code, path in files.items()}
    languages = [
        {
            "code": code,
            "name": found["name"],
            "read_by": found["read_by"],
            "keys": sorted(
                {k for c in _chain(files, code) if (one := read_in[c]) for k in one["words"]}
            ),
        }
        for code, found in read_in.items()
        if found
    ]
    chosen = [code for code in _chain(files, host.pref("lang", "")) if read_in[code]]
    return {
        "chosen": chosen[0] if chosen else "",
        "languages": languages,
        "damaged": [code for code, found in read_in.items() if not found],
    }


async def language_set(host, arg):
    """Choose one of them, or "en". The window is drawn again when the answer says "ok"."""
    code = arg.get("code") if isinstance(arg, dict) else None
    files = _files(host)
    known = isinstance(code, str) and code in files and _open(host, code, files[code])
    if code != ENGLISH and not known:
        return {"error": "Framey does not have that language.", "code": "no_language"}
    if host.pref("lang", "") == code:
        return {"same": True}
    state = host.use("fy_state")
    if not state:
        return {"error": "Your settings cannot be saved right now.", "code": "not_saved"}
    reply = await state.METHODS["prefs_set"](host, {"lang": code})
    if "error" in reply:
        return reply
    try:
        await _bar(host)
    except Exception as e:  # The choice is saved, so the window is drawn again all the same.
        host.log("Steam's bar keeps its words:", str(e) or type(e).__name__)
    return {"ok": True}


METHODS = {"language_list": language_list, "language_set": language_set}
