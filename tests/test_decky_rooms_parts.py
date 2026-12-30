"""Steam's sounds, the page it shows, and news of sleep, wake and changed values, for a plugin in a room: they arrive, and whichever way
the room ends, nobody listens any more. In a real browser, on the stand-in for Steam. Plugin and sounds are made up."""

import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rooms_case import HEAD, RoomsCase  # noqa: E402

# Made up, in the form of Steam's own.
STEAM = """(() => {
    const ears = steam.ears = { sleep: new Set(), wake: new Set() };
    const hears = kind => fn => { ears[kind].add(fn); return { unregister() { ears[kind].delete(fn); } }; };
    steam.said = []; steam.did = [];
    SteamClient.System = { RequestSuspend() { steam.did.push("SLEEP"); } };
    SteamClient.User = {
        RegisterForPrepareForSystemSuspendProgress: hears("sleep"),
        RegisterForResumeSuspendedGamesProgress: hears("wake"),
    };
    SteamUIStore.GamepadUIAudio = {
        PlayNavSound(number) { steam.did.push(number); },
        AudioPlaybackManager: { PlayAudioURL(address) { steam.did.push(address); return this; } },
    };
    steam.night = () => { for (const [kind, all] of Object.entries(ears)) for (const fn of [...all]) fn({ state: 2 }); };
    steam.value = 1;
    steam.set = now => { steam.value = now; for (const fn of [...steam.watched]) fn(); };
    steam.count = () => [ears.sleep.size, ears.wake.size, steam.watched.size, steam.listeners()];
    return steam.count();
})()"""
LISTENS = (
    HEAD
    + """
const D = window.DFL, find = name => D.findModuleExport(it => it?.[name]);
const way = find("m_history").m_history, sleep = find("RegisterForNotifyResumeFromSuspend"), audio = find("GamepadUIAudio").GamepadUIAudio;
const tell = what => () => { said.push(what); audio.PlayNavSound(6); };
const watch = D.findModuleExport(it => typeof it === "function" && it.length === 3 && ["fireImmediately", "requiresObservable"].every(word => it.toString().includes(word)));
const stops = [watch(() => steam.value, now => { said.push("value " + now); }), way.listen(info => { said.push(info.pathname); }), sleep.RegisterForNotifyRequestSuspend(tell("sleep")).unregister,
    sleep.RegisterForNotifyResumeFromSuspend(tell("wake")).unregister];
steam.kept = { fails() { throw new Error("mine"); }, watch, way, sleep, audio, stop: () => { for (const stop of stops) stop(); } };
%s
export default () => { %s; return { onDismount() { %s } }; };
"""
)


def listens(top="", start="", bye=""):
    return LISTENS % (top, start, bye)


class Parts(RoomsCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.none = await self.ask(STEAM)

    async def go(self, place):
        await self.ask("steam.way.push(%s); 1" % json.dumps(place))

    async def begin(self, code, pid="listener"):
        self.assertEqual(await self.on(pid, code), {"on": True})
        self.assertEqual((await self.ask("steam.count()"))[:2], [1, 1])

    async def nobody_listens(self):
        """Nothing hangs in Steam, nothing arrives, and what the plugin left behind cannot begin again."""
        self.assertEqual(await self.ask("steam.count()"), self.none)
        await self.ask("steam.said.length = 0; steam.did.length = 0; 1")
        await self.go("/library/app/700102")
        await self.ask(
            "(() => { const { watch, way, sleep, audio, stop } = steam.kept || {}; if (!way) return;"
            " way.listen(() => steam.said.push('late'));"
            " watch(() => steam.value, () => steam.said.push('late'), { fireImmediately: true }); audio.PlayNavSound(1);"
            " audio.AudioPlaybackManager.PlayAudioURL('/sounds/deck_ui_toast.wav');"
            " sleep.RegisterForNotifyRequestSuspend(() => steam.said.push('late')); stop(); })()"
        )
        await self.go("/library/app/700103")
        await self.ask("steam.night(); steam.set(steam.value + 1)")
        self.assertEqual(await self.ask("[steam.said, steam.did]"), [[], []])
        self.assertEqual(await self.ask("steam.count()"), self.none)

    async def test_it_all_arrives_and_ends_when_the_plugin_ends_it(self):
        await self.begin(
            listens(
                start="audio.AudioPlaybackManager.PlayAudioURL('/sounds/deck_ui_toast.wav');"
                " audio.AudioPlaybackManager.PlayAudioURL('https://example.org/a.wav')"
            )
        )
        await self.go("/library/app/700102")
        await self.ask("steam.night(); steam.set(2); steam.set(2)")
        self.assertEqual(
            await self.ask("[steam.said, steam.did]"),
            [
                ["/library/app/700102", "sleep", "wake", "value 2"],
                ["/sounds/deck_ui_toast.wav", 6, 6],
            ],
        )
        self.assertEqual(
            await self.ask("[...__frameyRooms.state().rooms[0].refused]"),
            ["Steam's sounds: a sound that is not Steam's own"],
        )
        await self.ask("steam.kept.stop(); steam.kept.stop(); steam.said.length = 0; 1")
        await self.go("/library/home")
        await self.ask("steam.night()")
        self.assertEqual(await self.ask("[steam.said, steam.count().slice(0, 3)]"), [[], [0, 0, 0]])

    async def test_steams_window_comes_long_after_the_plugin_or_is_made_anew(self):
        await self.ask("steam.store = SteamUIStore.WindowStore; delete SteamUIStore.WindowStore; 1")
        await self.begin(listens())
        self.assertEqual(await self.ask("steam.kept.way.location.pathname"), "")
        await asyncio.sleep(1)
        await self.ask("SteamUIStore.WindowStore = steam.store; 1")
        await self.until_said("/library/home")
        await self.go("/library/app/700102")
        self.assertEqual(await self.ask("steam.said"), ["/library/home", "/library/app/700102"])
        await self.ask(
            "(() => { const old = SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance; steam.anew = new Set();"
            " SteamUIStore.WindowStore = { VRGamepadUIMainWindowInstance: { ...old, m_history: { location: { pathname: '/settings' },"
            " listen(fn) { steam.anew.add(fn); return () => steam.anew.delete(fn); } } } }; })()"
        )
        await self.until_said("/settings")
        await self.rooms.turn_off("listener")
        self.assertEqual(await self.ask("steam.anew.size"), 0)
        await self.ask("SteamUIStore.WindowStore = steam.store; 1")
        await self.nobody_listens()

    async def until_said(self, what):
        """With the next sign of life."""
        for _ in range(100):
            if what in await self.ask("steam.said"):
                return
            await asyncio.sleep(0.1)
        self.fail("the plugin was never told of " + what)

    async def test_the_plugin_is_turned_off(self):
        await self.begin(listens())
        await self.rooms.turn_off("listener")
        await self.nobody_listens()

    async def test_the_plugin_breaks_as_it_says_goodbye(self):
        await self.begin(listens(bye="throw new Error('made up')"))
        await self.rooms.turn_off("listener")
        await self.nobody_listens()

    async def test_the_plugin_breaks_as_it_starts(self):
        for how in (
            {"top": "throw new Error('made up');"},
            {"start": "throw new Error('made up')"},
        ):
            with self.subTest(how):
                self.assertFalse((await self.on("listener", listens(**how)))["on"])
                await self.nobody_listens()

    async def test_the_plugin_freezes(self):
        await self.begin(listens(start="setTimeout(() => { for (;;); }, 400)"))
        await self.gone("listener")
        self.assertEqual(self.off("listener"), "froze")
        await self.nobody_listens()

    async def test_the_plugin_freezes_while_it_is_told_of_the_page(self):
        await self.begin(listens(start="way.listen(() => { if (steam.go) for (;;); })"))
        await self.ask(
            "steam.go = true; setTimeout(() => steam.way.push('/library/app/700102'), 50); 1"
        )
        await self.gone("listener")
        await self.ask("steam.go = false; 1")
        await self.nobody_listens()

    async def deaf(self, start, then):
        """The browser ends the code inside a change of Steam's values. From then on Steam tells nobody of any."""
        await self.begin(listens(start=start))
        await self.ask("setTimeout(() => { %s; }, 50); 1" % then)
        await self.gone("listener")
        self.assertEqual(self.off("listener"), "froze")
        await self.until(lambda: self.rooms.steam == "restart")

    async def test_a_freeze_while_it_reads_a_value_needs_a_restart(self):
        await self.deaf(
            "watch(() => { if (steam.value === 9) for (;;); }, () => {});", "steam.set(9)"
        )

    async def test_a_freeze_while_it_is_told_of_a_value_needs_a_restart(self):
        await self.deaf("watch(() => steam.value, () => { for (;;); });", "steam.set(9)")

    async def test_a_freeze_in_a_page_listener_inside_a_change_needs_a_restart(self):
        await self.deaf(
            "way.listen(() => { for (;;); });",
            "steam.inside(() => steam.way.push('/library/app/700102'))",
        )

    async def test_a_freeze_outside_of_one_needs_no_restart(self):
        await self.begin(listens(start="setTimeout(() => { for (;;); }, 400)"))
        await self.gone("listener")
        await asyncio.sleep(3)
        self.assertIsNone(self.rooms.steam)

    async def test_sixty_thousand_mistakes_do_not_slow_steam_down(self):
        await self.begin(listens())
        took = await self.ask(
            "(() => { const no = __frameyRooms.room('listener').lend(steam.kept.fails), at = performance.now();"
            " for (let n = 0; n < 60000; n++) no(); return performance.now() - at; })()",
            60,
        )
        self.assertLess(took, 4000)
        (room,) = (await self.ask("__frameyRooms.state()"))["rooms"]
        self.assertGreaterEqual(sum(room["failures"].values()), 60000)

    async def test_framey_ends(self):
        await self.begin(listens())
        await self.rooms.close()
        await self.nobody_listens()

    async def test_framey_is_killed_and_the_next_one_clears_up(self):
        await self.begin(listens())
        self.rooms._watching.cancel()  # As a crash: no goodbye, only the line is gone.
        self.rooms._line._ws.abort()
        await self.framey().clear_left()
        await self.nobody_listens()

    async def test_the_others_go_on_listening(self):
        await self.begin(listens())
        self.assertEqual((await self.on("other", listens()))["on"], True)
        await self.rooms.turn_off("other")
        await self.ask("steam.said.length = 0; 1")
        await self.go("/library/app/700102")
        await self.ask("steam.night()")
        self.assertEqual(await self.ask("steam.said"), ["/library/app/700102", "sleep", "wake"])


if __name__ == "__main__":
    unittest.main()
