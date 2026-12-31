/* The Framey Store: what is special about Framey's own plugins. The shared screens are in fy-store-view.js. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.kit || (framey.pages && framey.pages.store)) return;
	const MISSING = "The Store's files are missing. Update or repair Framey.";
	const { text, object, copy, tested, cancelPiece } = core.storeView || {};
	const INSTALLING = "Installing…",
		INSTALLED = "Installed";
	const ONGOING = "Installation continues when you leave this page.";
	const FROM_CUSTOM = "This comes from a custom catalog. Framey does not check what is on it.";
	const KNOWN = ["compatible", "incompatible", "unverified"];
	const BROWSE_ONLY = "This catalog entry is available for browsing only.";
	const STORE = "framey";
	let open = null,
		wanted = null;

	const updatable = item => item.installed === true && item.update_available === true && item.eligible === true;
	const jobKey = (item, view) => view.data.identity(item);
	const jobFor = (item, view) => core.storeJob.of(jobKey(item, view), item.installed === true);
	const pending = (item, view) => object(object(jobFor(item, view)).state).pending === true;
	const blocked = (item, view) =>
		item.read_only === true ||
		(item.installed === true && !updatable(item)) ||
		item.eligible !== true ||
		view.data.offline ||
		pending(item, view) ||
		!!view.detailError ||
		!view.reviewed;

	/* The service itself refuses this one, whatever the plugin declares. */
	const reachable = item => item.eligible === true || item.installed === true;
	/* The service's reasons in plain words, and what to do instead. */
	const REASONS = [
		[
			/signed privileged setup|protected update action/,
			"The Framey app on your computer looks after this one, because it needs administrator rights.",
			"Open that app and click Install / Update.",
		],
		[/linked/, "It is linked to a folder of your own.", "Look after it under Plugins."],
		[/^Unfreeze/, "You froze its version.", "Unfreeze it under Plugins, then update it here."],
		[/^Keep or restore/, "Its last update is not settled.", "Keep it or go back under Plugins, then try again."],
		[/^A newer version is installed/, "The version on this headset is newer than this one.", "There is nothing to do."],
		[
			/newer (version of Framey|Framey plugin)/,
			"It needs a newer Framey.",
			"Update Framey under Settings, then come back.",
		],
		[/^Supports an older/, "It was made for an older Framey.", "Look again when its author has updated it."],
	];
	/* What a list says of a plugin that is here, and that it can neither add nor update. */
	const NOT_FROM_HERE = /^(It came from another list|Framey does not know which list|This name belongs to)/;
	const FAN = "In that app, tick “Also install or update Fan Control”, then click Install / Update.";
	const reasons = item => {
		const said = text(item.reason, 600),
			found = REASONS.find(([pattern]) => pattern.test(said));
		if (!found) return [said || "Framey cannot add this one.", ""];
		return [found[1], item.id === "fan" && found === REASONS[0] ? FAN : found[2]];
	};
	/* Why the main button cannot be pressed, for the page itself. */
	const why = (item, view) =>
		item.read_only === true
			? { copy: text(item.reason, 600) || BROWSE_ONLY, tone: "ask" }
			: view.data.offline
				? { copy: view.data.hold || "This is a saved list. Refresh it before installing.", tone: "ask" }
				: item.installed === true && NOT_FROM_HERE.test(text(item.reason))
					? { copy: text(item.reason), tone: "soft" }
					: item.eligible !== true && item.installed === true && item.update_available === true
						? { copy: reasons(item).filter(Boolean).join(" "), tone: "ask" }
						: null;

	/* What the plugin declares about itself. Never more than that: nobody ran a test here. */
	const verdict = (item, view) => {
		const declared = object(item.compatibility),
			older = object(item.compat),
			badge = text(older.badge || older.state, 40);
		if (view.data.offline)
			return [
				"unverified",
				/* What to do about it is said beside the button already. */
				view.data.hold
					? "This list may be out of date."
					: "This catalog may be out of date. Refresh it before checking current compatibility.",
			];
		if (
			declared.status === "compatible" &&
			(item.platform_declared !== true || declared.basis !== "declared_requirements")
		)
			return ["unverified", "Platform support is not declared clearly enough to check this plugin on your headset."];
		if (KNOWN.includes(declared.status)) return [declared.status, text(declared.reason, 600)];
		if (
			older.state === "incompatible" ||
			["platform", "api", "incompatible", "blocked", "newer", "older"].includes(badge)
		)
			return ["incompatible", text(older.msg || older.message, 600)];
		if ((badge === "ok" || badge === "compatible") && item.platform_declared === true)
			return ["compatible", text(older.msg || older.message, 600)];
		return [
			"unverified",
			"Platform or compatibility requirements are missing. ARM64 compatibility has not been checked.",
		];
	};
	const compat = (item, view) => {
		const [status, reason] = verdict(item, view);
		const said = {
			compatible: ["Compatible", "good", "Meets the plugin’s declared requirements."],
			incompatible: ["Not compatible", "warn", "The plugin’s requirements do not match this device."],
			unverified: ["Not checked", "soft", "There is not enough compatibility information to check this plugin."],
		}[status];
		return [
			{ copy: said[0], tone: said[1] },
			{ copy: reason || said[2], tone: "text" },
			status === "compatible" && "Meets declared Framey, API and platform requirements. This is not a runtime test.",
		];
	};
	const card = (item, view) => {
		const [status, reason] = verdict(item, view),
			test = tested(item);
		const lines = {
			compatible: ["good", "Made for this headset and this Framey"],
			incompatible: ["bad", reason || "Made for a different device or Framey"],
			unverified: ["ask", reason || "Doesn't say if it fits this headset"],
		};
		if (item.installed === true && !updatable(item)) {
			const version = text(item.installed_version, 100);
			return {
				tone: "good",
				label: INSTALLED,
				short: INSTALLED,
				lines: [["good", version ? "Version " + version + " is on this headset" : "It is on this headset"], test.line],
			};
		}
		if (!reachable(item) && item.read_only !== true) {
			const [because, instead] = reasons(item),
				fits = status !== "incompatible";
			return {
				tone: fits ? "ask" : "bad",
				label: fits ? "Can't be added here" : "Won't work on this headset",
				short: fits ? "Can't add here" : "Won't work",
				lines: [
					[fits ? "ask" : "bad", (!fits && !text(item.reason) && reason) || because],
					instead && ["next", instead],
				].filter(Boolean),
				whole: true,
			};
		}
		if (test.label) return { ...test, lines: [test.line, lines[status]] };
		return {
			tone: { compatible: "good", incompatible: "bad", unverified: "ask" }[status],
			label:
				{ compatible: "Should work on this headset", incompatible: "Won't work on this headset" }[status] ||
				"Not checked on Frame",
			short: { compatible: "Should work", incompatible: "Won't work" }[status] || "Not checked",
			lines: [lines[status], test.line],
		};
	};

	/* An unknown result is not a failure. */
	const wrong = state =>
		state.unknown ? { copy: "Not confirmed.", tone: "ask" } : { copy: "Installation failed.", tone: "bad" };
	const endedBadly = (item, view) => {
		const state = object(object(jobFor(item, view)).state);
		if (!state.error) return null;
		if (state.unknown) return { copy: "Not confirmed", tone: "ask" };
		return { copy: item.installed === true ? "Not updated" : "Not installed", tone: "bad" };
	};
	const progress = ({ state, progress: now }) =>
		state.note
			? [state.note]
			: [
					state.pending
						? { copy: now.copy, tone: "up", mark: "progress" }
						: state.error
							? { ...wrong(state), tone: state.unknown ? "warn" : "bad" }
							: { copy: "Installation complete.", tone: "good" },
					(state.error || state.message) && {
						copy: state.error || state.message,
						tone: state.error && !state.unknown ? "bad" : "soft",
					},
					state.pending && ONGOING,
				];
	const hint = (item, view) =>
		pending(item, view)
			? ONGOING
			: view.data.offline
				? view.data.hold || "Refresh this catalog before installing."
				: item.eligible !== true
					? text(item.reason, 600) || (item.installed === true ? INSTALLED : "Not compatible")
					: updatable(item)
						? "An update is available."
						: item.installed === true && INSTALLED;

	const review = (item, view) => {
		if (blocked(item, view)) return;
		const from = object(item.source),
			rights = core.rightsOf ? core.rightsOf(item) : {};
		view.review({
			title: "Review installation",
			question: "Install this plugin?",
			subtitle: item.name + " · " + view.summary(item),
			from: "From " + (text(from.repository, 2000).replace(/^https:\/\//, "") || view.data.sourceName),
			warning: item._catalogSource === "custom" ? FROM_CUSTOM : "",
			pieces: [
				...copy("Review", [
					item.name,
					view.summary(item),
					text(from.repository, 2000),
					"Commit: " + text(from.commit, 200),
				]),
				...copy("Compatibility", compat(item, view)),
				...copy("Catalog source", item._catalogSource === "custom" && FROM_CUSTOM, "warn"),
			],
			risk: rights.asks ? rights.warning : undefined,
			hand: rights.asks === true, // Only a person can say yes to this.
			confirm: rights.asks ? core.word("rights.install") : "Install",
			confirmLabel: "Confirm installation",
			cancelLabel: "Cancel installation",
			blocked: () => blocked(item, view),
			run: () => install(item, view),
		});
	};
	const install = (item, view) => {
		return core.storeJob.start({
			key: jobKey(item, view),
			store: STORE,
			id: item.id,
			name: item.name,
			update: item.installed === true,
			send: view.data.call,
			method: "catalog_install",
			request: Object.assign(
				{ id: item.id, identity: item.identity, confirm: true },
				core.rightsOf && core.rightsOf(item).sends,
				view.data.sourceArgs(item),
			),
			busy: INSTALLING,
			unsure: "The installation result could not be confirmed. Refresh the catalog to check its state.",
		});
	};

	const page = {
		store: STORE,
		jobKey,
		why,
		/* The answer to an install leaves the catalog changed: its state is read again. */
		readsAgain: true,
		title: "Store",
		noun: "plugins",
		kind: "Framey plugin",
		maker: "Framey plugin",
		source: "stable",
		home: "Back to Framey's own list",
		homeShort: "Framey's list",
		sources: [
			{ id: "stable", label: "Stable", about: "Framey's own list" },
			{
				id: "testing",
				label: "Testing",
				short: "Testing",
				about: "Unfinished plugins. They may not work.",
			},
			{ id: "custom", label: "Custom", short: "Custom", about: "Somebody's own list. Framey does not check it." },
		],
		sourceList: "sources",
		savedSource: true,
		accept: item => item.format !== "decky" && item.kind !== "decky",
		compat,
		card,
		state: (item, view) =>
			item.read_only !== true && [
				pending(item, view) && { copy: INSTALLING, tone: "up" },
				endedBadly(item, view),
				item.installed === true && { copy: INSTALLED, tone: "good" },
			],
		notice(item, view) {
			const job = jobFor(item, view);
			if (!job) return null;
			const { state } = job;
			if (state.note) return { copy: state.note, tone: "soft" };
			return state.pending
				? { busy: true, ...job.progress }
				: state.error
					? wrong(state)
					: { copy: "Installation complete.", tone: "good" };
		},
		trouble(item, view) {
			const job = jobFor(item, view);
			return !view.detailError && job && job.state.error ? { message: job.state.error, code: job.state.code } : null;
		},
		lead: (item, view) =>
			item.read_only === true || (view.manage && !reachable(item) && !pending(item, view))
				? []
				: item.installed === true && !updatable(item) && view.manage && !pending(item, view)
					? [
							{
								label: "Installation",
								button: "Manage " + item.name,
								short: "Manage",
								run: () => view.manage(item.id),
								primary: true,
							},
						]
					: [
							{
								label: "Installation",
								button: pending(item, view)
									? INSTALLING
									: updatable(item)
										? "Update " + item.name
										: item.installed === true
											? INSTALLED
											: "Install " + item.name,
								short: updatable(item) ? "Update" : item.installed === true ? INSTALLED : "Install",
								run: () => review(item, view),
								primary: true,
								disabled: blocked(item, view),
							},
							...cancelPiece("Installation", "Cancel installation", jobFor(item, view), view),
						],
		details(item, view) {
			if (item.read_only === true) return copy("Read-only entry", text(item.reason, 600) || BROWSE_ONLY);
			const job = jobFor(item, view);
			return [
				...copy("Installation", [
					hint(item, view),
					!view.reviewed &&
						!view.detailError &&
						"A current catalog identity is required before installing. Refresh the catalog and retry.",
				]),
				...copy("Installation", job && progress(job)),
			];
		},
	};

	const leave = () => {
		if (open) open.dispose();
		open = null;
	};
	const render = box => {
		const straight = wanted;
		wanted = null;
		leave();
		if (framey.pages.decky_store) framey.pages.decky_store.leave();
		if (!core.storeView || !core.storePanel) {
			core.kit.make(box).show(core.kit.col(core.kit.BAD, MISSING));
			return leave;
		}
		open = core.storeView.open(page, {
			box,
			call: (name, arg) => core.call(name, arg),
			report: core.report && (context => core.report(context)),
			panelLayout: core.panelLayout,
			singleWindow: core.singleWindow,
			openHome: core.openHome,
			setPageNavigation: core.setPageNavigation,
			clearPageNavigation: core.clearPageNavigation,
			item: straight,
			leave: core.singleWindow && core.singleWindow() ? () => framey.open("#home") : null,
		});
		return open.dispose;
	};
	const dispose = () => {
		leave();
		window.removeEventListener("pagehide", leave);
	};
	Object.defineProperty(framey.pages, "store", {
		value: Object.freeze({ render, leave, dispose }),
		enumerable: true,
	});
	window.addEventListener("pagehide", leave);
	/* For Framey's other pages: opens this Store straight on one plugin of Framey's own list, or of the one that
	   update_news names for it under "lists". Back leads home. */
	core.openInStore = (id, list) => {
		const { source, url } = object(list),
			pid = text(id, 200);
		wanted = pid && {
			id: pid,
			name: pid,
			_catalogSource: page.sources.some(known => known.id === source) ? source : page.source,
			_catalogURL: text(url, 2000),
		};
		framey.open("#discover");
	};
})();
