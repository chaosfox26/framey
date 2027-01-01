"""A plugin inside Steam sends the person to a place: which presses count, in a real browser, on the stand-in for Steam.
What Framey's service does with the place is tested in test_fy_steam_places.py. Every plugin here is made up.

No test here waits for a time in which something should have happened: it waits until the place was asked for, or until
the plugin was refused. The one pause makes sure that the next press is another one, and may be as long as it likes."""

import asyncio
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import rooms_case  # noqa: E402
import test_decky_rooms_plugin as base  # noqa: E402

APART = 0.4  # Longer than what counts as one press (room-api.js).
BUTTONS = """
const go = (label, onClick) => h(D.ButtonItem, { onClick }, label);
const to = number => D.Navigation.Navigate("/library/app/" + number);
const add = callable("add");
parent.steam.byItself = () => void setTimeout(() => to(13));
const Heard = () => {
    const at = React.useRef();
    React.useLayoutEffect(() => { at.current.addEventListener("click", () => setTimeout(() => to(45), 300)); }, []);
    return h("button", { ref: at }, "heard");
};
const Panel = () => h("div", null,
    go("game", () => { D.Router.CloseSideMenus(); D.Navigation.NavigateToLibraryTab(); to(42); }),
    go("link", () => SteamClient.URL.ExecuteSteamURL("steam://open/settings")),
    go("wrong", () => SteamClient.URL.ExecuteSteamURL("steam://run/42")),
    go("later", () => setTimeout(() => to(43), 300)),
    go("helper", async () => { await add(1); to(44); }),
    h(Heard),
    go("three", () => { for (const n of [1, 2, 3]) setTimeout(() => to(50 + n), 100 * n); }),
    go("runs", () => {
        const [its, steams] = [D.Router.WindowStore, SteamUIStore.WindowStore].map(it => it.VRGamepadUIMainWindowInstance);
        said.push(String(its === steams && D.Router.WindowStore.GamepadUIMainWindowInstance === steams));
    }));"""
BADGE = """return h(D.DialogButton, { onClick: () => setTimeout(() => D.Navigation.Navigate("/library/app/46"), 300) }, "badge")"""
STEAM_JS = """
Framey.register({ start(steam, api) {
    parent.steam.ownByItself = () => void setTimeout(() => api.steam.open("library").catch(error => parent.steam.said.push(error.code)));
    steam.game(box => {
        const button = box.ownerDocument.createElement("button");
        button.textContent = "own";
        button.addEventListener("click", () => setTimeout(() => api.steam.open("game", { appId: 47 }), 300));
        box.append(button);
    });
} });"""
STEAMS_WINDOW = "SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow"


class Places(base.Plugins, rooms_case.GameCase):
    # What the plugins of that file do is tested there.
    locals().update({name: None for name in dir(base.Plugins) if name.startswith("test_")})

    async def sent(self, title, *messages):
        """Messages to the pages with this title, as from the browser itself. With None: to each window of Steam's."""
        host, reached = self.steam.host(), 0
        for page in await host.tabs():
            its = page.get("title")
            if page.get("type") != "page" or (its != title if title else its == "SharedJSContext"):
                continue
            reached += 1
            ws = await host.WS.open(page["webSocketDebuggerUrl"])
            try:
                for number, (method, params) in enumerate(messages, 1):
                    await ws.send({"id": number, "method": method, "params": params})
                    while json.loads(await asyncio.wait_for(ws.recv(), 10)).get("id") != number:
                        pass
            finally:
                ws.abort()
        self.assertTrue(reached)

    async def by_hand(self):
        """A press somewhere in Steam's windows. The browser says so for about five seconds."""
        await self.sent(None, ("Runtime.evaluate", {"expression": "1", "userGesture": True}))

    async def mouse(self, words):
        """The browser's own mouse on this button of the plugin's panel."""
        x, y = await self.ask(
            """(() => {
                const b = [...steam.main().querySelectorAll('button')].find(x => x.textContent.includes(%s));
                b.scrollIntoView();
                let { left, top, width, height } = b.getBoundingClientRect(), w = b.ownerDocument.defaultView;
                while (w.frameElement) {
                    const around = w.frameElement.getBoundingClientRect();
                    left += around.left; top += around.top; w = w.parent;
                }
                steam.title = w.document.title; w.document.title = 'pressed here';
                return [left + width / 2, top + height / 2];
            })()"""
            % json.dumps(words)
        )
        at = {"x": x, "y": y, "button": "left", "clickCount": 1}
        await self.sent(
            "pressed here",
            *(
                ("Input.dispatchMouseEvent", {"type": kind, **at})
                for kind in ("mousePressed", "mouseReleased")
            ),
        )
        await self.ask("void (steam.spot.ownerDocument.defaultView.document.title = steam.title)")

    async def in_steam(self, words):
        """The controller's OK button on a button that a plugin has put on a page of Steam's."""
        await self.ask(
            "[...%s.document.querySelectorAll('button')].find(x => x.textContent.includes(%s)).click()"
            % (STEAMS_WINDOW, json.dumps(words))
        )

    def places(self):
        return [
            {key: value for key, value in arg.items() if key not in ("pid", "id")}
            for method, arg in self.asked
            if method == "steam_open"
        ]

    async def opens(self, how, label, place):
        """This press opens this place and no other."""
        await asyncio.sleep(APART)
        self.asked.clear()
        await how(label)
        await self.until(self.places)
        self.assertEqual(self.places(), [place], label)

    async def refused(self, times):
        """Until the plugin was told so often that nobody pressed."""
        count = "__frameyRooms.state().rooms.find(it => it.id === 'goes').failures.timer ?? 0"
        end = asyncio.get_running_loop().time() + 12
        while (now := await self.ask(count)) < times:
            self.assertLess(asyncio.get_running_loop().time(), end, "refused %d times" % now)
            await asyncio.sleep(0.05)
        self.assertEqual(now, times)

    async def goes(self, own_window=False):
        if "goes" not in self.rooms.state()["open"]:
            content = base.modern("Goes", "{ content: h(Panel) }", BUTTONS)
            self.put("goes", "Goes", {"dist/index.js": content, "main.py": base.HELPER})
            self.assertEqual(await self.on("goes"), {"on": True})
        self.assertEqual(await self.panel("goes", own_window), "")
        await self.reads("three")

    async def test_the_controllers_button_opens_a_place_like_any_other_press(self):
        """Steam answers the controller's OK button with `currentTarget.click()`: a click that its own script makes. This
        test once held that such a click opens nothing. Then every button of a Decky plugin was dead for a controller."""
        await self.goes()
        for running in ("undefined", "{ appid: 42 }"):  # A game that is open changes nothing.
            await self.ask("void (SteamUIStore.MainRunningApp = %s)" % running)
            await self.opens(self.press, "game", {"address": "/library/app/42"})
        await self.opens(self.press, "link", {"address": "steam://open/settings"})
        await self.opens(self.press, "wrong", {"address": "steam://run/42"})
        self.assertEqual({arg["pid"] for _, arg in self.asked}, {"goes"})
        await self.press("runs")
        await self.reads("true", "JSON.stringify(steam.said || [])")

    async def test_a_place_may_come_a_moment_after_the_press_in_either_window(self):
        for own_window in (False, True):
            await self.goes(own_window)
            for how in (self.press, self.mouse):
                for label, number in (("later", 43), ("helper", 44), ("heard", 45)):
                    with self.subTest(label, own_window=own_window, how=how.__name__):
                        address = "/library/app/%d" % number
                        await self.opens(how, label, {"address": address})

    async def test_a_press_on_the_plugins_own_page_in_steam_counts(self):
        """As one in its panel does. The part hears it by itself, and only the page can tell Framey of the press."""
        code = BUTTONS + (
            """
const Own = () => { const at = React.useRef();
    React.useLayoutEffect(() => { at.current.addEventListener("click", () => setTimeout(() => to(48), 300)); }, []);
    return h("button", { ref: at }, "own page"); };
routerHook.addRoute("/goes/own", Own);
parent.steam.toOwn = () => D.Navigation.Navigate("/goes/own");"""
        )
        code = base.modern("Goes", "{}", code).replace(
            "const { call,", "const { routerHook, call,", 1
        )
        self.put("goes", "Goes", {"dist/index.js": code, "main.py": base.HELPER})
        self.assertEqual(await self.on("goes"), {"on": True})
        await self.ask("steam.toOwn(); 1")
        find = (
            "[...%s.document.querySelectorAll('iframe')].flatMap(it => [...it.contentDocument.querySelectorAll('button')])"
            ".find(it => it.textContent === 'own page')" % STEAMS_WINDOW
        )
        await self.reads("true", "String(!!%s)" % find)

        async def click(label):
            await self.ask("void %s.click()" % find)

        await self.opens(click, "own page", {"address": "/library/app/48"})

    async def test_no_plugin_takes_the_person_away_by_itself(self):
        await self.goes()
        await self.ask("steam.byItself()")
        await self.refused(1)
        await self.by_hand()  # The person uses Steam's menus, and the plugin only waits for that.
        await self.ask("steam.byItself()")
        await self.refused(2)
        self.assertEqual(self.places(), [])
        await self.opens(self.press, "three", {"address": "/library/app/51"})
        await self.refused(4)
        await self.by_hand()
        await self.ask("steam.byItself()")
        await self.refused(5)
        self.assertEqual(self.places(), [{"address": "/library/app/51"}], "one press, one place")

    async def test_buttons_on_steams_own_pages(self):
        code = rooms_case.badge("b", inside=BADGE)
        self.assertEqual(await rooms_case.GameCase.on(self, "b", code), {"on": True})
        own = await rooms_case.GameCase.on(self, "own", STEAM_JS, kind="framey")
        self.assertEqual(own, {"on": True})
        await self.ready()
        await self.open()
        await self.reads("badge", "steam.text()")
        await self.reads("own", "steam.text()")
        await self.opens(self.in_steam, "badge", {"address": "/library/app/46"})
        await self.by_hand()
        await self.ask("steam.said ||= []; steam.ownByItself()")
        await self.reads("not_pressed", "JSON.stringify(steam.said)")
        await self.opens(self.in_steam, "own", {"place": "game", "appId": 47})


if __name__ == "__main__":
    unittest.main()
