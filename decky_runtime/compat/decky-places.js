/* How a Decky plugin sends the person to a place: Decky's `Navigation` and `Router`, and Steam's own links. The plugin's
 * own pages come first (decky-routes.js), web pages go the way of all links (decky-navigation.js), and everything else is
 * asked of Framey's service, which has the list of places (fy_steam_places.py) and refuses what is not in it.
 *
 * As with Decky, nothing here gives an answer back: many plugins write `useEffect(() => Navigate(…))`, and React wants no
 * promise there. What fails is noted under the name of the function, and told to the person if they pressed for it.
 *
 * createFrameyDeckyPlaces({ api, routes, inSteam, web, closeMenus, active, isDisposed, recordError })
 *   web(url)       -> opens a web page
 *   -> { navigation, openLink(url), steamClient(client), hearPresses(window) } */
const createFrameyDeckyPlaces = function ({ api, routes, inSteam, web, closeMenus, active, isDisposed, recordError }) {
	const OPENS_WEB = "steam://openurl/",
		OWN_PANEL = 999, // Decky's own page in Steam's quick access menu.
		CARD = [
			"notifications",
			"remoteplay",
			"voicechat",
			"friends",
			"settings",
			"performance",
			"help",
			"soundtrack",
			"batteries",
		],
		/* No mistake of the plugin's that the person should read about: nobody pressed, or there is nowhere to go back to. */
		QUIET = new Set(["not_pressed", "moved_on", "disposed"]),
		TOLD = 8000,
		/* What only its maker can put right. The words for the maker name the places that there are. */
		MAKERS = new Set(["bad_place", "invalid_arguments"]),
		TO_PERSON = "This plugin asked for a place that Framey does not open.";
	let next = null,
		waiting = false,
		told = -TOLD;

	function failed(name, error) {
		if (isDisposed()) return;
		recordError(name + ": " + error.message);
		const now = performance.now();
		if (QUIET.has(error.code) || now - told < TOLD || typeof api.notify !== "function") return;
		told = now;
		try {
			Promise.resolve(
				api.notify({ title: "Steam did not open this", body: MAKERS.has(error.code) ? TO_PERSON : error.message }),
			).catch(() => {});
		} catch {}
	}
	function send() {
		const going = next;
		waiting = false;
		next = null;
		if (!going || isDisposed()) return;
		const { name, ...place } = going;
		if (inSteam && place.place === "plugin" && api.visible) return; // It is what the person is looking at.
		Promise.resolve(api._toPlace(place)).then(
			back => back?.opened === false && failed(name, new Error("Steam was asked, and nothing changed")),
			error => failed(name, error),
		);
	}
	/* Plugins often go to several places at once, for example the library and then a game in it. One press is for one
	 * place, so the last one counts, and "there and back again" is nowhere. */
	function go(name, place) {
		active();
		if (inSteam) api._pressed?.(); // The click that Steam makes for the controller is over before send() asks.
		const undone = place.place === "back" && next && next.place !== "back";
		next = undone ? null : { name, ...place };
		if (waiting) return;
		waiting = true;
		queueMicrotask(send);
	}

	const STEAMS = /^\/(?:library|app|settings|media|invites)(?:\/|$)/;
	const isPath = path => typeof path === "string" && STEAMS.test(path);
	const number = app => Number(app?.appid ?? app);
	function ownPanel(name) {
		routes?.close();
		if (inSteam) go(name, { place: "plugin" });
	}
	function openQuickAccess(name, tab = OWN_PANEL) {
		if (tab === null || tab === OWN_PANEL) return ownPanel(name);
		const page = CARD[tab] ?? String(tab);
		go(name, page === "friends" ? { place: "friends" } : { place: "quick", page });
	}
	const navigation = {
		Navigate(path) {
			if (isPath(path) || !routes) go("Navigation.Navigate", { address: String(path) });
			else routes.navigation.Navigate(path);
		},
		NavigateBack() {
			if (routes?.pathname()) routes.navigation.NavigateBack();
			else go("Navigation.NavigateBack", { place: "back", anywhere: inSteam });
		},
		NavigateToLibraryTab: tab =>
			go("Navigation.NavigateToLibraryTab", { place: "library", ...(tab && { page: String(tab) }) }),
		NavigateToAppProperties: app =>
			go("Navigation.NavigateToAppProperties", { place: "properties", appId: number(app) }),
		NavigateToStore: () => go("Navigation.NavigateToStore", { place: "store" }),
		NavigateToInvites: () => go("Navigation.NavigateToInvites", { place: "invites" }),
		/* Steam's page for chats is empty on this headset. The page with the same friends is not. */
		NavigateToChat: () => go("Navigation.NavigateToChat", { place: "friends" }),
		NavigateToSteamWeb: url => web(url),
		OpenMainMenu: () => go("Navigation.OpenMainMenu", { place: "menu" }),
		OpenPowerMenu: () => go("Navigation.OpenPowerMenu", { place: "power" }),
		OpenQuickAccessMenu: tab => openQuickAccess("Navigation.OpenQuickAccessMenu", tab),
		OpenSideMenu(menu) {
			if (menu === 1) go("Navigation.OpenSideMenu", { place: "menu" });
			else if (menu === 2) ownPanel("Navigation.OpenSideMenu");
			else closeMenus();
		},
	};

	function openLink(url) {
		const link = String(url);
		if (link.startsWith(OPENS_WEB)) web(link.slice(OPENS_WEB.length));
		else go("SteamClient.URL.ExecuteSteamURL", { address: link });
	}
	/* Steam's program as the plugin has it, but for the one call that opens a link: Steam would do whatever it says. */
	const steamClient = client =>
		Object.create(client, {
			URL: {
				enumerable: true,
				get: () => Object.create(client.URL ?? null, { ExecuteSteamURL: { enumerable: true, value: openLink } }),
			},
		});
	/* A press on the plugin's page is not seen by the window around it. Inside Steam a click is mostly made by Steam, for
	 * the controller. An arrow key is no press there. */
	function hearPresses(page) {
		if (typeof api._pressed !== "function") return;
		for (const kind of ["click", inSteam ? "vgp_onok" : "keydown"]) page.addEventListener(kind, api._pressed, true);
	}
	return Object.freeze({ navigation, openLink, steamClient, hearPresses });
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyPlaces };
