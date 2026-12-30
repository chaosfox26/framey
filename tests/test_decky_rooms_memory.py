"""What rooms cost and whether they give it back: 20 made-up plugins turned on and off 50 times, through the front
door, with the watcher's debugger on. Prints what it measured. Takes a few minutes; FRAMEY_ROUNDS makes it shorter.
No closed room may still be in memory after any round: the browser is asked for each of them by name."""

import asyncio
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import steam_standin as standin  # noqa: E402
import rooms_case as watched  # noqa: E402

ROUNDS = int(os.environ.get("FRAMEY_ROUNDS", 50))
# Leaves everything behind that a careless plugin leaves: a timer, a listener on its window, a lent function that Steam
# keeps, a part always on screen, a panel in Steam's page and 100 kB of its own. It has also looked at every game, listens
# to Steam, which keeps the listeners, and waits for an answer that never comes.
CARELESS = (
    watched.HEAD
    + """
const mine = new Array(12800).fill(1.5);
setInterval(() => mine.length, 1000);
addEventListener('message', () => mine.length);
const lent = parent.__frameyRooms.room(%s).lend(() => mine.length);
steam.kept.push(lent);
appStore.allApps.filter(game => game.tags.length > mine.length);
SteamClient.Apps.RegisterForNews(() => mine.length);
CONNECTED.routerHook.addGlobalComponent('mine', () => {
    const [n] = R.useState(mine.length);
    R.useEffect(() => { steam.drawn = (steam.drawn || 0) + 1; }, []);
    return h('b', { onClick: () => mine.pop() }, 'n' + n);
});
appStore.GetNever().then(() => mine.length);
const find = name => window.DFL.findModuleExport(it => it?.[name]), sleep = find('RegisterForNotifyResumeFromSuspend');
find('m_history').m_history.listen(() => mine.length);
sleep.RegisterForNotifyRequestSuspend(() => mine.length);
sleep.RegisterForNotifyResumeFromSuspend(() => mine.length);
find('GamepadUIAudio').GamepadUIAudio.PlayNavSound(mine.length %% 20);
window.DFL.findModuleExport(it => typeof it === 'function' && it.toString().includes('fireImmediately'))(() => mine.length, () => mine.length);
const { Menu } = window.DFL.findModule(it => it?.Menu), before = Menu.prototype.render;
Menu.prototype.render = function () { return mine.length && before.call(this); };
function Panel() { const [n] = R.useState(mine.length); return h('button', { onClick: () => mine.pop() }, 'n' + n); }
export default () => ({ content: h(Panel) });
"""
)


def careless(name):
    """Decky's part gives its functions only to the plugin whose name was asked for, as Decky does."""
    return CARELESS.replace("CONNECTED", watched.API % {"name": name}) % json.dumps(name)


# What Steam keeps lies in a list of Steam's own page. A list made by a plugin would belong to the plugin's room, and
# would itself keep that room.
LIBRARY = """(() => {
    steam.kept = [];
    steam.opened = [];
    const never = new Promise(() => {});
    appStore.allApps = Array.from({ length: 2000 }, (_, n) => ({ appid: n, tags: [n] }));
    appStore.GetNever = () => never;
    const keeps = fn => { steam.kept.push(fn); return { unregister() {} }; };
    SteamClient.Apps.RegisterForNews = keeps;
    SteamClient.System = {};
    SteamClient.User = { RegisterForPrepareForSystemSuspendProgress: keeps, RegisterForResumeSuspendedGamesProgress: keeps };
    SteamUIStore.GamepadUIAudio = { PlayNavSound() {}, AudioPlaybackManager: {} };
})()"""
# Every room that will be closed is noted in a way that does not keep it, and shown.
SHOW = """(() => {
    for (const frame of document.querySelectorAll('iframe')) {
        const id = frame.getAttribute('data-framey-room');
        if (id !== 'stays') steam.opened.push(['%d:' + id, new WeakRef(frame.contentWindow.Object)]);
        __frameyRooms.show(id, document.body);
    }
    return steam.opened.length;
})()"""
ON_TOP = (
    "[...SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow.document"
    ".querySelectorAll('[data-framey-room]')].map(box => box.textContent)"
)
ALIVE = "steam.opened.filter(room => room[1].deref()).map(room => room[0])"


@unittest.skipIf(standin.missing(), "NOT RUN: " + standin.missing())
class Memory(watched.RoomsCase):
    async def test_twenty_plugins_on_and_off_fifty_times(self):
        await self.ask(LIBRARY)
        await self.on("stays", watched.CALM)
        names = ["plugin-%d" % n for n in range(20)]
        rounds, alive = {}, {}
        start = await self.measured()
        for round_ in range(1, ROUNDS + 1):
            for name in names:
                self.assertEqual(await self.on(name, careless(name)), {"on": True})
            self.assertEqual(await self.ask(SHOW % round_), 20 * round_)
            if round_ == 1:
                full = await self.measured()
            self.assertEqual(
                await self.ask(ON_TOP), ["n12800"] * 20, "each with its own part on top"
            )
            for name in names:
                await self.rooms.turn_off(name)
            self.assertEqual(await self.ask(ON_TOP), [])
            now = await self.measured()
            if round_ in (1, ROUNDS // 2, ROUNDS):
                rounds[round_] = now
            if still := await self.ask(ALIVE):
                alive[round_] = "%d, the first is %s" % (len(still), still[0])
        for round_, (mb, frames, documents) in {0: start, **rounds}.items():
            print(
                "round %d: %.2f MB, %d frames, %d documents" % (round_, mb, frames, documents),
                file=sys.stderr,
            )
        print("20 rooms open: %.2f MB more" % (full[0] - rounds[1][0]), file=sys.stderr)
        self.assertEqual(alive, {}, "closed rooms still in memory, after which round")
        half, whole = rounds[ROUNDS // 2], rounds[ROUNDS]
        self.assertEqual((half[1], whole[1]), (1, 1), "only the room that stays")
        self.assertLessEqual(whole[2], half[2] + 1, "closed rooms were cleared from memory")
        self.assertLessEqual(whole[2], start[2], "as many as before the first of them")
        self.assertLess(whole[0] - half[0], 2)
        self.assertLess(whole[0] - rounds[1][0], 4)
        await asyncio.sleep(0)


# Only what is written here; the tests of the borrowed class run in their own file.
for name in dir(watched.RoomsCase):
    if name.startswith("test_"):
        setattr(Memory, name, None)
del name


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([Memory("test_twenty_plugins_on_and_off_fifty_times")])


if __name__ == "__main__":
    unittest.main()
