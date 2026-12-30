/* Installing a Decky plugin, or another version of it: what is asked before, and the request to the service. */
function createFrameyDeckyImport({ context, store, check, expect, report, canImport }) {
	const { copy, text, object, job: storeJob } = context.storeView;
	const { chosen, onDetails, versions } = check;
	const { expected } = expect;
	const list = value => (Array.isArray(value) ? value : []);
	/* What the service said about the programs of a package when it was asked to install it without a look first. */
	const told = new Map();
	/* The last import changed a plugin that was there. */
	let changed = false;

	/* Framey imported it, so another version may take its place. A folder of the person's own is never changed. */
	const changeable = item => item.installed === true && item.catalog_managed === true && item.linked !== true;
	/* What taking the chosen version means for one that is here. Versions stand newest first. */
	const change = (item, version) => {
		const names = versions(item).map(each => each.name),
			here = names.indexOf(item.installed_version);
		if (version.name === item.installed_version)
			return {
				button: "Install again",
				question: "Install this version again?",
				confirm: "Install again",
			};
		if (here < 0 && item.update_available !== true)
			return {
				button: "Change version",
				question: "Change to this version?",
				confirm: "Change to this version",
			};
		return here >= 0 && names.indexOf(version.name) > here
			? {
					button: "Change version",
					question: "Change to this older version?",
					confirm: "Change to this version",
				}
			: {
					button: "Update",
					question: "Update this plugin?",
					confirm: "Update",
				};
	};
	const importKey = (item, version, view) => ["decky-import", view.data.identity(item), version.identity].join("\n");
	const jobKey = (item, view) => {
		const version = chosen(item);
		return version ? importKey(item, version, view) : "";
	};
	const jobFor = (item, view) => {
		const key = jobKey(item, view);
		return key ? storeJob.of(key, item.installed === true) : undefined;
	};
	const importBlocked = (item, version, view) => {
		const job = jobFor(item, view);
		return (
			!canImport() ||
			view.selected !== item ||
			!version ||
			version.identity !== check.now().version ||
			version.inspectable === false ||
			!view.reviewed ||
			!!view.detailError ||
			view.data.offline ||
			(item.installed === true && !changeable(item)) ||
			!!(job && !job.state.error && !job.state.note && (job.state.pending || !changeable(item)))
		);
	};
	const startImport = (item, version, request, view) => {
		changed = item.installed === true;
		return storeJob.start({
			key: importKey(item, version, view),
			store,
			id: request.id,
			name: item.name,
			version: version.identity,
			update: item.installed === true,
			send: (method, asked) =>
				view.data.call(method, asked).then(reply => {
					if (object(reply).code !== "programs_first") return reply;
					const found = object(reply.programs);
					if (list(found.needs).length) {
						told.set(importKey(item, version, view), found);
						return reply;
					}
					/* An older Framey does not pass the list on. */
					const error = 'Nothing was changed yet. Press "See what it needs" first: it shows what this plugin fetches.';
					return { ...reply, error };
				}),
			method: "catalog_import",
			request,
			busy: item.installed === true ? "Updating…" : "Installing…",
			unsure: "Framey could not confirm the result. Refresh the list before you try again.",
		});
	};
	/* What a plugin can do with the one administrator right it asks for: said in place of the usual last sentence. */
	const WITH_RIGHT = {
		network:
			"It needs administrator rights: it can change the headset's whole network. What you send could be read or redirected, and the picture from your computer can stop. You can remove it at any time.",
	};
	/* Said before a version is changed: what a plugin may start on its own. */
	const scriptsOf = version => {
		const count = check.now().version === version.identity && object(check.now().result).own_scripts;
		if (count === 0) return "";
		if (!Number.isInteger(count) || count < 0) return " It may run scripts of its own, never as administrator.";
		return " It can run " + (count === 1 ? "1 script" : count + " scripts") + " of its own, never as administrator.";
	};
	/*
	 * What programs.py says about the programs of the package: after a look at it, or in answer to a first import that
	 * did not know of them. The question names each program that would be fetched, and the yes carries their
	 * fingerprints, so that the service fetches no other one.
	 */
	const programsOf = (item, version, view) => {
		const looked = check.now().version === version.identity && object(check.now().result).programs,
			seen = object(looked || told.get(importKey(item, version, view)));
		return { words: list(seen.words).map(each => text(each, 600)), needs: list(seen.needs).map(object) };
	};
	const fetching = needs => {
		if (!needs.length) return "";
		const each = needs.map(
			({ name, host, bytes }) =>
				text(name, 100) +
				" from " +
				text(host, 100) +
				(counted(bytes) ? " (" + megabytes(bytes) + ")" : " (up to 100 MB)"),
		);
		const last = each.pop();
		return "Framey also fetches " + (each.length ? each.join(", ") + " and " : "") + last + ".";
	};
	const LARGEST = 1e8; // As in package.py, which refuses more.
	const counted = value => Number.isFinite(value) && value >= 0;
	const megabytes = bytes => (bytes < 1e6 ? "Less than 1" : Math.round(bytes / 1e6)) + " MB";
	const measure = (item, version, view) => {
		const arg = Object.assign({ id: item.id, measure: version.identity }, view.data.sourceArgs(item));
		const measured = reply => object(object(reply).download);
		return view.data.call("catalog_details", arg).then(measured, measured);
	};
	/* Said before a version is changed: how much is downloaded, and the space on this headset, where it stays. */
	const roomOf = ({ bytes, free }, needs) => {
		const all = needs.reduce((sum, need) => sum + (counted(need.bytes) ? need.bytes : 0), bytes),
			whole = needs.every(need => counted(need.bytes));
		const size =
			!counted(bytes) || (!whole && all < 1e6)
				? "Size not known"
				: bytes > LARGEST
					? "Over 100 MB, too large"
					: (whole ? "" : "More than ") + megabytes(all);
		return size + (counted(free) ? " · " + (free / 1e9).toFixed(free < 1e10 ? 1 : 0) + " GB free" : "");
	};
	const stillAllowed = item =>
		list(item.still_allowed)
			.map(each => text(each, 400))
			.filter(Boolean);
	const importRequest = (item, version, needs) => {
		const right = frameyDeckyRight(version.hash);
		return Object.freeze({
			source: item._catalogSource,
			id: item.id,
			identity: item.identity,
			version_identity: version.identity,
			profile: 1,
			confirm: true,
			...(needs.length && { programs: needs.map(need => text(need.sha256, 64)) }),
			/* Framey gives it only when this names exactly what the package needs. The warning stands before it. */
			...(right && { administrator: right, name: text(item.name, 80) }),
			...(item.installed === true && { update: true }),
		});
	};
	/* The service may answer that it needs programs nobody was asked about. Then the question comes by itself. */
	const begin = (item, version, needs, view) => {
		const run = startImport(item, version, importRequest(item, version, needs), view),
			unasked = () => !needs.length && onDetails(item, view) && programsOf(item, version, view).needs.length > 0;
		return run && (() => run().then(() => unasked() && reviewImport(item, version, view)));
	};
	/* The same words as "Update" under Plugins, in fy_update_sources.py. */
	const otherMaker = item => {
		const before = text(item.maker_before, 120);
		return before ? "Its maker is now " + (text(item.author, 120) || "not named") + ". It was " + before + "." : "";
	};
	/* One press. Shown first are only administrator rights that nobody said yes to yet, another maker than before, and
	   a program that has to be fetched from elsewhere. */
	const importNow = (item, version, view) => {
		const right = frameyDeckyRight(version.hash);
		if (importBlocked(item, version, view)) return;
		if (
			(right && right !== item.installed_right) ||
			otherMaker(item) ||
			programsOf(item, version, view).needs.length > 0
		)
			return reviewImport(item, version, view);
		const start = begin(item, version, [], view);
		view.redraw();
		return start && start();
	};
	const reviewImport = (item, version, view) => {
		if (importBlocked(item, version, view)) return;
		const known = expected(item, view),
			changing = item.installed === true && change(item, version),
			right = frameyDeckyRight(version.hash),
			/* An update that needs what the plugin has already is an ordinary update. */
			asks = right && item.installed_right !== right,
			note = asks ? "" : frameyDeckyNote(version.hash),
			maker = otherMaker(item),
			programs = programsOf(item, version, view);
		const expectation = known
			? {
					should:
						"It should work, but nobody has run it on a Steam Frame." +
						(known.reasons.length ? " " + known.reasons[0] + "." : ""),
					tried: "It opened in our test room. " + known.reasons[0] + ". " + known.basis + ".",
					later: known.basis
						? known.reasons[0] + ". " + known.basis + "."
						: "It will probably not work yet" + (note ? "." : ": " + known.reasons[0] + "."),
					never: "It will not work here: " + known.reasons[0] + ".",
				}[known.status]
			: "Parts of this plugin may not work. Nobody has recorded a test in VR.";
		const had = text(item.installed_version, 100);
		const kept = changing
			? "You have version " + (had || "unknown") + ". Its settings stay, and you can go back to it."
			: "";
		/* What the person once said yes to, so that it is not forgotten. */
		const still = changing ? stillAllowed(item) : [];
		let room = "Asking for the size…";
		const plan = {
			title: changing ? changing.button : "Install",
			question: changing ? changing.question : "Install this plugin?",
			subtitle: item.name + " · version " + text(version.name, 200),
			/* Whoever has it already knows what to expect, unless the other version does less. */
			warning:
				(maker && maker + " ") +
				(context.storeView.namesFetches ? "" : fetching(programs.needs) + " ") +
				(changing ? kept + (known && known.status !== "should" ? " " + expectation : "") : expectation) +
				(note && " " + note) +
				(asks ? "" : scriptsOf(version)),
			risk: asks ? WITH_RIGHT[right] : undefined,
			/* For a question with too little room. That it can do anything you can do, scripts too, always stays below it. */
			brief: (
				(maker && maker + " ") +
				(changing ? "Its settings stay, and you can go back to " + (had ? "version " + had : "it") + "." : "") +
				(note && " " + note)
			).trim(),
			fetches: [programs.words.join(" "), fetching(programs.needs)].filter(Boolean),
			still,
			/* Where a yes stays with the new version, only a person's own press may start this. The same for administrator rights. */
			hand: still.length > 0 || !!asks,
			get from() {
				return room + " · " + view.data.sourceName;
			},
			get pieces() {
				return [
					...copy("Review", [
						text(item.name, 200),
						"Version " + text(version.name, 200),
						"SHA-256: " + version.hash,
						"Source: " + item._catalogSource,
						"Download: " + room,
						still[0],
					]),
					...copy("Good to know", [maker, note], "warn"),
					...copy("Its programs", programs.words, "warn"),
					...copy("What may not work", report.LIMIT, "warn"),
				];
			},
			confirm: asks ? "Install anyway" : changing ? changing.confirm : "Install",
			confirmLabel: changing ? changing.confirm : "Confirm installation",
			cancelLabel: "Cancel installation",
			blocked: () => importBlocked(item, version, view),
			run: () => begin(item, version, programs.needs, view),
		};
		view.review(plan);
		measure(item, version, view).then(download => {
			room = roomOf(download, programs.needs);
			if (view.alive() && view.at === "confirm" && view.plan === plan) view.redraw();
		});
	};
	return Object.freeze({
		/* After a change, which version is here is read again. */
		readsAgain: () => changed,
		change,
		changeable,
		importBlocked,
		importNow,
		jobFor,
		jobKey,
		reviewImport,
		scriptsOf,
		stillAllowed,
	});
}
