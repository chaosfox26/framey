/* Adding a plugin that is not in the Store, from a ZIP on the headset or from a web link: choosing it, seeing what is
   inside, and one press to install. Front door: core.homeFile(ui), which gives start(back), or null while a part it
   needs is missing. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { add, call, failure, fit, node, text } = core.homeKit;
	/* What a person can do about it, for each reason why a plugin cannot go in. */
	const MANAGED = ["linked", "checkout", "pending", "frozen"];
	const short = (value, most) => (value.length > most ? value.slice(0, most - 1).trimEnd() + "…" : value);
	/* What it brings, what it may do, and who it says it is by, in one paragraph. A name takes at most "most" letters. */
	const trust = (seen, most) => {
		const named = value => '"' + short(text(value, 200).replaceAll('"', ""), most) + '"';
		const has = [seen.page && "a page", seen.program && "a program", seen.downloads > 0 && "downloads"]
			.filter(Boolean)
			.join(", ")
			.replace(/, (?=[^,]*$)/, " and ");
		const brings =
			seen.page || seen.program
				? "It has " + has + "."
				: "It has " + (has && has + ", but ") + "no page of its own. Another plugin can use it.";
		if (seen.eligible !== true) return brings;
		return [
			seen.replaces ? "It replaces " + named(seen.replaces) + " and gets its settings." : brings,
			"It can do anything you can do on this headset.",
			seen.maker
				? "It says it is by " + named(seen.maker) + ". Nobody has checked that."
				: "It does not say who made it.",
		].join(" ");
	};
	/* The last words about the maker must be seen, so names give way until everything is above the buttons. */
	const NAMES = 40;
	const makeRoom = (words, seen) => {
		const over = () => words.getBoundingClientRect().bottom > words.parentNode.getBoundingClientRect().bottom;
		for (let most = NAMES; most > 6 && over(); most--) words.textContent = trust(seen, most);
	};
	/* There is little room, and the card's title already says what the line left out says. */
	const brief = result => {
		const leave = { ask: 2, likely: 0 }[result.status];
		return { ...result, lines: result.lines.filter((_, at) => at !== leave) };
	};
	/* Whose address it is. When there is no room, the start goes: anybody can write that part of a name, and
	   only the end had to be registered. */
	const nameOrigin = (title, link) => {
		const { hostname, pathname } = new URL(link);
		/* Elsewhere in a project's address, others can have put a file too. */
		const project = hostname === "github.com" && /^\/([\w.-]+)\/[\w.-]+(\/?$|\/releases\/)/.exec(pathname);
		const start = project ? "github.com/" : "";
		let owner = project ? project[1] : hostname;
		title.textContent = start + owner;
		while (owner.length > 1 && title.scrollWidth > title.clientWidth) {
			owner = owner.slice(1);
			title.textContent = start + "…" + owner;
		}
	};
	/* A link in the clipboard is offered, never followed. It is read only where that needs no new permission. */
	const copied = async () => {
		const { clipboard, permissions } = window.navigator;
		if (!clipboard || !clipboard.readText || !permissions) return "";
		const { state } = await permissions.query({ name: "clipboard-read" });
		const found = state === "granted" ? text(await clipboard.readText(), 2000) : "";
		return /^https:\/\/\S+$/.test(found) ? found : "";
	};
	core.homeFile = ui => {
		if (!ui.pages.store || !ui.pages.store.install) return null;
		const { about, act, alive, card, foot, onLeave, row, rows, show, tab, top } = ui;
		const TITLE = "Add a plugin";
		const start = back => {
			const here = () => start(back);
			show(
				[
					top(back, TITLE),
					rows(
						core.pickFile &&
							row({ name: "From a file", sub: "A ZIP on this headset", icon: "down" }, 0, () => choose(here)),
						row({ name: "From a link", sub: "A web address from its maker", icon: "link" }, 1, () => typed(here)),
					),
					add(node("fyh-about"), node("fyh-text fyh-soft", "Framey shows what is inside before it adds anything.")),
				],
				back,
			);
		};
		const choose = back =>
			core
				.pickFile({
					title: "Choose a plugin's ZIP",
					exts: ["zip"],
					list: (root, path) => core.call("file_places", { root, path }),
					onLeave,
				})
				.then(file => {
					if (!file) return;
					const another = () => act("Another file", () => choose(back));
					look({
						method: "file_look",
						arg: { place: file.root, path: file.path },
						back,
						another,
						wrong: why => refused(file.name, why, back, another),
					});
				});
		const typed = (back, value = "", message = "") => {
			const field = document.createElement("input");
			field.className = "fyh-field";
			field.dataset.fy = "";
			field.setAttribute("aria-label", "The plugin's link");
			field.placeholder = "https://";
			field.maxLength = 2000;
			field.value = value;
			const line = add(node("fyh-foot"), field),
				note = node("fyh-text fyh-why");
			line.style.margin = "8px 14px 0 0";
			note.setAttribute("role", "status");
			const say = (words, tone) => {
				note.textContent = words;
				note.className = "fyh-text fyh-why fyh-" + tone;
			};
			say(message, "bad");
			const go = () => {
				const link = field.value.trim();
				if (!link) return say("Type or paste the link first.", "ask");
				if (!/^https:\/\//i.test(link) || !URL.canParse(link))
					return say("Framey needs a whole web address that begins with https://", "ask");
				look({
					method: "link_look",
					arg: { link },
					back: () => typed(back, link),
					another: () => act("Another link", () => typed(back)),
					wrong: why => typed(back, link, why),
				});
			};
			field.addEventListener("keydown", event => {
				if (event.key === "Enter" && __trusted(event)) go();
			});
			const at = show(
				[
					top(back, "From a link"),
					line,
					add(node("fyh-about"), node("fyh-text", "The link to a plugin's ZIP, or its project page on GitHub."), note),
					foot(act("Look inside", go, "fyh-go"), act("Cancel", back)),
				],
				back,
			);
			field.focus({ preventScroll: true });
			if (value) return;
			copied().then(
				link => {
					if (!link || !alive(at) || field.value) return;
					field.value = link;
					say("This link is from your clipboard.", "soft");
				},
				() => {},
			);
		};
		/* A page about the chosen file. For one from a link, the title says whose address that is. */
		const present = ({ arg, back }, parts) => {
			const title = node("fyh-title", TITLE),
				at = show([top(back, title), ...parts], back);
			if (arg.link) nameOrigin(title, arg.link);
			return at;
		};
		/* "wanted" says what to look at, where Back leads, how to choose another, and what to do when it cannot be read. */
		const look = wanted => {
			const { arg, method } = wanted;
			const at = present(wanted, [node("fyh-none fyh-late", "Looking inside…")]);
			return call(method, arg).then(seen => {
				if (!alive(at)) return;
				if (seen.error) return wanted.wrong(failure(seen));
				if (seen.format === "decky") return decky(seen, wanted);
				details(seen, wanted);
			});
		};
		const refused = (name, why, back, another) =>
			show(
				[
					top(back, TITLE),
					about({ name: text(name, 80), icon: "ask" }, 0, "Not added", "ask", node("fyh-text fyh-why", why)),
					foot(another(), act("Cancel", back)),
				],
				back,
			);
		const decky = (seen, wanted) =>
			present(wanted, [
				about(
					{ name: text(seen.name, 80) || "Decky plugin", icon: "layers" },
					0,
					seen.version && "Version " + text(seen.version, 40),
					"soft",
					node("fyh-text fyh-why", text(seen.reason, 300)),
				),
				foot(
					act("Open Decky Store", () => framey.open("#decky-store"), "fyh-go"),
					wanted.another(),
				),
			]);
		const details = (seen, wanted) => {
			const { another, arg, back } = wanted;
			const item = { name: text(seen.name, 80) || seen.id },
				version = seen.version ? "Version " + text(seen.version, 40) : "No version",
				yours = seen.installed && (seen.older ? "Older than your " : "You have ") + text(seen.installed, 16),
				words = node("fyh-text fyh-why", trust(seen, NAMES));
			const sure = fit(seen, false),
				unfit = seen.code === "incompatible",
				blocked = seen.eligible !== true && !unfit;
			const install = () =>
				ui.pages.store.install(
					seen,
					0,
					() => look(wanted),
					() => call("file_install", { ...arg, identity: seen.identity, confirm: true }),
				);
			let main;
			if (seen.eligible === true)
				main = act(
					seen.replaces ? "Replace" : !seen.installed ? "Install" : seen.older ? "Install older" : "Update",
					install,
					"fyh-go",
				);
			else if (unfit && sure.wantsNewer) main = act("Update Framey", () => tab("settings", "check"), "fyh-go");
			else if (MANAGED.includes(seen.code)) main = act("Manage", () => ui.pages.plugins.find(seen.id), "fyh-go");
			present(wanted, [
				about(
					item,
					0,
					[yours, version].filter(Boolean).join(". "),
					seen.older || seen.replaces ? "ask" : "soft",
					blocked
						? node("fyh-text fyh-why fyh-ask", text(seen.reason, 300))
						: card(seen.eligible === true ? brief(sure) : sure),
					words,
				),
				foot(main, main ? act("Cancel", back) : another()),
			]);
			makeRoom(words, seen);
		};
		return { start };
	};
})();
