/*
 * What is expected of each plugin in Decky's store: judged on 28 December 2026 by reading its newest package, which is
 * named here by the start of its hash. NOTHING HERE WAS RUN IN THE HEADSET, so no card may call it a test. Any other
 * package of the same plugin is simply not checked. "tried" is one that was not expected to work, but that opened, closed,
 * opened again and turned off in a sealed room that day (those that Steam's translator runs: on 31 December), with a stand-in for Steam: its line says what was missing. "ok" should work today; digits and D are what Framey still lacks for it (see STEPS);
 * a letter is a plugin for something the Frame does not have (see ELSEWHERE), with 1 when the package check refuses it,
 * and 4 when it asks for administrator rights.
 * When Framey learns a step, add its digit to FRAMEY_DECKY_BUILT, and the cards follow.
 * Where those words are not exact, a line has its own, after "|", the most important first, and "later" means not ready
 * yet. Such a line changes only by hand. With a D behind it, "tried" and "later" wait for Framey's question as well;
 * such a "later" is one that started in that room, without the whole trial.
 */
const FRAMEY_DECKY_BUILT = "49";
/* What a plugin gets from its room. D is Framey's question about Steam's windows. Set before this file in the bundle.
   The service reads this table too, for the card of an installed plugin: judged() in decky_plugins.py. */
const FRAMEY_DECKY_NEED_ROOMS = "567D";
const frameyDeckyBuilt = step =>
	FRAMEY_DECKY_BUILT.includes(step) ||
	(FRAMEY_DECKY_NEED_ROOMS.includes(step) && typeof FRAMEY_DECKY_ROOMS !== "undefined" && FRAMEY_DECKY_ROOMS === true);
const FRAMEY_DECKY_STEPS = {
	9: "Needs administrator rights to do its job", // Its switch gives them.
	0: "Needs a program this headset does not have",
	8: "Its program is made for PC chips",
	D: "Its helper seems to change Steam's pages, and Framey cannot ask you about that yet",
	7: "Changes Steam's own pages",
	6: "Must keep running while Framey is closed",
	5: "Needs Steam to tell it about your games",
	2: "May use controls Framey does not have",
	3: "Expects a Steam Deck's folders or tools",
	1: "Framey's package check still refuses it",
	4: "Asks for administrator rights", // The flag "root".
};
/* The steps without which the importer refuses the package. Without the others it is imported, but will hardly work. */
const FRAMEY_DECKY_REFUSED = "1D";
/* Framey learns to ask about these, so the list shows such a plugin with its "Not yet". Refused otherwise, made for
   something the Frame does not have, or with a program for PC chips (8), it is left out of the list at first (out). */
const FRAMEY_DECKY_ASKABLE = "D";
/* Flags that ask for nothing. The importer decides (HARMLESS in decky_flags.py); a test compares the two. */
const FRAMEY_DECKY_HARMLESS = ["debug", "_debug", "_root", "global-dfl"];
const FRAMEY_DECKY_ELSEWHERE = {
	a: "Made for AMD processors",
	d: "Made for docks and outside screens",
	f: "For the Steam Deck's fan. Use Fan Control",
	g: "Made for the Steam Deck's own gamepad",
	l: "Made for the lights of other handhelds",
	o: "Made for the Steam Deck's OLED screen",
	t: "TeamSpeak 3 has no version for this chip",
	u: "Made for the Steam Deck's USB port",
	x: "Made for AR glasses",
};
const FRAMEY_DECKY_KNOWN = new Map(
	`
47f97308170f 257 SteamGridDB
99beaf1374af triedD CSS Loader | There was no theme to try it with
90a3453ac027 567 ProtonDB Badges
f2c62b90ca60 tried Animation Changer | Nobody knows yet whether the headset plays start-up films | Its films come from the internet, which that room did not have
47614f53b8c5 a1 PowerTools
ff19cac1cab7 tried EmuDecky | Works only together with EmuDeck, which has to be on this headset first
f07f7b74f31d ok Bluetooth
272f6f3cd66c ok vibrantDeck
1afa1a6f129c tried Storage Cleaner | Cannot read the details of your games yet
fd5a090c2e2c later Audio Loader | Changes the sounds inside Steam's own pages, which Framey cannot do yet
14015d5a652c tried Decky-Framegen | For PC games. Nobody has seen it in a game on this headset | It can replace a game's own files. If a game no longer starts, empty its launch options and let Steam check its files
ec59fc8aceb4 13 Decky LSFG-VK
9ce293ab4db2 2567 Game Theme Music
f7ad2a0103c8 25 Junk-Store
bd54a23b0b8e 267 HLTB for Deck
cbbea485a2cf 2567 TabMaster
7e077b933c23 tried Wine Cellar | Made for PC processors. The headset translates it, which costs some battery | Most of what it downloads is made for PCs, and may not run here
344fce82cfb4 12456 AutoFlatpaks
6dfe1f821b0c 257 CheatDeck
d06db1056c38 125678 MagicPods
1192864fddc5 257D Web Browser
05208aee6f6b tried Free Loader | Its offers come from the internet, which that room did not have | Part of it stops when Framey's window closes
a60cbe438226 u1 DeckMTP
18e133b2e620 567 IsThereAnyDeal for Deck
a70f291d2ba6 f1 Fantastic
d53d0b406d27 27 PlayCount
724def939c10 2567 PlayTime
98dcb443e81b 12578 Emuchievements
23c2a933a688 tried Deck Settings | Cannot see yet which game is running, or where your games are
9450e54cbf28 tried Controller Tools | Made for PC processors. The headset translates it, which costs some battery | No controller was there to try it with
e43ad27e0ecb 2567 MoonDeck
11b259ad234d ok Volume Mixer
91c388d3c1b5 tried Battery Tracker | Reads a Steam Deck's battery file, which this headset does not have
00a45dd919ab 56 Discord Status
2cc576a7f607 ok Volume Boost
709746bfe2a7 tried Quick Launch | Needs Steam to add its shortcuts | Works without administrator rights, too
71dc21ce5f9f later MangoPeel | Waits for Steam's own performance settings, which Framey cannot give it yet
96f8400be987 l1 HueSync
9e1794477fe3 ok TunnelDeck | Works without administrator rights, too | A change to IPv6 may only take effect at the next connection
f7f79c3f5d12 5 Reshadeck
e0115148305c 67 Picture in Picture
246b89fd653c ok MusicControl
d7aaf6481a24 2567 Brightness Bar
b311d967ddf1 256 Decky Cloud Save
69f4707c2a05 12489 Memory Deck
647111578aa7 tried RadiYo! | Part of it stops when Framey's window closes
baed8ba21589 ok BT Wake Control
5f7decb4de48 tried KDE Connect | Needs a program this headset does not have: KDE Connect itself
adec614a2686 later MicroSDeck | Made for PC processors. The headset translates it, which costs some battery | Changes Steam's own pages
c35b09de4bba 25 Notebook
b73c6b697b4f x1 XR Gaming
b6c514d147cc tried Virtual Surround Sound | Cannot see yet which game is running
2df6f8095acf a1 Decky-Undervolt
ae9cf06bb59a tried LetMeReShade | For PC games. Nobody has seen it in one here, and you set the launch options yourself | It can replace a game's own files. If a game no longer starts, empty its launch options and let Steam check its files | Its button Patch shows an error here, but its files are in the game. Framey's guide says what to set
20ceb9aa5327 56 AutoSuspend
7bd8765ca576 ok Decky Terminal
3f56a3f56034 ok Music Control
335285d75df6 later Decky Sunshine | Nobody knows yet whether it can send this headset's picture. It might show the room around you | Needs administrator rights to do its job
7dc2ecdcd05a tried DeckyFileServer | Made for PC processors. The headset translates it, which costs some battery | Nobody has opened its web page from another device yet
321426191c12 g4 steamdeck-input-disabler
27e47379c280 tried Syncthing | Works only together with Syncthing, which has to be on this headset first | Made for PC processors. The headset translates it, which costs some battery
d6cbedcd6443 2356 DeckSP
8e065d37b5c9 later Better Keyboard | Changes Steam's own keyboard | Works without administrator rights, too
8b1ee429aece ok Speed Test
06411711b271 tried Tailscale Control | Needs the Tailscale program, which this headset does not have | The setup code for a phone cannot be shown
ab7f6618b264 56 Shotty
e7b98a7ca881 tried Decky Proton Launch | Its actions on a controller's second and cancel buttons do nothing yet
4d892785ea5e ok WiFi Locker | Works without administrator rights, too | Cannot lock a network with an accent or a quotation mark in its name
9c12b21fd02d 3567 Non-Steam Badges
49309a02fa02 tried Decky-Lookup | Cannot see yet which game is running
b566280ad38f 567 Deck Shelves
60152ca9a49b 56 ScreenshotUploader
381ac8b91540 257 Launch Options
ed5f2fbb47cd 56 Steamback
973d927e9d9a tried Simple Timer | Part of it stops when Framey's window closes
cb4d9091e0e2 5 Dimmer Deck
19544af36962 ok Crosshair
3def99993c41 12578 Decky Translator
784c59e7e2a3 3567 Deck Progress Tracker
8a69f45aadce 56 Decky Ludusavi
7957de906e9b 1 MuraDeck
d3e07f40a0c8 ok Network Sentinel | Forgets its settings at every start
d0eba28f4b09 25678 Game Sync
0641231eec13 5 Download All
3b22dc337209 tried Decky Notifications | There were no notifications in that room, so nobody saw it show one | Part of it stops when Framey's window closes
9053308e04a7 ok Steam Status
17d4166a9e98 2567 AlarMe
248294b5d6b9 tried SuggestMe | Is not told yet when a game starts or ends
5e61f20d53e2 56 ScreenSaver
e271ccb55eb2 tried Decky Localsend | Made for PC processors. The headset translates it, which costs some battery | Nobody has sent a file to another device with it yet
fb573890f5f8 12489 Reroll
e37d613ffab3 18 Decky-SpoofDPI
2d431a89826e tried DeckySpy | Is not told yet when the headset wakes up
da33cbc0ffdb 49 Decky DoT DNS
04c853f6e0e2 t1 TS3 QuickAccess
193fb3aa0446 1 DeckyParty File Manager
ef8c72794318 34 Games Prefix Manager
4cacfcf96b11 489 Decky Zerotier
a7659c79b741 1489 Muon
d2638cd2943e 489 XIVOmega
d283bd9a5c35 1348 Decky Clipboard
33fb674993c9 tried Desktop Apps | Needs Steam to add its shortcuts
4aefdfb0ef25 56 Pause Games
d2099f902289 18 Decky-Clipper
4be32fd39ce4 tried DeckPass | Needs the program KeePassXC
c4f9760724bf d4 Docky
21c8fb587496 o MagicBlack
187871a13986 137 Quick User Switcher
a9c36e78927f 2567 Activity
4b3546170e5f ok Mixer
2b96cc96ad37 489 Decky Clash
2b97b769a49a 489 ShadowDeck
a13202785b57 d4 Output Manager
fae2aa350e6f tried Audio Output Switcher | Cannot see the headset's sound outputs yet | Part of it stops when Framey's window closes
6e4cca8931d8 67 Deckamine
4df068dc0b47 tried MuteOnSleep | Cannot see the headset going to sleep, so nothing would be muted | Its switch would show on all the same
1f0a62bf005c 49 SSH Switch
7c01464c55d8 laterD VARTA | Its marks on the tiles of your games do not show yet
0198bdc752ff 49 IPv6 Enabler Plugin
02a08172c878 49 DeckyClocker
6c4783ad7696 18 Pixel Buddy
`
		.trim()
		.split("\n")
		.map(line => {
			const [entry, ...own] = line.split(" | ");
			const [hash, needs] = entry.split(" ", 2);
			return [hash, { needs, own }];
		}),
);
/*
 * What stays so whatever Framey learns, by the same start of the hash: whom a plugin tells about the person's games or
 * account, and what it cannot do here. Read in its code, all of it on 31 December 2026. The first is said on its card.
 */
const FRAMEY_DECKY_FACTS = new Map(
	`
99beaf1374af: Its themes stay in Steam's windows until Steam restarts, also after you turn it off | Themes are made for a Steam Deck. Some may look wrong here
47f97308170f: It asks steamgriddb.com about the games you choose pictures for
90a3453ac027: It sends the numbers of your games to protondb.com and protondb.schelstraete.org
9ce293ab4db2: It looks for music by the names of your games, on YouTube or a site that shows its videos
f7ad2a0103c8: It asks gamesdb.gog.com and umu.openwinecomponents.org about your games from other stores
bd54a23b0b8e: It sends the names of your games to howlongtobeat.com
1192864fddc5: It opens websites in Steam's own browser. Its maker warns that harmful sites could misuse that
18e133b2e620: It tells isthereanydeal.com which games you look at in Steam's store
d53d0b406d27: It asks steamcharts.com about the games you look at
98dcb443e81b: It asks retroachievements.org about your games, with your name and key for that site
23c2a933a688: It asks deckverified.games about your games, and sends a random number that stays the same
00a45dd919ab: It tells Discord which game you play
709746bfe2a7: With your own key for steamgriddb.com, it asks there for pictures by a game's name
b6c514d147cc: It sends deckverified.games a random number that stays the same
9c12b21fd02d: It looks in Steam's store for the names of your games that are not from Steam
49309a02fa02: When you press a search, that website learns which game you play
3def99993c41: It sends text from your screen to Google. Some settings send pictures of it to Google or ocr.space
784c59e7e2a3: It sends the names of your games to howlongtobeat.com
248294b5d6b9: It asks protondb.com about your games, and rawg.io if you give it a key for that
7c01464c55d8: It tells its maker how you use it and when it fails. Framey brings its updates, not its own button | You can turn off in it that it tells how you use it, but not its error reports | It asks prystanok.com.ua about games you look at | Its marks, and its button to report a game, do not show in Steam's store here | Framey brings its updates. Its own button for that changes nothing here
a9c36e78927f: Once you sign in, it asks activity.o3h3.com about your games that are not from Steam
`
		.trim()
		.split("\n")
		.map(line => [line.slice(0, 12), line.slice(14).split(" | ")]),
);
const FRAMEY_DECKY_STARTED = "It started in our test room. Nobody has tried it in the headset yet";
const frameyDeckyStart = hash =>
	String(hash || "")
		.slice(0, 12)
		.toLowerCase();
const frameyDeckyFacts = hash => FRAMEY_DECKY_FACTS.get(frameyDeckyStart(hash)) || [];
/* What a person must know about exactly this package, from Framey's own notes (compat/reviewed.json). "" for every other one. */
function frameyDeckyNote(hash) {
	const notes = typeof FRAMEY_DECKY_NOTES === "undefined" ? null : FRAMEY_DECKY_NOTES;
	return (notes && Object.hasOwn(notes, hash) && notes[hash]) || "";
}
/* Whether this package asks for administrator rights, or undefined for one that nobody has read. */
function frameyDeckyAsks(hash) {
	const known = FRAMEY_DECKY_KNOWN.get(frameyDeckyStart(hash));
	return known && (/[49]/.test(known.needs) || known.own.some(line => line.includes("administrator rights")));
}
/*
 * Nothing for a package nobody has read. Otherwise what to expect ("should", "tried", "later", "held" or "never"), every
 * reason, heaviest first, whether to leave out Install (refused), and whether the list leaves it out at first (out).
 */
function frameyDeckyExpected(hash, name) {
	/* What the importer refuses by name, in every version, and why. Its own list, set before this file in the bundle. */
	const held = typeof FRAMEY_DECKY_HELD === "undefined" ? null : FRAMEY_DECKY_HELD,
		listed = !!held && typeof held === "object" && !Array.isArray(held),
		plain = String(name || "")
			.trim()
			.toLowerCase()
			.replace(/\s+/g, " ");
	if (listed && Object.hasOwn(held, plain)) return { status: "held", reasons: [held[plain]], refused: true, out: true };
	const known = FRAMEY_DECKY_KNOWN.get(frameyDeckyStart(hash));
	/* Empty, the list holds nobody back. Without one, nobody can tell. */
	if (!known)
		return listed
			? null
			: {
					status: "later",
					reasons: ["Framey's list of plugins it holds back is missing"],
					basis: "Install stays off without it",
					refused: true,
				};
	const { own } = known,
		ran = /^(tried|later)D$/.exec(known.needs),
		needs = ran ? ran[1] : known.needs;
	if (ran && !frameyDeckyBuilt("D"))
		return {
			status: "later",
			reasons: [FRAMEY_DECKY_STEPS.D, ...own],
			basis: FRAMEY_DECKY_STARTED,
			refused: true,
			out: false,
		};
	if (ran && needs === "later") return { status: needs, reasons: own, basis: FRAMEY_DECKY_STARTED, refused: false };
	if (needs === "tried")
		return { status: needs, reasons: own, basis: "Nobody has tried it in the headset yet", refused: false };
	if (own.length) return { status: needs === "ok" ? "should" : needs, reasons: own, refused: false };
	const order = "84109D76523",
		missing = [...order].filter(step => needs.includes(step) && !frameyDeckyBuilt(step)),
		refuses = missing.filter(step => FRAMEY_DECKY_REFUSED.includes(step)),
		refused = refuses.length > 0,
		elsewhere = needs !== "ok" && FRAMEY_DECKY_ELSEWHERE[needs[0]];
	if (elsewhere) return { status: "never", reasons: [elsewhere], refused, out: true };
	/* It only waited for its room. Now it has one, and nobody has seen yet what it does in there. */
	if (!missing.length && [...FRAMEY_DECKY_NEED_ROOMS].some(step => needs.includes(step))) return null;
	return {
		status: missing.length ? "later" : "should",
		reasons: missing.map(step => FRAMEY_DECKY_STEPS[step]),
		refused,
		out: missing.includes("8") || refuses.some(step => !FRAMEY_DECKY_ASKABLE.includes(step)),
	};
}
