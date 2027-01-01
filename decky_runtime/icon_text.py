"""Finds the icon of a Decky plugin in its text and writes it anew as a small SVG, without running the plugin.

Front door: `draw(package)`, for the folder with the plugin's original files: the SVG, or b"" when the text does not say how the
icon looks. Then the plugin's page draws it when it is opened first (compat/decky-icon.js), by the same rules.
What is written here is Framey's own: a fixed list of shapes, gradients, numbers and colours, and small pictures from the plugin's
folder. No word of the plugin gets in unread, so there can be no script and no address.
"""

import base64
import ctypes
import re
from pathlib import PurePosixPath
from urllib.parse import unquote
from xml.sax.saxutils import quoteattr

import fy_image

from .compat.decky_streams import _open
from .js_values import MISSING, Function, Text

SIDE, INSIDE = 152, 100  # As compat/decky-icon.js draws it.
TEXT_MAX = 8 << 20
DRAWING_MAX = 48 << 10
SHAPES_MAX = 300
PICTURE_MAX = 32 << 10
DECKY = "http://127.0.0.1:1337/plugins/"
CREATES = ("createElement", "jsx", "jsxs", "jsxDEV", "h")
WRAPS = ("memo", "forwardRef")
SHAPES = set("svg g path circle ellipse rect line polyline polygon".split())
# Parts that others name. In a mask or a cut nothing is masked again: a few of them could keep a browser busy for minutes.
CUTS = {"mask", "clipPath"}
COLOURS = {"linearGradient", "radialGradient", "stop"}
NAMES = {
    name.replace("-", "").lower(): name
    for name in (
        "d points x y x1 y1 x2 y2 cx cy r rx ry width height viewBox preserveAspectRatio transform fill fill-rule "
        "fill-opacity clip-rule opacity stroke stroke-width stroke-linecap stroke-linejoin stroke-miterlimit "
        "stroke-opacity gradientUnits gradientTransform spreadMethod offset stop-color stop-opacity fx fy fr mask maskUnits "
        "maskContentUnits clip-path clipPathUnits"
    ).split()
}
PLAIN = re.compile(r"[-+\w#.,%()\s]*\Z")
INNER = re.compile(r"url\(\s*[\"']?#([\w.:-]+)[\"']?\s*\)\Z")
NUMBER = re.compile(r"\s*(\d+(?:\.\d+)?)(?:px)?\s*\Z")
ICON = re.compile(r"(?<![\w$.])[\"']?icon(?:[\"']?\s*:\s*|(?=\s*,))")
# What stands beside the icon in the object that a plugin gives back, and how much that tells.
BESIDE = (
    (r"\bdefinePlugin\b", 3),
    (r"\bonDismount\b", 4),
    (r"\btitleView\b", 3),
    (r"\balwaysRender\b", 3),
    (r"\bcontent\s*:", 2),
    (r"\btitle\s*:", 1),
)
ENOUGH = 3
TRIES = 6


class Element:
    def __init__(self, kind, given):
        self.kind, self.given = kind, given


def _call(text, name, given, found=MISSING):
    """What the calls give that draw: React's own, and those of the well-known icon collections."""
    first = given[0] if given else MISSING
    if name in CREATES and len(given) > 1 or name in CREATES and first is not MISSING:
        about = dict(given[1]) if len(given) > 1 and isinstance(given[1], dict) else {}
        if name in ("createElement", "h") and len(given) > 2:
            about["children"] = given[2:]
        return Element(first, about)
    if name in WRAPS:
        return first
    if isinstance(first, dict) and isinstance(first.get("attr"), dict) and "child" in first:
        return Function([], _collected(first), {})
    if given and isinstance(given[-1], list) and given[-1] and all(map(_is_pair, given[-1])):
        children = [Element(kind, about) for kind, about, *_ in given[-1]]
        return Element("svg", {**LINES, "children": children})
    return found if isinstance(found, Element) else MISSING


def _is_pair(entry):
    return (
        isinstance(entry, list)
        and len(entry) > 1
        and entry[0] in SHAPES
        and isinstance(entry[1], dict)
    )


LINES = {
    "viewBox": "0 0 24 24",
    "fill": "none",
    "stroke": "currentColor",
    "strokeWidth": 2,
    "strokeLinecap": "round",
    "strokeLinejoin": "round",
}


def _collected(tree, top=True):
    """The form of react-icons: {tag, attr, child}."""
    children = [
        _collected(child, False) for child in tree.get("child") or () if isinstance(child, dict)
    ]
    about = tree["attr"] if isinstance(tree.get("attr"), dict) else {}
    usual = {"stroke": "currentColor", "fill": "currentColor", "strokeWidth": "0"} if top else {}
    return Element("svg" if top else tree.get("tag"), {**usual, **about, "children": children})


def _made(text, element, deep=0):
    """The first drawing that an element comes to: an svg or an img, or None."""
    if deep > 12:
        return None
    if isinstance(element, list):
        return next(filter(None, (_made(text, one, deep + 1) for one in element)), None)
    if not isinstance(element, Element):
        return None
    if element.kind in ("svg", "img"):
        return element
    if isinstance(element.kind, Element):
        return _made(text, element.kind, deep + 1)
    if isinstance(element.kind, Function):
        return _made(text, text.run(element.kind, [element.given]), deep + 1)
    if found := _packed(element.given.get("icon")):
        return found
    return _made(text, element.given.get("children"), deep + 1)


def _packed(icon):
    """The form of Font Awesome: {icon: [width, height, …, path]}."""
    parts = icon.get("icon") if isinstance(icon, dict) else None
    if not isinstance(parts, list) or len(parts) != 5:
        return None
    paths = [
        Element("path", {"d": d}) for d in (parts[4] if isinstance(parts[4], list) else [parts[4]])
    ]
    about = {"viewBox": "0 0 %s %s" % tuple(parts[:2]), "fill": "currentColor", "children": paths}
    return Element("svg", about)


class _Drawing:
    def __init__(self, picture):
        self._picture, self._shapes, self._size = picture, 0, 0
        self._parts = {}  # The plugin's name of a gradient, mask or cut: Framey's.
        self._cutting = False

    def write(self, top):
        self._find(top)
        about = self._about(top)
        if not about.get("viewBox"):
            sides = [NUMBER.match(about.get(name, "")) for name in ("width", "height")]
            if not all(sides) or not all(float(side[1]) for side in sides):
                return ""
            about["viewBox"] = "0 0 %s %s" % tuple(side[1] for side in sides)
        edge = str((SIDE - INSIDE) // 2)
        about.update(x=edge, y=edge, width=str(INSIDE), height=str(INSIDE))
        inside = self._children(top)
        return "%s%s</svg>" % (self._open("svg", about), inside) if inside else ""

    def _find(self, element):
        for child in _flat(element.given.get("children")):
            name = child.given.get("id")
            if child.kind in COLOURS | CUTS and isinstance(name, str):
                self._parts[name] = "p%d" % len(self._parts)
            self._find(child)

    def _about(self, element):
        given = dict(element.given)
        if isinstance(given.get("style"), dict):
            given.update(given["style"])
        about = {}
        for name, value in given.items():
            own = NAMES.get(str(name).replace("-", "").lower())
            if own in ("mask", "clip-path") and self._cutting:
                continue
            if own and type(value) in (str, int, float) and (words := self._words(value)):
                about[own] = words
        if element.kind in COLOURS | CUTS and given.get("id") in self._parts:
            about["id"] = self._parts[given["id"]]
        return about

    def _words(self, value):
        words = str(value).strip()
        self._size += len(words)
        if self._size > DRAWING_MAX:
            raise ValueError("too large")
        if inner := INNER.match(words):
            return "url(#%s)" % self._parts[inner[1]] if inner[1] in self._parts else ""
        # "url(" would name something else, and "var(" a colour of a page that is not there.
        return words if PLAIN.match(words) and not re.search(r"(?i)url|var\s*\(", words) else ""

    def _open(self, kind, about):
        return "<%s%s>" % (
            kind,
            "".join(" %s=%s" % (name, quoteattr(about[name])) for name in about),
        )

    def _children(self, element):
        whole = []
        for child in _flat(element.given.get("children")):
            self._shapes += 1
            if self._shapes > SHAPES_MAX:
                raise ValueError("too many shapes")
            if child.kind == "defs":
                whole.append(self._children(child))
            elif child.kind == "image":
                whole.append(self.picture(child))
            elif child.kind in SHAPES | COLOURS | CUTS:
                around, self._cutting = self._cutting, self._cutting or child.kind in CUTS
                inside = self._children(child)
                self._cutting = around
                whole.append(
                    "%s%s</%s>" % (self._open(child.kind, self._about(child)), inside, child.kind)
                )
        return "".join(whole)

    def picture(self, element, **place):
        found = self._picture(element.given.get("src") or element.given.get("href"))
        if not found:
            return ""
        about = {name: value for name, value in self._about(element).items() if name in PLACE}
        return self._open("image", {**about, **place, "href": found}) + "</image>"


PLACE = ("x", "y", "width", "height", "transform", "opacity")


def _flat(children):
    if isinstance(children, Element):
        return [children]
    if not isinstance(children, (list, tuple)):
        return []
    return [one for child in children for one in _flat(child)]


def _likely(source):
    """Where the plugin's own icon may stand, the likeliest first. The object that is given back mostly comes last."""
    found = []
    for match in ICON.finditer(source):
        beside = source[max(0, match.start() - 1500) : match.end() + 1000]
        sure = sum(much for word, much in BESIDE if re.search(word, beside))
        if sure >= ENOUGH:
            # `{ icon, … }` is short for `{ icon: icon, … }`.
            found.append((sure, match.end() if ":" in match[0] else match.start()))
    return [place for _, place in sorted(found, reverse=True)[:TRIES]]


def _own_picture(package):
    """A picture of the plugin's folder as words for the drawing, or ""."""

    def picture(address):
        if not isinstance(address, str):
            return ""
        if address.startswith("data:image/"):
            try:
                data = base64.b64decode(address.partition(";base64,")[2], validate=True)
            except ValueError:
                return ""
        elif address.startswith(DECKY):
            parts = PurePosixPath(unquote(address.removeprefix(DECKY))).parts[1:]
            data = _read(package, ("dist", *parts)) or _read(package, parts)
        else:
            return ""
        try:
            kind = fy_image.check(data, PICTURE_MAX, points=1_000_000)[0]
        except fy_image.ImageError:
            return ""
        return "data:%s;base64,%s" % (fy_image.MIME[kind], base64.b64encode(data).decode())

    return picture


def _read(package, parts, most=PICTURE_MAX):
    try:
        with _open(package, parts) as file:
            data = file.read(most + 1)
    except OSError:
        return b""
    return data if len(data) <= most else b""


def draw(package):
    try:
        return _draw(package)
    finally:
        _give_back()


def _give_back():
    """The text of a plugin takes up to some MB for a moment. Without this, Framey would keep them."""
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except (AttributeError, OSError):
        pass  # Not every C library has it.


def _draw(package):
    source = _read(package, ("dist", "index.js"), TEXT_MAX).decode("utf-8", "replace")
    for place in _likely(source):
        text = Text(source, _call, CREATES + WRAPS)
        try:
            top = _made(text, text.value(place))
            if top is None:
                continue
            drawing = _Drawing(_own_picture(package))
            edge, inside = str((SIDE - INSIDE) // 2), str(INSIDE)
            if top.kind == "img":
                whole = drawing.picture(top, x=edge, y=edge, width=inside, height=inside)
            else:
                whole = drawing.write(top)
        except Exception:  # Text of another person can be anything. Then there is no icon yet.
            continue
        if whole:
            return (
                '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" color="#fff">%s</svg>'
                % (SIDE, SIDE, SIDE, SIDE, whole)
            ).encode()
    return b""
