/* A plugin's own code in one of Steam's windows, as Decky's executeInTab does. Nothing here limits or undoes what it does:
 * whether it may run at all is decided before, in window_scripts.py, and the only one who asks for this is Framey's
 * service.
 *
 * run(plugin, title, code, wait) -> { success, result }, or { waits: number } when the code handed back a promise and
 *                                   `wait` was asked for. While this has not come back, that code itself is running.
 * answer(number)                 -> { success, result } of that promise. Refused at once when Steam closes the window: its
 *                                   timers and requests end with it, so the promise would never come
 * As with Decky, a result is a text, a number, yes or no, or nothing. A text over 256 KB is refused: Framey's line to
 * Steam takes 4 MB, and one that is longer would end it for all plugins. */
const createFrameyWindowScripts = function ({ windows, layout }) {
	const LONGEST = 256 * 1024;
	const waiting = new Map();
	let count = 0;
	const yes = said => {
		if (typeof said === "string" && said.length > LONGEST) return no("The answer may have 256 KB");
		return { success: true, result: ["string", "number", "boolean"].includes(typeof said) ? said : null };
	};
	const failed = error => no(String(error).slice(0, 2000));
	const no = result => ({ success: false, result });
	function orClosed(win, said) {
		let end;
		const closed = new Promise(done => {
			end = () => done(no("Steam closed this window"));
			win.addEventListener("pagehide", end, { once: true });
		});
		return Promise.race([said, closed]).finally(() => win.removeEventListener("pagehide", end));
	}
	function run(plugin, title, code, wait) {
		if (layout.place()?.startsWith("/login")) return no("Nobody is logged in to Steam");
		const win = windows.named(title)[0];
		if (!win) return no("Steam has no window with this title now");
		try {
			/* The name tells the watcher whose code it is when it freezes. The last such line counts, so it is Framey's. */
			const said = win.eval(code + "\n//# sourceURL=framey-window/" + plugin + ".js");
			/* This promise was handed to Framey. If it fails and nobody looks, Steam would report that as its own mistake. */
			if (!wait && said instanceof win.Promise) said.then(null, () => {});
			if (!wait || typeof said?.then !== "function") return yes(said);
			waiting.set(++count, orClosed(win, Promise.resolve(said).then(yes, failed)));
			return { waits: count };
		} catch (error) {
			return failed(error);
		}
	}
	function answer(number) {
		const said = waiting.get(number);
		waiting.delete(number);
		return said;
	}
	return Object.freeze({ run, answer });
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyWindowScripts };
