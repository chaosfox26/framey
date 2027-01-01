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
	const ownerOf = path => {
		const marked = path.find(node => node.dataset && node.dataset.fy);
		if (marked && marked.dataset.fy !== "core") return marked.dataset.fy;
		const onPage = path.some(node => node.getAttribute && node.getAttribute("role") === "tabpanel");
		return (onPage && privateApi.shell && privateApi.shell.owner()) || "";
	};
	/* Only a press by hand counts, also before the first one was seen: a script's click must not move Steam. */
	/* A browser makes a click of its own from a key press on a button (detail 0). Those two are one press, */
	/* and so is a key held down, which repeats both. */
	const note = (ev, owner) => {
		const key = ev.type === "keydown";
		if ((key && ev.key !== "Enter" && ev.key !== " ") || !__trusted(ev, true)) return;
		const fromKey = byKey && !key && ev.isTrusted && ev.detail === 0;
		byKey = key;
		if (!fromKey && !ev.repeat) pressed = { id: owner || ownerOf(ev.composedPath()), at: performance.now() };
	};
	const kinds = ["click", "keydown"];
	const here = ev => note(ev);
	kinds.forEach(kind => window.addEventListener(kind, here, true));
	privateApi.onEnd(() => kinds.forEach(kind => window.removeEventListener(kind, here, true)));
	/* What a page does itself when one of its messages is pressed. Only the last few: older ones lead to its page. */
	const TOLD_MAX = 12;
	const told = new Map();
	if (privateApi.listen)
		privateApi.listen("steam_press", ({ plugin, told: name }) => {
			const it = told.get(name);
			if (it && it.id === plugin) it.press(name);
		});
	framey.ext.push((api, p) => {
		/* A missing part of Framey answers without a code, and the guide promises one for every refusal. */
		const ask = (method, arg) =>
			api._rpc(method, arg).catch(error => {
				throw Object.assign(error, { code: error.code || "unavailable" });
			});
		/* `asked` names a place, or holds an address of Steam's that a Decky plugin had (decky-places.js). */
		const toPlace = asked => {
			if (pressed.id !== api.id || performance.now() - pressed.at > PRESS_MS)
				return refuse("not_pressed", "A place in Steam opens only right after a press on this plugin");
			const used = pressed;
			pressed = NOBODY;
			return ask("steam_open", { ...asked, pid: api.id }).then(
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
		const open = (place, options) => {
			const { appId, page, id, text } = options || {};
			return toPlace({ place, appId, page, id, text });
		};
		const notify = message => {
			/* `seen` comes from decky-toasts.js: Framey's window shows this message as well. */
			const { title, body, picture, press, sound, popup, duration, seen, onPress } = message || {};
			const asked = { title, body, picture, press, sound, popup, duration, seen, pid: api.id };
			if (typeof onPress === "function") {
				asked.told = Math.random().toString(36).slice(2);
				told.set(asked.told, {
					id: api.id,
					press(name) {
						if (p.dead) return told.delete(name);
						/* First the word that somebody takes it, as Framey opens the plugin's page otherwise. */
						ask("steam_notify", { heard: name, pid: api.id }).catch(() => {});
						pressed = { id: api.id, at: performance.now() };
						privateApi.tools.safe(onPress, "api.notification_failed");
					},
				});
				if (told.size > TOLD_MAX) told.delete(told.keys().next().value);
			}
			return ask("steam_notify", asked).then(() => ({ requested: true }));
		};
		api.steam = Object.freeze({ ...api.steam, open, notify });
		api._toPlace = toPlace;
		/* For the page around a Decky plugin: its presses happen in a frame, where this window does not see them. */
		/* So only a press that happens right now counts, in a frame on this plugin's own page. */
		api._pressed = ev => {
			const path = [];
			for (let at = ev.eventPhase && ev.view && ev.view.frameElement; at; at = at.parentNode || at.host) path.push(at);
			if (path.length && ownerOf(path) === api.id) note(ev, api.id);
		};
	});
})();
