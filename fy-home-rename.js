/* The page to give a plugin a name of one's own. Framey brings this file only when the page is opened.
   Front door: core.homeRename(ui, x, back, done). x is the plugin as the list has it, and done(words) follows a change. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit || core.homeRename) return;
	const { add, call, node, text } = core.homeKit,
		T = core.word;
	const LONGEST = 40;
	core.homeRename = (ui, x, back, done) => {
		const { act, failedOn, foot, said, show, top, wait } = ui;
		const maker = text(x.maker_name, 80) || text(x.name, 80) || x.id,
			now = text(x.own_name, LONGEST) || maker;
		const field = document.createElement("input");
		field.className = "fyh-field";
		field.dataset.fy = "";
		field.setAttribute("aria-label", T("hn.the_name_you_see"));
		field.autocomplete = "off";
		field.spellcheck = false;
		field.maxLength = LONGEST;
		field.value = now;
		const note = said(" ", "bad");
		const keep = name =>
			wait(
				call("mod_name", { id: x.id, name }),
				() => done(T(name && name !== maker ? "hn.renamed" : "hn.has_its_makers_name")),
				failedOn(maker, error => void (note.textContent = error), back, x),
				T("hn.was_not_renamed", { name: maker }),
			);
		const save = () => (field.value.trim() === now ? back() : keep(field.value.trim()));
		/* In braces: a handler that gives back false would swallow every letter. */
		field.onkeydown = ev => {
			if (ev.key === "Enter" && ev.isTrusted) save();
		};
		show(
			[
				top(back, T("hn.rename")),
				add(node("fyh-form"), field),
				add(
					node("fyh-about"),
					node("fyh-text", T("hn.its_maker_calls_it", { name: maker })),
					node("fyh-text fyh-soft", T("hn.only_you_see_it")),
				),
				foot(act(T("hn.save"), save, "fyh-go"), x.own_name && act(T("hn.makers_name"), () => keep("")), note),
			],
			back,
		);
		field.focus({ preventScroll: true });
		field.select();
	};
})();
