/* Developer tools as they look in the Framey window: one short list, and a page for each tool. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.windowKit || privateApi.devWindow) return;
	const { T, col, make, openReport, GREY, BAD, WARN } = privateApi.kit;
	privateApi.devWindow = (box, tools) => {
		const { ask, copy, snapshot, cut, contexts, exposures } = tools;
		const k = make(box);
		k.bounded = true;
		const { row, said, show } = privateApi.windowKit(k, box);
		const back = home => k.btn("c.back", home);
		let problem = "developer_diagnostics",
			status = {};
		const report = () =>
			k.btn(privateApi.say(contexts.label), () => openReport({ code: problem, error: contexts.texts[problem] }));
		const settle = (code, failed) => {
			if (failed) problem = code;
			else if (problem === code) problem = "developer_diagnostics";
		};
		const words = value => cut(value, 200);

		const port = () => {
			const exposure = status.exposure || {},
				known = exposures[exposure.state];
			if (!known) return null;
			const open = exposure.state === "exposed",
				list = (exposure.addresses || []).slice(0, 16).join(", ");
			const more = () =>
				show(privateApi.say(known[0]), [
					list && col("#fff", T("d.listening", { list })),
					open && col(WARN, T("d.exposed")),
					col(GREY, T("d.port_owner")),
					back(home),
				]);
			return row(privateApi.say(known[0]), open ? T("d.exposed_sub") : T("d.port_sub"), more, {
				color: open ? BAD : GREY,
			});
		};
		const home = message => {
			show(T("d.title"), [
				typeof message === "string" && said(message, GREY),
				status.error && col(BAD, T("d.failed", { error: words(status.error) })),
				status.warning && col(WARN, words(status.warning)),
				!status.error && !status.enabled && col(GREY, T("d.off")),
				port(),
				status.enabled && row(T("d.hot"), T("d.hot_sub"), () => hot()),
				row(T("d.targets"), T("d.targets_sub"), targets),
				status.enabled && row(T("d.inside"), T("d.inside_sub"), () => inside()),
				status.enabled &&
					privateApi.tryBuild &&
					row(T("d.try"), T("d.try_sub"), () => privateApi.tryBuild({ k, show, ask, home })),
				k.btn(T("d.run"), diagnostics, { primary: true }),
				report(),
				back(() => framey.open(privateApi.shell.hasHome() ? "#home" : "#settings:preferences")),
			]);
		};
		const load = () =>
			ask("dev_status").then(value => {
				if (!k.alive()) return false;
				status = value;
				settle("developer_status_failed", value.error);
				return true;
			});

		const diagnostics = () => {
			k.hold(true, T("d.running"));
			return snapshot().then(result => {
				if (!k.alive()) return;
				k.hold(false);
				settle("developer_diagnostics_failed", result.error);
				const paint = (message, failed) =>
					show(T("d.diagnostics"), [
						message && said(message, failed ? BAD : GREY),
						result.error && col(BAD, T("d.diag_failed", { error: words(result.error) })),
						col("#fff", result.text),
						k.btn(T("d.copy"), () => copy(result.text, paint)),
						result.error && report(),
						back(home),
					]);
				paint(T("d.review"), false);
			});
		};

		const targets = () => {
			k.hold(true, T("d.finding"));
			return ask("devtools_info").then(result => {
				if (!k.alive()) return;
				k.hold(false);
				settle("developer_debug_targets_failed", result.error);
				const found = (Array.isArray(result.targets) ? result.targets : [])
					.filter(target => target && typeof target === "object")
					.slice(0, 64);
				const paint = (message, failed) =>
					show(T("d.targets"), [
						message && said(message, failed ? BAD : GREY),
						result.error && col(BAD, words(result.error)),
						result.hint && col(GREY, cut(result.hint, 1000)),
						result.available && !found.length && col(GREY, T("d.no_targets")),
						...found.map(target => {
							const address = cut(target.inspector, 4096),
								name = cut(target.name || T("d.other"), 80) + (target.title ? ": " + words(target.title) : "");
							return row(name, address ? T("d.press_copy") : T("d.no_address"), () => copy(address, paint));
						}),
						back(home),
					]);
				paint();
			});
		};

		const hot = () => {
			k.hold(true, T("c.loading"));
			return Promise.all([load(), ask("list")]).then(([alive, list]) => {
				if (!alive || !k.alive()) return;
				k.hold(false);
				settle("developer_module_list_failed", list.error);
				const on = new Map(
					(Array.isArray(status.hot) ? status.hot : [])
						.filter(item => item && typeof item === "object")
						.map(item => [item.id, item]),
				);
				const line = plugin => {
					const now = on.get(plugin.id),
						name = cut(plugin.name || plugin.id, 60);
					const change = (value, control) => {
						k.hold(true);
						ask("dev_set", { id: plugin.id, hot: value }).then(result => {
							settle("developer_hot_reload_failed", result.error);
							if (result.error || result.warning)
								framey.toast(
									result.error ? T("d.failed", { error: cut(result.error, 120) }) : words(result.warning),
									4000,
								);
							if (!k.alive()) return;
							k.hold(false);
							if (result.error) control.value = !value;
							return hot();
						});
					};
					const control = k.sw(name, !!now, change);
					const sub = now ? T("d.left", { count: Math.ceil((+now.remaining_s || 0) / 60) }) : T("d.hot_off");
					return row(name, sub, () => control.click(), { extra: control });
				};
				const plugins = (Array.isArray(list) ? list : [])
					.filter(plugin => plugin && typeof plugin === "object" && typeof plugin.id === "string")
					.slice(0, 64);
				show(T("d.hot"), [
					status.error && col(BAD, T("d.failed", { error: words(status.error) })),
					list.error && col(BAD, T("d.list_failed", { error: words(list.error) })),
					col(GREY, T("d.hot_text")),
					...plugins.map(line),
					back(home),
				]);
			});
		};
		/* Steam's page says itself what is on, so nothing here can be out of date. */
		const inside = change => {
			k.hold(true, T("c.loading"));
			return ask(change ? "inside_set" : "inside_look", change).then(now => {
				if (!k.alive()) return;
				k.hold(false);
				const line = (key, name, sub) => {
					if (typeof now[key] !== "boolean") return null;
					const turn = on => inside({ [key]: on });
					const extra = k.sw(name, now[key], turn, { byHand: true });
					return row(name, sub, () => turn(!now[key]), { extra, byHand: true });
				};
				show(T("d.inside"), [
					now.error && col(BAD, words(now.error)),
					col(GREY, T("d.inside_who")),
					line("valve", T("d.valve"), T("d.valve_sub")),
					line("react", T("d.react"), T("d.react_sub")),
					typeof now.tools === "boolean" &&
						row(
							T("d.tools"),
							T(now.tools ? "d.tools_on" : "d.tools_sub"),
							now.tools ? () => inside({ tools: false }) : reactTools,
							{
								byHand: true,
							},
						),
					col(GREY, T("d.inside_text")),
					back(home),
				]);
			});
		};
		const reactTools = () =>
			show(T("d.tools"), [
				col("#fff", T("d.tools_text")),
				col(WARN, T("d.tools_warn")),
				k.btn(T("d.tools_go"), () => inside({ tools: true }), { danger: true, byHand: true }),
				back(() => inside()),
			]);
		show(T("d.title"), [col(GREY, T("c.loading"))]);
		return load().then(alive => alive && home());
	};
})();
