/* The picture of a plugin on its tile. Every tile gets a quiet shape made from the plugin's id, so two plugins with the
   same letter look different. A plugin's own picture, or the Store's, covers it once the service has sent one.
   Front door: core.pictures.dress(tile, { id, version, icon, store }) and core.pictures.large(store), which gives an address or "".
   The page never names a place on the internet: it asks the service for "the picture of this plugin". */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.pictures) return;
	/* The colours of the tiles, in the order of Framey's ring. */
	const RING = Object.freeze(["#4f79ea", "#7565dd", "#9b52cc", "#bb41b0"]);
	const FILE = /^[^\\]{1,300}\.(?:png|jpe?g|webp)$/i;
	/* What the service gives: the picture itself, or a short-lived link to the service on this headset. */
	const GIVEN = /^(?:data:image\/(?:png|jpeg|webp|svg\+xml)[;,]|http:\/\/127\.0\.0\.1:\d+\/m\/)/;
	const KEPT = 80,
		SQUARE = [152, 152],
		WIDE = [244, 152],
		LARGE = [1072, 670],
		PATIENCE = 10000;
	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = `
.fyi.fyi{position:relative;overflow:hidden;isolation:isolate}
.fyi.fyi>:is(.fyi-shape,img){position:absolute;inset:0;width:100%;height:100%}
.fyi.fyi>.fyi-shape{z-index:-1;opacity:.2}
.fyi.fyi>img{object-fit:cover;border-radius:inherit}
.fyi.fyi[data-shown]{color:transparent!important}
.fyi.fyi[data-shown]>.fyi-shape{display:none}
.fyi.fyi.fyi-off>img{filter:grayscale(1);opacity:.55}`;
	document.head.append(style);

	/* Drawn on 56 x 56, each kept to one side or corner, so the letter stays easy to read. */
	const SHAPES = [
		"M56 0v44A44 44 0 0 1 12 0Z",
		"M56 56H6L56 6Z",
		"M0 36C12 26 22 46 34 38S50 28 56 34V56H0Z",
		"M44 4a14 14 0 1 1 0 28 14 14 0 0 1 0-28ZM14 38a9 9 0 1 1 0 18 9 9 0 0 1 0-18Z",
		"M0 56 20 30l12 14L44 26l12 14v16Z",
		"M34 0h10v56H34ZM50 0h6v56h-6Z",
		"M56 8a48 48 0 0 0-48 48h12a36 36 0 0 1 36-36ZM56 32a24 24 0 0 0-24 24h12a12 12 0 0 1 12-12Z",
		"M0 40h18v16H0ZM18 28h19v28H18ZM37 14h19v42H37Z",
	];
	const number = id => {
		let sum = 2166136261;
		for (const letter of String(id)) sum = Math.imul(sum ^ letter.codePointAt(0), 16777619);
		sum ^= sum >>> 15;
		return Math.imul(sum, 2246822507) >>> 7;
	};
	const shape = id => {
		const ns = "http://www.w3.org/2000/svg",
			svg = document.createElementNS(ns, "svg"),
			path = document.createElementNS(ns, "path"),
			from = number(id);
		svg.setAttribute("viewBox", "0 0 56 56");
		svg.setAttribute("preserveAspectRatio", "xMidYMid slice");
		svg.setAttribute("aria-hidden", "true");
		svg.classList.add("fyi-shape");
		path.setAttribute("d", SHAPES[from % 8]);
		path.setAttribute("fill", (from >> 5) & 1 ? "#000" : "#fff");
		path.setAttribute("transform", "rotate(" + ((from >> 3) & 3) * 90 + " 28 28)");
		svg.append(path);
		return svg;
	};

	/* Drawn once in the size it is shown at. The original, which can be hundreds of times larger, is let go. */
	const shrink = async (address, [width, height], whole) => {
		const image = new Image();
		image.crossOrigin = "anonymous";
		image.src = address;
		/* A strange file can take minutes. The others do not wait for it. */
		let clock;
		const late = new Promise(done => (clock = setTimeout(done, PATIENCE, true)));
		const gaveUp = await Promise.race([image.decode(), late]).finally(() => clearTimeout(clock));
		if (gaveUp) {
			image.src = "";
			return "";
		}
		const [w, h] = [image.naturalWidth, image.naturalHeight];
		if (!w || !h) return "";
		const canvas = document.createElement("canvas"),
			scale = whole ? Math.min(1, width / w, height / h) : Math.max(width / w, height / h);
		canvas.width = whole ? Math.round(w * scale) : width;
		canvas.height = whole ? Math.round(h * scale) : height;
		const pen = canvas.getContext("2d");
		pen.imageSmoothingQuality = "high";
		pen.drawImage(image, (canvas.width - w * scale) / 2, (canvas.height - h * scale) / 2, w * scale, h * scale);
		image.src = "";
		return canvas.toDataURL("image/webp", 0.85);
	};

	/* The small copies, "" where there is none. The oldest go first. Each belongs to the plugin as it was loaded then: a
	   plugin that is loaded again may have brought another picture. */
	const small = new Map();
	const loaded = id => core.plugins && core.plugins().find(plugin => plugin.id === id);
	const known = (key, id) => {
		const found = small.get(key);
		return found && found.plugin === loaded(id) ? found.address : undefined;
	};
	const keep = (key, address, plugin) => {
		small.delete(key);
		small.set(key, { address, plugin });
		if (small.size > KEPT) small.delete(small.keys().next().value);
	};
	const waiting = [];
	let busy = false;
	const next = async () => {
		if (busy || framey.panelOpen === false || core.ended()) return;
		let job;
		do job = waiting.shift();
		while (job && !job.wanted());
		if (!job) return;
		busy = true;
		let address = "",
			later = false;
		try {
			const reply = await core.call("picture", job.ask);
			later = !reply || !!reply.error || reply.none === "later";
			if (reply && typeof reply.url === "string" && GIVEN.test(reply.url))
				address = await shrink(reply.url, job.size, job.whole);
		} catch (error) {
			/* No picture. The tile is already there. */
		}
		busy = false;
		job.done(address, later);
		next();
	};
	const soon = job => {
		waiting.push(job);
		/* The tile is only being made now, and is not on the page yet. */
		Promise.resolve().then(next);
	};
	if (framey.onPanel) framey.onPanel(open => open && next());

	const cover = (tile, address) => {
		const image = document.createElement("img");
		image.alt = "";
		image.src = address;
		tile.append(image);
		tile.dataset.shown = "";
	};
	const dress = (tile, { id, version, icon, store, off = false }) => {
		tile.classList.add("fyi");
		tile.classList.toggle("fyi-off", off);
		tile.prepend(shape(id));
		const ask = store || (typeof icon === "string" && FILE.test(icon) && { plugin: id });
		if (!ask) return tile;
		const key = JSON.stringify([ask, version, icon]),
			/* Says whether nothing has to be asked. */
			covered = () => {
				const address = known(key, id);
				if (address) cover(tile, address);
				return address !== undefined;
			};
		if (covered()) return tile;
		let plugin;
		soon({
			ask,
			size: store && /^decky_/.test(store.source) ? WIDE : SQUARE,
			wanted: () => {
				/* Its twin on the same page may have got the picture meanwhile. */
				if (!tile.isConnected || covered()) return false;
				plugin = loaded(id);
				return true;
			},
			done(address, later) {
				if (!later) keep(key, address, plugin);
				if (address && tile.isConnected) cover(tile, address);
			},
		});
		return tile;
	};
	const large = store =>
		new Promise(done =>
			soon({ ask: store, size: LARGE, whole: true, wanted: () => true, done: address => done(address) }),
		);
	core.pictures = Object.freeze({ RING, dress, large });
})();
