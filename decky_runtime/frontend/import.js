/* Installing a Decky plugin, or another version of it: what is asked before, and the request to the service. */
function createFrameyDeckyImport({ context, store, check, expect, report, canImport }) {
	const { copy, text, object, job: storeJob } = context.storeView;
	const { chosen, onDetails, versions } = check;
	const { rightsOf, asks, expected } = expect;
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
	/* Said before a version is changed: what a plugin may start on its own. Installing gives no administrator rights: the
	   switch for them, with its warning, is on the plugin's card. See fy-home-rights.js. */
	const scriptsOf = (item, version, view) => {
		const count = check.now().version === version.identity && object(check.now().result).own_scripts,
			known = Number.isInteger(count) && count >= 0;
		if (count === 0) return "";
		return (
			(known ? " It can run " + (count === 1 ? "1 script" : count + " scripts") : " It may run scripts") +
			(asks(item, version, view)
				? " of its own, as administrator only while its switch for that is on."
				: " of its own, never as administrator.")
		);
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
		/* What each file for a PC game is called tells nobody anything. programs.py lets in only those from one place. */
		const games = needs.filter(need => need.games),
			many = games.length + " files for PC games from " + text(object(games[0]).host, 100);
		const each = needs
			.filter(need => !need.games)
			.map(
				({ name, host, bytes }) =>
					text(name, 100) +
					" from " +
					text(host, 100) +
					(counted(bytes) ? " (" + megabytes(bytes) + ")" : " (up to 100 MB)"),
			)
			.concat(games.length ? many : []);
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
					: (whole ? "" : "Over ") + megabytes(all);
		return size + (counted(free) ? " · " + (free / 1e9).toFixed(free < 1e10 ? 1 : 0) + " GB free" : "");
	};
	const stillAllowed = item =>
		list(item.still_allowed)
			.map(each => text(each, 400))
			.filter(Boolean);
	const importRequest = (item, version, needs, view) => {
		return Object.freeze({
			...view.data.sourceArgs(item),
			id: item.id,
			identity: item.identity,
			version_identity: version.identity,
			profile: 1,
			confirm: true,
			...(needs.length && { programs: needs.map(need => text(need.sha256, 64)) }),
			...(item.installed === true && { update: true }),
		});
	};
	/* The service may answer that it needs programs nobody was asked about. Then the question comes by itself. */
	const begin = (item, version, needs, view) => {
		const run = startImport(item, version, importRequest(item, version, needs, view), view),
			unasked = () => !needs.length && onDetails(item, view) && programsOf(item, version, view).needs.length > 0;
		return run && (() => run().then(() => unasked() && reviewImport(item, version, view, true)));
	};
	/* The same words as "Update" under Plugins, in fy_update_sources.py. */
	const otherMaker = item => {
		const before = text(item.maker_before, 120);
		return before ? "Its maker is now " + (text(item.author, 120) || "not named") + ". It was " + before + "." : "";
	};
	/* One press. Shown first are only another maker than before, and a program that has to be fetched from elsewhere. */
	const importNow = (item, version, view) => {
		if (importBlocked(item, version, view)) return;
		if (otherMaker(item) || programsOf(item, version, view).needs.length > 0) return reviewImport(item, version, view);
		const start = begin(item, version, [], view);
		view.redraw();
		return start && start();
	};
	/* One thing at a time, so that each is read whole in a small window: first the maker, then the programs, which the
	   service asks about by itself. makerKnown: that question was answered just now. */
	const reviewImport = (item, version, view, makerKnown = false) => {
		if (importBlocked(item, version, view)) return;
		const known = expected(item, view),
			changing = item.installed === true && change(item, version),
			own = frameyDeckyNote(version.hash),
			rights = rightsOf(item, version, view),
			note = [own, rights && rights + "."].filter(Boolean).join(" "),
			maker = makerKnown ? "" : otherMaker(item),
			programs = maker ? { words: [], needs: [] } : programsOf(item, version, view);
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
		/* For a question with too little room, the shorter the later. That it can do anything you can do, scripts too,
		   always stays below it, and all of it is under All details. */
		const goBack = changing ? "Its settings stay, and you can go back to " + (had ? "version " + had : "it") + "." : "";
		const briefs = [[maker, goBack, own], [maker, own], [maker]].map(said => said.filter(Boolean).join(" "));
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
				scriptsOf(item, version, view),
			brief: briefs[0], // A Framey from before knows only this one.
			briefs,
			fetches: [programs.words.join(" "), fetching(programs.needs)].filter(Boolean),
			still,
			/* Where a yes stays with the new version, only a person's own press may start this. */
			hand: still.length > 0,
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
			confirm: changing ? changing.confirm : "Install",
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
