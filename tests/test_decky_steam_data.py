"""What a room sees of Steam's data: reading works at every depth, changing is refused in words, and whatever a plugin
listened to ends with its room. In a real browser, with made-up games and a made-up SteamClient."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import steam_standin as standin  # noqa: E402
from inside_steam import home  # noqa: E402

STEAM = ROOT / "inside_steam"

# Made-up, but with the forms that Steam's own have: classes with methods, a list that tells its listeners, a list of
# its own kind of array, and calls that hand back something to end them with.
DATA = """(() => {
    delete window.downloadsStore; // Of another test.
    const ears = steam.ears = {}, did = steam.did = [];
    const hears = name => fn => { (ears[name] ||= new Set()).add(fn); return { unregister() { ears[name].delete(fn); } }; };
    steam.say = (name, ...what) => [...(ears[name] || [])].map(fn => fn(...what));
    class Game {
        constructor(appid, name) { this.appid = appid; this.display_name = name; this.tags = { list: [1, 2] }; }
        BIsShortcut() { return this.appid > 700102; }
        GetName() { return this.display_name; }
        Rename(name) { this.display_name = name; }
    }
    class Watched {
        constructor(all) { this.data_ = new Map(all); this.ears_ = new Set(); }
        get size() { return this.data_.size; }
        get [Symbol.toStringTag]() { return "Map"; }
        get(k) { return this.data_.get(k); }
        has(k) { return this.data_.has(k); }
        set(k, v) { this.data_.set(k, v); for (const fn of this.ears_) fn({ name: k, newValue: v }); return this; }
        keys() { return this.data_.keys(); }
        values() { return this.data_.values(); }
        entries() { return this.data_.entries(); }
        forEach(fn, self) { for (const [k, v] of this) fn.call(self, v, k, this); }
        observe_(fn) { this.ears_.add(fn); return () => this.ears_.delete(fn); }
        [Symbol.iterator]() { return this.entries(); }
    }
    const games = [new Game(700101, "Invented Game A"), new Game(700102, "Invented Game B"), new Game(700103, "Invented Game C")];
    const map = new Watched(games.map(g => [g.appid, g]));
    window.appStore = {
        allApps: games, m_mapApps: map,
        GetAppOverviewByAppID: id => map.get(id), async GetLater(id) { return map.get(id); }, async GetNothing() { throw new Error("made up"); },
        UpdateAppOverview() { did.push("update"); },
    };
    const saved = { id: "one", displayName: "Made-up shelf", apps: map, allApps: games, Save() { did.push("save"); }, Delete() { did.push("delete"); } };
    window.collectionStore = { userCollections: [saved], GetCollection: () => saved, NewUnsavedCollection() { did.push("new"); return saved; } };
    window.SteamClient = {
        Apps: {
            RegisterForAppDetails: (id, fn) => hears("details")(fn),
            async GetPlaytime(id) { return { nPlaytimeForever: id }; },
            RunGame(id) { did.push("run"); }, SetAppLaunchOptions() { did.push("options"); },
        },
        Auth: { async GetRefreshInfo() { return "made-up secret"; } },
        System: { UI: { RegisterForFocusChangeEvents: hears("focus") } },
        User: {
            RegisterForPrepareForSystemSuspendProgress: hears("sleep"),
            RegisterForResumeSuspendedGamesProgress: hears("wake"),
        },
    };
})()"""


# What a plugin gets for the number of the account: the same for everybody, and nobody has it.
NUMBER = "76561202255233023"
HEARS = "const hears = name => fn => { (steam.ears[name] ||= new Set()).add(fn); return { unregister() { steam.ears[name].delete(fn); } }; };"
WHO = (
    "(() => { %s" % HEARS
    + """
    window.App = { m_CurrentUser: { strSteamID: "invented 1", strAccountName: "invented name", strAccountBalance: "invented 3", strEmail: "invented 4", bIsOfflineMode: true } };
    window.loginStore = { m_strAccountName: "invented name" };
    window.friendStore = { allFriends: [{ persona: "invented 5" }], m_mapFriends: new Map([[1, "invented 6"]]), m_self: { m_strPlayerName: "invented 7" }, GetFriendState() { return "invented 8"; } };
    Object.assign(SteamClient.User, {
        GetSteamID: async () => "invented 1", RegisterForLoginStateChange: hears("login"), RegisterForCurrentUserChanges: hears("user"),
        GetLoginUsers: async () => [{ accountName: "invented name", personaName: "invented 9", avatarUrl: "invented 10", timestamp: 5 }],
    });
    return 1; })()"""
)
DOWNLOADS = (
    "(() => { %s" % HEARS
    + """
    const act = name => () => { steam.did.push(name); };
    SteamClient.Downloads = { RegisterForDownloadItems: hears("items"), RegisterForDownloadOverview: hears("overview"),
        QueueAppUpdate: act("queue"), PauseAppUpdate: act("pause"), EnableAllDownloads: act("all") };
    const now = new Map([["0", { update_appid: 700101 }]]);
    window.downloadsStore = { m_DownloadItems: new Map([["0", [{ appid: 700101 }]]]), m_DownloadOverview: now, get LocalDownloadOverview() { return now.get("0"); } };
    return 1; })()"""
)
MOST_READ = (
    "(() => { %s" % HEARS
    + """
    const C = SteamClient, put = (at, fn) => { const way = at.split("."), last = way.pop(); way.reduce((it, key) => (it[key] ??= {}), C)[last] = fn; };
    steam.listens = ["GameSessions.RegisterForAppLifetimeNotifications", "GameSessions.RegisterForScreenshotNotification",
        "Input.RegisterForControllerInputMessages", "System.Display.RegisterForBrightnessChanges"];
    steam.gives = ["Settings.GetCurrentLanguage", "InstallFolder.GetInstallFolders", "System.Audio.GetDevices", "System.GetSystemInfo"];
    for (const at of steam.listens) put(at, hears(at));
    for (const at of steam.gives) put(at, async () => ({ made: at }));
    appStore.GetAppOverviewByGameID = id => appStore.m_mapApps.get(Number(id));
    window.appDetailsStore = { GetAppDetails: id => ({ unAppID: id, strLaunchOptions: "-made-up" }) };
    window.appAchievementProgressCache = { m_achievementProgress: { mapCache: new Map([[700101, { unlocked: 3 }]]) } };
    Object.defineProperty(collectionStore, "deckDesktopApps", { get: () => ({ apps: appStore.m_mapApps }) });
    window.settingsStore = { m_ClientSettings: { bigpicture_windowed: true } };
    window.SteamUIStore = { WindowStore: { SteamUIWindows: [{}] }, get RunningApps() { return [appStore.allApps[1]]; } };
    return 1; })()"""
)


@unittest.skipIf(standin.missing(), "NOT RUN: " + standin.missing())
class Data(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.steam = standin.StandIn()
        cls.steam.__enter__()
        cls.addClassCleanup(cls.steam.__exit__)

    def setUp(self):
        self.steam.ask(
            "(async () => { await window.__frameyRooms?.close(); steam.said = []; steam.heard.length = 0; })()"
        )
        self.steam.ask(DATA)
        said = self.steam.ask(standin.with_decky("one"))
        self.assertEqual(said["answer"], "found")

    def run_plugin(self, body, name="reader", bye=""):
        """Runs `body` as a plugin's own code, inside its room. What it returns, or how it failed, comes back."""
        code = (
            "const steam = parent.steam;\n"
            "const run = async () => { %s };\n"
            "export default () => { run().then(x => steam.back = [JSON.stringify(x) ?? 'undefined'],"
            " e => steam.back = [String(e), e instanceof Error]); return { onDismount() { %s } }; };\n"
            % (body, bye)
        )
        url = self.steam.serve(name + ".js", code)
        said = self.js(
            "steam.back = null; const said = await __frameyRooms.open(%s);"
            "for (let n = 0; n < 60 && !steam.back; n++) await new Promise(d => setTimeout(d, 25));"
            "return [said.ok, steam.back];" % json.dumps({"id": name, "url": url})
        )
        self.assertTrue(said[0])
        back = said[1]
        return back if len(back) == 2 else None if back[0] == "undefined" else json.loads(back[0])

    def js(self, body):
        return self.steam.ask("(async () => { %s })()" % body, 20)

    def note(self, name="reader"):
        return next(r for r in self.steam.ask("__frameyRooms.state()")["rooms"] if r["id"] == name)

    # ---------- reading ----------

    def test_games_can_be_read_in_every_way_that_plugins_use(self):
        got = self.run_plugin(
            """const all = appStore.allApps, map = appStore.m_mapApps, game = appStore.GetAppOverviewByAppID(700102);
            let each = 0; map.forEach((g, id, whole) => { if (g.appid === id && whole === map) each++; });
            return {
                names: all.filter(g => g.BIsShortcut()).map(g => g.display_name),
                same: [game === map.get(700102), game === all[1], all.includes(game), all.indexOf(game)],
                kinds: [Array.isArray(all), all instanceof Array, map instanceof Map, map.data_ instanceof Map, all.length],
                ways: [[...map.keys()], Array.from(map.values(), g => g.GetName()).length, [...map].length, map.size, each],
                deep: [game.tags.list[1], [...game.tags.list, 3], { ...game }.appid, Object.keys(game)],
                json: JSON.parse(JSON.stringify(game)).tags.list, later: (await appStore.GetLater(700101)).GetName(),
                window: window.appStore.allApps.length, shelf: collectionStore.userCollections.find(c => c.displayName === "Made-up shelf").apps.has(700103),
                sorted: [...all].sort((a, b) => b.appid - a.appid)[0].appid, asked: "appStore" in window && typeof downloadsStore,
            };"""
        )
        self.assertEqual(
            got,
            {
                "names": ["Invented Game C"],
                "same": [True, True, True, 1],
                "kinds": [True, True, True, True, 3],
                "ways": [[700101, 700102, 700103], 3, 3, 3, 3],
                "deep": [2, [1, 2, 3], 700102, ["appid", "display_name", "tags"]],
                "json": [1, 2],
                "later": "Invented Game A",
                "window": 3,
                "shelf": True,
                "sorted": 700103,
                "asked": "undefined",
            },
        )

    def test_what_steams_program_answers_arrives_and_a_failure_stays_in_the_room(self):
        self.assertEqual(
            self.run_plugin("return (await SteamClient.Apps.GetPlaytime(700101)).nPlaytimeForever"),
            700101,
        )
        self.assertEqual(
            self.run_plugin("return await appStore.GetNothing()"), ["Error: made up", True]
        )
        self.run_plugin("appStore.GetNothing(); return 1")  # Nobody waits for it.
        self.js("await new Promise(d => setTimeout(d, 100))")
        self.assertEqual(self.steam.ask("steam.heard"), [])

    # ---------- changing ----------

    def test_every_change_to_steams_own_things_is_refused_in_words_and_changes_nothing(self):
        for change in (
            "appStore.m_mapApps.set(1, {})",
            "appStore.m_mapApps.data_.clear()",
            "appStore.m_mapApps.set = () => {}",
            "appStore.allApps.push({})",
            "appStore.allApps.sort()",
            "appStore.allApps[0].display_name = 'Other'",
            "appStore.allApps[0].tags.list[0] = 9",
            "appStore.allApps[0].Rename('Other')",
            "delete appStore.allApps[0].display_name",
            "Object.defineProperty(appStore, 'x', { value: 1 })",
            "appStore.UpdateAppOverview()",
            "collectionStore.NewUnsavedCollection('Made-up shelf').Save()",
            "collectionStore.GetCollection('one').Save()",
            "collectionStore.userCollections[0].Delete()",
            "SteamClient.Apps.RunGame = () => {}",
            "SteamClient.System = {}",
            "await SteamClient.Apps.RunGame(700101)",
        ):
            with self.subTest(change):
                said, is_error = self.run_plugin(change)
                self.assertIn("Framey cannot change this yet", said)
                self.assertTrue(is_error)
        self.assertEqual(self.steam.ask("steam.did"), [])
        self.assertEqual(
            self.steam.ask(
                "[appStore.m_mapApps.size, appStore.allApps.length, appStore.allApps[0].display_name,"
                " appStore.allApps[0].tags.list, Object.keys(appStore.m_mapApps), 'x' in appStore]"
            ),
            [3, 3, "Invented Game A", [1, 2], ["data_", "ears_"], False],
        )

    def test_an_action_that_nobody_waits_for_breaks_nothing_and_is_noted_with_its_name(self):
        self.assertEqual(
            self.run_plugin("SteamClient.Apps.SetAppLaunchOptions(700101, 'x'); return 1"), 1
        )
        self.js("await new Promise(d => setTimeout(d, 100))")
        self.assertEqual(self.note()["refused"], ["Apps.SetAppLaunchOptions"])
        self.assertEqual(self.note()["failures"], {})
        self.assertEqual(self.steam.ask("steam.heard"), [])

    def test_no_way_of_reading_hands_out_steams_own_object(self):
        ways = (
            "SteamClient.Apps.valueOf()",
            "appStore.valueOf()",
            "Object.getOwnPropertyDescriptor(SteamClient, 'Apps').value",
            "Object.values(SteamClient)[0]",
            "Object.assign({}, SteamClient).Apps",
            "appStore.allApps.at(0)",
            "appStore.allApps.concat([])[0]",
            "appStore.allApps.valueOf()",
            "[...appStore.m_mapApps.entries()][0][1]",
            "appStore.m_mapApps.entries().next().value",
            "Object.getPrototypeOf(appStore.allApps[0])",
            "appStore.allApps[0].__proto__",
            "appStore.allApps[0].constructor.prototype",
            "Reflect.get(appStore, 'm_mapApps', {})",
        )
        self.js(
            "steam.own = [SteamClient.Apps, appStore, ...appStore.allApps, appStore.allApps, Object.getPrototypeOf(appStore.allApps[0])]"
        )
        for way in ways:
            with self.subTest(way):
                self.assertEqual(
                    self.run_plugin(
                        "return steam.own.includes((() => { try { return %s; } catch { return 0; } })())"
                        % way
                    ),
                    False,
                )
        self.assertEqual(
            self.run_plugin("return `${appStore.allApps[0]} ${SteamClient}`"),
            "[object Object] [object Object]",
        )

    def test_steam_never_gets_a_view_back(self):
        self.run_plugin(
            "SteamClient.Apps.RegisterForAppDetails(1, () => appStore.allApps[1]); appStore.m_mapApps.observe_(c => ({ game: c.newValue }));"
        )
        self.assertEqual(
            self.js(
                "const [a] = steam.say('details'), [b] = [...appStore.m_mapApps.ears_].map(fn => fn({ newValue: appStore.allApps[2] }));"
                "return [a === appStore.allApps[1], b.game === appStore.allApps[2], b instanceof Object]"
            ),
            [True, True, True],
        )

    def test_what_belongs_to_the_login_is_not_handed_out(self):
        said, _ = self.run_plugin("return await SteamClient.Auth.GetRefreshInfo()")
        self.assertIn("Framey does not hand this out", said)

    def test_what_belongs_to_the_login_cannot_be_read_either(self):
        self.steam.ask(
            "window.loginStore = { m_strPassword: 'made-up secret', steam_guard_code: 'made-up secret', m_rgTokens: ['made-up secret'],"
            " m_strLanguage: 'english' }; SteamClient.Auth.token = 'made-up secret'; 1"
        )
        said = self.run_plugin(
            "const all = {}; for (const key in loginStore) all[key] = loginStore[key];"
            "return [loginStore.m_strPassword ?? null, SteamClient.Auth.token ?? null, 'm_rgTokens' in loginStore, Object.keys(loginStore),"
            " JSON.stringify([loginStore, all, { ...loginStore }, Object.getOwnPropertyDescriptors(loginStore), SteamClient.Auth])]"
        )
        self.assertEqual(said[:4], [None, None, False, ["m_strLanguage"]])
        self.assertNotIn("secret", said[4])
        self.assertIn("english", said[4])
        self.assertIn("loginStore.m_strPassword", self.note()["refused"])

    def test_the_person_s_own_record_without_the_line_to_steams_servers(self):
        """Plugins wait there until Steam is ready, and read who is using it."""
        self.steam.ask(
            "window.App = { m_CurrentUser: { strSteamID: 'invented' }, async WaitForServicesInitialized() { return true; },"
            " m_cm: { name: 'made-up line', persona_name: 'invented name' }, get cm() { return this.m_cm; }, Logoff() { steam.did.push('off'); } }; 1"
        )
        said = self.run_plugin(
            "let no = ''; try { window.App.Logoff(); } catch (error) { no = error.message; }"
            "return [await App.WaitForServicesInitialized(), App.m_CurrentUser.strSteamID, Object.entries(App.m_cm), Object.entries(App.cm), no]"
        )
        name = [["persona_name", "player"]]  # DeckSP starts only when it has one from there.
        self.assertEqual(
            said, [True, NUMBER, name, name, "Framey cannot change this yet: App.Logoff"]
        )

    # ---------- who it is ----------

    def test_who_uses_it_is_handed_out_by_no_way_of_reading(self):
        self.steam.ask(WHO)
        said = self.run_plugin(
            """const me = App.m_CurrentUser, heard = [], told = [];
            SteamClient.User.RegisterForLoginStateChange((...a) => heard.push(a));
            SteamClient.User.RegisterForCurrentUserChanges(it => heard.push(it));
            steam.say("login", "invented name", 4, 1); steam.say("login", "", 0, 1);
            steam.say("user", { strSteamID: "invented 1", strAccountName: "invented name", nAccountBalance: 3, bIsOfflineMode: false });
            for (const ask of [() => SteamClient.User.GetSteamID(), () => friendStore.GetFriendState(1)])
                try { told.push(await ask()); } catch (error) { told.push(error.message); }
            const users = await SteamClient.User.GetLoginUsers();
            return { me: { ...me }, name: loginStore.m_strAccountName, users, heard, told, friends: [friendStore.allFriends, friendStore.m_mapFriends.size],
                all: JSON.stringify([App, loginStore, friendStore, me, users, heard, Object.getOwnPropertyDescriptors(me), Object.values(me)]),
                number: String(BigInt.asUintN(32, BigInt(me.strSteamID))) };"""
        )
        self.assertNotIn("invented", json.dumps(said))
        self.assertEqual(
            said["me"], {"strSteamID": NUMBER, "strAccountName": "player", "bIsOfflineMode": True}
        )
        self.assertEqual([said["name"], said["number"], said["friends"]], ["player", "4294967295", [[], 0]])
        self.assertEqual(
            said["users"], [{"accountName": "player", "personaName": "player", "timestamp": 5}]
        )
        self.assertEqual(
            said["heard"],
            [
                ["player", 4, 1],
                ["", 0, 1],
                {"strSteamID": NUMBER, "strAccountName": "player", "bIsOfflineMode": False},
            ],
        )
        for words in said["told"]:
            self.assertIn("Framey does not hand this out", words)

    def test_messages_of_friends_are_not_read(self):
        self.steam.ask(
            """(() => { window.NotificationStore = { m_rgNotificationTray: [{ data: { title: "invented 1", body: "invented 2" } }],
                GetNotificationTray() { return this.m_rgNotificationTray; }, RemoveFromToastsWhere() { steam.did.push("toast"); } };
            appStore.allApps[0].m_strPlayerName = "invented 3"; return 1; })()"""
        )
        said = self.run_plugin(
            """const told = [NotificationStore.m_rgNotificationTray?.[0].data.title ?? null, appStore.allApps[0].m_strPlayerName];
            for (const ask of [() => NotificationStore.GetNotificationTray()[0].data.body, () => NotificationStore.RemoveFromToastsWhere()])
                try { told.push(ask()); } catch (error) { told.push(error.message); }
            return told;"""
        )
        self.assertEqual(
            said,
            [
                None,
                "player",
                "Framey does not hand this out: NotificationStore.GetNotificationTray",
                "Framey cannot change this yet: NotificationStore.RemoveFromToastsWhere",
            ],
        )

    def test_a_failure_of_steams_does_not_name_the_person(self):
        self.steam.ask(
            """(() => { const said = "no 76561198000000001 made-up@example.invalid here";
            appStore.GetBroken = () => { throw new TypeError(said); };
            Object.assign(SteamClient.Apps, { GetBroken: async () => { throw new Error(said); },
                GetRefused: async () => { throw { result: 2, strSteamID: "invented 1", message: said }; } });
            return 1; })()"""
        )
        said = self.run_plugin(
            """const told = [];
            for (const ask of [() => appStore.GetBroken(), () => SteamClient.Apps.GetBroken(), () => SteamClient.Apps.GetRefused()])
                try { await ask(); } catch (error) { told.push([error.name ?? error.result, error.message, error instanceof Error, JSON.stringify(error)]); }
            return told;"""
        )
        self.assertNotRegex(json.dumps(said), "76561198|@|invented")
        words = "no %s … here" % NUMBER
        self.assertEqual(
            [it[:3] for it in said],
            [["TypeError", words, True], ["Error", words, True], [2, words, False]],
        )

    def test_what_only_sounds_like_a_person_is_still_there(self):
        self.steam.ask(
            "(() => { window.settingsStore = { m_ClientSettings: { personal_layout: 7, microphone_number: 8 } }; return 1; })()"
        )
        self.assertEqual(
            self.run_plugin(
                "const s = settingsStore.m_ClientSettings; return [s.personal_layout ?? null, s.microphone_number ?? null]"
            ),
            [7, 8],
        )

    # ---------- downloads ----------

    def test_downloads_are_told_in_steams_own_form_and_at_most_four_times_a_second(self):
        self.steam.ask(DOWNLOADS)
        self.run_plugin(
            "steam.said = []; const { Downloads } = SteamClient;"
            "steam.ends = [Downloads.RegisterForDownloadOverview(now => steam.said.push(now.remote_client_id + now.overall_percent_complete)),"
            " Downloads.RegisterForDownloadItems((first, all) => steam.said.push([first, all[0].item_data[0].appid, all.length]))]"
        )
        said = self.js(
            """const began = performance.now(); let n = 0;
            steam.say("items", true, [{ remote_client_id: "0", item_data: [{ appid: 700101 }] }]);
            steam.say("items", true, [{ remote_client_id: "0", item_data: [{ appid: 700102 }] }]);
            steam.say("items", false, [{ remote_client_id: "0", item_data: [{ appid: 700103 }] }]);
            while (performance.now() - began < 1000) {
                steam.say("overview", { remote_client_id: "0", overall_percent_complete: ++n });
                steam.say("overview", { remote_client_id: "5", overall_percent_complete: n });
                await new Promise(d => setTimeout(d, 10));
            }
            const until = performance.now() + 5000;
            while (!(steam.said.includes("0" + n) && steam.said.includes("5" + n)) && performance.now() < until) await new Promise(d => setTimeout(d, 20));
            return { took: performance.now() - began, last: n, said: steam.said };"""
        )
        items = [it for it in said["said"] if isinstance(it, list)]
        self.assertEqual(items, [[True, 700101, 1], [True, 700103, 1]])
        overview = [it for it in said["said"] if isinstance(it, str)]
        self.assertLessEqual(len(overview), said["took"] / 250 + 1)
        for computer in "05":  # Whatever was left out, the last word of each computer arrives.
            self.assertIn(computer + str(said["last"]), overview)

    def test_no_older_list_of_downloads_comes_after_a_newer_one(self):
        self.steam.ask(DOWNLOADS)
        self.run_plugin(
            "steam.said = []; SteamClient.Downloads.RegisterForDownloadItems((first, all) =>"
            " steam.said.push([first, ...all.map(it => (it.remote_client_id ?? 'old') + ':' + it.n)]));"
        )
        said = self.js(
            """const one = (id, n) => ({ remote_client_id: id, n }), say = (...what) => steam.say("items", ...what);
            say(true, [one("0", 0), one("5", 0)]);
            say(false, [one("0", 1)]); say(true, [one("0", 2), one("5", 2)]); say(false, [one("0", 3)]);
            await new Promise(d => setTimeout(d, 900));
            say(false, [{ n: 4 }, { n: 5 }]); say(false, [{ n: 6 }, { n: 7 }]); // An older Steam: the games themselves.
            say(false, [{ n: 8 }, { n: 9 }]);
            await new Promise(d => setTimeout(d, 900));
            say(false, [one("0", 10)]); say(false, [one("5", 11)]); say(true, [one("0", 12)]); // Each list is of its own computers.
            await new Promise(d => setTimeout(d, 900));
            return steam.said;"""
        )
        self.assertEqual(
            said,
            [
                [True, "0:0", "5:0"],
                [True, "0:3", "5:2"],
                [False, "old:4", "old:5"],
                [False, "old:8", "old:9"],
                [False, "0:10"],
                [True, "5:11", "0:12"],
            ],
        )

    def test_no_download_news_after_the_plugin_ended_it_or_is_gone(self):
        self.steam.ask(DOWNLOADS)
        self.run_plugin(
            "steam.said = []; steam.end = SteamClient.Downloads.RegisterForDownloadOverview(now => steam.said.push(now));"
        )
        self.js("for (let n = 0; n < 3; n++) steam.say('overview', { n }); steam.end.unregister()")
        self.js("await new Promise(d => setTimeout(d, 400))")
        self.assertEqual(self.js("return [steam.said, steam.ears.overview.size]"), [[{"n": 0}], 0])

    def test_no_download_can_be_changed(self):
        self.steam.ask(DOWNLOADS)
        for change in (
            "QueueAppUpdate(700101)",
            "PauseAppUpdate(700101)",
            "EnableAllDownloads(false)",
        ):
            said, _ = self.run_plugin("return await SteamClient.Downloads." + change)
            self.assertIn("Framey cannot change this yet", said)
        self.assertEqual(self.steam.ask("steam.did"), [])
        self.assertEqual(
            self.run_plugin(
                "return [downloadsStore.m_DownloadItems.get('0')[0].appid, downloadsStore.LocalDownloadOverview.update_appid]"
            ),
            [700101, 700101],
        )

    # ---------- what the 121 plugins of Decky's store ask for ----------

    def test_what_three_or_more_plugins_read_is_there(self):
        self.steam.ask(MOST_READ)
        got = self.run_plugin(
            """const seen = {}, C = SteamClient, on = [];
            for (const at of steam.listens) { on.push(at.split(".").reduce((it, key) => it[key], C)(it => (seen[at] = it.made))); }
            for (const at of steam.listens) steam.say(at, { made: at });
            for (const at of steam.gives) seen[at] = (await at.split(".").reduce((it, key) => it[key], C)()).made;
            seen.byGame = appStore.GetAppOverviewByGameID("700102").display_name;
            seen.details = appDetailsStore.GetAppDetails(700101).strLaunchOptions;
            seen.medals = appAchievementProgressCache.m_achievementProgress.mapCache.get(700101).unlocked;
            seen.deck = collectionStore.deckDesktopApps.apps.size;
            seen.settings = settingsStore.m_ClientSettings.bigpicture_windowed;
            seen.window = SteamUIStore.WindowStore.SteamUIWindows.length;
            seen.running = SteamUIStore.RunningApps.map(it => it.appid);
            on.forEach(it => it.unregister()); steam.listens.forEach(at => steam.say(at, { made: "late" }));
            return seen;"""
        )
        listens, gives = self.js("return [steam.listens, steam.gives]")
        self.assertEqual(
            {at: got.pop(at) for at in listens + gives}, {at: at for at in listens + gives}
        )
        self.assertEqual(
            got,
            {
                "byGame": "Invented Game B",
                "details": "-made-up",
                "medals": 3,
                "deck": 3,
                "settings": True,
                "window": 1,
                "running": [700102],
            },
        )

    def test_a_name_that_only_begins_like_reading_changes_nothing(self):
        self.steam.ask(
            "appStore.when = new Date(5000); appStore.BSetHidden = () => { steam.did.push('hidden'); };"
            " appStore.FindAndDelete = () => { steam.did.push('deleted'); }; 1"
        )
        said = self.run_plugin(
            "const no = []; for (const name of ['BSetHidden', 'FindAndDelete']) try { appStore[name](); } catch { no.push(name); }"
            "appStore.when.setTime(1); return [no, appStore.when.getTime(), appStore.when instanceof Date]"
        )
        self.assertEqual(said, [["BSetHidden", "FindAndDelete"], 5000, True])
        self.assertEqual(
            self.steam.ask("steam.did.filter(x => ['hidden', 'deleted'].includes(x))"), []
        )

    def test_a_plugin_may_still_change_what_it_was_told_and_what_is_its_own(self):
        self.assertEqual(
            self.run_plugin(
                "const p = await SteamClient.Apps.GetPlaytime(5); p.more = 1;"
                "const mine = appStore.allApps.map(g => ({ id: g.appid })); mine[0].id = 7; mine.push(1);"
                "window.appStore = 'its own'; return [p, mine.length, mine[0].id, appStore]"
            ),
            [{"nPlaytimeForever": 5, "more": 1}, 4, 7, "its own"],
        )
        self.assertEqual(self.steam.ask("typeof appStore"), "object")

    # ---------- something is not there ----------

    def test_a_call_that_steam_no_longer_has_fails_alone_with_its_name(self):
        said, _ = self.run_plugin("SteamClient.Input.RegisterForControllerStateChanges(() => {})")
        self.assertIn("TypeError", said)
        self.assertEqual(self.run_plugin("return typeof SteamClient.Apps.Nope"), "undefined")
        self.assertEqual(self.note()["missing"], ["Apps.Nope"])

    # ---------- listening ----------

    def test_listeners_hear_steam_and_end_when_the_plugin_ends_them(self):
        self.run_plugin(
            "steam.said = []; const a = SteamClient.Apps.RegisterForAppDetails(1, d => steam.said.push(d.unAppID));"
            "const { unregister } = SteamClient.System.UI.RegisterForFocusChangeEvents(() => steam.said.push('focus'));"
            "const stop = appStore.m_mapApps.observe_(c => { steam.said.push(c.name, c.newValue === appStore.allApps[0]); });"
            "steam.end = () => { a.unregister(); a.unregister(); unregister(); stop(); };"
        )
        say = "steam.say('details', { unAppID: 5 }); steam.say('focus'); appStore.m_mapApps.set(9, appStore.allApps[0]);"
        self.assertEqual(self.js(say + "return steam.said"), [5, "focus", 9, True])
        self.assertEqual(self.js("steam.end(); " + say + "return steam.said.length"), 4)

    def test_everything_it_listened_to_ends_with_the_room(self):
        for way in ("await __frameyRooms.close('reader')", "__frameyRooms.drop(['reader'])"):
            with self.subTest(way):
                self.steam.ask(DATA)
                self.run_plugin(
                    "steam.said = []; steam.kept = { client: SteamClient, store: appStore };"
                    "SteamClient.Apps.RegisterForAppDetails(1, () => steam.said.push('heard'));"
                    "appStore.m_mapApps.observe_(() => steam.said.push('heard'));"
                    "SteamClient.System.RegisterForOnSuspendRequest(() => steam.said.push('heard'));"
                )
                left = (
                    "return [steam.ears.details.size, steam.ears.sleep.size, appStore.m_mapApps.ears_.size,"
                    " (steam.say('details'), appStore.m_mapApps.set(1, null), steam.said)]"
                )
                self.assertEqual(self.js(way + ";" + left), [0, 0, 0, []])
                # What it left behind cannot begin to listen again.
                self.js(
                    "steam.kept.client.Apps.RegisterForAppDetails(1, () => {}); steam.kept.store.m_mapApps.observe_(() => {})"
                )
                self.assertEqual(self.js(left), [0, 0, 0, []])

    def test_steam_gets_a_copy_of_what_a_plugin_hands_it_with_every_function_in_it_lent(self):
        self.js("appStore.GetWith = more => { steam.more = more; return more.list[0].appid; }")
        self.assertEqual(
            self.run_plugin(
                "const more = { list: [appStore.allApps[1]], tell: { back: g => steam.said.push(g.BIsShortcut()) } }; more.self = more;"
                "steam.mine = more; steam.said = []; return appStore.GetWith(more)"
            ),
            700102,
        )
        self.assertEqual(
            self.js(
                "steam.more.tell.back(appStore.allApps[2]); const one = [...steam.said]; await __frameyRooms.close('reader');"
                "steam.more.tell.back(appStore.allApps[2]);"
                "return [one, steam.said.length, steam.more.list[0] === appStore.allApps[1], steam.more instanceof Object]"
            ),
            [[True], 1, True, True],
        )

    def test_a_listener_that_fails_stays_with_the_plugin(self):
        self.run_plugin(
            "SteamClient.Apps.RegisterForAppDetails(1, () => { throw new Error('made up'); })"
        )
        self.js("steam.say('details', {})")
        self.assertEqual(self.note()["failures"], {"call": 1})
        self.assertEqual(self.steam.ask("steam.heard"), [])

    # ---------- sleep and wake ----------

    def test_the_old_calls_for_sleep_and_wake_answer_from_the_new_ones_once_each(self):
        self.assertTrue(
            self.run_plugin(
                "steam.said = []; const a = SteamClient.System.RegisterForOnSuspendRequest(() => steam.said.push('sleep'));"
                "SteamClient.System.RegisterForOnResumeFromSuspend(() => steam.said.push('wake')); steam.end = () => a.unregister();"
                "return 'RegisterForOnSuspendRequest' in SteamClient.System"
            )
        )
        night = "for (const state of [2, 5, 1]) steam.say('sleep', { state }); for (const state of [3, 1]) steam.say('wake', { state });"
        self.assertEqual(
            self.js(night + night + "return steam.said"), ["sleep", "wake", "sleep", "wake"]
        )
        self.assertEqual(self.js("steam.end();" + night + "return steam.said.length"), 5)

    def test_no_stand_in_when_steam_has_the_call(self):
        self.js("SteamClient.System.RegisterForOnSuspendRequest = () => 'its own'")
        self.assertEqual(
            self.run_plugin("return SteamClient.System.RegisterForOnSuspendRequest(() => {})"),
            "its own",
        )

    def from_the_system(self, kind, value="null"):
        self.js(
            "const text = JSON.stringify({ event: 'framey headset', payload: { kind: '%s', value: %s, number: 1 } });"
            "window.__frameyRooms.hear('reader', text)" % (kind, value)
        )

    def test_sleep_and_wake_come_from_the_system_when_steam_no_longer_tells(self):
        self.js(
            "delete SteamClient.User.RegisterForPrepareForSystemSuspendProgress;"
            "delete SteamClient.User.RegisterForResumeSuspendedGamesProgress"
        )
        self.run_plugin(
            "steam.said = []; const say = (...what) => steam.said.push(what);"
            "steam.ends = [SteamClient.System.RegisterForOnSuspendRequest((...a) => say('sleep', ...a)),"
            "SteamClient.System.RegisterForOnResumeFromSuspend((...a) => say('wake', ...a)),"
            "SteamClient.User.RegisterForPrepareForSystemSuspendProgress(it => say('step', it.state)),"
            "SteamClient.User.RegisterForResumeSuspendedGamesProgress(it => say('back', it.state))]; return 1"
        )
        self.from_the_system("sleep")
        self.from_the_system("wake", "60")
        said = [["sleep"], ["step", 1], ["wake"], ["back", 1]]
        self.assertEqual(self.js("return steam.said"), said)
        self.js("for (const it of steam.ends) it.unregister()")
        self.from_the_system("sleep")
        self.assertEqual(self.js("return steam.said"), said)

    def test_what_both_tell_is_heard_once(self):
        self.run_plugin(
            "steam.said = []; SteamClient.System.RegisterForOnSuspendRequest(() => steam.said.push('sleep'));"
            "SteamClient.System.RegisterForOnResumeFromSuspend(() => steam.said.push('wake')); return 1"
        )
        steps = "for (const state of [2, 5, 1]) steam.say('%s', { state })"
        self.from_the_system("sleep")
        self.js(steps % "sleep")
        self.js(steps % "wake")
        self.from_the_system("wake", "60")
        self.from_the_system("sleep")
        self.assertEqual(self.js("return steam.said"), ["sleep", "wake", "sleep"])

    def test_whether_the_headset_goes_to_sleep_can_be_read_but_not_held_up(self):
        self.js(
            "window.SuspendResumeStore = { suspending: false, GetSuspendResumeState() { return 3; }, BlockSuspendAction() { steam.did.push('block'); } }"
        )
        self.assertEqual(
            self.run_plugin(
                "return [SuspendResumeStore.suspending, SuspendResumeStore.GetSuspendResumeState()]"
            ),
            [False, 3],
        )
        self.run_plugin("try { SuspendResumeStore.BlockSuspendAction(); } catch {} return 1")
        self.assertEqual(self.js("return steam.did.includes('block')"), False)


class Names(unittest.TestCase):
    def test_a_room_has_every_list_that_makes_a_plugin_need_a_room(self):
        code = (STEAM / "steam-data.js").read_text(encoding="utf-8")
        for name in home._LIST:
            self.assertIn('"%s"' % name, code)


if __name__ == "__main__":
    unittest.main()
