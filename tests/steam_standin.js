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
/* Steam's list for a game page. A plugin may put its own part between "Play" and "Notes". */
function GamePage() {
	const [, again] = React.useReducer(n => n + 1, 0);
	React.useEffect(() => { steam.redraw = again; if (shape !== "late never") setTimeout(() => { window.gameDetails = { open() {} }; }, 400); }, []);
	return e("article", null, e("b", null, "Play "), steam.draw(), e("i", null, " Notes"));
}
const game = shape === "renamed route" ? "/library/title/:appid" : GAME;
const Routes = () => e(Switch, null, e(Route, { path: "/library/home" }, "home"), e(Route, { path: game }, e(GamePage)), e(Route, { path: "/settings" }, "settings"));
function Main() {
	const [now, set] = React.useState(way.location);
	React.useEffect(() => way.listen(set), []);
	return e(SteamGuard, null, e(Place.Provider, { value: now }, e(Routes), shape === "two routers" ? e("aside", null, e(Routes)) : null));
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
Object.assign(steam, { way, start, React, listeners: () => ears.size });
window.steam = steam;
if (shape !== "slow start") start();
export { clientPart as ct };
