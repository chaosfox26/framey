/* Lets plugins change the menu that Steam opens for a game.
 *
 * Steam keeps the class of that menu to itself, so nobody can look it up. Plugins know it by its methods, and in a room
 * they find an empty class in its form (part-views.js). That one is the handle: what a plugin changes on it, is changed on
 * Steam's own as the menu opens. All menus are opened by one method of Steam's, and only that is changed here, only while
 * a plugin wants something of it.
 *
 * Steam draws what opens its menus only inside its window, and that may come long after a plugin. So while a plugin
 * wants it, it is looked for: with Steam's window, a few times after that, and at the next turns of Steam's page.
 *
 * there()      -> can Steam's menus be changed now?
 * whenThere(fn) -> fn is called once, when they can. Until then they are looked for. Returns what takes that back
 * stand(proto) -> from now on this prototype stands for that of Steam's menu of a game. Only its render can be changed
 * Line        -> the part that draws a plugin's line in such a menu as one of Steam's own, for whoever stands in one.
 *                `otherwise()` is asked when it stands in none
 * of(plugin)   -> does it change the menu now?
 * dispose()    -> Steam's own again */
const createFrameySteamMenus = function ({ React, layout, patches, sign, news = () => {} }) {
	const OPEN = "CreateContextMenuInstance",
		TURNS = 3; // So many turns of Steam's page are worth another search each, when there was nothing to find.
	const ears = new Set(); // Who waits for the menus
	let giveBack = null,
		quit = null, // Ends the search that goes on now.
		over = false;
	const site = patches.loose(rest);
	const wanted = () => !over && (site.links.length > 0 || ears.size > 0);
	function rest() {
		if (!site.links.length) {
			giveBack?.();
			giveBack = null;
		}
		if (!wanted()) quit?.();
	}
	const forms = new WeakMap(); // Steam's function that draws the menu -> ours
	/* Steam keeps the part for a line to itself too. It is seen in what the menu draws. */
	let steams = null;
	const InMenu = React.createContext(false);
	const noteLine = drawn => {
		steams ??= frameyFindParts.inDrawing(
			drawn,
			it => typeof it.type === "function" && typeof it.props?.[sign.line] === "function",
		)?.type;
	};
	function Line({ otherwise, ...props }) {
		return React.useContext(InMenu) && steams ? React.createElement(steams, props) : otherwise();
	}
	const isMenu = type =>
		typeof type === "function" && sign.methods.every(name => typeof type.prototype?.[name] === "function");
	/* Steam's function reads something for the menu with React's hooks. Here they belong to ours, which calls it. */
	function formOf(draw) {
		if (!forms.has(draw))
			forms.set(draw, props => {
				const drawn = draw(props);
				if (!isMenu(drawn?.type)) return drawn;
				const menu = { ...drawn, type: patches.within(site, drawn.type, noteLine) };
				return React.createElement(InMenu.Provider, { value: true }, menu);
			});
		return forms.get(draw);
	}
	const isOfGame = it =>
		React.isValidElement(it) &&
		typeof it.type === "function" &&
		!it.type.prototype?.isReactComponent &&
		sign.given.every(name => name in it.props);
	const menus = () => layout.now("menus").value?.prototype;
	function change() {
		const proto = menus();
		if (giveBack || !proto) return;
		const real = proto[OPEN];
		const mine = function (content, ...rest) {
			return real.call(this, isOfGame(content) ? { ...content, type: formOf(content.type) } : content, ...rest);
		};
		proto[OPEN] = mine;
		giveBack = () => void (proto[OPEN] === mine && (proto[OPEN] = real));
	}
	const nextTurn = () =>
		new Promise(next => {
			const stop = layout.onTurn(() => quit());
			quit = () => {
				stop();
				next();
			};
		});
	async function look() {
		if (quit) return;
		for (let turns = 0; ; turns++) {
			await layout.whenLoaded("menus", end => (quit = end));
			if (menus() || !wanted() || turns === TURNS) break;
			await nextTurn();
			if (!wanted()) break;
		}
		quit = null;
		if (!menus()) return;
		if (site.links.length) change();
		for (const fn of ears) fn();
		ears.clear();
		news();
	}
	return Object.freeze({
		Line,
		there: () => !!menus(),
		whenThere(fn) {
			ears.add(fn);
			look();
			return () => {
				ears.delete(fn);
				rest();
			};
		},
		stand: proto =>
			patches.stand(proto, name => {
				if (name !== "render") return null;
				if (menus()) change();
				else look();
				news();
				return site;
			}),
		of: plugin => !!giveBack && site.links.some(it => it.plugin === plugin),
		dispose() {
			over = true;
			giveBack?.();
			giveBack = null;
			quit?.();
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameySteamMenus };
