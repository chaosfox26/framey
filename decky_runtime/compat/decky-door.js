/* A page's way to the programs of its own plugin: what it asks of localhost goes through the door in the plugin's helper
 * (decky_door.py). The page learns the door's address before it opens, because `new WebSocket` cannot wait. */
const createFrameyDeckyDoor = function ({ ask, clock, say, own }) {
	const HERE = ["localhost", "127.0.0.1", "[::1]"];
	let address = "";
	/* The same place behind the door, or "" for anything that is not on this headset. */
	const near = url => {
		let place;
		try {
			place = new URL(String(url));
		} catch {
			return "";
		}
		if (!address || !HERE.includes(place.hostname) || !["http:", "ws:"].includes(place.protocol)) return "";
		return address + "/" + (place.port || 80) + place.pathname + place.search;
	};
	return Object.freeze({
		/* What the page may connect to, or "". */
		async open() {
			address = await frameyDeckyAddress({ ask, clock, say });
			return address && address + "/ " + address.replace("http:", "ws:") + "/";
		},
		/* A promise of the answer, or nothing when this is not for the door. */
		fetch(url, init, browserFetch) {
			const place = near(url);
			if (!place || !browserFetch) return null;
			return browserFetch(place, init).then(answer => {
				if (answer.headers.get("framey-door") !== "closed") return answer;
				throw new TypeError(
					answer.status === 403
						? "Framey lets a page reach only the programs of its own plugin on this headset"
						: "This plugin's program does not answer",
				);
			});
		},
		/* The browser's WebSocket for this page, for these addresses only. */
		socket(realm, otherwise) {
			const Line = realm.WebSocket;
			const Near = function WebSocket(url, protocols = []) {
				const place = near(url);
				if (!place) return otherwise();
				const line = new Line(place.replace("http:", "ws:"), protocols);
				line.addEventListener(
					"close",
					own(() => line.close()),
				);
				return line;
			};
			Near.prototype = Line.prototype; // So that `instanceof` and WebSocket.OPEN are as the plugin knows them.
			for (const name of ["CONNECTING", "OPEN", "CLOSING", "CLOSED"]) Near[name] = Line[name];
			return Near;
		},
	});
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyDoor };
