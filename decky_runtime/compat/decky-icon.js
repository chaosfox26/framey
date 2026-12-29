/* Makes a still picture of a plugin's own icon, for Framey's list. The plugin draws the icon in its own page. Only the
 * plain shapes of that drawing are copied from there, as words, and painted as an image: nothing in it can run, load
 * something or be larger than its place. Whatever does not fit in that gives "", and the list keeps its letter. */
const createFrameyDeckyIcon = async function ({ icon, view, page, document }) {
	const SIDE = 152, // What fy_pictures.py takes, and nothing else.
		INSIDE = 100,
		SHAPES_MAX = 300,
		LETTERS_MAX = 100000,
		SVG = "http://www.w3.org/2000/svg";
	const SHAPES = new Set("svg g path circle ellipse rect line polyline polygon".split(" "));
	/* Without dashes: a few circles with very fine ones would hold up Framey's window for many seconds. */
	const NAMES = new Set(
		(
			"d points x y x1 y1 x2 y2 cx cy r rx ry width height viewBox preserveAspectRatio transform fill fill-rule " +
			"fill-opacity clip-rule opacity stroke stroke-width stroke-linecap stroke-linejoin stroke-miterlimit " +
			"stroke-opacity"
		).split(" "),
	);
	const copy = drawing => {
		let shapes = 0,
			letters = 0;
		const one = from => {
			const kind = String(from.localName);
			if (!SHAPES.has(kind)) return "";
			if (++shapes > SHAPES_MAX) throw new Error("Too many shapes");
			const to = document.createElementNS(SVG, kind);
			for (const { name, value } of [...from.attributes]) {
				const words = String(value);
				letters += words.length;
				if (letters > LETTERS_MAX) throw new Error("Too large");
				// "url(" would name another part of the drawing, or something outside it.
				if (NAMES.has(name) && !/url\s*\(/i.test(words)) to.setAttribute(name, words);
			}
			to.append(...[...from.children].map(one));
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
	const paint = async words => {
		const image = document.createElement("img");
		image.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(words);
		await image.decode();
		const canvas = document.createElement("canvas");
		canvas.width = canvas.height = SIDE;
		const pen = canvas.getContext("2d", { willReadFrequently: true }),
			edge = (SIDE - INSIDE) / 2;
		pen.drawImage(image, edge, edge, INSIDE, INSIDE);
		const { data } = pen.getImageData(0, 0, SIDE, SIDE);
		for (let at = 3; at < data.length; at += 4) if (data[at]) return canvas.toDataURL("image/png");
		return "";
	};
	const place = page.createElement("div");
	let root = null,
		words = "";
	try {
		if (!view.React.isValidElement(icon)) return "";
		place.hidden = true;
		page.body.append(place);
		root = view.ReactDOM.createRoot(place, { onUncaughtError() {} });
		root.render(icon);
		const drawing = place.querySelector("svg");
		if (drawing) words = copy(drawing);
	} catch {
		return ""; // The plugin's page works without its icon, so its mistake stays here.
	} finally {
		try {
			root?.unmount();
		} catch {}
		place.remove();
	}
	try {
		return words && (await paint(words));
	} catch {
		return "";
	}
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyIcon };
