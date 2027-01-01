/* What Framey really knows about whether a plugin suits this headset. It reads facts and never claims a test nobody ran.
   Front door: core.fit(plugin, installed) gives { status, label, short, lines, wantsNewer }; core.plain(words) rewrites the
   service's technical reasons for a newcomer. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.fit) return;
	const obj = value => (value && typeof value === "object" && !Array.isArray(value) ? value : {});
	const T = core.word;
	const SHORT = { bad: "f.will_not_work", likely: "f.should_work", ask: "f.not_checked", good: "f.running" };
	const LABEL = { good: "f.running_here", likely: "f.should_work_here", ask: "f.not_checked_here" };
	const JUDGED = { later: ["f.not_ready", "f.not_yet"], tried: ["f.opened_in_test_room", "f.opened_once"] };
	/* The service's own words, in English whatever Framey speaks, and what a newcomer reads instead. */
	const PLAIN = [
		[/not found on GitHub|GitHub could not find/, "f.no_release_found"],
		[/signed privileged setup/, "f.the_app_adds_it"],
		[/protected update action/, "f.the_app_updates_it"],
		[/^network error/, "f.no_internet"],
		[/^timed out/, "f.took_too_long"],
	];
	/* Dates in the chosen language. In English they stay as this headset writes them. */
	core.dates = () => (framey.i18n.lang() === "en" ? undefined : framey.i18n.lang());
	core.plain = words => {
		const said = core.say(words);
		if (said !== words) return said;
		const known = PLAIN.find(([pattern]) => pattern.test(words));
		return known
			? T(known[1])
			: words
					.replace(/\[Errno 28\] No space left on device/, () => T("f.the_disk_is_full"))
					.replace(/\[Errno \d+\] /g, "");
	};
	core.fit = (item, installed) => {
		const compat = obj(item.compat),
			reasons = Array.isArray(compat.reasons) ? compat.reasons.map(x => String(x)) : [],
			said = start => reasons.find(x => x.startsWith(start));
		const lines = [];
		const chip = said("built for "),
			needsNew = said("needs Framey ") || said("needs API generation "),
			needsOld = said("supports Framey up to ");
		const platforms = Array.isArray(item.platform) ? item.platform.length : item.platform;
		if (compat.badge === "name") lines.push(["bad", T("f.same_name_as_framey")]);
		else if (chip) lines.push(["bad", T("f.for_another_device")]);
		else if (compat.state === "ok" && platforms) lines.push(["good", T("f.for_this_chip")]);
		else lines.push(["ask", T("f.device_not_said")]);
		const version = (/Framey (?:up to )?([\w.+-]+)/.exec(needsNew || needsOld || "") || [])[1];
		if (needsNew) lines.push(["bad", version ? T("f.or_newer", { v: version }) : T("f.missing_parts")]);
		else if (needsOld) lines.push(["bad", T("f.or_older", { v: version })]);
		else if (compat.state === "ok" && (item.api || Object.keys(obj(item.framey)).length))
			lines.push(["good", T("f.works_with_yours")]);
		else lines.push(["ask", T("f.version_not_said")]);
		if (compat.state === "incompatible" && !lines.some(x => x[0] === "bad"))
			lines[0] = ["bad", T("f.details_are_broken")];
		const blocked = installed && item.decky_runtime_available === false;
		if (blocked) lines.push(["bad", T("f.needs_decky")]);
		else if (installed && item.fail) lines.push(["ask", T("f.it_stopped")]);
		else if (installed && item.paused) lines.push(["ask", T("f.paused")]);
		else if (installed && item.waiting) lines.push(["ask", T("f.not_started")]);
		else if (installed && item.enabled && lines.some(x => x[0] === "bad"))
			lines.push(["ask", T("f.on_but_may_do_nothing")]);
		else if (installed && item.enabled) lines.push(["good", T("f.no_problems")]);
		else lines.push(["ask", T("f.no_test_in_vr")]);
		/* The Store's own word about this package. That it is on and shows no problem does not make it ready. */
		const judged = installed && !blocked && Object.hasOwn(JUDGED, item.judged) && JUDGED[item.judged];
		const status = lines.some(x => x[0] === "bad")
			? "bad"
			: judged
				? "ask"
				: lines[2][0] === "good"
					? "good"
					: compat.state === "ok" && !lines.slice(0, 2).some(x => x[0] === "ask")
						? "likely"
						: "ask";
		/* When only Framey's version is in the way, that is what to say. The headset is fine. */
		const tooOld = chip ? "" : needsNew ? "f.needs_a_newer_framey" : needsOld ? "f.made_for_an_older_framey" : "";
		const whyNot =
			tooOld ||
			(compat.badge === "name"
				? "f.cannot_run"
				: compat.state === "incompatible"
					? "f.will_not_work_here"
					: "f.not_working_now");
		return {
			status,
			label: T(status === "bad" ? whyNot : judged ? judged[0] : LABEL[status]),
			short: T(tooOld || (status !== "bad" && judged ? judged[1] : SHORT[status])),
			lines,
			wantsNewer: !chip && !!needsNew,
		};
	};
})();
