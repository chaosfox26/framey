"""icon_text.py and js_values.py: a Decky plugin's icon, read from its text without running it. All plugins here are made up."""

import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from xml.etree import ElementTree

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from decky_runtime import icon_text
from decky_runtime.js_values import MISSING, STEPS, Text
from picture_fixture import png

GIVES_BACK = "var index = definePlugin(() => { return { content: h(Page), icon: %s, onDismount() {} }; });"
COLLECTED = """
function GenIcon(data) { return props => h(IconBase, Object.assign({attr: data.attr}, props), Tree2Element(data.child)); }
function FaLamp (props) { return GenIcon({"attr":{"viewBox":"0 0 8 8"},"child":[
  {"tag":"path","attr":{"d":"M1 1h6"},"child":[]}]})(props); }
"""
SVG = "{http://www.w3.org/2000/svg}"


class Case(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="framey-icon-text-")
        self.addCleanup(temporary.cleanup)
        self.package = Path(temporary.name).resolve()

    def put(self, path, content):
        file = self.package / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content if isinstance(content, bytes) else content.encode())

    def draw(self, icon, before=""):
        """The drawing as Framey writes it, read as XML, or None."""
        self.put("dist/index.js", before + GIVES_BACK % icon)
        self.words = icon_text.draw(self.package).decode()
        return ElementTree.fromstring(self.words) if self.words else None

    def shapes(self, icon, before=""):
        whole = self.draw(icon, before)
        self.assertIsNotNone(whole, icon)
        return [(node.tag.removeprefix(SVG), node.attrib) for node in whole[0].iter()][1:]


class Forms(Case):
    """The ways in which plugins write their icon."""

    def test_an_icon_of_a_collection(self):
        line = [("path", {"d": "M1 1h6"})]
        for icon in (
            "window.SP_REACT.createElement(FaLamp, null)",
            "SP_JSX.jsx(FaLamp, {})",
            "/* @__PURE__ */ (0, G.jsx)(FaLamp, {})",
            'React__default["default"].createElement(FaLamp, null)',
        ):
            self.assertEqual(self.shapes(icon, COLLECTED), line, icon)
        top = self.draw("jsx(FaLamp, {})", COLLECTED)[0]
        self.assertEqual((top.get("fill"), top.get("viewBox")), ("currentColor", "0 0 8 8"))

    def test_an_icon_that_the_plugin_draws_itself(self):
        svg = '("svg", { width: size, viewBox: "0 0 9 9", fill: "none", ...rest }, h("circle", { cx: 4.5, cy: "4", r: 2, strokeWidth: 1 }))'
        circle = [("circle", {"cx": "4.5", "cy": "4", "r": "2", "stroke-width": "1"})]
        for before in (
            "const Lamp = ({ size = '1em', ...rest }) => (h%s);" % svg,
            "function Lamp(props) { const size = props.size ?? 3, rest = {}; return h%s; }" % svg,
            "const Lamp = memo(function Lamp({ size, ...rest }) { return h%s; });" % svg,
            "const Own = ({ size, ...rest }) => { if (!size) { size = 1; } return h%s; }; const Lamp = Own;" % svg,
        ):
            self.assertEqual(self.shapes("h(Lamp, null)", before), circle, before)
        self.assertEqual(self.shapes("lamp", "let lamp = h%s;" % svg), circle)
        self.put("dist/index.js", "const icon = h%s; definePlugin(() => ({ content: h(Page), icon, onDismount() {} }));" % svg)
        self.assertIn(b"<circle", icon_text.draw(self.package))

    def test_the_forms_of_two_more_collections(self):
        lines = 'const Lamp = createLucideIcon("Lamp", [["path", { d: "M1 2", key: "x" }]]);'
        self.assertEqual(self.shapes("h(Lamp, {})", lines), [("path", {"d": "M1 2"})])
        solid = 'var faLamp = { prefix: "fas", iconName: "lamp", icon: [512, 256, [], "f0", "M3 4"] };'
        self.assertEqual(
            self.shapes("h(FontAwesomeIcon, { icon: faLamp })", solid), [("path", {"d": "M3 4"})]
        )

    def test_gradients_masks_and_their_names(self):
        shapes = self.shapes(
            'h("svg", { viewBox: "0 0 9 9" }, h("defs", null, '
            'h("linearGradient", { id: "warm" }, h("stop", { offset: "0", stopColor: "#f00" })), '
            'h("mask", { id: "hole" }, h("rect", { width: 9, height: 9, mask: "url(#hole)" }))), '
            'h("path", { d: "M0 0", fill: "url(#warm)", mask: "url(#hole)", stroke: "url(#none)" }))'
        )
        names = [kind for kind, _ in shapes]
        self.assertEqual(names, ["linearGradient", "stop", "mask", "rect", "path"])
        self.assertEqual(shapes[1][1], {"offset": "0", "stop-color": "#f00"})
        self.assertNotIn("mask", shapes[3][1])
        path = shapes[4][1]
        self.assertEqual(path["fill"], "url(#%s)" % shapes[0][1]["id"])
        self.assertEqual(path["mask"], "url(#%s)" % shapes[2][1]["id"])
        self.assertNotIn("stroke", path)

    def test_an_icon_that_is_a_picture_of_the_plugin(self):
        self.put("dist/assets/lamp-12.png", png(20, 10))
        before = "var lamp = 'http://127.0.0.1:1337/plugins/Made Up/assets/lamp-12.png';"
        for icon in ('h("img", { src: lamp })', 'h("svg", { viewBox: "0 0 9 9" }, h("image", { href: lamp }))'):
            image = self.draw(icon, before).find(".//%simage" % SVG)
            self.assertTrue(image.get("href").startswith("data:image/png;base64,"), icon)

    def test_the_icon_of_the_plugin_and_not_one_of_its_buttons(self):
        page = COLLECTED + 'const Page = () => h(Button, { icon: h("svg", { viewBox: "0 0 1 1" }, h("rect")) });'
        self.assertEqual(self.shapes("h(FaLamp)", page + " " * 3000), [("path", {"d": "M1 1h6"})])


class NothingElse(Case):
    """No word of the plugin gets into the drawing unread."""

    def test_no_script_no_address_and_no_other_part(self):
        self.draw(
            'h("svg", { viewBox: "0 0 9 9", onload: "alert(1)", style: { fill: "url(https://made.up/a)" } }, '
            'h("script", null, "alert(1)"), h("foreignObject", null, h("p")), h("style", null, "@import url(x)"), '
            'h("use", { href: "https://made.up/#a" }), h("image", { href: "https://made.up/a.png" }), '
            'h("path", { d: "M0 0\\"><script>", fill: "red\\" onload=\\"alert(1)" }), h("circle", { r: 1 }))'
        )
        self.assertNotRegex(self.words, re.compile(r"script|alert|made|import|onload|foreign|<use|<p\b", re.I))
        self.assertIn("<circle", self.words)

    def test_a_picture_from_beside_the_plugin_or_through_a_link_is_not_taken(self):
        self.put("dist/a.txt", "x")
        (self.package.parent / "framey-made-up-other.png").write_bytes(png(9, 9))
        self.addCleanup((self.package.parent / "framey-made-up-other.png").unlink)
        (self.package / "dist/link.png").symlink_to(self.package.parent / "framey-made-up-other.png")
        root = "http://127.0.0.1:1337/plugins/Made Up/"
        for path in ("link.png", "../../framey-made-up-other.png", "%2e%2e/%2e%2e/framey-made-up-other.png", "a.txt"):
            self.assertIsNone(self.draw('h("img", { src: "%s" })' % (root + path)), path)

    def test_what_the_text_does_not_say_gives_no_icon(self):
        for icon in ("Steam.icons.lamp()", "h(Steam.Lamp)", "null", "h(Lamp)", 'h("svg", null)', 'h("div")', "{", "h("):
            self.assertIsNone(self.draw(icon), icon)
        self.assertEqual(icon_text.draw(self.package / "none"), b"")

    def test_a_strange_text_ends_soon(self):
        loop = "const A = () => h(A); const B = () => h(C); const C = () => h(B);"
        wide = "".join("a%d = [a%d, a%d];" % (n, n + 1, n + 1) for n in range(60))
        many = "h('svg', {viewBox: '0 0 1 1'}, %s)" % ",".join(["h('rect')"] * 400)
        started = time.process_time()
        for icon, before in (("h(A)", loop), ("h(B)", loop), ("a0", wide), ("(" * 5000, ""), (many, ""), ("`${" * 900, "")):
            self.assertIsNone(self.draw(icon, before), icon[:20])
        self.assertLess(time.process_time() - started, 20)


class Values(unittest.TestCase):
    def test_plain_values(self):
        for text, value in {
            "'a\\x41\\n' + 1": "aA\n1",
            "`${2 * 3 + 1}px`": "7px",
            "[1, .5, ...[2], -3]": [1, 0.5, 2, -3],
            "{a: 1, 'b': !0, ...{c: null}, d() { return '}' }, e}": {"a": 1, "b": True, "c": None, "e": MISSING},
            "x === 1 ? 'yes' : 'no'": "yes",
            "false || null ?? 'last'": "last",
            "(a => a.b)({b: 4})": 4,
            "(({a, b = a}) => { const c = b + 1; return c; })({a: 1})": 2,
            "/['\"]/.test(y)": MISSING,
            "'open": MISSING,
        }.items():
            self.assertEqual(Text(text + ";var x = 1").value(0), value, text)

    def test_words_that_double_themselves_do_not_fill_the_memory(self):
        for form in ("%s + %s", "`${%s}${%s}`"):
            names = ["a%d" % n for n in range(40)]
            twice = "".join("const %s = %s;" % (a, form % (b, b)) for a, b in zip(names, names[1:]))
            text = "%sconst a39 = 'word'; (a0)" % twice
            self.assertIs(Text(text).value(text.rindex("(")), MISSING, form)

    def test_reading_has_an_end(self):
        text = Text("[" + "1," * STEPS + "]")
        self.assertIs(text.value(0), MISSING)


if __name__ == "__main__":
    unittest.main()
