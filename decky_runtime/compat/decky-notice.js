/* The line above a plugin's page. A plugin that works needs no words. Otherwise: that its helper is starting, that a
 * part is missing, that its older files were moved, or that its page broke. `opened` and `broke(why)` hear once that the
 * page opened, or broke. */
const createFrameyDeckyNotice = function ({
	current = () => true,
	again = "Leave it and open it again.",
	opened = () => {},
	broke = () => {},
}) {
	const WAITING = {
		starting: "This plugin is starting. That can take a few seconds.",
		waiting: "Waiting for this plugin to answer.",
		ready: "",
	};
	let line = null,
		about = "",
		waiting = "",
		news = "",
		seen = null,
		wasOpen = false,
		isBroken = false;
	/* What the plugin looked for in Steam and did not find (part-views.js), without its technical word. */
	const lacking = names => {
		const parts = names.filter(name => name.startsWith("Steam: ")).map(name => name.slice(7).replace(/ \[.*\]$/, ""));
		const some = [...new Set(parts)];
		return some.length ? " Missing here: " + some.slice(0, 2).join(", ") + (some.length > 2 ? " and more." : ".") : "";
	};
	const say = () => {
		if (!line || !current()) return;
		const calm = [about, news].filter(Boolean).join(" ");
		line.textContent = isBroken ? about : waiting || calm; // After a break nobody takes the waiting words back.
		line.style.display = line.textContent ? "" : "none";
		if (!seen || isBroken || waiting) return;
		const tell = seen;
		seen = null;
		tell();
	};
	return Object.freeze({
		/* Puts the line into this element. Returns the place for the page itself. */
		open(container) {
			const surface = container.ownerDocument.createElement("div");
			line = container.ownerDocument.createElement("div");
			container.style.cssText += ";display:flex;flex-direction:column;min-height:0;gap:8px";
			line.style.cssText = "font:14px sans-serif;color:#a9a9bd;flex:none";
			surface.style.cssText = "flex:1;min-height:0";
			container.replaceChildren(line, surface);
			say();
			return surface;
		},
		close() {
			line = null;
		},
		onStatus(state) {
			if (state.panel === "mounted" && !wasOpen) {
				wasOpen = true;
				if (current()) opened();
			}
			/* The list of plugins and Framey's log say it too, with the reason. */
			if (state.panel === "failed" && !isBroken) {
				isBroken = true;
				if (current()) broke(state.failure || "Its page could not be drawn");
			}
			const unavailable = state.unsupported.some(name => name !== "layout.overflow"),
				overflow = state.unsupported.includes("layout.overflow");
			if (isBroken) about = wasOpen ? "This page stopped working. " + again : "This page did not open.";
			else
				about = [
					unavailable && "Part of this plugin may not work in Framey." + lacking(state.unsupported),
					overflow && "Scroll to see everything.",
				]
					.filter(Boolean)
					.join(" ");
			say();
		},
		/* A sentence from Framey itself. `shown` hears once that a person can read it, which may be later. */
		onNews(text, shown) {
			news = text;
			seen = shown;
			say();
		},
		onBackend(state, why) {
			waiting = WAITING[state] ?? why;
			say();
		},
	});
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyNotice };
