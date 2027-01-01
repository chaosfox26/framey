"""Reads plain values out of a plugin's text: words, numbers, lists, objects, and the functions that only put those together.

Front door: `Text(source).value(place)`, which gives what stands at that place, or MISSING. Nothing of the plugin runs: this is
a reader of the few forms in which build tools write a drawing, and whatever is worked out in another way is MISSING.
A call is handed to `call`, which its owner gives (see icon_text.py). Every step counts, so a strange text ends early.
"""

import re
import string

STEPS = (
    8_000  # For one value. The largest drawing of the packages in Decky's store takes about 500.
)
DEEP = 60
PLACES = 12  # How many places are tried where a name could have been given its value.


class Ended(Exception):
    """Too much to read."""


class _Missing:
    def __repr__(self):
        return "MISSING"

    def __bool__(self):
        return False


MISSING = _Missing()
WORD = re.compile(r"[A-Za-z_$][\w$]*")
NUMBER = re.compile(r"0[xX][0-9a-fA-F]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
SPACE = re.compile(r"(?:\s+|//[^\n]*|/\*.*?\*/)+", re.S)
SIGNS = re.compile(r"\.\.\.|=>|===|!==|==|!=|\?\?|\?\.|\|\||&&|<=|>=|\*\*|[-+*%]=|[-+]{2}|.", re.S)
REGEX = re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/\w*")
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0", "\n": ""}
CONSTANTS = {"true": True, "false": False, "null": None, "undefined": None}
BEFORE_VALUE = set("( [ { , ; : ? = => && || ?? ! + - * % < > == === != !== return typeof".split())


class Function:
    """`names` is what it takes. `body` is the place of its value, (place,) of its block, or the value that it always gives."""

    def __init__(self, names, body, around):
        self.names, self.body, self.around = names, body, around


class Text:
    """`call(text, name, given, found)` says what a call gives. For the names in `calls` it does not matter whose they are."""

    def __init__(self, source, call=None, calls=()):
        self.source, self._call, self._calls, self._steps = source, call, calls, 0
        self._opening = set()

    def _step(self):
        self._steps += 1
        if self._steps > STEPS:
            raise Ended()

    # The words of the text: (kind, value, end)

    def _next(self, at, before="("):
        self._step()
        if space := SPACE.match(self.source, at):
            at = space.end()
        if at >= len(self.source):
            return "end", "", at
        letter = self.source[at]
        if letter in "\"'":
            return self._string(at)
        if letter == "`":
            return "template", at, at
        if found := WORD.match(self.source, at):
            return "word", found[0], found.end()
        if found := NUMBER.match(self.source, at):
            number = float(int(found[0], 16)) if found[0][:2] in ("0x", "0X") else float(found[0])
            return "number", int(number) if number.is_integer() else number, found.end()
        if letter == "/" and before in BEFORE_VALUE and (found := REGEX.match(self.source, at)):
            return "regex", MISSING, found.end()
        found = SIGNS.match(self.source, at)
        return "sign", found[0], found.end()

    def _is(self, at, sign):
        kind, value, end = self._next(at)
        return end if kind == "sign" and value == sign else 0

    def _letters(self, at, ends):
        """Up to one of `ends`, with the escapes put in: (words, place of the end)."""
        parts, begin = [], at
        while at < len(self.source):
            letter = self.source[at]
            if letter == "\\":
                parts.append(self.source[begin:at])
                escape = self.source[at + 1 : at + 2]
                at += 2
                digits = {"x": 2, "u": 4}.get(escape, 0)
                code = self.source[at : at + digits]
                if digits and re.fullmatch("[0-9a-fA-F]{%d}" % digits, code):
                    parts.append(chr(int(code, 16)))
                    at += digits
                else:
                    parts.append(ESCAPES.get(escape, escape))
                begin = at
            elif self.source.startswith(ends, at):
                return "".join([*parts, self.source[begin:at]]), at
            else:
                at += 1
        raise Ended()

    def _string(self, at):
        words, end = self._letters(at + 1, self.source[at])
        return "string", words, end + 1

    # Values

    def value(self, at, around=None):
        try:
            return self._value(at, around or {}, 0)[0]
        except (Ended, RecursionError):
            return MISSING

    def _value(self, at, names, deep):
        """(value, place after it). Reads on after something unknown, so that what is beside it is still found."""
        if deep > DEEP:
            raise Ended()
        if function := self._function(at, names):
            return function
        left, at = self._joined(at, names, deep, 0)
        if then := self._is(at, "?"):
            yes, at = self._value(then, names, deep + 1)
            no, at = self._value(self._need(at, ":"), names, deep + 1)
            if left is MISSING:
                return (yes if yes is not MISSING else no), at
            return (yes if left else no), at
        return left, at

    def _need(self, at, sign):
        end = self._is(at, sign)
        if not end:
            raise Ended()
        return end

    def _joined(self, at, names, deep, least):
        left, at = self._single(at, names, deep)
        while True:
            kind, sign, end = self._next(at, ")")
            if kind != "sign" or sign not in JOIN or JOIN[sign][0] < least:
                return left, at
            order, join = JOIN[sign]
            right, at = self._joined(end, names, deep + 1, order + 1)
            try:
                left = join(left, right)
            except (TypeError, ValueError, ZeroDivisionError, OverflowError):
                left = MISSING

    def _single(self, at, names, deep):
        kind, value, end = self._next(at)
        if kind == "sign" and value in ("!", "-", "+"):
            found, at = self._single(end, names, deep + 1)
            if value == "!":
                return (MISSING if found is MISSING else not found), at
            number = type(found) in (int, float)
            return (-found if value == "-" else found) if number else MISSING, at
        if kind == "word" and value in ("typeof", "void", "await", "new"):
            return MISSING, self._single(end, names, deep + 1)[1]
        name = ""
        if kind == "template":
            found, at = self._template(end, names, deep)
        elif kind == "word":
            name, at = value, end
            found = self._named(name, at, names, deep) if not self._goes_on(at) else MISSING
        elif kind in ("string", "number", "regex"):
            found, at = value, end
        elif value == "(":
            found, at, name = self._bracket(end, names, deep)
        elif value == "[":
            found, at = self._list(end, "]", names, deep)
        elif value == "{":
            found, at = self._object(end, names, deep)
        else:
            raise Ended()
        return self._after(found, name, at, names, deep)

    def _goes_on(self, at):
        """Is the name before this only the beginning, as in `React.createElement` or `jsx(…)`?"""
        kind, sign, _ = self._next(at, ")")
        return kind == "sign" and sign in (".", "?.", "(", "[")

    def _bracket(self, at, names, deep):
        """`(0, x.jsx)` is x.jsx. What stands before the last comma only has effects."""
        while True:
            kind, name, end = self._next(at)
            alone = kind == "word" and self._is(end, ")")
            if alone:
                found = MISSING if self._goes_on(alone) else self._named(name, end, names, deep)
                return found, alone, name
            begin = at
            found, at = self._value(at, names, deep + 1)
            if more := self._is(at, ","):
                at = more
                continue
            ends = self._need(at, ")")
            path = re.fullmatch(r"[\w$.\s]+", self.source[begin:at])
            return found, ends, path[0].rpartition(".")[2].strip() if path else ""

    def _after(self, found, name, at, names, deep):
        """What follows a value: `.name`, `[…]` and calls."""
        first = name
        while True:
            kind, sign, end = self._next(at, ")")
            if kind != "sign" or sign not in (".", "?.", "(", "["):
                return found, at
            if first and sign != "(" and self._next(end)[1] not in self._calls:
                found = self._named(first, at, names, deep, quiet=True)
            first = ""
            if sign == "(" or sign == "?." and self._is(end, "("):
                given, at = self._list(end if sign == "(" else self._is(end, "("), ")", names, deep)
                if found is MISSING and name:
                    found = self._called(name, given, at, names, deep)
                else:
                    found = self._run(found, given, name, deep)
                name = ""
            elif sign == "[":
                key, at = self._value(end, names, deep + 1)
                at = self._need(at, "]")
                found, name = _of(found, key), str(key) if isinstance(key, str) else ""
            else:
                kind, name, at = self._next(end)
                if kind != "word":
                    raise Ended()
                found = _of(found, name)

    def _called(self, name, given, at, names, deep):
        found = self._call(self, name, given) if self._call else MISSING
        if found is MISSING:
            own = self._named(name, at, names, deep, quiet=True)
            if isinstance(own, Function):
                return self.run(own, given, deep + 1)
        return found

    def _run(self, found, given, name, deep):
        if isinstance(found, Function):
            return self.run(found, given, deep + 1)
        return self._call(self, name, given, found) if self._call else MISSING

    def _template(self, at, names, deep):
        whole, at = [], at + 1
        while True:
            words, at = self._letters(at, ("`", "${"))
            whole.append(words)
            if self.source[at] == "`":
                return (MISSING if MISSING in whole else "".join(map(_word, whole))), at + 1
            found, at = self._value(at + 2, names, deep + 1)
            whole.append(found)
            at = self._need(at, "}")

    def _list(self, at, ends, names, deep):
        found = []
        while not (end := self._is(at, ends)):
            if more := self._is(at, "..."):
                several, at = self._value(more, names, deep + 1)
                found.extend(several if isinstance(several, list) else ())
            else:
                one, at = self._value(at, names, deep + 1)
                found.append(one)
            at = self._is(at, ",") or at
            self._step()
        return found, end

    def _object(self, at, names, deep):
        found = {}
        while not (end := self._is(at, "}")):
            kind, key, after = self._next(at)
            if kind == "sign" and key == "...":
                more, at = self._value(after, names, deep + 1)
                found.update(more if isinstance(more, dict) else ())
            elif kind == "sign" and key == "[":
                _, at = self._value(after, names, deep + 1)
                _, at = self._value(self._need(self._need(at, "]"), ":"), names, deep + 1)
            elif kind not in ("word", "string", "number"):
                raise Ended()
            elif colon := self._is(after, ":"):
                found[str(key)], at = self._value(colon, names, deep + 1)
            elif self._is(after, "(") or self._next(after)[0] == "word":  # A method: `render() {…}`
                at = self._skip(self.source.index("(", after), ")")
                at = self._skip(self._need(at, "{") - 1, "}")
            else:
                found[key], at = self._named(key, after, names, deep), after
            at = self._is(at, ",") or at
        return found, end

    # Functions and names

    def _function(self, at, names):
        """`name => …`, `(names) => …` or `function name(names) {…}`: (Function, place after it), or None."""
        kind, value, end = self._next(at)
        if kind == "word" and value == "async":
            return None
        if kind == "word" and value == "function":
            kind, _, after = self._next(end)
            given, end = self._names(self._need(after if kind == "word" else end, "("))
            start = self._need(end, "{")
            return Function(given, (start,), names), self._skip(start - 1, "}")
        if kind == "word" and self._is(end, "=>"):
            given = [("one", value, None)]
        elif kind == "sign" and value == "(":
            closed = self._skip(at if self.source[at] == "(" else end - 1, ")")
            if not self._is(closed, "=>"):
                return None
            given, end = self._names(end)
        else:
            return None
        body = self._need(end, "=>")
        if start := self._is(body, "{"):
            return Function(given, (start,), names), self._skip(start - 1, "}")
        return Function(given, body, names), self._past(body)

    def _past(self, at):
        """The end of a value that is not read now."""
        before = "("
        while True:
            kind, value, end = self._next(at, before)
            if kind == "end" or kind == "sign" and value in (",", ";", ")", "]", "}"):
                return at
            if kind == "template":
                end = self._template_end(at)
            elif kind == "sign" and value in PAIRS:
                end = self._skip(end - 1, PAIRS[value])
            before, at = value if isinstance(value, str) and kind in ("sign", "word") else ")", end

    def _template_end(self, at):
        at = self.source.index("`", at) + 1
        while True:
            _, at = self._letters(at, ("`", "${"))
            if self.source[at] == "`":
                return at + 1
            at = self._skip(at + 1, "}")

    def _skip(self, at, ends):
        """From an opening bracket to the place after the one that closes it."""
        waiting, before = [], "("
        while True:
            kind, value, end = self._next(at, before)
            if kind == "end":
                raise Ended()
            if kind == "template":
                end = self._template_end(at)
            elif kind == "sign" and value in PAIRS:
                waiting.append(PAIRS[value])
            elif kind == "sign" and value in (")", "]", "}"):
                if not waiting or waiting.pop() != value:
                    raise Ended()
                if not waiting:
                    return end
            before, at = value if isinstance(value, str) and kind in ("sign", "word") else ")", end

    def _names(self, at):
        """What a function takes, from after its bracket: [("one", name, default place) or ("parts", {key: (name, default place)})]."""
        found = []
        while not (end := self._is(at, ")")):
            self._step()
            if start := self._is(at, "{"):
                parts, at = self._parts(start)
                found.append(("parts", parts, None))
            else:
                kind, name, at = self._next(self._is(at, "...") or at)
                if kind != "word":
                    raise Ended()
                found.append(("one", name, None))
            if default := self._is(at, "="):
                at = self._past(default)
            at = self._is(at, ",") or at
        return found, end

    def _parts(self, at):
        parts = {}
        while not (end := self._is(at, "}")):
            self._step()
            rest = self._is(at, "...")
            kind, key, at = self._next(rest or at)
            if kind not in ("word", "string"):
                raise Ended()
            name, default = key, None
            if colon := self._is(at, ":"):
                kind, name, at = self._next(colon)
                if kind != "word":
                    raise Ended()
            if starts := self._is(at, "="):
                default, at = starts, self._past(starts)
            parts["..." if rest else key] = name, default
            at = self._is(at, ",") or at
        return parts, end

    def run(self, function, given, deep=0):
        """What a function gives back for these values."""
        self._step()
        if deep > DEEP:
            raise Ended()
        if not isinstance(function.body, (int, tuple)):
            return function.body
        names = dict(function.around)
        for index, (kind, name, _) in enumerate(function.names):
            value = given[index] if index < len(given) else None
            if kind == "one":
                names[name] = value
                continue
            value = value if isinstance(value, dict) else {}
            for key, (part, default) in name.items():
                if key == "...":
                    names[part] = {other: value[other] for other in value if other not in name}
                elif value.get(key) is None and default is not None:
                    names[part] = self._value(default, names, deep + 1)[0]
                else:
                    names[part] = value.get(key)
        if isinstance(function.body, tuple):
            return self._block(function.body[0], names, deep)
        return self._value(function.body, names, deep + 1)[0]

    def _block(self, at, names, deep):
        """The value after the last `return` that stands directly in the block. Its own names are read on the way."""
        before = ";"
        while True:
            kind, value, end = self._next(at, before)
            if kind == "end" or kind == "sign" and value == "}":
                return MISSING
            if kind == "word" and value == "return":
                return self._value(end, names, deep + 1)[0]
            if kind == "word" and value in ("const", "let", "var"):
                end = self._declared(end, names, deep)
            elif kind == "word" and value == "if":
                end = self._skip(end, ")")
                kind, value, after = self._next(end)
                if kind == "word" and value == "return":
                    end = self._past(after)
            elif kind == "word" and value == "function":
                kind, name, _ = self._next(end)
                function, end = self._function(at, names)
                if kind == "word":
                    names[name] = function
            elif kind == "template":
                end = self._template_end(at)
            elif kind == "sign" and value in PAIRS:
                end = self._skip(end - 1, PAIRS[value])
            before, at = value if isinstance(value, str) and kind in ("sign", "word") else ")", end

    def _declared(self, at, names, deep):
        while True:
            kind, name, end = self._next(at)
            starts = self._is(end, "=") if kind == "word" else 0
            if not starts:
                return at
            try:
                names[name], at = self._value(starts, names, deep + 1)
            except Ended:
                self._step()
                names[name], at = MISSING, self._past(starts)
            if not (more := self._is(at, ",")):
                return at
            at = more

    def _named(self, name, at, names, deep, quiet=False):
        """The value of a name. The nearest place before `at` that gives it one comes first, and then the others."""
        if name in CONSTANTS:
            return CONSTANTS[name]
        if name in names:
            return names[name]
        if name in self._opening or deep > DEEP or len(self._opening) > 12:
            return MISSING
        self._opening.add(name)
        try:
            for place in self.places(name, at)[: 3 if quiet else PLACES]:
                try:
                    found = self._value(place, {}, deep + 1)[0]
                except Ended:
                    self._step()
                    continue
                if found is not MISSING and found is not None:
                    return found
            return MISSING
        finally:
            self._opening.discard(name)

    def places(self, name, at):
        """Where `name` is given a value, as the places of those values."""
        before, after, start = [], [], -1
        self._steps += len(self.source) >> 13  # A search through a large text takes its time.
        while (start := self.source.find(name, start + 1)) >= 0:
            end = start + len(name)
            if self.source[start - 1 : start] in PART or self.source[end : end + 1] in WITHIN:
                continue
            if gives := GIVES.match(self.source, end):
                place = gives.end()
            elif function := FUNCTION.search(self.source, max(0, start - 12), start):
                place = function.start()
            else:
                continue
            (before if start < at else after).append(place)
        return before[::-1] + after


def _word(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return value if isinstance(value, str) else "" if value is None else str(value)


def _of(found, key):
    if isinstance(found, dict):
        return found.get(key, None)
    if isinstance(found, list) and type(key) is int and 0 <= key < len(found):
        return found[key]
    return MISSING


def _known(work):
    return lambda left, right: MISSING if MISSING in (left, right) else work(left, right)


def _plus(left, right):
    if isinstance(left, str) or isinstance(right, str):
        return _word(left) + _word(right)
    return left + right


GIVES = re.compile(r"\s*=(?![=>])\s*")
FUNCTION = re.compile(r"(?<![\w$.])function\s+\Z")
WITHIN = frozenset(string.ascii_letters + string.digits + "_$")
PART = WITHIN | {"."}
PAIRS = {"(": ")", "[": "]", "{": "}"}
JOIN = {  # sign: (how tightly it holds, what it does)
    "??": (1, lambda left, right: right if left is None or left is MISSING else left),
    "||": (1, lambda left, right: left or right),
    "&&": (2, lambda left, right: right if left is MISSING or left else left),
    "===": (3, _known(lambda left, right: left == right)),
    "==": (3, _known(lambda left, right: left == right)),
    "!==": (3, _known(lambda left, right: left != right)),
    "!=": (3, _known(lambda left, right: left != right)),
    "<": (4, _known(lambda left, right: left < right)),
    ">": (4, _known(lambda left, right: left > right)),
    "<=": (4, _known(lambda left, right: left <= right)),
    ">=": (4, _known(lambda left, right: left >= right)),
    "+": (5, _known(_plus)),
    "-": (5, _known(lambda left, right: left - right)),
    "*": (6, _known(lambda left, right: float(left) * float(right))),
    "/": (6, _known(lambda left, right: left / right)),
}
