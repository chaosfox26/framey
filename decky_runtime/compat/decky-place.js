/* The place in Framey's window for a plugin that runs inside Steam. Nothing of the plugin runs here: its room draws
 * the panel into this place, and Framey's service says why when there is nothing to draw.
 *
 * open() -> false: this plugin has no room, and may run here as usual.
 * noRoom() is called once when that is only decided later. */
const createFrameyDeckyPlace = function ({ api, request, cleanupRequest }, container, noRoom = () => {}) {
	const document = container.ownerDocument,
		{ crypto } = document.defaultView,
		place = document.createElement("div"),
		words = document.createElement("div");
	const mark = [...crypto.getRandomValues(new Uint8Array(8))].map(x => x.toString(16).padStart(2, "0")).join("");
	const offs = [];
	let gone = false,
		room = false,
		turn = 0;
	place.setAttribute("data-framey-place", mark);
	place.style.cssText = "flex:1;min-height:0";
	words.style.cssText = "font:16px sans-serif;color:#edf4fa";
	const hide = () => cleanupRequest("decky_room", { place: "" });

	async function ask() {
		if (gone || api.visible === false) return true;
		const mine = ++turn;
		let said;
		try {
			said = await request("decky_room", { place: mark });
		} catch {
			said = { room: true, why: "Framey could not ask Steam for this page. Close it and open it again." };
		}
		room = said.room === true;
		if (gone && room) hide(); // It was drawn into a page that is gone.
		if (!gone && mine === turn) words.textContent = said.why ?? "";
		return room;
	}
	async function again() {
		if ((await ask()) || gone) return;
		dispose();
		noRoom();
	}
	function dispose() {
		if (gone) return;
		gone = true;
		for (const off of offs) off();
		if (room) hide();
		words.remove();
		place.remove();
	}
	return Object.freeze({
		async open() {
			container.style.cssText += ";display:flex;flex-direction:column;min-height:0";
			container.replaceChildren(words, place);
			if (!(await ask())) return false;
			if (gone) return true;
			offs.push(
				api.events.on("decky_room", again), // The plugin has started, or has gone.
				api.onVisible(on => (on ? again() : hide())),
			);
			return true;
		},
		status: () => ({ panel: "in-steam", unsupported: [], errors: [] }),
		dispose,
	});
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyPlace };
