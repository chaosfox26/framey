/* Makes a still picture of a plugin's own icon, for Framey's list and Steam's messages. The plugin draws the icon in its own page.
 * Only the plain shapes and colours of that drawing are copied from there, as words, and painted as an image: nothing in it can
 * run, load something or be larger than its place. An icon that is a picture is painted as it is. Whatever does not fit in that
 * gives "", and the list keeps what it has. icon_text.py does the same without the page, by the same rules. */
const createFrameyDeckyIcon = async function ({ icon, view, page, document }) {
	const SIDE = 152, // What fy_pictures.py takes, and nothing else.
		INSIDE = 100,
		SHAPES_MAX = 300,
		LETTERS_MAX = 100000,
		WAIT = 10000,
		SVG = "http://www.w3.org/2000/svg";
	const SHAPES = new Set("svg g path circle ellipse rect line polyline polygon defs".split(" "));
	/* Parts that others name. In a mask or a cut nothing is masked again: a few of them could keep the window busy for minutes. */
	const CUTS = new Set(["mask", "clipPath"]),
		COLOURS = new Set(["linearGradient", "radialGradient", "stop"]);
	/* Without dashes: a few circles with very fine ones would hold up Framey's window for many seconds. */
	const NAMES = new Set(
		(
			"d points x y x1 y1 x2 y2 cx cy r rx ry width height viewBox preserveAspectRatio transform fill fill-rule " +
			"fill-opacity clip-rule opacity stroke stroke-width stroke-linecap stroke-linejoin stroke-miterlimit " +
			"stroke-opacity gradientUnits gradientTransform spreadMethod offset stop-color stop-opacity fx fy fr mask " +
			"maskUnits maskContentUnits clip-path clipPathUnits"
		).split(" "),
	);
	/* A picture of the plugin's own: in its text, or served on this headset. An SVG file could be drawn so that it takes minutes. */
	const OWN =
		/^(?:data:image\/(?:png|jpeg|webp|gif)[;,]|http:\/\/127\.0\.0\.1:\d+\/[a-f0-9]{64}\/plugins\/[^?#]+\.(?:png|jpe?g|webp|gif)$)/i;
	const copy = drawing => {
		let shapes = 0,
			letters = 0,
			cutting = false;
		const parts = new Map(); // The plugin's name of a gradient, mask or cut: ours.
		for (const { id } of drawing.querySelectorAll([...CUTS, ...COLOURS].join()))
			if (id) parts.set(id, "p" + parts.size);
		/* "url(" may only name one of those, nothing outside the drawing. */
		const plain = words => {
			if (!/url\s*\(/i.test(words)) return words;
			const inner = parts.get(/^\s*url\(\s*["']?#([^"')]+)["']?\s*\)\s*$/.exec(words)?.[1]);
			return inner && `url(#${inner})`;
		};
		const one = from => {
			const kind = String(from.localName),
				named = CUTS.has(kind) || COLOURS.has(kind);
			if (!named && !SHAPES.has(kind)) return "";
			if (++shapes > SHAPES_MAX) throw new Error("Too many shapes");
			const to = document.createElementNS(SVG, kind);
			for (const { name, value } of [...from.attributes]) {
				const words = String(value);
				letters += words.length;
				if (letters > LETTERS_MAX) throw new Error("Too large");
				if (!NAMES.has(name) || (cutting && (name === "mask" || name === "clip-path"))) continue;
				const kept = plain(words);
				if (kept) to.setAttribute(name, kept);
			}
			if (named && parts.has(from.id)) to.setAttribute("id", parts.get(from.id));
			const around = cutting;
			cutting ||= CUTS.has(kind);
			to.append(...[...from.children].map(one));
			cutting = around;
			return to;
		};
		const whole = one(drawing);
		if (!whole.getAttribute("viewBox")) {
			const [width, height] = ["width", "height"].map(name => parseFloat(whole.getAttribute(name)));
			if (!(width > 0 && height > 0)) throw new Error("No size");
			whole.setAttribute("viewBox", `0 0 ${width} ${height}`);
		}
		for (const name of ["width", "height"]) whole.setAttribute(name, INSIDE);
		whole.setAttribute("color", "#fff"); // Most icons are drawn in "the colour of the words".
		return new XMLSerializer().serializeToString(whole);
	};
	const paint = async address => {
		const image = document.createElement("img");
		image.crossOrigin = "anonymous"; // Otherwise nobody may read what was painted.
		image.src = address;
		let clock;
		const late = new Promise((_, no) => (clock = setTimeout(no, WAIT, new Error("Too slow"))));
		await Promise.race([image.decode(), late]).finally(() => clearTimeout(clock));
		const canvas = document.createElement("canvas");
		canvas.width = canvas.height = SIDE;
		const pen = canvas.getContext("2d", { willReadFrequently: true }),
			edge = (SIDE - INSIDE) / 2;
		const { naturalWidth: wide, naturalHeight: high } = image,
			scale = INSIDE / Math.max(wide, high);
		pen.imageSmoothingQuality = "high";
		pen.drawImage(
			image,
			edge + (INSIDE - wide * scale) / 2,
			edge + (INSIDE - high * scale) / 2,
			wide * scale,
			high * scale,
		);
		const { data } = pen.getImageData(0, 0, SIDE, SIDE);
		for (let at = 3; at < data.length; at += 4) if (data[at]) return canvas.toDataURL("image/png");
		return "";
	};
	const place = page.createElement("div");
	let root = null,
		address = "";
	try {
		if (!view.React.isValidElement(icon)) return "";
		place.hidden = true;
		page.body.append(place);
		root = view.ReactDOM.createRoot(place, { onUncaughtError() {} });
		const draw = () => root.render(icon);
		/* Steam's own library draws a moment later, unless it is asked to do it now. */
		if ("flushSync" in view.ReactDOM) view.ReactDOM.flushSync(draw);
		else draw();
		const drawing = place.querySelector("svg, img");
		if (drawing?.localName === "img") address = OWN.test(drawing.src) ? drawing.src : "";
		else if (drawing) address = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(copy(drawing));
	} catch {
		return ""; // The plugin's page works without its icon, so its mistake stays here.
	} finally {
		try {
			root?.unmount();
		} catch {}
		place.remove();
	}
	try {
		return address && (await paint(address));
	} catch {
		return "";
	}
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyIcon };
