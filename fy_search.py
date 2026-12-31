"""The search that forgives, for lists the service sorts out. fy-search.js is the same for the window.

The rules, for both. tests/fixtures/search-examples.json has an example of each, and the tests of both languages read it.

1.  What is typed is cut at its spaces. Every word has to be found, in any order. Nothing typed shows everything.
2.  Letter for letter: the word stands somewhere in the texts, capitals aside. That is how it always was, so these stand
    first, in the order they came in.
3.  The same but for signs: accents do not matter, nor do dashes, points, underscores and other signs. ä, ö and ü are
    also ae, oe and ue, and ß is ss. From 3 letters on; shorter words count only letter for letter.
    -   From 4 letters on, words may be written together: "nightclock", "wifi". Such a word begins where a word begins.
        In a description it also ends where one ends, and below 6 letters only signs may stand between, not spaces.
    -   "loader-css" is also "loader css", when each part has 3 letters or more. A sign alone does not count.
4.  Forgiven: one mistake in a word of 5 letters or more, two in one of 9 or more. A mistake is a letter missing, too
    many or wrong, or two neighbours swapped. The beginning of a word is enough. Names, IDs and tags are looked at.
    Descriptions only when nothing else was found, because common words such as "there" are close to too much.
    A maker's name is found by 2 and 3 only: a slip in one would lead to somebody else.
5.  2 stands before 3, and 3 before 4. Within each, the order stays.

Front door: seek.
"""

import re
import unicodedata

HUMPS = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")  # SteamGrid, CSSLoader
ACCENTS = re.compile("[\u0300-\u036f]+")
FOREIGN = re.compile(r"[^\x00-\x7f]")
SIGNS = re.compile(r"[^a-z0-9\s\x80-\U0010ffff]+")
LOOSE = re.compile("-* -*")  # Signs beside a space say nothing.
UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})
OTHERS = str.maketrans(
    {
        "ß": "ss",
        "ς": "σ",
        "æ": "ae",
        "œ": "oe",
        "ø": "o",
        "ł": "l",
        "đ": "d",
        "ð": "d",
        "þ": "th",
        "ı": "i",
    }
)


def _sign(match):
    c = match[0]
    return c if unicodedata.category(c)[0] in "LNM" else " " if c.isspace() else "-"


def _plain(low):
    """Small letters without accents, and "-" for all signs between two of them."""
    if not low.isascii():
        low = ACCENTS.sub("", unicodedata.normalize("NFKD", low.translate(OTHERS))).lower()
        low = FOREIGN.sub(_sign, unicodedata.normalize("NFC", low))
    low = " ".join(SIGNS.sub("-", low).split())
    return LOOSE.sub(" ", low).strip("- ") if "-" in low else low


def _forms(text):
    """The text in plain letters, and once more with ae, oe and ue if that is something else."""
    low = unicodedata.normalize("NFC", text).lower()
    long = low if low.isascii() else low.translate(UMLAUTS)
    return [_plain(low)] if long == low else [_plain(low), _plain(long)]


def _lined(texts):
    """Each text on a line of its own, with a space around it, so that no word reaches from one into the next."""
    return "".join(" %s \n" % form for text in texts for form in _forms(text))


class _Word:
    """One typed word and the ways it may stand in a text."""

    def __init__(self, typed):
        self.typed = typed.lower()
        parts = [form.split("-") for form in _forms(typed)]
        self.forms = ["".join(x) for x in parts]
        self.signs = not self.forms[0]
        self.parts = [
            [_Word(part) for part in x] for x in parts if len(x) > 1 and min(map(len, x)) > 2
        ]
        size = len(self.forms[0])
        self.forgives = 2 if size > 8 else 1 if size > 4 else 0
        self.inside = [x for x in self.forms if len(x) > 2]
        long = [x for x in self.forms if len(x) > 3]
        self.name = [re.compile("[ -]" + "[ -]?".join(x)) for x in long]
        self.story = [
            re.compile("[ -]" + ("[ -]?" if len(x) > 5 else "-?").join(x) + "[ -]") for x in long
        ]

    def stands(self, row):
        """Rule 3."""
        return (
            self.signs
            or any(x in row.names or x in row.story for x in self.inside)
            or any(x.search(row.names) for x in self.name)
            or any(x.search(row.story) for x in self.story)
            or any(all(part.stands(row) for part in x) for x in self.parts)
        )


class _Row:
    def __init__(self, names, story, maker=""):
        self.typed = " ".join((*names, story, maker)).lower()
        self.names, self.tale = _lined(HUMPS.sub(" ", x) for x in names), _lined([story])
        self.story = self.tale + _lined(
            [maker]
        )  # A maker is found, but no mistake in one is forgiven.

    def begins(self):
        """What a typed word may begin with in the names: the rest from each word on, written together."""
        lines = [re.split("[ -]", line.strip()) for line in self.names.split("\n")]
        return {"".join(words[at:]) for words in lines for at in range(len(words))}

    def told(self):
        return {*self.begins(), *self.tale.replace("-", " ").split()}


def _near(typed, word, most):
    """Whether word begins with typed, but for so many mistakes."""
    word = word[: len(typed) + most]
    size, wide = len(typed), len(word)
    if wide < size - most:
        return False
    far = most + 1
    older, old = [], list(range(wide + 1))
    for i in range(1, size + 1):
        now = [far] * (wide + 1)
        if i <= most:
            now[0] = i
        for j in range(max(1, i - most), min(wide, i + most) + 1):
            same = typed[i - 1] == word[j - 1]
            now[j] = min(old[j - 1] + (not same), old[j] + 1, now[j - 1] + 1)
            if i > 1 and j > 1 and typed[i - 1] == word[j - 2] and typed[i - 2] == word[j - 1]:
                now[j] = min(now[j], older[j - 2] + 1)
        if min(now) > most:
            return False
        older, old = old, now
    return True


def seek(rows, typed, texts):
    """The rows that fit, best first, and how many were found: letter for letter, but for signs, and forgiven.

    texts(row) gives the short texts of a row, such as its name and tags, and its description.
    """
    words = [_Word(x) for x in typed.split()]
    if all(word.signs for word in words):  # Signs alone are only looked for as they are.
        for word in words:
            word.signs = False
    found, rest = ([], [], []), []
    for row in rows:
        known = _Row(*texts(row))
        ways = [0 if x.typed in known.typed else 1 if x.stands(known) else 2 for x in words]
        way = max(ways, default=0)
        if way < 2:
            found[way].append(row)
        elif all(way < 2 or x.forgives for way, x in zip(ways, words)):
            rest.append((row, known, [x for way, x in zip(ways, words) if way == 2]))

    def forgiven(places):
        """The rows where each word that is still open is close to one of these places."""
        looked = [(row, places(known), missing) for row, known, missing in rest]
        every = {place for _, those, _ in looked for place in those}
        close = {
            x: {place for place in every if any(_near(form, place, x.forgives) for form in x.forms)}
            for x in words
            if x.forgives
        }
        return [
            row
            for row, those, missing in looked
            if not any(close[x].isdisjoint(those) for x in missing)
        ]

    found[2].extend(forgiven(_Row.begins))
    if not any(found):
        found[2].extend(forgiven(_Row.told))
    return [x for part in found for x in part], [len(part) for part in found]
