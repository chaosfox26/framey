/* A stand-in for Steam's shared page: made-up games, a router, a game page and one main window, drawn by the real
 * React 19 in the form Steam's packer gives it. Our own code; it holds none of Steam's. tests/steam_standin.py
 * serves it, fills in REACT_CLIENT, and may ask for another SHAPE of the page. */
import { t as wrap } from "./chunk~helper.js?contenthash=aa";
import { eo as reactPart, $a as domPart, sc as schedulerPart } from "./chunk~react.js?contenthash=bb";
const clientPart = wrap((exports, module) => { REACT_CLIENT });
const shape = window.standinShape;
const React = reactPart(), Client = clientPart(), e = React.createElement ?? React.makeElement;
const GAME = "/library/app/:appid", ROUTES = "/routes";

/* On the Frame, Steam walks through the browser's own history, under /routes. */
const ears = new Set();
const here = () => ({ pathname: location.pathname.startsWith(ROUTES) ? location.pathname.slice(ROUTES.length) : "/library/home" });
const way = {
	location: here(),
	push(p) { history.pushState({}, "", ROUTES + p); turn("PUSH"); },
	go(n) { history.go(n); },
	listen(fn) { ears.add(fn); return () => ears.delete(fn); },
};
const turn = how => { way.location = here(); for (const fn of [...ears]) fn(way.location, how); };
addEventListener("popstate", () => turn("POP"));

const games = [700101, 700102, 700103].map((appid, n) => ({ appid, display_name: "Invented Game " + "ABC"[n] }));
/* Steam's own work, which plugins hook into: it calls whatever stands in these places. */
const steam = { draw: () => null, walk: { next: null }, calls: 0, busyFor(ms) { const end = performance.now() + ms; while (performance.now() < end); steam.worked = true; } };
setInterval(function steamCalls() { if (steam.go) { steam.calls++; steam.tick?.(); } }, 50);
setInterval(function steamWalks() { if (steam.go) for (let n = steam.walk; n; n = n.next); }, 50);

class SteamGuard extends React.Component {
	state = {};
	static getDerivedStateFromError() { return { bad: true }; }
	render() { return this.state.bad ? e("p", null, "STEAM'S PAGE IS REPLACED BY AN ERROR") : this.props.children; }
}
const Place = React.createContext(null);
const matching = (pathname, path) => new RegExp("^" + path.replace(/:\w+/g, "[^/]+") + "(/|$)").test(pathname);
function Switch({ children }) {
	const now = React.useContext(Place);
	return React.Children.toArray(children).find(x => matching(now.pathname, x.props.path)) ?? null;
}
const Route = ({ children }) => children;
/* A game's page, in the layers that Steam's has: the list of pages, a part that looks the game up and calls renderFunc,
 * a part that remembers what it drew, and in it the box with the header and the body. A plugin may put its own part
 * between "Play" and "Notes". `steam.begun` counts how often the body began from nothing. With `steam.slow` the game is
 * looked up for that many ms first, and with `steam.keeps` the list of pages is not made anew at each turn. */
const Head = () => e("b", null, "Play ");
const Focus = ({ className, children }) => e("div", { className, style: { display: "inline" } }, children);
function Body() {
	React.useEffect(() => { steam.begun = (steam.begun || 0) + 1; }, []);
	return e("i", null, " Notes");
}
const Details = React.memo(function ({ overview, details }) {
	return e("article", null, e("div", { className: "Box-x Wide-x" },
		e(Head, { overview, className: "Head-x" }), steam.draw(),
		e(Focus, { navRef: {}, className: "Body-x", childFocusDisabled: false, children: e(Body, { overview, details }) })));
});
const Launching = React.createContext(null);
const drawGame = (overview, details) => e(Launching.Provider, { value: 1, children: e(Details, { overview, details }) });
function GamePage({ renderFunc }) {
	const [, again] = React.useReducer(n => n + 1, 0), [due, soon] = React.useState(!steam.slow);
	React.useEffect(() => { if (!due) setTimeout(() => soon(true), steam.slow); }, []);
	React.useEffect(() => { steam.redraw = again; if (shape !== "late never") setTimeout(() => { window.gameDetails = { open() {} }; }, 400); }, []);
	const id = Number(React.useContext(Place).pathname.split("/")[3]);
	return !due ? "loading" : renderFunc(games.find(g => g.appid === id) ?? games[0], { made: "up" });
}
const game = shape === "renamed route" ? "/library/title/:appid" : GAME;
const Routes = () => {
	const made = e(Switch, null, e(Route, { path: "/library/home" }, "home"), e(Route, { path: game }, e(GamePage, { renderFunc: drawGame })), e(Route, { path: "/settings" }, "settings"));
	steam.lists?.push(made.props.children); // Also those that React throws away again.
	return made;
};
/* Steam's bar, which stands in a window of its own, and the button on it that opens a card with the quick access tabs.
 * As in Steam: the card remembers its list of tabs, chooses the open one from it before it draws, and falls back to the
 * first. What a tab shows stays for a while after another one was chosen. */
const HERE = "quick-access-menu";
const ownTab = (key, name, vrLocation = HERE) =>
	({ key, title: e("h1", null, name), strTitle: name, tab: name[0], panel: e(SteamPanel, { name }), vrPopupSize: "fit-content", vrLocation });
function SteamPanel({ name }) {
	React.useEffect(() => { steam.panels = (steam.panels || 0) + 1; }, []);
	return name.toLowerCase() + " of Steam";
}
const useTabs = (place, seen) => React.useMemo(() => (steam.tabLists ||= []).push([ownTab(4, "Settings"), ownTab(7, "Music", "dashboard-bar"), ownTab(6, "Help")].filter(t => t.vrLocation === place)) && steam.tabLists.at(-1), steam.tabsAnew ? [{}] : [place, seen]);
const TabButton = ({ tab, selected }) => tab.vrLocation !== HERE ? null : e("button", { id: "quickaccess_tab_" + tab.key, "aria-label": tab.strTitle, "aria-selected": selected, onClick: () => bar.choose(tab.key) }, tab.tab);
const TabButtons = ({ tabs, activeTab }) => tabs.map(tab => e(TabButton, { tab, selected: tab.key == activeTab, key: tab.key.toString() }));
const TabPanel = React.memo(function ({ tab, activeTab }) {
	const active = tab.key == activeTab, [was, stay] = React.useState(false);
	React.useEffect(() => { if (active) stay(true); }, [active]);
	return e("section", { hidden: !active }, tab.title, (active || was) && tab.panel);
});
const TabPanels = ({ tabs, activeTab }) => tabs.map(tab => e(TabPanel, { tab, activeTab, key: tab.key.toString() }));
const bar = { key: 4, ears: new Set(), seen: 0, choose(key) { bar.key = key; for (const fn of [...bar.ears]) fn(); }, renew() { bar.seen++; for (const fn of [...bar.ears]) fn(); } };
function Card() {
	const [, again] = React.useReducer(n => n + 1, 0);
	React.useEffect(() => { bar.begun = (bar.begun || 0) + 1; bar.ears.add(again); return () => bar.ears.delete(again); }, []);
	const tabs = useTabs(HERE, bar.seen), activeTab = tabs.some(t => t.key === bar.key) ? bar.key : tabs[0].key;
	return e("div", { id: "card" }, e("div", null, e(TabButtons, { tabs, activeTab })), e("div", null, e(TabPanels, { tabs, activeTab, bMenuVisible: true })));
}
function BarPopup({ popupContents, children }) {
	const [open, set] = React.useState(false);
	bar.open = set;
	return e(React.Fragment, null, children(), open && e("div", null, popupContents));
}
const BarButton = () => e(BarPopup, { popupContents: e(Card, { vr: true, active: true, visible: true, showHeaderAndFooter: false }), interactionType: "manual", children: () => e("button", null, "=") });
const Bar = React.memo(() => e("nav", null, e(BarButton), shape === "two cards" && e(BarButton)));
function BarWindow() {
	const [there, set] = React.useState(shape !== "no card");
	bar.stands = set;
	return there ? domPart().createPortal(e(Bar), bar.box) : null;
}
Object.assign(bar, {
	buttons: () => [...bar.box.querySelectorAll("#card button")].filter(it => it.id.startsWith("quickaccess_tab_")).map(it => it.textContent + (it.getAttribute("aria-selected") === "true" ? "*" : "")).join(" "),
	press: words => [...bar.box.querySelectorAll("button")].find(it => it.textContent.includes(words))?.click(),
	shows: () => [...bar.box.querySelectorAll("#card section")].filter(it => !it.hidden).map(it => it.textContent).join("|"),
	/* Whatever of all the lists that Steam ever made is not Steam's own now. */
	strange: () => (steam.tabLists ?? []).filter(list => list.length !== 2 || list.some(it => ![4, 6].includes(it.key) || it.panel.type !== SteamPanel || it.title.type !== "h1")).length,
});
function Main() {
	const [now, set] = React.useState(way.location);
	React.useEffect(() => way.listen(set), []);
	return e(SteamGuard, null, e(Place.Provider, { value: now }, steam.keeps ? (steam.kept ||= e(Routes)) : e(Routes), shape === "two routers" ? e("aside", null, e(Routes)) : null), e(BarWindow));
}

function start() {
	const win = window.open("about:blank", "main", "width=800,height=500");
	win.document.title = "Stand-in main window";
	const box = win.document.createElement("div");
	bar.box = win.document.createElement("div");
	win.document.body.append(box, bar.box);
	const hears = () => ({ unregister() {} });
	window.SteamClient = {
		Apps: {},
		System: {},
		User: { RegisterForPrepareForSystemSuspendProgress: hears, RegisterForResumeSuspendedGamesProgress: hears },
	};
	window.appStore = shape === "renamed store" ? { everyApp: games } : { allApps: games, GetAppOverviewByAppID: id => games.find(g => g.appid === id) };
	window.SteamUIStore = {
		WindowStore: { VRGamepadUIMainWindowInstance: { BrowserWindow: win, m_history: way } },
		GamepadUIAudio: { PlayNavSound() {}, AudioPlaybackManager: { PlayAudioURL() {} } },
	};
	Client.createRoot(box).render(e(Main));
	addEventListener("pagehide", () => win.close());
	steam.text = () => box.textContent;
	steam.ready = true;
}
/* Steam's page has put its error reporter in these places, and React writes each mistake it catches to the first. What
 * arrives here would go out to Valve. */
steam.reports = [];
for (const [name, bad] of [["error", () => true], ["assert", right => !right]]) {
	const real = console[name];
	console[name] = (...words) => { if (bad(...words)) steam.reports.push(name + ": " + words.map(String).join(" ")); real.apply(console, words); };
}
steam.heard = [];
addEventListener("error", x => steam.heard.push(String(x.message)));
addEventListener("unhandledrejection", () => steam.heard.push("promise"));
steam.changed = () => steam.lists.filter(list => list.some(it => it.props.path === game && it.props.children.props.renderFunc !== drawGame)).length;
/* In the form of Steam's own, which is known by its three parameters and by words in its text. */
const watched = new Set();
/* Like Steam's own it counts how deep it is inside a change, and while it is inside, nobody is told of anything. Code
 * that the browser ends there leaves the count up for good. */
const change = { deep: 0, due: new Set() };
steam.inside = fn => {
	change.deep++;
	try {
		return fn();
	} finally {
		change.deep--;
		if (!change.deep) for (const again of [...change.due]) if (change.due.delete(again)) again();
	}
};
function watch(look, tell, options) {
	const about = { requiresObservable: true };
	let old,
		first = true;
	const again = () => {
		if (change.deep) return void change.due.add(again);
		const was = old;
		steam.inside(() => { old = look(about); });
		if (first ? options.fireImmediately : !Object.is(was, old)) steam.inside(() => tell(old, was, about));
		first = false;
	};
	watched.add(again);
	again();
	return () => { change.due.delete(again); watched.delete(again); };
}
Object.assign(steam, { bar, watched, way, start, React, listeners: () => ears.size });
window.steam = steam;
if (shape !== "slow start") start();
export { clientPart as ct, watch as wa };
