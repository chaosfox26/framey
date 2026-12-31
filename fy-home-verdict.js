/* "How did it go?": a person says whether a plugin works, reads the finished report and sends it, or does not. The
   service brings this file only when somebody asks for it, and writes the text, see fy_test_report.py.
   Front door: core.homeVerdict(ui, plugin, back, found) shows it, where found is what the service can fill in. */
(() => {
	/* Whom it goes to, in words. */
	const goesTo = { list: "hv.to_list", maker: "hv.to_maker" };
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit || core.homeVerdict) return;
	const { add, call, node, obj, text } = core.homeKit;
	const T = core.word;
	const LINE_MAX = 300;

	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = `
.fyh-went>.fyh-field{display:block;width:100%;margin:8px 0 4px;font-size:21px}
.fyh-went>.fyh-row{height:66px}
.fyh-went .fyh-name{font-size:21px;line-height:27px}
.fyh-went .fyh-sub{font-size:18px;line-height:24px}
.fyh-went .fyh-sw{height:64px}
.fyh-went>.fyh-text{margin-top:0;font-size:18px;line-height:24px;-webkit-line-clamp:6}
.fyh-report .fyh-sub{font-size:17px;line-height:20px;white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}`;
	document.head.append(style);

	core.homeVerdict = (ui, x, back, found) => {
		const { act, copy, foot, problem, reader, show, toggle, top, wait } = ui;
		const name = text(x.name, 80) || x.id,
			to = obj(found.to);
		/* What the person has said so far. It is still there after a look at the text. */
		const said = { line: "", names: false, mistakes: true };

		const choice = (key, label, sub) => {
			const control = toggle(label, said[key], () => {
				said[key] = !said[key];
				control.setAttribute("aria-checked", String(said[key]));
			});
			return add(node("fyh-row"), add(node("fyh-words"), node("fyh-name", label), node("fyh-sub", sub)), control);
		};
		const ask = () => {
			const field = document.createElement("input");
			field.className = "fyh-field";
			field.dataset.fy = "";
			field.placeholder = T("hv.your_line");
			field.setAttribute("aria-label", T("hv.your_line"));
			field.maxLength = LINE_MAX;
			field.value = said.line;
			field.addEventListener("input", () => (said.line = field.value));
			const answer = (went, label) => act(label, () => write(went));
			show(
				[
					top(back, T("hv.how_did_it_go")),
					add(
						node("fyh-about fyh-went"),
						node("fyh-text fyh-soft", T(goesTo[to.kind] || "hv.to_nobody", { where: to.where })),
						field,
						found.mistakes > 0 && choice("mistakes", T("hv.its_last_errors"), T("hv.private_details_left_out")),
						found.named > 0 &&
							choice("names", T("hv.name_the_other_plugins"), T("hv.otherwise_only_how_many", { count: found.others })),
					),
					foot(answer("works", T("hv.works")), answer("partly", T("hv.partly")), answer("fails", T("hv.fails"))),
				],
				back,
			);
		};
		const failed = again => error => problem(name, error, again, null, x, "test_report_failed");
		const write = went =>
			wait(call("report_draft", { tried: x.id, went, ...said }), read, failed(ask), T("hv.was_not_made", { name }));

		/* Shown without the signs that make letters bold on GitHub. Everything else is as it will stand there. */
		const read = made => {
			const words = made.text.replace(/\*\*|`/g, ""),
				again = () => read(made);
			const copyIt = () => {
				const button = act(T("hv.copy"), async () => {
					if (!(await copy(made.text, again))) return;
					button.lastChild.textContent = T("hv.copied");
					button.setAttribute("aria-label", T("hv.copied"));
				});
				button.setAttribute("aria-live", "polite");
				return button;
			};
			const open = () =>
				wait(
					call("report_open", { tried: x.id, made: made.made }),
					reply => opened(reply, again),
					failed(again),
					T("hv.was_not_opened", { name }),
				);
			const title = add(
				node("fyh-words fyh-report"),
				node("fyh-name", T("hv.read_it_first")),
				node("fyh-sub", made.title),
			);
			reader(title, words, ask, () =>
				add(document.createDocumentFragment(), copyIt(), made.opens && act(T("hv.open_on_github"), open, "fyh-go")),
			);
			/* A file that comes later has no toast on its own `framey`. */
			if (!made.opens && to.kind !== "none") window.Framey.toast(T("hv.too_long_for_a_link"), 8000);
		};
		const opened = (reply, again) =>
			show(
				[
					top(again, name),
					add(
						node("fyh-about"),
						node("fyh-long", T(reply.in_steam ? "hv.it_is_open_in_steam" : "hv.it_is_open_in_the_browser")),
						node("fyh-text fyh-why fyh-soft", T("hv.nothing_is_sent_until")),
					),
					foot(act(T("hp.done"), back, "fyh-go")),
				],
				again,
			);
		ask();
	};
})();
