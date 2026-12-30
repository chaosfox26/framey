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
function Main() {
	const [now, set] = React.useState(way.location);
	React.useEffect(() => way.listen(set), []);
	return e(SteamGuard, null, e(Place.Provider, { value: now }, steam.keeps ? (steam.kept ||= e(Routes)) : e(Routes), shape === "two routers" ? e("aside", null, e(Routes)) : null));
}

function start() {
	const win = window.open("about:blank", "main", "width=800,height=500");
	win.document.title = "Stand-in main window";
	const box = win.document.createElement("div");
	win.document.body.append(box);
	window.SteamClient = { Apps: {} };
	window.appStore = shape === "renamed store" ? { everyApp: games } : { allApps: games, GetAppOverviewByAppID: id => games.find(g => g.appid === id) };
	window.SteamUIStore = { WindowStore: { VRGamepadUIMainWindowInstance: { BrowserWindow: win, m_history: way } } };
	Client.createRoot(box).render(e(Main));
	addEventListener("pagehide", () => win.close());
	steam.text = () => box.textContent;
	steam.ready = true;
}
steam.heard = [];
addEventListener("error", x => steam.heard.push(String(x.message)));
addEventListener("unhandledrejection", () => steam.heard.push("promise"));
steam.changed = () => steam.lists.filter(list => list.some(it => it.props.path === game && it.props.children.props.renderFunc !== drawGame)).length;
Object.assign(steam, { way, start, React, listeners: () => ears.size });
window.steam = steam;
if (shape !== "slow start") start();
export { clientPart as ct };
