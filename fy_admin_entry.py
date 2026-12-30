"""What an entry on Framey's list says about a plugin's part with administrator rights. Framey and that part both read it here.

"administrator": "backend"      the plugin's whole backend runs as administrator, once the person turned it on
"administrator": {"service": "root/clock.service", "words": {"@CONFIG@": "~/.config/clock.json"}, "does": {"en": "…"}}
                                the plugin brings a service of SteamOS, which runs as its maker wrote it

What lies beside the service file goes to /var/lib/NAME, where NAME is the name of the service. "words" are places
that the maker left open in that file, and "does" is the one sentence that stands beside the switch.

A Decky plugin has no such entry: it asks with the flag "root" in its own package, which means the first kind.

Front door: BACKEND and SERVICE, check(raw), right(raw), unit(raw) and parts(raw).
"""

import re

BACKEND, SERVICE = "backend", "service"
PATH = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}(/[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}){1,5}")
UNIT = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}\.service")
WORD = re.compile(r"@[A-Z][A-Z_]{0,31}@")
HOME = re.compile(r"~(/(?!\.{1,2}(/|$))[A-Za-z0-9._-]{1,64}){1,8}")
LANGUAGE = re.compile(r"[a-z]{2,3}(-[A-Z]{2})?")
DOES_MAX = 110  # Two lines beside the switch.
OTHERS = ("framey", "frame-fan", "deckard-")  # Framey's own, Fan Control's and Valve's.


def check(raw):
    """Nothing when the entry can be used, otherwise a ValueError."""
    if isinstance(raw, str):
        if raw != BACKEND:
            raise ValueError("it names a right that this Framey does not know")
        return
    if not isinstance(raw, dict) or set(raw) - {"service", "words", "does"}:
        raise ValueError("it is not written as this Framey reads it")
    file, words, does = raw.get("service"), raw.get("words", {}), raw.get("does")
    if not _is(PATH, file) or not _is(UNIT, file.split("/")[-1]):
        raise ValueError("the service file needs a folder of its own and a plain name")
    if file.split("/")[-1].startswith(OTHERS):
        raise ValueError("this name belongs to another service")
    if not isinstance(words, dict) or len(words) > 8:
        raise ValueError("its words are not a short list")
    if not all(_is(WORD, k) and _is(HOME, v) for k, v in words.items()):
        raise ValueError("a word is written as @WORD@ and stands for a place in the home folder")
    if not isinstance(does, dict) or "en" not in does or len(does) > 40:
        raise ValueError("it does not say in English what the plugin does with the rights")
    if not all(_is(LANGUAGE, k) and _sentence(v) for k, v in does.items()):
        raise ValueError("what it does is one sentence of up to %d letters" % DOES_MAX)


def _is(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _sentence(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= DOES_MAX and value.isprintable()


def right(raw):
    """ "backend", "service", or "" for an entry without such a part."""
    return raw if isinstance(raw, str) else SERVICE if isinstance(raw, dict) else ""


def unit(raw):
    """The name of its service without the ending, or ""."""
    return raw["service"].split("/")[-1].removesuffix(".service") if isinstance(raw, dict) else ""


def parts(raw):
    """What the window needs: {"right", "does"}."""
    return {"right": right(raw), "does": raw["does"] if isinstance(raw, dict) else {}}
