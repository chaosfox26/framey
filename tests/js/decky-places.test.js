"use strict";
// Decky's Navigation and Router, and steam:// links: what a Decky plugin says becomes a place that Framey may open.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { withBoth, openPlugin, panel } = require("./decky-renderers.cjs");
const { compatSource } = require("./decky-compat-source.cjs");
const { create, createNavigation } = new Function(
	compatSource() + "\nreturn { create: createFrameyDeckyPlaces, createNavigation: createFrameyDeckyNavigation };",
)();

const soon = () => new Promise(done => setImmediate(done));
function given({ own = [], open = null, answer = async () => ({ opened: true }), ...more } = {}) {
	const e = { asked: [], web: [], went: [], errors: [], told: [], closed: 0, open, disposed: false };
	e.api = {
		visible: false,
		_toPlace: place => (e.asked.push(place), answer(place)),
		notify: async message => void e.told.push(message.body),
		...more.api,
	};
	e.routes = {
		navigation: {
			Navigate(path) {
				if (!own.includes(path)) throw new Error("unsupported nativeRoutes.unknownRoute");
				e.went.push((e.open = path));
			},
			NavigateBack: () => e.went.push((e.open = null)),
		},
		pathname: () => e.open,
		close: () => e.went.push((e.open = null)),
	};
	Object.assign(
		e,
		create({
			api: e.api,
			routes: e.routes,
			inSteam: more.inSteam === true,
			web: url => e.web.push(url),
			closeMenus: () => e.closed++,
			active() {
				if (e.disposed) throw new Error("disposed");
			},
			isDisposed: () => e.disposed,
			recordError: error => e.errors.push(error),
		}),
	);
	return e;
}

test("each function of Decky's goes to the place that it means, and gives nothing back", async () => {
	for (const [name, args, place] of [
		["Navigate", ["/library/app/42"], { address: "/library/app/42" }],
		["Navigate", ["/settings/developer"], { address: "/settings/developer" }],
		["NavigateBack", [], { place: "back", anywhere: true }],
		["NavigateToLibraryTab", [], { place: "library" }],
		["NavigateToLibraryTab", ["Installed"], { place: "library", page: "Installed" }],
		["NavigateToAppProperties", [42], { place: "properties", appId: 42 }],
		["NavigateToAppProperties", ["42"], { place: "properties", appId: 42 }],
		["NavigateToStore", [], { place: "store" }],
		["NavigateToInvites", [], { place: "invites" }],
		["NavigateToChat", [], { place: "friends" }],
		["OpenMainMenu", [], { place: "menu" }],
		["OpenPowerMenu", [], { place: "power" }],
		["OpenSideMenu", [1], { place: "menu" }],
		["OpenSideMenu", [2], { place: "plugin" }],
		["OpenQuickAccessMenu", [], { place: "plugin" }],
		["OpenQuickAccessMenu", [999], { place: "plugin" }],
		["OpenQuickAccessMenu", [5], { place: "quick", page: "performance" }],
		["OpenQuickAccessMenu", [3], { place: "friends" }],
		["OpenQuickAccessMenu", [0], { place: "quick", page: "notifications" }],
	]) {
		const e = given({ inSteam: true });
		assert.equal(e.navigation[name](...args), undefined, name);
		assert.deepEqual(e.asked, [], "it goes when the plugin has said all");
		await soon();
		assert.deepEqual(e.asked, [place], name + " " + args);
	}
});

test("the plugin's own pages come first, and a page that nobody has is refused at once", async () => {
	const e = given({ own: ["/example/page"] });
	e.navigation.Navigate("/example/page");
	assert.throws(() => e.navigation.Navigate("/example/other"), /unknownRoute/);
	e.navigation.NavigateBack();
	await soon();
	assert.deepEqual([e.went, e.asked], [["/example/page", null], []]);
	e.navigation.NavigateBack();
	await soon();
	assert.deepEqual(e.asked, [{ place: "back", anywhere: false }], "in Framey's window only from where it led");
});

test("several places in one go: the last one counts, and there and back is nowhere", async () => {
	const e = given();
	e.navigation.NavigateToLibraryTab();
	e.navigation.Navigate("/library/app/42");
	await soon();
	assert.deepEqual(e.asked, [{ address: "/library/app/42" }]);
	e.navigation.Navigate("/library/home");
	e.navigation.NavigateBack();
	await soon();
	assert.equal(e.asked.length, 1);
});

test("back to its own panel: in Framey's window that is where the person is", async () => {
	const window = given({ open: "/example/page" });
	window.navigation.OpenQuickAccessMenu();
	await soon();
	assert.deepEqual([window.open, window.asked], [null, []]);
	const seen = given({ inSteam: true, open: "/example/page", api: { visible: true } });
	seen.navigation.OpenQuickAccessMenu();
	await soon();
	assert.deepEqual([seen.open, seen.asked], [null, []]);
});

test("web pages go the way of all links", async () => {
	const e = given();
	e.navigation.NavigateToSteamWeb("https://store.steampowered.com/");
	e.openLink("steam://openurl/https://example.invalid/?a=1");
	await soon();
	assert.deepEqual([e.web, e.asked], [["https://store.steampowered.com/", "https://example.invalid/?a=1"], []]);
});

test("a link to Steam is asked for and never handed on, and the rest of SteamClient is as it was", async () => {
	const did = [];
	const url = { ExecuteSteamURL: link => did.push(link), GetSteamURLList: () => "list" };
	const e = given();
	const client = e.steamClient({ URL: url, Apps: { name: "apps" } });
	assert.equal(client.URL.ExecuteSteamURL("steam://run/42"), undefined);
	await soon();
	assert.deepEqual([did, e.asked], [[], [{ address: "steam://run/42" }]]);
	assert.deepEqual([client.URL.GetSteamURLList(), client.Apps.name], ["list", "apps"]);
	assert.equal(typeof e.steamClient({}).URL.ExecuteSteamURL, "function", "also while Steam's own is not there");
});

test("inside Steam the press is noticed at once, because a controller's is over before the place is asked for", async () => {
	const order = [];
	for (const inSteam of [true, false]) {
		const e = given({ inSteam, api: { _pressed: () => order.push("press " + inSteam) } });
		e.navigation.Navigate("/library");
		order.push("said");
		await soon();
		assert.equal(e.asked.length, 1);
	}
	assert.deepEqual(order, ["press true", "said", "said"]);
});

test("a person reads why nothing opened, and the maker which name was wrong", async () => {
	const error = Object.assign(new Error('The pages of "quick" are batteries, help'), { code: "bad_place" });
	const e = given({ answer: () => Promise.reject(error) });
	e.navigation.OpenQuickAccessMenu(0);
	await soon();
	assert.deepEqual(e.errors, ['Navigation.OpenQuickAccessMenu: The pages of "quick" are batteries, help']);
	assert.deepEqual(e.told, ["This plugin asked for a place that Framey does not open."]);
});

test("a refusal is noted with its name and told once, but not when nobody pressed", async () => {
	const says = (code, message) => Promise.reject(Object.assign(new Error(message), { code }));
	const e = given({ answer: () => says("bad_place", "Framey does not open this") });
	e.openLink("steam://run/42");
	await soon();
	e.openLink("steam://run/43");
	await soon();
	assert.deepEqual(e.errors, Array(2).fill("SteamClient.URL.ExecuteSteamURL: Framey does not open this"));
	assert.deepEqual(e.told, ["This plugin asked for a place that Framey does not open."]);
	const quiet = given({ answer: () => says("not_pressed", "only after a press") });
	quiet.navigation.Navigate("/library");
	await soon();
	assert.deepEqual([quiet.errors.length, quiet.told], [1, []]);
	const same = given({ answer: async () => ({ opened: false }) });
	same.navigation.Navigate("/library");
	await soon();
	assert.deepEqual(same.told, ["Steam was asked, and nothing changed"]);
});

test("a plugin that is gone asks for nothing and hears nothing", async () => {
	const e = given();
	e.navigation.Navigate("/library");
	e.disposed = true;
	await soon();
	assert.deepEqual([e.asked, e.errors], [[], []]);
	assert.throws(() => e.navigation.Navigate("/library"), /disposed/);
});

/* ---------- with the whole of what a plugin finds ---------- */

const PLACES = asked => ({ _toPlace: async place => (asked.push(place), { opened: true }) });

withBoth(test, "a plugin's buttons, links and presses reach Framey", async (t, view) => {
	const asked = [],
		presses = [];
	const e = await openPlugin(
		t,
		view,
		panel(
			`h("div",null,h(DFL.DialogButton,{onClick:()=>{DFL.Router.CloseSideMenus();DFL.Router.Navigate("/library/app/42")}},"Game"),h("span",{onClick:()=>window.open("steam://store/42","_blank")},"Store"))`,
		),
		{ createNavigation, api: { ...PLACES(asked), _pressed: event => presses.push(event.type) } },
	);
	e.click(e.find("button"));
	await soon();
	e.click(e.find("main span"));
	await soon();
	assert.deepEqual(asked, [{ address: "/library/app/42" }, { address: "steam://store/42" }]);
	assert.deepEqual(presses, ["click", "click"]);
	assert.deepEqual(e.warnings, []);
});
