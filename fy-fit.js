/* What Framey really knows about whether a plugin suits this headset. It reads facts and never claims a test nobody ran.
   Front door: core.fit(plugin, installed) gives { status, label, short, lines, wantsNewer }; core.plain(words) rewrites the
   service's technical reasons for a newcomer. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.fit) return;
	const obj = value => (value && typeof value === "object" && !Array.isArray(value) ? value : {});
	const SHORT = { bad: "Won't work", likely: "Should work", ask: "Not checked", good: "Running" };
	const PLAIN = [
		[/not found on GitHub|GitHub could not find/, "Could not check. No release was found."],
		[/signed privileged setup/, "The Framey app for your computer adds this one."],
		[/protected update action/, "The Framey app for your computer updates this one."],
		[/^network error/, "Framey could not reach the internet. Check your connection."],
		[/^timed out/, "The answer took too long. Try again."],
	];
	core.plain = words => {
		const known = PLAIN.find(([pattern]) => pattern.test(words));
		return known
			? known[1]
			: words.replace(/\[Errno 28\] No space left on device/, "the disk is full").replace(/\[Errno \d+\] /g, "");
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
		if (compat.badge === "name") lines.push(["bad", "Has the same name as a part of Framey"]);
		else if (chip) lines.push(["bad", "Made for a different kind of device"]);
		else if (compat.state === "ok" && platforms) lines.push(["good", "Made for this headset's chip"]);
		else lines.push(["ask", "Doesn't say if it fits this headset"]);
		const version = (/Framey (?:up to )?([\w.+-]+)/.exec(needsNew || needsOld || "") || [])[1];
		if (needsNew)
			lines.push([
				"bad",
				version ? "Made for Framey " + version + " or newer" : "Uses parts this Framey does not have",
			]);
		else if (needsOld) lines.push(["bad", "Made for Framey " + version + " or older"]);
		else if (compat.state === "ok" && (item.api || Object.keys(obj(item.framey)).length))
			lines.push(["good", "Works with your version of Framey"]);
		else lines.push(["ask", "Doesn't say which Framey it needs"]);
		if (compat.state === "incompatible" && !lines.some(x => x[0] === "bad"))
			lines[0] = ["bad", "Its compatibility details are broken"];
		const blocked = installed && item.decky_runtime_available === false;
		if (blocked) lines.push(["bad", "Needs Decky plugins turned on"]);
		else if (installed && item.fail) lines.push(["ask", "It stopped, so nobody knows yet"]);
		else if (installed && item.paused) lines.push(["ask", "Paused while safe mode is on"]);
		else if (installed && item.waiting) lines.push(["ask", "Not started yet"]);
		else if (installed && item.enabled && lines.some(x => x[0] === "bad"))
			lines.push(["ask", "Turned on, but it may not do anything"]);
		else if (installed && item.enabled) lines.push(["good", "No problems reported"]);
		else lines.push(["ask", "Nobody has recorded a test in VR"]);
		const status = lines.some(x => x[0] === "bad")
			? "bad"
			: lines[2][0] === "good"
				? "good"
				: compat.state === "ok" && !lines.slice(0, 2).some(x => x[0] === "ask")
					? "likely"
					: "ask";
		/* When only Framey's version is in the way, that is what to say. The headset is fine. */
		const framey = chip ? "" : needsNew ? "Needs a newer Framey" : needsOld ? "Made for an older Framey" : "";
		const label = {
			bad:
				framey ||
				(compat.badge === "name"
					? "Cannot run"
					: compat.state === "incompatible"
						? "Won't work on this headset"
						: "Not working right now"),
			good: "Running on this headset",
			likely: "Should work on this headset",
			ask: "Not checked on Frame",
		}[status];
		return { status, label, short: framey || SHORT[status], lines, wantsNewer: !chip && !!needsNew };
	};
})();
