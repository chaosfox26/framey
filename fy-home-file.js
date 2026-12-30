/* Adding a plugin that is not in the Store, from a ZIP on the headset or from a web link: choosing it, seeing what is
   inside, and one press to install. Front door: core.homeFile(ui), which gives start(back), or null while a part it
   needs is missing. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { add, brief, call, failure, fit, node, text } = core.homeKit;
	const T = core.word;
	/* What a person can do about it, for each reason why a plugin cannot go in. */
	const MANAGED = ["linked", "checkout", "pending", "frozen"];
	const short = (value, most) => (value.length > most ? value.slice(0, most - 1).trimEnd() + "…" : value);
	/* What it brings, what it may do, and who it says it is by, in one paragraph. A name takes at most "most" letters. */
	const trust = (seen, most) => {
		const named = value => ({ name: short(text(value, 200).replaceAll('"', ""), most) });
		const parts = [
			seen.page && T("hi.a_page"),
			seen.program && T("hi.a_program"),
			seen.downloads > 0 && T("hi.downloads"),
		];
		const has = parts.filter(Boolean),
			last = has.pop(),
			what = has.length ? T("hi.and", { list: has.join(", "), last }) : last;
		const brings =
			seen.page || seen.program
				? T("hi.it_has", { what })
				: what
					? T("hi.it_has_but_no_page", { what })
					: T("hi.it_has_no_page");
		if (seen.eligible !== true) return brings;
		return [
			seen.replaces ? T("hi.it_replaces", named(seen.replaces)) : brings,
			T("hi.it_can_do_anything_you_can_do_on_this_headset"),
			seen.maker ? T("hi.it_says_it_is_by", named(seen.maker)) : T("hi.it_does_not_say_who_made_it"),
		].join(" ");
	};
	/* The last words about the maker must be seen, so names give way until everything is above the buttons. */
	const NAMES = 40;
	const makeRoom = (words, seen) => {
		const over = () => words.getBoundingClientRect().bottom > words.parentNode.getBoundingClientRect().bottom;
		for (let most = NAMES; most > 6 && over(); most--) words.textContent = trust(seen, most);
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
		const TITLE = T("hi.add_a_plugin");
		const start = back => {
			const here = () => start(back);
			show(
				[
					top(back, TITLE),
					rows(
						core.pickFile &&
							row({ name: T("hi.from_a_file"), sub: T("hi.a_zip_on_this_headset"), icon: "down" }, 0, () =>
								choose(here),
							),
						row({ name: T("hi.from_a_link"), sub: T("hi.a_web_address_from_its_maker"), icon: "link" }, 1, () =>
							typed(here),
						),
					),
					add(
						node("fyh-about"),
						node("fyh-text fyh-soft", T("hi.framey_shows_what_is_inside_before_it_adds_anything")),
					),
				],
				back,
			);
		};
		const choose = back =>
			core
				.pickFile({
					title: T("hi.choose_a_plugins_zip"),
					exts: ["zip"],
					list: (root, path) => core.call("file_places", { root, path }),
					onLeave,
				})
				.then(file => {
					if (!file) return;
					const another = () => act(T("hi.another_file"), () => choose(back));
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
			field.setAttribute("aria-label", T("hi.the_plugins_link"));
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
				if (!link) return say(T("hi.type_or_paste_the_link_first"), "ask");
				if (!/^https:\/\//i.test(link) || !URL.canParse(link))
					return say(T("hi.framey_needs_a_whole_web_address_that_begins_with_https"), "ask");
				look({
					method: "link_look",
					arg: { link },
					back: () => typed(back, link),
					another: () => act(T("hi.another_link"), () => typed(back)),
					wrong: why => typed(back, link, why),
				});
			};
			field.addEventListener("keydown", event => {
				if (event.key === "Enter" && __trusted(event)) go();
			});
			const at = show(
				[
					top(back, T("hi.from_a_link")),
					line,
					add(node("fyh-about"), node("fyh-text", T("hi.the_link_to_a_plugins_zip_or_its_project_page")), note),
					foot(act(T("hi.look_inside"), go, "fyh-go"), act(T("c.cancel"), back)),
				],
				back,
			);
			field.focus({ preventScroll: true });
			if (value) return;
			copied().then(
				link => {
					if (!link || !alive(at) || field.value) return;
					field.value = link;
					say(T("hi.this_link_is_from_your_clipboard"), "soft");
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
			const at = present(wanted, [node("fyh-none fyh-late", T("hi.looking_inside"))]);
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
					about({ name: text(name, 80), icon: "ask" }, 0, T("hi.not_added"), "ask", node("fyh-text fyh-why", why)),
					foot(another(), act(T("c.cancel"), back)),
				],
				back,
			);
		const decky = (seen, wanted) =>
			present(wanted, [
				about(
					{ name: text(seen.name, 80) || T("hi.decky_plugin"), icon: "layers" },
					0,
					seen.version && T("hi.version", { v: text(seen.version, 40) }),
					"soft",
					node("fyh-text fyh-why", text(seen.reason, 300)),
				),
				foot(
					act(T("hi.open_decky_store"), () => framey.open("#decky-store"), "fyh-go"),
					wanted.another(),
				),
			]);
		const details = (seen, wanted) => {
			const { another, arg, back } = wanted;
			const item = { name: text(seen.name, 80) || seen.id },
				version = seen.version ? T("hi.version", { v: text(seen.version, 40) }) : T("hi.no_version"),
				yours =
					seen.installed && T(seen.older ? "hi.older_than_yours" : "hi.you_have", { v: text(seen.installed, 16) }),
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
					seen.replaces
						? T("hi.replace")
						: !seen.installed
							? T("hi.install")
							: seen.older
								? T("hi.install_older")
								: T("hi.update"),
					install,
					"fyh-go",
				);
			else if (unfit && sure.wantsNewer) main = act(T("hi.update_framey"), () => tab("settings", "check"), "fyh-go");
			else if (MANAGED.includes(seen.code)) main = act(T("hi.manage"), () => ui.pages.plugins.find(seen.id), "fyh-go");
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
				foot(main, main ? act(T("c.cancel"), back) : another()),
			]);
			makeRoom(words, seen);
		};
		return { start };
	};
})();
