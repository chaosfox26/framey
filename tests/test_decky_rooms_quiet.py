"""No mistake of a plugin may reach Steam's own error reporter, which sends to Valve. React writes every mistake it catches
to the page's `console.error`, and there the reporter sits. Steam's own errors go there as they always did, and nobody
touches the reporter. On the stand-in for Steam, with the real React. Every plugin here is made up."""

import asyncio
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import rooms_case  # noqa: E402
import test_decky_rooms_mistakes as mistakes  # noqa: E402

badge = rooms_case.badge
drawn = mistakes.drawn
OOPS = "throw new Error('made up')"
COUNT = "const [n, more] = React.useState(0); steam.more = more; "


def part(make):
    """Puts a part of the plugin's own between "Play" and "Notes". `make` is what stands behind `const Part =`."""
    return (
        rooms_case.PAGES_HEAD % {"name": "a"}
        + "const Part = %s;\n" % make
        + drawn("put(h(Part, { key: 'a' }))").split("\n", 1)[1]
    )


def shown(more="", inside="h('u', null, '[a]')"):
    return part("() => { %s; return %s; }" % (more, inside))


# At once, when the piece is drawn for the first time.
AT_ONCE = {
    "its part fails": shown(OOPS),
    "its part fails after a hook": shown("React.useState(0); " + OOPS),
    "a hook's own function fails": shown("React.useMemo(() => { %s; }, [])" % OOPS),
    "an effect": shown("React.useEffect(() => { %s; }, [])" % OOPS),
    "a layout effect": shown("React.useLayoutEffect(() => { %s; }, [])" % OOPS),
    "an insertion effect": shown("React.useInsertionEffect(() => { %s; }, [])" % OOPS),
    "listening to a store": shown("React.useSyncExternalStore(() => { %s; }, () => 1)" % OOPS),
    "a handle for others": shown("React.useImperativeHandle(React.useRef(), () => { %s; })" % OOPS),
    "a ref": shown(inside="h('u', { ref() { %s; } }, '[a]')" % OOPS),
    "draws an object": shown(inside="{ made: 'up' }"),
    "draws an object deep inside": shown(
        inside="h('u', null, ['x', h('b', { key: 1 }, { made: 'up' })])"
    ),
    "draws a part that is not there": shown(inside="h('u', null, h(undefined))"),
    "draws a part of its own that fails": shown(inside="h('u', null, h(() => { %s; }))" % OOPS),
    "a class that fails": part("class extends React.Component { render() { %s; } }" % OOPS),
    "a class that cannot begin": part(
        "class extends React.Component { constructor(p) { super(p); %s; } render() { return 'x'; } }"
        % OOPS
    ),
    "a class that fails once it is there": part(
        "class extends React.Component { componentDidMount() { %s; } render() { return 'x'; } }"
        % OOPS
    ),
    "a class that draws an object": part(
        "class extends React.Component { render() { return { made: 'up' }; } }"
    ),
    "a part in memo": part("React.memo(() => { %s; })" % OOPS),
    "a part in forwardRef": part("React.forwardRef(() => { %s; })" % OOPS),
    "a part in both": part("React.memo(React.forwardRef(() => { %s; }))" % OOPS),
    "a part that cannot be loaded": part("React.lazy(() => Promise.reject(new Error('made up')))"),
    "a loaded part that fails": part("React.lazy(async () => ({ default: () => { %s; } }))" % OOPS),
    "a style that is text": shown(inside="h('u', { style: 'color: red' }, '[a]')"),
    "text inside a picture": shown(inside="h('img', null, 'made up')"),
    "HTML in the wrong form": shown(inside="h('u', { dangerouslySetInnerHTML: 'made up' })"),
    "a ref that is text": shown(inside="h('u', { ref: 'made up' })"),
    "an element where a part belongs": shown(inside="h('u', null, h(h('b')))"),
    "a transition": shown(
        "React.useEffect(() => { React.startTransition(() => { %s; }); }, [])" % OOPS, "'[a]'"
    ),
    "a transition that fails in the end": shown(
        "React.useEffect(() => { React.startTransition(async () => { %s; }); }, [])" % OOPS, "'[a]'"
    ),
    "the next step of a counter": shown(
        "const [, go] = React.useReducer(() => { %s; }, 0); React.useEffect(() => go(), [])" % OOPS
    ),
    "a control of Framey's in its own part": shown(
        inside="h(D.DropdownItem, { label: { made: 'up' }, rgOptions: [] })"
    ),
    "a function that a context's reader calls": shown(
        inside="h(React.createContext(1).Consumer, null, () => { %s; })" % OOPS
    ),
}
AT_ONCE |= {
    "a ref that is a number": shown(inside="h('u', { ref: 5 }, '[a]')"),
    "a ref that is a number, on a class of its own": shown(
        inside="h(class extends React.Component { render() { return 'x'; } }, { ref: 5 })"
    ),
    "objects in a Set": shown(inside="h('u', null, new Set([{ made: 'up' }]))"),
    "objects from a list that is walked": shown(
        inside="h('u', null, new Map([['a', { made: 'up' }]]).values())"
    ),
    "draws a list that is walked, with objects": shown(inside="new Set([{ made: 'up' }]).values()"),
    "an object in a context's part": shown(
        inside="h(React.createContext(1).Provider, { value: 2 }, { made: 'up' })"
    ),
    "an object from a context's reader": shown(
        inside="h(React.createContext(1).Consumer, null, () => ({ made: 'up' }))"
    ),
    "an object in a portal": shown(
        inside="window.SP_REACTDOM.createPortal({ made: 'up' }, document.body)"
    ),
    "a class name without a text": shown(
        inside="h('u', { className: Object.create(null) }, '[a]')"
    ),
    "a title whose text fails": shown(
        inside="h('u', { title: { toString() { %s; } } }, '[a]')" % OOPS
    ),
    "a style value whose text fails": shown(
        inside="h('u', { style: { width: { toString() { %s; } } } }, '[a]')" % OOPS
    ),
    "a value of a field without a text": shown(
        inside="h('input', { value: Object.create(null), onChange() {} })"
    ),
    "a field with two beginnings": shown(inside="h('textarea', { defaultValue: 'x' }, 'y')"),
    "a part made around one that is not there": shown(inside="h(React.memo(undefined))"),
    "a loaded thing as a child, that fails": part(
        "(() => { const it = React.lazy(() => Promise.reject(new Error('made up'))); return () => h('u', null, it); })()"
    ),
    "a promise as a child, that fails": part(
        "(() => { const never = Promise.reject(new Error('made up')); return () => h('u', null, never); })()"
    ),
    "a promise as a child, that brings an object": part(
        "(() => { const it = Promise.resolve({ made: 'up' }); return () => h('u', null, it); })()"
    ),
    "sets its state without end while drawing": shown(
        "const [n, set] = React.useState(0); set(n + 1)"
    ),
    "sets its state without end once it is there": shown(
        "const [n, set] = React.useState(0); React.useLayoutEffect(() => set(n + 1))"
    ),
}
# Later: it is on the screen already, and steam.more(1) has it drawn again.
LATER = {
    "fails later": shown(COUNT + "if (n) " + OOPS),
    "fails later between its hooks": shown(
        COUNT + "if (n) %s; React.useEffect(() => {}); React.useRef(1)" % OOPS
    ),
    "fewer hooks later": shown(
        COUNT + "if (n) return 'x'; React.useEffect(() => {}); React.useRef(1)"
    ),
    "more hooks later": shown(COUNT + "if (n) React.useRef(1)"),
    "draws an object later": shown(COUNT, "n ? { made: 'up' } : '[a]'"),
    "an effect later": shown(COUNT + "React.useEffect(() => { if (n) %s; })" % OOPS),
    "what an effect does at its end": shown(COUNT + "React.useEffect(() => () => { %s; })" % OOPS),
    "a class's next state": part(
        "class extends React.Component { componentDidMount() { steam.more = () => this.setState(() => { %s; }); } render() { return '[a]'; } }"
        % OOPS
    ),
    "after a class's next state": part(
        "class extends React.Component { componentDidMount() { steam.more = () => this.setState({}, () => { %s; }); } render() { return '[a]'; } }"
        % OOPS
    ),
    "a class that fails later": part(
        "class extends React.Component { state = {}; componentDidMount() { steam.more = n => this.setState({ n }); }"
        " render() { if (this.state.n) %s; return '[a]'; } }" % OOPS
    ),
    "a class that ends badly": part(
        "class extends React.Component { state = {}; componentDidMount() { steam.more = n => this.setState({ n }); }"
        " componentDidUpdate() { %s; } render() { return '[a]'; } }" % OOPS
    ),
    "a part in memo, asked whether it is the same": part(
        "(() => { const Same = React.memo(() => '[a]', () => { %s; }); return () => { %s return h(Same, { n }); }; })()"
        % (OOPS, COUNT)
    ),
    "a click": shown(
        inside="h('u', { onClick() { %s; }, ref(it) { steam.more = () => it.click(); } }, '[a]')"
        % OOPS
    ),
    "a click on what is no function": shown(
        inside="h('u', { onClick: 'made up', ref(it) { steam.more = () => it.click(); } }, '[a]')"
    ),
    "a click on a control of Framey's": shown(
        inside="h('u', { ref(it) { steam.more = () => it.querySelector('button').click(); } }, h(D.DialogButton, { onClick() { %s; } }, 'x'))"
        % OOPS
    ),
}
# Unusual, but right: React draws all of these, so they stay. steam.more(1), (2), (3) has them drawn again.
INNER = "(() => { const Inner = ({ n }) => { %s }; return () => { %s return h('u', null, h(Inner, { n })); }; })()"
SOUND = {
    "a part that returns before its first hook": (
        part(
            INNER
            % ("if (!n) return '[early]'; const [x] = React.useState('[hooks]'); return x;", COUNT)
        ),
        ["[early]", "[hooks]", "[hooks]", "[hooks]"],
    ),
    "a part with hooks only now and then": (
        part(
            INNER
            % (
                "if (n % 2) return '[none' + n + ']'; const [x] = React.useState('[hooks'); return x + n + ']';",
                COUNT,
            )
        ),
        ["[hooks0]", "[none1]", "[hooks2]", "[none3]"],
    ),
    "sets its state while drawing": (
        part(
            INNER
            % (
                "const [x, set] = React.useState(0); if (x !== n) set(n); return '[x' + x + ']';",
                COUNT,
            )
        ),
        ["[x0]", "[x1]", "[x2]", "[x3]"],
    ),
    "drawn again 25 times at once, as often as React allows": (
        part(
            INNER
            % (
                "const [x, set] = React.useState(0), to = n ? 25 * n : 0; if (x < to) set(x + 1); return '[r' + x + ']';",
                COUNT,
            )
        ),
        ["[r0]", "[r25]", "[r50]", "[r75]"],
    ),
    "made smaller in 40 steps until it fits": (
        part(
            INNER
            % (
                "const [x, set] = React.useState(40); React.useLayoutEffect(() => { if (x > n) set(x - 1); }); return h(Leaf, { x });",
                COUNT,
            )
        ).replace("const Part =", "const Leaf = ({ x }) => '[' + x + ']';\nconst Part =", 1),
        ["[0]", "[0]", "[0]", "[0]"],
    ),
    "HTML that is nothing beside children": (
        shown(COUNT, "h('u', { dangerouslySetInnerHTML: { __html: null } }, '[h' + n + ']')"),
        ["[h0]", "[h1]", "[h2]", "[h3]"],
    ),
    "a ref that is text on a part of its own": (
        shown(
            COUNT + "const P = React.useMemo(() => p => '[' + p.ref + p.n + ']', [])",
            "h('u', null, h(P, { ref: 'x', n }))",
        ),
        ["[x0]", "[x1]", "[x2]", "[x3]"],
    ),
    "a Set, and a Map's values": (
        shown(COUNT, "h('u', null, new Set(['[s', n]), new Map([['a', ']']]).values())"),
        ["[s0]", "[s1]", "[s2]", "[s3]"],
    ),
    "draws a list that is walked": (
        shown(COUNT, "new Set(['[w', n, ']']).values()"),
        ["[w0]", "[w1]", "[w2]", "[w3]"],
    ),
    "a promise as a child, and one that brings a part": (
        part(
            "(() => { const it = Promise.resolve('[p'), L = React.lazy(async () => ({ default: ({ n }) => n + ']' }));"
            " return () => { %s return h('u', null, it, h(L, { n })); }; })()" % COUNT
        ),
        ["[p0]", "[p1]", "[p2]", "[p3]"],
    ),
    "a context, its reader and a portal": (
        part(
            "(() => { const C = React.createContext('no'); return () => { %s return h(C.Provider, { value: '[c' + n + ']' },"
            " h('u', null, h(C.Consumer, null, x => x)), window.SP_REACTDOM.createPortal('', document.body)); }; })()"
            % COUNT
        ),
        ["[c0]", "[c1]", "[c2]", "[c3]"],
    ),
    "a class name that is an object with a text": (
        shown(COUNT, "h('u', { className: { toString: () => 'x' + n } }, '[o' + n + ']')"),
        ["[o0]", "[o1]", "[o2]", "[o3]"],
    ),
}
# Away from any drawing. steam.more() begins it.
ELSEWHERE = {
    "a promise": "Promise.reject(new Error('made up'))",
    "an async function": "(async () => { %s; })()" % OOPS,
    "a timer": "setTimeout(() => { %s; })" % OOPS,
    "the browser's next picture": "requestAnimationFrame(() => { %s; }); setTimeout(() => { %s; })"
    % (OOPS, OOPS),
    "its own console.error": "console.error('made up', new Error('made up'))",
    "its own console.assert": "console.assert(false, 'made up')",
    "its own reportError": "reportError(new Error('made up'))",
}


class Quiet(rooms_case.GameCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.assertEqual(await self.on("b", badge("b")), {"on": True})
        await self.ready()

    async def nothing_arrived(self):
        await asyncio.sleep(0.4)
        self.assertEqual(await self.ask("[steam.reports, steam.heard]"), [[], []])

    async def begin(self, code, **more):
        await self.ask("steam.reports.length = steam.heard.length = 0; delete steam.more; 1")
        self.assertEqual(await self.on("a", code), {"on": True})
        await self.open(**more)

    async def failures(self):
        await self.look()
        return sum(self.note("a")["failures"].values())

    async def test_the_reporter_hears_steam_s_own_errors(self):
        """So that silence below means something."""
        await self.ask("steam.draw = () => { throw new Error('Steam has a bad day'); }; 1")
        await self.open()
        await self.shows("STEAM'S PAGE IS REPLACED BY AN ERROR")
        self.assertIn("Steam has a bad day", " ".join(await self.ask("steam.reports")))

    async def test_a_mistake_as_the_page_is_drawn(self):
        for name, code in AT_ONCE.items():
            with self.subTest(name):
                await self.begin(code)
                await self.nothing_arrived()
                self.assertIn("[b] Notes", await self.ask("steam.text()"))
                self.assertGreater(await self.failures(), 0, "nobody noticed")
                await self.rooms.turn_off("a")
                await self.shows("Play [b] Notes")

    async def test_a_mistake_in_its_panel(self):
        """The panel is a drawing of Framey's own, where React is told to be quiet."""
        main = (
            "window.SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow.document"
        )
        await self.ask(
            "(() => { const spot = %s.createElement('div'); spot.id = 'spot'; spot.style.height = '300px'; %s.body.append(spot); })()"
            % (main, main)
        )
        for name, code in AT_ONCE.items():
            with self.subTest(name):
                code = code[: code.index("const patch = ")]
                await self.ask("steam.reports.length = steam.heard.length = 0; 1")
                code += "export default () => ({ content: h('p', null, 'panel ', h(Part)) });"
                self.assertEqual(await self.on("a", code), {"on": True})
                self.assertTrue(
                    await self.ask("__frameyRooms.show('a', %s.getElementById('spot'))" % main)
                )
                await self.nothing_arrived()
                self.assertGreater(await self.failures(), 0, "nobody noticed")
                await self.rooms.turn_off("a")

    async def test_steam_s_own_errors_go_on_while_plugins_are_there(self):
        self.assertEqual(await self.on("a", badge("a")), {"on": True})
        await self.open()
        await self.shows("Play [a][b] Notes")
        await self.ask(
            "steam.reports.length = 0; steam.draw = () => { throw new Error('Steam has a bad day'); }; steam.redraw(); 1"
        )
        await self.shows("STEAM'S PAGE IS REPLACED BY AN ERROR")
        self.assertIn("Steam has a bad day", " ".join(await self.ask("steam.reports")))
        await self.ask("steam.reports.length = 0; console.error('Steam says so itself'); 1")
        self.assertEqual(await self.ask("steam.reports"), ["error: Steam says so itself"])

    async def test_a_mistake_later(self):
        for name, code in LATER.items():
            with self.subTest(name):
                await self.begin(code)
                for _ in range(100):
                    if await self.ask("!!steam.more"):
                        break
                    await asyncio.sleep(0.05)
                await self.nothing_arrived()
                self.assertEqual(await self.failures(), 0)
                await self.ask("steam.more(1); 1")
                await self.nothing_arrived()
                self.assertIn("[b] Notes", await self.ask("steam.text()"))
                self.assertGreater(await self.failures(), 0, "nobody noticed")
                await self.rooms.turn_off("a")
                await self.shows("Play [b] Notes")

    async def test_what_react_draws_is_not_called_a_mistake(self):
        for name, (code, texts) in SOUND.items():
            with self.subTest(name):
                await self.begin(code)
                for n, text in enumerate(texts):
                    if n:
                        await self.ask("steam.more(%d); 1" % n)
                    await self.shows("Play %s[b] Notes" % text)
                await self.nothing_arrived()
                self.assertEqual(await self.failures(), 0)
                await self.rooms.turn_off("a")

    async def test_a_mistake_in_what_it_makes_of_steam_s_page(self):
        for name, code in mistakes.MISTAKES.items():
            with self.subTest(name):
                await self.begin(code)
                await self.shows("Play [b] Notes")
                await self.nothing_arrived()
                await self.rooms.turn_off("a")

    async def test_a_call_that_fails_and_that_nobody_looks_at(self):
        host = self.rooms.host

        async def fails(*_):
            raise LookupError("made up")

        host.TOKS, host.new_tok, host.NOAUTH = {}, lambda pid: "made-up-" + pid, {"error": "no"}
        host.enabled = host.backend_ok = lambda _: True
        host.payload_max, host.backend = lambda _: 1 << 19, fails
        for name, begins, ends in (
            (
                "now",
                "api.call('x', 1); api.injectCssIntoTab('Nothing', 'i{}'); fetch('nowhere');",
                "",
            ),
            ("later", "steam.later = () => api.call('x', 1);", "api.call('bye', 1);"),
        ):
            code = rooms_case.PAGES_HEAD.replace("{ routerHook }", "api") % {"name": name}
            code += begins + "\nexport default () => ({ onDismount() { %s } });" % ends
            self.assertEqual(await self.on(name, code), {"on": True})
            await asyncio.sleep(0.3)
            await self.rooms.turn_off(name)
        await self.ask("steam.later(), 1")
        await asyncio.sleep(0.3)
        self.assertEqual(await self.ask("steam.heard"), [], "it would go out to Valve")

    async def test_a_mistake_away_from_any_drawing(self):
        for name, code in ELSEWHERE.items():
            with self.subTest(name):
                await self.begin(
                    rooms_case.HEAD + "steam.more = () => { %s; };\n" % code + mistakes.NONE
                )
                await self.ask("steam.more(); 1")
                await self.nothing_arrived()
                await self.rooms.turn_off("a")


if __name__ == "__main__":
    unittest.main()
