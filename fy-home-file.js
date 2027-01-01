/* Adding a plugin that is not in the Store, from a ZIP on the headset or from a web link: choosing it, seeing what is
   inside, and one press to install. A package made for Decky goes the same way. Front door: core.homeFile(ui), which
   gives start(back), or null while a part it needs is missing. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { add, brief, call, failure, fit, node, obj, text } = core.homeKit;
	const T = core.word;
	/* What a person can do about it, for each reason why a plugin cannot go in. */
	const MANAGED = ["linked", "checkout", "pending", "frozen"];
	const FILES = 3; // On one page, when a release has several.
	const list = value => (Array.isArray(value) ? value : []);
	const short = (value, most) => (value.length > most ? value.slice(0, most - 1).trimEnd() + "…" : value);
	const named = (value, most) => ({ name: short(text(value, 200).replaceAll('"', ""), most) });
	const maker = (seen, most) =>
		seen.maker ? T("hi.it_says_it_is_by", named(seen.maker, most)) : T("hi.it_does_not_say_who_made_it");
	/* The names of a release's files often differ only at their end, so a long one loses its middle. */
	const bothEnds = name => (name.length > 26 ? name.slice(0, 12) + "…" + name.slice(-13) : name);
	/* What it brings, what it may do, and who it says it is by, in one paragraph. A name takes at most "most" letters. */
	const trust = (seen, most) => {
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
			seen.replaces ? T("hi.it_replaces", named(seen.replaces, most)) : brings,
			T("hi.it_can_do_anything_you_can_do_on_this_headset"),
			maker(seen, most),
		].join(" ");
	};
	/* The last words about the maker must be seen, so names give way until everything is above the buttons. */
	const NAMES = 40;
	const shorten = (button, label) => {
		button.setAttribute("aria-label", label);
		button.lastChild.textContent = label;
	};
	const isOver = words => words.getBoundingClientRect().bottom > words.parentNode.getBoundingClientRect().bottom;
	const fewer = (words, said) => {
		for (let most = NAMES; most > 6 && isOver(words); most--) words.textContent = said(most);
	};
	const makeRoom = (words, seen) => fewer(words, most => trust(seen, most));
	/* What to expect of a Decky package. Decky support has the list of what works here, for its Store too. */
	const expected = async seen => {
		const given = { hash: seen.identity, name: seen.name, lacks: list(seen.lacks) };
		let known = null;
		try {
			const provider = await core.optionalRuntime.ensure("decky", 1);
			known = provider.expected ? provider.expected(given) : null;
		} catch {} // Without it the page says that nobody checked the package, which is true then.
		const lines = known ? list(known.lines).map(line => ["ask", core.say(text(line, 300))]) : [];
		if (seen.listed === "same") lines.push(["good", T("hi.same_as_in_decky_store")]);
		else if (seen.listed === "name") lines.push(["ask", T("hi.not_the_one_in_decky_store")]);
		if (!known && seen.listed !== "same") lines.unshift(["ask", T("hi.nobody_looked")]);
		return known
			? { status: known.tone === "good" ? "likely" : known.tone, label: core.say(known.label), lines }
			: { status: "ask", label: T("f.not_checked_here"), lines };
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
		const { about, act, alive, card, foot, onLeave, pager, reader, row, rows, show, tab, top } = ui;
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
		/* "wanted" says what to look at, where Back leads, how to choose another, and what to do when it cannot be read.
		   "asked" is true when Decky support was already turned on for this. */
		const look = (wanted, asked) => {
			const { arg, method } = wanted;
			const at = present(wanted, [node("fyh-none fyh-late", T("hi.looking_inside"))]);
			return call(method, arg).then(async seen => {
				if (!alive(at)) return;
				if (seen.error) return wanted.wrong(failure(seen));
				if (seen.format === "choice") return several(seen, wanted);
				if (seen.code === "decky_off") return seen.starts && !asked ? support(wanted) : off(seen, wanted);
				if (seen.format !== "decky" || seen.eligible !== true) return details(seen, wanted);
				const sure = await expected(seen);
				if (alive(at)) deckyDetails(seen, wanted, sure);
			});
		};
		/* A release can hold more than one package. Only its maker's names tell them apart. */
		const several = (seen, wanted, page = 0) => {
			const files = list(seen.files),
				from = page * FILES,
				again = () => several(seen, wanted, page);
			present(wanted, [
				add(node("fyh-said"), node("fyh-soft", files.length ? T("hi.which_file") : T("h.nothing_to_show"))),
				rows(
					...files.slice(from, from + FILES).map((file, at) =>
						row({ name: bothEnds(text(file.name, 100)), icon: "down" }, from + at, () =>
							look({
								method: "link_look",
								arg: { link: text(file.link, 2000) },
								back: again,
								another: () => act(T("hi.another_file"), again),
								wrong: why => refused(file.name, why, again, () => act(T("hi.another_file"), again)),
							}),
						),
					),
				),
				foot(pager(page, Math.ceil(files.length / FILES), to => several(seen, wanted, to))),
			]);
		};
		/* The look needs Decky support. It comes by itself where nobody ever turned it off, as in the Decky Store. */
		const support = wanted => {
			const at = present(wanted, [
				node("fyh-none fyh-late", T("decks.getting")),
				add(node("fyh-about"), node("fyh-text fyh-soft", T("decks.once"))),
			]);
			return call("decky_runtime_enable", { enabled: true }).then(reply => {
				core.optionalRuntime?.invalidate(reply);
				if (!alive(at)) return;
				if (reply.enabled === true) return look(wanted, true);
				off({ reason: failure(reply) }, wanted);
			});
		};
		const off = (seen, wanted) =>
			present(wanted, [
				about(
					{ name: text(seen.name, 80) || T("hi.decky_plugin"), icon: "layers" },
					0,
					seen.version && T("hi.version", { v: text(seen.version, 40) }),
					"soft",
					node("fyh-text fyh-why", core.say(text(seen.reason, 300))),
				),
				foot(
					act(T("decks.turn_on"), () => support(wanted), "fyh-go"),
					wanted.another(),
				),
			]);
		const refused = (name, why, back, another) =>
			show(
				[
					top(back, TITLE),
					about({ name: text(name, 80), icon: "ask" }, 0, T("hi.not_added"), "ask", node("fyh-text fyh-why", why)),
					foot(another(), act(T("c.cancel"), back)),
				],
				back,
			);
		/* The person agrees to exactly what was looked at, and to exactly these programs. */
		const put = (seen, wanted, needs) => {
			const arg = {
				...(seen.link ? { link: seen.link } : wanted.arg),
				identity: seen.identity,
				confirm: true,
				...(needs && { programs: needs.map(need => text(need.sha256, 64)) }),
			};
			return ui.pages.store.install(
				seen,
				0,
				() => look(wanted),
				() => call("file_install", arg),
			);
		};
		const doing = seen => {
			if (seen.replaces) return T("hi.replace");
			if (!seen.installed) return T("hi.install");
			return T(seen.older ? "hi.install_older" : "hi.update");
		};
		/* The first of these says what happens to the one that is here. */
		const versionParts = (seen, most = NAMES) =>
			[
				seen.replaces && seen.format === "decky"
					? T("hi.it_replaces", named(seen.replaces, most)).replace(/\.$/, "")
					: seen.installed && T(seen.older ? "hi.older_than_yours" : "hi.you_have", { v: text(seen.installed, 16) }),
				seen.version ? T("hi.version", { v: text(seen.version, 40) }) : T("hi.no_version"),
				seen.format === "decky" && T("hi.decky_plugin"),
			].filter(Boolean);
		const versions = seen => versionParts(seen).join(". ");
		const details = (seen, wanted) => {
			const { another, back } = wanted,
				decky = seen.format === "decky";
			const item = { name: text(seen.name, 80) || seen.id || T("hi.decky_plugin"), ...(decky && { icon: "layers" }) },
				words = node("fyh-text fyh-why", decky ? "" : trust(seen, NAMES)); // Its reason says enough.
			const sure = fit(seen, false),
				unfit = seen.code === "incompatible",
				blocked = seen.eligible !== true && !unfit;
			let main;
			if (seen.eligible === true) main = act(doing(seen), () => put(seen, wanted), "fyh-go");
			else if (seen.code === "decky_old") main = act(T("hi.manage"), () => tab("settings", "decky"), "fyh-go");
			else if (unfit && sure.wantsNewer) main = act(T("hi.update_framey"), () => tab("settings", "check"), "fyh-go");
			else if (MANAGED.includes(seen.code)) main = act(T("hi.manage"), () => ui.pages.plugins.find(seen.id), "fyh-go");
			present(wanted, [
				about(
					item,
					0,
					versions(seen),
					seen.older || seen.replaces ? "ask" : "soft",
					blocked
						? node("fyh-text fyh-why fyh-ask", core.say(text(seen.reason, 300)))
						: card(seen.eligible === true ? brief(sure) : sure),
					words,
				),
				foot(main, main ? act(T("c.cancel"), back) : another()),
			]);
			if (!decky) makeRoom(words, seen);
		};
		/* A Decky package that can go in. More has to be said about it than about one of Framey's own, so what finds no
		   room goes to a page of its own behind "Read more", together with what Decky support says about its programs. */
		const deckyDetails = (seen, wanted, sure) => {
			const name = text(seen.name, 80),
				said = lines => lines.map(line => core.say(text(line, 600))).filter(Boolean),
				needs = list(obj(seen.programs).needs),
				programs = said([seen.note, ...list(obj(seen.programs).words)]),
				/* First where they go on or end now, then where they would be new. */
				rightsKey = seen.rights_on ? ["hi.rights_end", "hi.rights_stay"] : ["hi.rights_elsewhere", "hi.rights_on_card"],
				rights = seen.administrator ? T(rightsKey[seen.rights_here ? 1 : 0]) : "",
				able = T("hi.it_can_do_anything_you_can_do_on_this_headset"),
				again = () => deckyDetails(seen, wanted, sure);
			const all = () => [
				sure.label + ": " + sure.lines.map(([, line]) => line).join(". ") + ".",
				versions(seen) + ".",
				rights,
				trust({ ...seen, replaces: "" }, 200), // That it replaces another one stands in the versions.
			];
			const more = () => reader(name, [...all(), ...programs].filter(Boolean).join("\n\n"), again);
			/* It needs a program that does not come with it, so the page about that has the button. */
			const yes = () => act(T("vs.fetch_too"), () => put(seen, wanted, needs), "fyh-go fyh-slow"),
				main = needs.length
					? act(T("sk.next"), () => reader(name, programs.join("\n\n"), again, yes), "fyh-go")
					: act(doing(seen), () => put(seen, wanted, needs), "fyh-go");
			const checks = card(sure),
				orange = rights && node("fyh-text fyh-why fyh-ask", rights),
				words = node("fyh-text fyh-why", able + " " + maker(seen, NAMES)),
				second = programs.length && !needs.length ? act(T("ht.read_more"), more) : act(T("c.cancel"), wanted.back),
				buttons = foot(main, second);
			present(wanted, [
				about(
					{ name, icon: "layers" },
					0,
					versions(seen),
					seen.older || seen.replaces ? "ask" : "soft",
					checks,
					orange,
					words,
				),
				buttons,
			]);
			let left = false;
			const lines = [...checks.querySelectorAll(".fyh-line")];
			for (; lines.length && isOver(words); left = true) lines.pop().remove();
			if (isOver(words)) {
				words.textContent = maker(seen, NAMES);
				left = true;
			}
			/* Of the versions only the first part stays, which says that this one is older or what is here. */
			const below = words.parentNode.querySelector(".fyh-head .fyh-sub");
			const tall = () => below && below.scrollHeight > below.clientHeight + 1;
			if (below && (isOver(words) || tall())) {
				below.textContent = versionParts(seen)[0];
				left = true;
			}
			for (let most = NAMES; most > 6 && tall(); most--) below.textContent = versionParts(seen, most)[0];
			if (orange && isOver(words)) {
				orange.textContent = T("rights.title");
				left = true;
			}
			fewer(words, most => maker(seen, most));
			if (left && second.isConnected) second.replaceWith(act(T("ht.read_more"), more));
			/* That it is older stands above. */
			if (seen.older && !seen.replaces && buttons.scrollWidth > buttons.clientWidth) shorten(main, T("hi.install"));
		};
		return { start };
	};
})();
