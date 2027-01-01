/* What goes on for a while in Framey's window: the one line on a plugin's page for its downloads and its functions, with
   Stop, and "Working" beside its name in the list. Framey brings this file, with inside_steam/runs.js before it, when
   something goes on or a page first uses api.run.
   Front door: core.work. now(all) is what the service says (fy_progress.py), fill(place) and row(place) write it into one
   place, sizes are for fy-download.js, and runs is createFrameyRuns for a plugin's page. */
(() => {
	const core = __FY && __FY._k && __FY._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.work) return;
	const T = core.word;
	const GB = 1e9,
		MB = 1e6,
		LETTERS = 48; // More of a plugin's own sentence would push how far it is out of the three lines.
	const number = (bytes, unit) =>
		(bytes / unit).toLocaleString(core.dates?.(), { maximumFractionDigits: unit === GB ? 1 : 0 });
	const size = (bytes, unit = GB) => number(bytes, unit) + (unit === GB ? " GB" : " MB");

	/* What goes on, as the service last said it. A download has { job, plugin, name, state, bytes, total }, a function
	   { job, plugin, kind: "work", state, part, text }. */
	let all = [];
	const RANK = ["running", "stopping", "waiting", "asking"];
	const saysMore = one => (one.kind === "work" ? !!one.text || one.part !== null : true);
	const first = mine =>
		mine.reduce((a, b) => {
			const by = RANK.indexOf(a.state) - RANK.indexOf(b.state) || saysMore(b) - saysMore(a);
			return by > 0 ? b : a;
		});
	const howFar = ({ bytes, total }) => {
		const unit = (total ?? bytes) >= GB ? GB : MB;
		return total === null
			? T("dl.so_far", { done: size(bytes, unit) })
			: T("dl.of", { done: number(bytes, unit), total: size(total, unit) });
	};
	/* The end of a name says as much as its beginning, and the size behind it matters more than its middle. */
	const short = name => {
		const letters = [...name];
		return letters.length > 26 ? letters.slice(0, 14).join("") + "…" + letters.slice(-11).join("") : name;
	};
	const cut = text => {
		const letters = [...text];
		return letters.length > LETTERS
			? letters
					.slice(0, LETTERS - 1)
					.join("")
					.trimEnd() + "…"
			: text;
	};
	const loading = one => {
		const gaps = { name: short(one.name), size: howFar(one) };
		if (one.state === "running") return T("dl.loading", gaps);
		if (one.state === "asking") return T("dl.asks", gaps);
		return T(one.bytes ? "dl.waits" : "dl.comes_next", gaps);
	};
	const working = ({ state, part, text }) => {
		if (state === "stopping") return T("work.stopping");
		if (state === "waiting") return T("work.waits");
		const said = text ? cut(text) : T("work.working");
		return part === null ? said : T("work.so_far", { what: said, part: Math.round(part * 100) });
	};
	const words = (one, others) => {
		const said = one.kind === "work" ? working(one) : loading(one);
		const dot = one.kind === "work" && !/[.!?…]$/.test(said) ? "." : "";
		return others ? said + dot + " " + T("dl.and_more", { n: others }) : said;
	};

	/* A place has its plugin's id in data-loads, and `act` to make a button. */
	const fill = place => {
		const mine = all.filter(one => one.plugin === place.dataset.loads);
		if (!mine.length) return place.replaceChildren();
		const one = first(mine);
		if (!place.firstChild) {
			const line = document.createElement("div"),
				text = document.createElement("span");
			line.style.cssText = "display:flex;align-items:center;gap:12px;margin-top:10px";
			text.style.cssText =
				"flex:1;min-width:0;overflow:hidden;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow-wrap:anywhere;font-size:19px;line-height:26px;color:#c9c9d8";
			/* The same button all the while, so that it keeps the focus. It stops what the line says at that moment. */
			const stop = place.act(T("dl.stop"), () => {
				stop.setAttribute("aria-disabled", "true");
				core.call(place.kind === "work" ? "work_stop" : "download_stop", { job: place.job });
			});
			line.append(text, stop);
			/* On the smaller window there is no room for both this and what was checked, line by line. */
			const less = document.createElement("style");
			less.textContent = "@media(max-height:520px){[data-loads]:not(:empty)~* .fyh-line{display:none}}";
			place.append(line, less);
		}
		const [text, stop] = place.firstChild.children;
		if (place.job !== one.job) stop.removeAttribute("aria-disabled");
		Object.assign(place, { job: one.job, kind: one.kind });
		text.textContent = words(one, mine.length - 1);
	};

	/* A row of the list has its plugin's id in data-works. What it said before comes back at the end. */
	const row = place => {
		const under = place.querySelector(".fyh-sub"),
			open = place.querySelector("[aria-label]");
		if (!under || !open) return;
		place.said ??= under.textContent;
		const said = all.some(one => one.plugin === place.dataset.works) ? T("work.working") : place.said;
		if (said === under.textContent) return;
		open.setAttribute(
			"aria-label",
			open.getAttribute("aria-label").replace(under.textContent, () => said),
		);
		under.textContent = said;
	};
	const now = said => {
		all = said;
		document.querySelectorAll("[data-loads]").forEach(fill);
		document.querySelectorAll("[data-works]").forEach(row);
	};
	core.work = Object.freeze({ now, fill, row, size, runs: createFrameyRuns });
})();
