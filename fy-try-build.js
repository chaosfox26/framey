/* Developer tools > Try a build: one build of Framey that nobody has accepted yet, so the warning and the exact commit come first. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || privateApi.tryBuild) return;
	const { T, col, GREY, GOOD, BAD, WARN } = privateApi.kit;
	privateApi.tryBuild = ({ k, show, ask, home }) => {
		let typed = "";
		const back = to => k.btn(T("c.back"), to);
		const wait = (said, method, arg, then) => {
			k.hold(true, said);
			return ask(method, arg).then(reply => {
				if (!k.alive()) return k.lateError(reply);
				k.hold(false);
				return then(reply);
			});
		};
		const start = wrong => {
			const field = document.createElement("input");
			field.type = "text";
			field.maxLength = 300;
			field.value = typed;
			field.placeholder = T("d.try_field");
			field.setAttribute("aria-label", T("d.try_field"));
			field.addEventListener("input", () => {
				typed = field.value;
			});
			show(T("d.try"), [
				wrong && col(BAD, wrong),
				col(GREY, T("d.try_text")),
				field,
				k.btn(T("d.try_look"), look, { primary: true }),
				back(home),
			]);
		};
		const look = () =>
			wait(T("d.try_looking"), "build_look", { build: typed }, build =>
				build.error
					? start(build.error)
					: show(T("d.try_title", { number: build.number }), [
							col("#fff", T("d.try_who", { by: build.by, commit: build.commit.slice(0, 7) })),
							col(WARN, build.warning),
							col("#fff", build.kept),
							build.title && col(GREY, T("d.try_called", { title: build.title })),
							k.btn(T("d.try_go"), () => put(build), { danger: true, byHand: true }),
							k.btn(T("c.cancel"), () => start()),
						]),
			);
		const put = build =>
			wait(T("d.try_doing"), "build_try", { build: build.number, commit: build.commit, confirm: true }, reply => {
				const same = reply.current && T("s.already");
				return reply.ok || same
					? show(T("d.try"), [col(GOOD, same || T("s.restarting")), back(home)])
					: start(reply.error || T("c.noanswer"));
			});
		start();
	};
})();
