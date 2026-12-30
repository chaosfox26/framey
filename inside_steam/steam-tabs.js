/* Tabs of plugins in Steam's side menu. On the headset that is the card which a button on Steam's bar opens.
 *
 * Steam gives that button the card to open. Here the button gets the same card with a part of ours around it, and
 * nothing of Steam's is written into for that. The card remembers a list of its tabs, and from that list it chooses the
 * open one. So ours go into the list itself; Steam's own order is remembered, weakly, and put back at the end.
 *
 * add(plugin, { id, title, icon, content }, name) -> one with the same id takes the place of the first. `name` is
 *                 the plugin's, for a title that is no text
 * remove(plugin, id)
 * change(plugin, id, fn), unchange(plugin, id, fn) -> fn({ key, title, tab, panel }) may change one of Steam's tabs
 * off(plugin)  -> all of that. Runs none of its code. Returns a function that has the open card drawn again
 * dispose()    -> Steam's own again
 * Seen         -> the context in which a tab learns whether it is the open one: true, false, or null outside of a tab */
const createFrameySteamTabs = function ({ window, React, layout, patches, failed, noted }) {
	const CARD = "side-menu",
		WHAT = "Steam's side menu",
		LOOKS = [1000, 4000, 12000], // Ms to the next looks: Steam makes its bar a while after its main window.
		TURNS = 5, // After those, so many turns of Steam's page are worth another look each.
		SOON = 500;
	const PLACE = { vrPopupSize: "fit-content", vrLocation: "quick-access-menu", allowInKioskMode: false };
	const PORTAL = 4,
		TOP = 3; // React's numbers for a piece that is drawn into another window, and for the outermost piece.
	const h = React.createElement;
	const Seen = React.createContext(null),
		Open = React.createContext(null);
	const shown = new Set(); // What draws the card, and each piece of a plugin in it, again.
	let entries = [],
		changes = [],
		count = 0,
		closed = false;

	/* ---------- one tab ---------- */

	const Piece = ({ plugins, draw }) => h(patches.Careful, { inside: Drawn, plugins, shown, draw });
	const Drawn = ({ draw, without, strict }) => patches.keep(draw(without), strict) ?? null;
	const Watched = ({ tab, children }) => h(Seen.Provider, { value: React.useContext(Open) === tab }, children);
	const isText = it => typeof it === "string" || typeof it === "number";
	const HEADING = { fontSize: "22px", fontWeight: 700, lineHeight: "28px", padding: "16px 16px 8px" };

	function made(entry) {
		const key = "framey:" + entry.plugin + ":" + entry.id;
		const piece = name =>
			h(Piece, {
				plugins: () => [entry.plugin],
				draw: without => (without.has(entry.plugin) ? null : entry.tab?.[name]),
			});
		const { title } = entry.tab;
		return {
			key,
			title: isText(title) ? h("div", { style: HEADING }, title) : piece("title"),
			strTitle: isText(title) ? String(title) : entry.name,
			tab: piece("icon"),
			panel: h(Watched, { tab: key }, piece("content")),
			...PLACE,
		};
	}
	/* One of Steam's tabs, as the plugins want it. What they leave alone stays Steam's own, and so does all else in it,
	 * such as whether a guest may open it. */
	const NAMES = ["title", "tab", "panel"];
	const mended = new Map(); // Steam's tab -> ours, until the next change
	function mend(tab) {
		const mine = () => changes.filter(it => it.id === tab.key);
		if (!mine().length) return tab;
		if (mended.has(tab)) return mended.get(tab);
		const broken = new Set();
		const make = without => {
			let now = { key: tab.key, title: tab.title, tab: tab.tab, panel: tab.panel };
			for (const one of mine()) {
				if (without.has(one.plugin) || broken.has(one)) continue;
				try {
					const said = patches.run(one.plugin, one.key, () => one.fn({ ...now }));
					if (!said || typeof said !== "object") throw new TypeError("This is no tab any more");
					now = { ...now, title: said.title, tab: said.tab, panel: said.panel };
				} catch (error) {
					broken.add(one);
					failed(one.plugin, error);
				}
			}
			return now;
		};
		const all = make(new Set()),
			out = { ...tab };
		for (const name of NAMES)
			if (all[name] !== tab[name])
				out[name] = h(Piece, {
					plugins: () => mine().map(it => it.plugin),
					draw: without => (without.size ? make(without) : all)[name],
				});
		mended.set(tab, out);
		return out;
	}

	/* ---------- Steam's lists ---------- */

	const steams = new WeakMap(); // a list we have written into -> what Steam had in it
	let lists = [];
	function fill(list) {
		if (!steams.has(list)) {
			steams.set(list, [...list]);
			lists = lists.filter(ref => ref.deref());
			lists.push(new WeakRef(list));
		}
		list.splice(0, list.length, ...steams.get(list).map(mend), ...entries.map(it => it.made));
	}
	const each = fn => {
		for (const ref of lists) {
			const list = ref.deref();
			if (list) fn(list);
		}
	};
	function giveBack() {
		each(list => list.splice(0, list.length, ...steams.get(list)));
		each(list => steams.delete(list));
		lists = [];
	}

	/* ---------- the card ---------- */

	const cards = new Map(); // Steam's card -> the same with ours around it
	const isTabs = it => Array.isArray(it?.props?.tabs) && "activeTab" in it.props;
	function around(type) {
		if (cards.has(type)) return cards.get(type);
		const Card = props => {
			const [, again] = React.useReducer(n => n + 1, 0);
			React.useEffect(() => {
				shown.add(again);
				return () => void shown.delete(again);
			}, []);
			const twice = React.useRef(false); // Is this drawing the one that we asked for?
			const drawn = type(props),
				found = frameyFindParts.inDrawing(drawn, isTabs)?.props,
				fresh = !!found && !steams.has(found.tabs) && (entries.length > 0 || changes.length > 0);
			if (fresh && !twice.current) fill(found.tabs);
			/* Steam has chosen the open tab before ours were in the list. So once more, before anybody sees it. And only
			 * once: a Steam that makes its list anew in each drawing would never come to an end. Such a card stays Steam's. */
			React.useLayoutEffect(() => {
				if (twice.current && found) tellAll(!fresh);
				if (fresh && !twice.current) again();
				twice.current = fresh;
			});
			return h(Open.Provider, { value: found?.activeTab }, drawn);
		};
		cards.set(type, Card);
		return Card;
	}
	const isPlain = type => typeof type === "function" && !type.prototype?.isReactComponent;
	const ours = new WeakMap(); // the card, as Steam's button is given it -> with ours around it
	function dressed(card) {
		if (!React.isValidElement(card) || !isPlain(card.type)) return card;
		if (!ours.has(card)) ours.set(card, h(around(card.type), { ...card.props, key: card.key }));
		return ours.get(card);
	}

	/* ---------- the button on Steam's bar ---------- */

	let button = null, // The part of Steam that opens the card,
		keeper = null, // and the one that puts the whole bar into its window. It stays when the bar goes for a while.
		undo = [],
		stopTurns = null,
		looking = false,
		timer = 0,
		looks = 0;
	const stands = part => {
		let at = part;
		while (at?.return) at = at.return;
		return at?.tag === TOP;
	};
	function keeperOf(part) {
		let at = part.return;
		while (at && at.tag !== PORTAL) at = at.return;
		while (at && typeof at.type !== "function") at = at.return;
		return at ?? null;
	}
	const idle = () => closed || (!entries.length && !changes.length);
	const later = (fn, ms) => {
		window.clearTimeout(timer);
		timer = window.setTimeout(fn, ms);
	};
	const tellAll = there => {
		for (const { plugin } of [...entries, ...changes]) noted(plugin, "missing", WHAT, there);
	};
	async function look() {
		if (looking || button || idle()) return;
		looking = true;
		const { answer, value } = await layout.whenLoaded(CARD);
		looking = false;
		layout.forget(CARD); // It would keep a bar that Steam has taken away.
		if (button || idle()) return;
		if (answer === "found") {
			looks = 0;
			button = value;
			undo.push(
				frameyChangePart(value, (draw, props) => draw({ ...props, popupContents: dressed(props.popupContents) })),
			);
			if (!keeper && (keeper = keeperOf(value)))
				undo.push(
					frameyChangePart(keeper, draw => {
						later(check, SOON);
						return draw();
					}),
				);
			tellAll(true);
		} else if (!keeper) {
			/* With a keeper, Steam has only put its bar away, and says so when it is back. */
			if (looks < LOOKS.length) later(look, LOOKS[looks]);
			if (looks === LOOKS.length) tellAll(false);
			looks++;
		}
	}
	/* Did Steam make its bar, or the whole window, anew? */
	function check() {
		if (keeper && !stands(keeper)) return (leave(), look());
		if (button && !stands(button)) button = null;
		if (!button && (keeper || (looks > LOOKS.length && looks <= LOOKS.length + TURNS))) look();
	}
	function leave() {
		window.clearTimeout(timer);
		for (const fn of undo.splice(0)) fn();
		button = keeper = null;
		looks = 0;
	}

	const again = () => {
		for (const fn of [...shown]) fn();
	};
	/* The button keeps our card until Framey leaves: without tabs it is Steam's own in all but name, and taking it away
	 * would close and open it under somebody's hand. */
	function changed() {
		mended.clear();
		if (entries.length || changes.length) each(fill);
		else giveBack();
	}
	function put() {
		changed();
		again();
		if (idle()) return;
		stopTurns ||= layout.onTurn(() => later(check, SOON));
		if (looks > LOOKS.length && !button) tellAll(false);
		look();
	}
	return Object.freeze({
		Seen,
		add(plugin, { id, title, icon, content }, name) {
			if (closed) return;
			const entry = { plugin, id, name, tab: { title, icon, content } };
			entry.made = made(entry);
			const at = entries.findIndex(it => it.plugin === plugin && it.id === id);
			entries = at < 0 ? [...entries, entry] : entries.with(at, entry);
			put();
		},
		remove(plugin, id) {
			const left = entries.filter(it => it.plugin !== plugin || it.id !== id);
			if (left.length === entries.length) return;
			entries = left;
			put();
		},
		change(plugin, id, fn) {
			if (closed || typeof fn !== "function") return;
			changes = [...changes, { plugin, id, fn, key: plugin + "@tab" + ++count }];
			put();
		},
		unchange(plugin, id, fn) {
			const left = changes.filter(it => it.plugin !== plugin || it.id !== id || it.fn !== fn);
			if (left.length === changes.length) return;
			changes = left;
			put();
		},
		off(plugin) {
			const theirs = it => it.plugin === plugin;
			/* Steam may keep a tab that it has drawn. Nothing of the plugin may hang on it. */
			const gone = [...entries, ...changes].filter(theirs);
			for (const it of gone) it.tab = it.fn = null;
			entries = entries.filter(it => !theirs(it));
			changes = changes.filter(it => !theirs(it));
			if (gone.length) changed();
			return () => {
				if (gone.length) again();
			};
		},
		dispose() {
			closed = true;
			entries = changes = [];
			changed();
			leave();
			stopTurns?.();
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameySteamTabs };
