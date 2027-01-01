/* Styles that plugins put into Steam's windows, as Decky's injectCssIntoTab does. A plugin names a window as
 * steam-windows.js knows it. The style stands in every open window of that name, and in one that Steam opens later. Every
 * one of them can be taken out again, without running any code of the plugin.
 *
 * add(plugin, title, css, later) -> the name of the new style. Throws in words, with a `code`: too large, too many, no such
 *                                window. With `later` it may also wait for one that Steam has not opened yet
 * remove(plugin, title, name) -> takes that one out. Throws when this plugin has none of that name
 * off(plugin), dispose()      -> all of one plugin's, or everybody's */
const createFrameyWindowStyles = function ({ window, windows }) {
	const MARK = "data-framey-style",
		LONGEST = 256 * 1024,
		MOST = 32, // for one plugin
		TITLED = 1000; // Ms after which a new window has its title at the latest.
	const styles = new Map(); // name -> { plugin, title, css, shown: window -> element }
	let count = 0,
		stop = null;

	function put(style, win) {
		for (const old of style.shown.keys()) if (old.closed) style.shown.delete(old);
		if (style.shown.has(win)) return;
		const doc = windows.documentOf(win),
			element = doc.createElement("style");
		element.setAttribute(MARK, style.plugin);
		element.textContent = style.css;
		doc.head.append(element);
		style.shown.set(win, element);
	}
	function look(win) {
		if (windows.documentOf(win)) for (const style of styles.values()) if (windows.is(win, style.title)) put(style, win);
	}
	/* One listener in Steam, only while there is a style. */
	function follow() {
		if (styles.size && !stop)
			stop = windows.onNew(win => {
				look(win);
				window.setTimeout(() => look(win), TITLED);
			});
		if (styles.size || !stop) return;
		const end = stop;
		stop = null;
		try {
			end();
		} catch {} // Then Steam keeps a listener that finds no style. All else of the plugin still has to go.
	}
	function drop(name) {
		for (const element of styles.get(name).shown.values()) element.remove();
		styles.delete(name);
	}
	const refusal = (code, words) => Object.assign(new Error(words), { code });
	const of = plugin => [...styles].filter(([, it]) => it.plugin === plugin).map(([name]) => name);

	/* What a Framey left that ended without its goodbye. */
	for (const win of windows.all())
		for (const old of windows.documentOf(win).querySelectorAll("style[" + MARK + "]")) old.remove();

	return Object.freeze({
		add(plugin, title, css, later = false) {
			if (typeof css !== "string" || css.length > LONGEST) throw refusal("too_large", "A style may have 256 KB");
			if (of(plugin).length >= MOST)
				throw refusal("too_many", "A plugin may have " + MOST + " styles in Steam's windows");
			const there = windows.named(title);
			if (!there.length && !(later && windows.known(title)))
				throw refusal("no_window", "Steam has no window with this title now: " + String(title).slice(0, 60));
			const name = "framey-style-" + ++count,
				style = { plugin, title, css, shown: new Map() };
			styles.set(name, style);
			for (const win of there) put(style, win);
			follow();
			return name;
		},
		remove(plugin, _title, name) {
			if (styles.get(name)?.plugin !== plugin) throw new Error("This plugin has no such style");
			drop(name);
			follow();
		},
		off(plugin) {
			of(plugin).forEach(drop);
			follow();
		},
		dispose() {
			[...styles.keys()].forEach(drop);
			follow();
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyWindowStyles };
