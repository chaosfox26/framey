/* What a plugin's page can ask of Steam: open a named place, and show a message while Framey is closed. */
/* A place opens only right after the person's own press on that plugin, and this file knows who was pressed last. */
/* The work itself is done by fy_steam_places.py and fy_steam_messages.py. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !Array.isArray(framey.ext) || Object.isFrozen(framey.ext)) return;
	const PRESS_MS = 5000;
	const NOBODY = { id: "", at: -PRESS_MS };
	let pressed = NOBODY,
		byKey = false;
	const refuse = (code, words) => Promise.reject(Object.assign(new Error(words), { code }));
	/* The plugin whose control was pressed. A part of its page that carries no mark counts as its own; Framey's own */
	/* buttons around the page do not. */
	const ownerOf = ev => {
		const path = ev.composedPath();
		const marked = path.find(node => node.dataset && node.dataset.fy);
		if (marked && marked.dataset.fy !== "core") return marked.dataset.fy;
		const onPage = path.some(node => node.getAttribute && node.getAttribute("role") === "tabpanel");
		return (onPage && privateApi.shell && privateApi.shell.owner()) || "";
	};
	/* Only a press by hand counts, also before the first one was seen: a script's click must not move Steam. */
	/* A browser makes a click of its own from a key press on a button (detail 0). Those two are one press, */
	/* and so is a key held down, which repeats both. */
	const note = ev => {
		const key = ev.type === "keydown";
		if ((key && ev.key !== "Enter" && ev.key !== " ") || !__trusted(ev, true)) return;
		const fromKey = byKey && !key && ev.isTrusted && ev.detail === 0;
		byKey = key;
		if (!fromKey && !ev.repeat) pressed = { id: ownerOf(ev), at: performance.now() };
	};
	const kinds = ["click", "keydown"];
	kinds.forEach(kind => window.addEventListener(kind, note, true));
	privateApi.onEnd(() => kinds.forEach(kind => window.removeEventListener(kind, note, true)));
	framey.ext.push((api, p) => {
		/* A missing part of Framey answers without a code, and the guide promises one for every refusal. */
		const ask = (method, arg) =>
			api._rpc(method, arg).catch(error => {
				throw Object.assign(error, { code: error.code || "unavailable" });
			});
		const open = (place, options) => {
			if (pressed.id !== api.id || performance.now() - pressed.at > PRESS_MS)
				return refuse("not_pressed", "A place in Steam opens only right after a press on this plugin");
			const used = pressed;
			pressed = NOBODY;
			const { appId } = options || {};
			return ask("steam_open", { place, appId, pid: api.id }).then(
				answer => {
					if (p.dead) return refuse("disposed", "module disposed");
					return { opened: answer && typeof answer.opened === "boolean" ? answer.opened : null };
				},
				error => {
					/* Nothing was opened, so the plugin may offer the store page for the same press. */
					if (error.code === "not_in_library" && pressed === NOBODY) pressed = used;
					throw error;
				},
			);
		};
		const notify = message => {
			const { title, body } = message || {};
			return ask("steam_notify", { title, body, pid: api.id }).then(() => ({ requested: true }));
		};
		api.steam = Object.freeze({ ...api.steam, open, notify });
	});
})();
