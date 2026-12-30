/* Draws what plugins want always on screen: over Steam's main window, in no drawing of Steam's. Each part has a box and
 * a root of its own, so one that breaks takes nothing with it. A box has no size: only what a part draws catches presses.
 *
 * put(id, name, draw) -> shows a plugin's part, in place of one it had under this name. draw(box) draws it and gives
 *                        back what takes the drawing down (room.js)
 * take(id, name)      -> takes it away
 * off(id)             -> takes away all of one plugin, at once and without running its code. Gives back what lets React
 *                        take the rest down, for when the plugin may run again
 * look()              -> Steam may have made its window anew, or only now. Then the parts are drawn there. The service's
 *                        sign of life asks for it, so there is no clock in here.
 * failed(id, kind) is told of each mistake: none may reach whoever asked, or one plugin would hold up all others. */
const createFrameyOnTop = function ({ window: steam, place, failed }) {
	const MARK = "data-framey-room";
	/* Plugins take 7001 and more to be above Steam. Whatever they ask for counts only inside their box, and Framey's own
	 * things begin at 99989: there a plugin that covers everything can still be turned off. */
	const STYLE = "position:fixed;top:0;left:0;width:0;height:0;z-index:7100";
	const all = new Map(); // a plugin -> the name of a part -> what is known of it

	const page = () => {
		const win = place();
		return win && !win.closed && win.document?.body ? win.document : null;
	};
	/* Out of sight at once. Returns what React has to do then, which runs the plugin's own tidying. */
	function clear(id, it) {
		const { box, end } = it;
		it.box = it.end = null;
		box?.remove();
		return () => {
			try {
				end?.();
			} catch {
				failed(id, "goodbye");
			}
		};
	}
	/* Not at once: a part may take itself away in the middle of a drawing, which React would report to Steam. */
	const soon = fn => steam.queueMicrotask(fn);

	function show(id, it, doc) {
		const box = doc.createElement("div");
		box.setAttribute(MARK, id);
		box.style.cssText = STYLE;
		doc.body.append(box);
		it.box = box;
		try {
			it.end = it.draw(box);
		} catch {
			failed(id, "part"); // Its empty box stays, so that nobody tries again in this window.
		}
	}
	function take(id, name) {
		const mine = all.get(id),
			it = mine?.get(name);
		if (!it) return;
		mine.delete(name);
		if (!mine.size) all.delete(id);
		soon(clear(id, it));
	}
	for (const left of page()?.querySelectorAll("[" + MARK + "]") ?? []) left.remove(); // Of a Framey that is gone.

	return Object.freeze({
		put(id, name, draw) {
			take(id, name);
			const it = { draw, box: null, end: null },
				doc = page();
			if (!all.has(id)) all.set(id, new Map());
			all.get(id).set(name, it);
			if (doc) show(id, it, doc);
		},
		take,
		off(id) {
			const ends = [...(all.get(id)?.values() ?? [])].map(it => clear(id, it));
			all.delete(id);
			return () => ends.forEach(end => end());
		},
		look() {
			if (!all.size) return;
			const doc = page();
			for (const [id, mine] of all)
				for (const it of mine.values()) {
					if (it.box ? doc && it.box.ownerDocument === doc && it.box.isConnected : !doc) continue;
					soon(clear(id, it));
					if (doc) show(id, it, doc);
				}
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyOnTop };
