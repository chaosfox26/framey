/*
 * The Decky Store: what is special about Decky plugins. Loaded only from a verified, admitted runtime bundle.
 * Lists, search, filters and screens are Framey's own and arrive as context.storeView (fy-store-view.js), so there
 * is one copy of them. Checking a package and importing one are here.
 */
const frameyDeckyStoreOwner = { active: null };
function createFrameyDeckyStore(context) {
	if (!context || !context.kit || !context.alive || !context.alive())
		throw new Error("Decky Store view is no longer active");
	if (!context.storeView || context.storeView.version !== 1 || !context.storeView.job.check)
		throw new Error("This Decky Store needs a different version of Framey. Update Framey, then open it again.");
	const { copy, text, object, tested, cancelPiece, job: storeJob } = context.storeView;
	const inspections = new Map();
	const STORE = "decky";
	const SOURCES = ["decky_stable", "decky_testing"];
	const LIMIT =
		"Partial compatibility profile. Installation does not mean full Steam plugin functionality. Only a plugin that was imported here can be updated here.";
	const INDEPENDENT = "Framey is independent and is not affiliated with or endorsed by Decky Loader.";
	const SUPPORT = "Report Framey issues to Framey, not Decky or plugin authors.";
	const OTHER_CHIP = "Includes a program built for Intel/AMD processors; your headset needs an ARM64 build.";
	const NEEDS_PORT = "Built for Decky’s interface; it needs a Framey version before it can run here.";
	const blank = version => ({ version, pending: false, error: "", code: "", result: null });
	const canImport = () => context.importEnabled === true && context.current();
	const failure = reply => ({
		message: text(object(reply).error) || text(object(reply).message) || "No response was received.",
		code: text(object(reply).code, 80),
	});
	let inspection = blank(""),
		/* The version whose import was started last for the plugin on screen. */
		started = "",
		/* The last import changed a plugin that was there. */
		changed = false;

	const storage = use => {
		try {
			return use(sessionStorage);
		} catch (error) {
			if (typeof context.diagnostic === "function") context.diagnostic("core.storage_failed");
		}
	};
	const remembered = storage(store => store.fyDeckyCatalogSource);

	const versions = item => {
		const usable = (Array.isArray(item.versions) ? item.versions : [])
			.slice(0, 100)
			.map(object)
			.filter(
				version =>
					text(version.name) &&
					text(version.identity) &&
					version.identity.length <= 512 &&
					/^[a-f0-9]{64}$/i.test(text(version.hash)),
			);
		return [...new Map(usable.map(version => [version.identity, version])).values()];
	};
	const latest = item => {
		const all = versions(item);
		return all.find(version => version.name === item.version) || all[0];
	};
	const chosen = item => versions(item).find(version => version.identity === inspection.version);
	/* Framey imported it, so another version may take its place. A folder of the person's own is never changed. */
	const changeable = item => item.installed === true && item.catalog_managed === true && item.linked !== true;
	/* What taking the chosen version means for one that is here. Versions stand newest first. */
	const change = (item, version) => {
		const names = versions(item).map(each => each.name),
			here = names.indexOf(item.installed_version);
		if (version.name === item.installed_version)
			return {
				button: "Review import again",
				short: "Import again",
				question: "Import this version again?",
				confirm: "Import again",
			};
		if (here < 0 && item.update_available !== true)
			return {
				button: "Review another version",
				short: "Change version",
				question: "Change to this version?",
				confirm: "Change to this version",
			};
		return here >= 0 && names.indexOf(version.name) > here
			? {
					button: "Review older version",
					short: "Change version",
					question: "Change to this older version?",
					confirm: "Change to this version",
				}
			: {
					button: "Review update",
					short: "Update",
					question: "Update this plugin?",
					confirm: "Update to this version",
				};
	};
	const inspectionKey = (item, version, view) => [view.data.identity(item), version.identity, version.hash].join("\n");
	const choose = (item, version, view) => {
		const key = inspectionKey(item, version, view),
			check = !inspections.has(key) && checkOf(item);
		inspection = inspections.get(key) || blank(version.identity);
		if (check && check.version === version.identity) attend(item, version, view, check);
	};
	/* The check of this plugin that this window started last. It outlives the page, so a page opened again finds it. */
	const checkOf = item => storeJob.checked(item._catalogSource, item.id);
	/* The version last looked at stays chosen, or the one being imported. Otherwise start at the newest one. */
	const selectedVersion = (item, view) => {
		const version = chosen(item) || versions(item).find(each => each.identity === started) || latest(item);
		if (version && inspection.version !== version.identity) choose(item, version, view);
		return version;
	};
	const onDetails = (item, view) => view.at === "details" && view.selected === item;

	/* A row that was read again names its package and no versions. What a check found out still holds for that package. */
	const checkedBefore = (item, view) => {
		const start = view.data.identity(item) + "\n",
			end = "\n" + text(item.hash),
			found = [...inspections].find(([key]) => end.length > 1 && key.startsWith(start) && key.endsWith(end));
		return found && found[1];
	};
	/* What an inspected package says about its programs. Nothing here means it was ever run. */
	const evidence = (item, view) => {
		const version = latest(item);
		const known = onDetails(item, view)
			? inspection
			: version
				? inspections.get(inspectionKey(item, version, view))
				: checkedBefore(item, view);
		const result = known && known.result;
		if (!result) return { result: null };
		const programs = [result, ...(Array.isArray(result.native_binaries) ? result.native_binaries : [])].map(
			program => object(program).architecture,
		);
		const x86 = programs.includes("x86_64"),
			arm = programs.includes("aarch64"),
			mixed = result.architecture === "mixed" || (x86 && arm);
		return {
			result,
			arm,
			mixed,
			wrongChip: !mixed && !arm && (x86 || result.architecture_status === "incompatible"),
		};
	};
	/* The note stands first, because the window makes room by leaving out the lines that come after it. */
	const noteFor = (item, view) => {
		const version = (onDetails(item, view) && chosen(item)) || latest(item);
		return version ? frameyDeckyNote(version.hash) : "";
	};
	const NOT_YET = "Framey cannot import such plugins yet";
	const ASKABLE = [...FRAMEY_DECKY_ASKABLE].map(step => FRAMEY_DECKY_STEPS[step]);
	const JUDGED = "Judged by reading it. Nobody has run it here";
	/* What reading the newest package told, or the chosen one on the details page. */
	const expected = (item, view) => {
		const version = onDetails(item, view) ? chosen(item) || latest(item) : latest(item);
		const known = frameyDeckyExpected(version ? version.hash : item.hash, item.name),
			rights = !known && refused(item, view);
		return rights
			? { status: "later", reasons: [rights], basis: NOT_YET, refused: true, out: !ASKABLE.includes(rights) }
			: known;
	};
	/* What the importer refuses in a package nobody has read. The store's tag counts only until it was checked. */
	const refused = (item, view) => {
		const result = object(evidence(item, view).result),
			some = (list, matters) => Array.isArray(list) && list.some(matters),
			tags = (Array.isArray(item.tags) ? item.tags : []).map(tag => text(tag, 40).toLowerCase()),
			step =
				result.root_required === true || (result.root_required !== false && tags.includes("root"))
					? "4"
					: some(result.flags, flag => !FRAMEY_DECKY_HARMLESS.includes(flag)) ||
						  some(result.native_binaries, () => true) ||
						  result.has_frontend === false
						? "1"
						: result.steam_door === true
							? "D"
							: "";
		return step && !FRAMEY_DECKY_BUILT.includes(step) ? FRAMEY_DECKY_STEPS[step] : "";
	};
	/* An import that would certainly be refused is not offered. */
	const refusal = ({ status, reasons, basis = NOT_YET }) =>
		reasons[0] + { never: ".", held: ". Framey does not offer it yet.", later: ". " + basis + "." }[status];
	const certain = (item, view) => canImport() && object(expected(item, view)).refused === true;
	const EXPECT = {
		should: { tone: "good", label: "Should work on this headset", short: "Should work" },
		tried: { tone: "ask", label: "Opened in our test room", short: "Opened once" },
		later: { tone: "ask", label: "Not ready for Framey yet", short: "Not yet" },
		held: { tone: "ask", label: "Not offered yet", short: "Not yet" },
		never: { tone: "bad", label: "Won't work on this headset", short: "Won't work" },
	};
	const compat = (item, view) => {
		const found = evidence(item, view),
			here = onDetails(item, view),
			known = canImport() && expected(item, view),
			version = here && found.result && chosen(item);
		const reason =
			here && inspection.error
				? "The archive inspection failed: " + inspection.error
				: view.data.offline
					? "This catalog may be out of date. Refresh it before inspecting an archive for ARM64 support."
					: found.mixed
						? "This archive contains mixed native architectures. A manual porting review is needed to determine which programs it uses on ARM64."
						: found.arm
							? "ARM64 binaries were found, but running this plugin in Framey has not been verified."
							: "ARM64 compatibility is unverified. The catalog alone cannot confirm support for your headset.";
		return [
			{ copy: canImport() ? "Experimental profile" : "Not compatible", tone: "warn" },
			{
				copy: canImport()
					? "Original Decky package; partial Framey compatibility is available. Full Steam features are not verified."
					: NEEDS_PORT,
				tone: "text",
			},
			...(known
				? [
						{ copy: EXPECT[known.status].label + ".", tone: "text" },
						{ copy: noteFor(item, view), tone: "warn" },
						...known.reasons,
						(known.basis || JUDGED) + ".",
					]
				: []),
			version && "Version " + text(version.name, 200) + " · SHA-256 " + text(version.hash, 12),
			...(found.wrongChip
				? [
						{ copy: "Needs an ARM64 build", tone: "warn" },
						{ copy: OTHER_CHIP, tone: "text" },
					]
				: ["ARM64: Not checked", reason]),
		];
	};
	/* The same facts for the Framey window: one verdict and up to three short reasons. */
	const card = (item, view) => {
		const found = evidence(item, view),
			test = tested(item),
			known = canImport() && !found.wrongChip && expected(item, view),
			note = noteFor(item, view),
			noted = note ? [["ask", note]] : [],
			verified = object(item.compatibility).runtime_verified === true;
		const status = !canImport() || found.wrongChip ? "incompatible" : verified ? "compatible" : "unverified";
		const said = {
			incompatible: {
				tone: "bad",
				label: canImport() ? "Unlikely to work on this headset" : "Won't work in Framey yet",
				short: canImport() ? "Unlikely" : "Won't work",
			},
			compatible: { tone: "good", label: "Tested on this kind of headset", short: "Tested" },
			unverified: { tone: "ask", label: "Not checked on Frame", short: "Not checked" },
		}[status];
		const chip = !found.result
			? ["ask", "Its programs have not been checked"]
			: found.wrongChip
				? ["bad", "Its program is made for PC chips"]
				: found.mixed
					? ["ask", "Mixes programs for PC and headset chips"]
					: found.arm
						? ["good", "Its program is made for headset chips"]
						: ["ask", "Doesn't say which chip it is made for"];
		if (item.installed === true) {
			const now = text(item.installed_version, 100);
			return {
				tone: "good",
				label: "Installed",
				short: "Installed",
				lines: [
					...noted,
					["good", now ? "Version " + now + " is on this headset" : "It is on this headset"],
					test.line,
				],
			};
		}
		if (test.label) return { ...test, lines: [...noted, test.line, ...(found.result ? [chip] : [])] };
		if (known && !verified) {
			/* What limits a plugin that should work is no good news, so it gets no tick. */
			const tone = known.status === "never" ? "bad" : "ask",
				why = [...noted, ...known.reasons.map(reason => [tone, reason])].slice(0, 2);
			return {
				...EXPECT[known.status],
				lines: [...(why.length ? why : [["good", "Nothing missing was found"]]), ["ask", known.basis || JUDGED]],
			};
		}
		return Object.assign(said, {
			lines: [
				canImport()
					? ["ask", "Only parts of Decky are supported"]
					: ["bad", "Made for Decky, and importing is turned off"],
				chip,
				verified ? ["good", "A test in VR has been recorded"] : test.line,
			],
		});
	};

	/* Why it cannot be imported, for the page itself. */
	const why = (item, view) => {
		const version = chosen(item);
		return !canImport()
			? null
			: item.installed === true
				? {
						copy: !changeable(item)
							? "It is on this headset. For another version, remove it under Plugins first."
							: !version || version.name === item.installed_version
								? "It is on this headset."
								: "Version " +
									(text(item.installed_version, 100) || "unknown") +
									" is on this headset." +
									(!item.installed_version ||
									item.versions_truncated === true ||
									versions(item).some(each => each.name === item.installed_version)
										? ""
										: " The store no longer has it.") +
									" Its settings stay when you change it.",
						tone: "soft",
					}
				: view.data.offline && !certain(item, view)
					? { copy: "This is a saved list. Refresh it before importing.", tone: "ask" }
					: !version || version.inspectable === false
						? { copy: "The store gives no package that Framey can import for this version.", tone: "ask" }
						: null;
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
			version.identity !== inspection.version ||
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
			store: STORE,
			id: request.id,
			name: item.name,
			version: version.identity,
			update: item.installed === true,
			send: view.data.call,
			method: "catalog_import",
			request,
			busy: "Importing…",
			unsure: "The import result could not be confirmed. Refresh the catalog before retrying.",
		});
	};
	/* Said before every import: what a plugin may start on its own. */
	const scriptsOf = version => {
		const count = inspection.version === version.identity && object(inspection.result).own_scripts;
		if (count === 0) return "";
		if (!Number.isInteger(count) || count < 0) return " It may run scripts of its own, never as administrator.";
		return " It can run " + (count === 1 ? "1 script" : count + " scripts") + " of its own, never as administrator.";
	};
	const STOPPED = "The check was stopped. Nothing was kept.";
	const LARGEST = 1e8; // As in package.py, which refuses more.
	const counted = value => Number.isFinite(value) && value >= 0;
	const megabytes = bytes => (bytes < 1e6 ? "Less than 1" : Math.round(bytes / 1e6)) + " MB";
	const measure = (item, version, view) => {
		const arg = Object.assign({ id: item.id, measure: version.identity }, view.data.sourceArgs(item));
		const measured = reply => object(object(reply).download);
		return view.data.call("catalog_details", arg).then(measured, measured);
	};
	/* Said before every import: how much is downloaded, and the space on this headset, where it stays. */
	const roomOf = ({ bytes, free }) =>
		(!counted(bytes) ? "Size not known" : bytes > LARGEST ? "Over 100 MB, too large" : megabytes(bytes)) +
		(counted(free) ? " · " + (free / 1e9).toFixed(free < 1e10 ? 1 : 0) + " GB free" : "");
	const reviewImport = (item, version, view) => {
		if (importBlocked(item, version, view)) return;
		const known = expected(item, view),
			changing = item.installed === true && change(item, version),
			note = frameyDeckyNote(version.hash);
		const request = Object.freeze({
			source: item._catalogSource,
			id: item.id,
			identity: item.identity,
			version_identity: version.identity,
			profile: 1,
			confirm: true,
			...(changing && { update: true }),
		});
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
		const kept = changing
			? "You have version " +
				(text(item.installed_version, 100) || "unknown") +
				". Its settings stay, and you can go back to it."
			: "";
		/* What the person once said yes to, so that it is not forgotten. */
		const still = (changing && Array.isArray(item.still_allowed) ? item.still_allowed : [])
			.map(each => text(each, 400))
			.filter(Boolean);
		let room = "Asking for the size…";
		const plan = {
			title: changing ? changing.button : "Review experimental import",
			question: changing ? changing.question : "Import this plugin?",
			subtitle: item.name + " · version " + text(version.name, 200),
			/* Whoever has it already knows what to expect, unless the other version does less. */
			warning:
				(changing ? kept + (known && known.status !== "should" ? " " + expectation : "") : expectation) +
				(note && " " + note) +
				scriptsOf(version),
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
						"Source: " + request.source,
						"Download: " + room,
						still[0],
					]),
					...copy("Good to know", note, "warn"),
					...copy("Experimental profile", LIMIT, "warn"),
				];
			},
			confirm: changing ? changing.confirm : "Import experimental profile",
			confirmShort: changing ? changing.short : "Import",
			confirmLabel: changing ? changing.confirm : "Confirm experimental import",
			cancelLabel: "Cancel experimental import",
			blocked: () => importBlocked(item, version, view),
			run: () => startImport(item, version, request, view),
		};
		view.review(plan);
		measure(item, version, view).then(download => {
			room = roomOf(download);
			if (view.alive() && view.at === "confirm" && view.plan === plan) view.redraw();
		});
	};

	const inspectBlocked = (version, view) =>
		inspection.pending ||
		inspection.version !== version.identity ||
		version.inspectable === false ||
		!view.reviewed ||
		!!view.detailError ||
		view.data.offline;
	/* Shows a check of the service on this page: its steps, and then its result. */
	const attend = (item, version, view, check) => {
		const mine = inspection;
		inspections.set(inspectionKey(item, version, view), mine);
		Object.assign(mine, { pending: true, check, stopped: false, error: "", code: "", result: null });
		const seen = () => mine === inspection && view.alive() && view.at === "details";
		const redraw = all => {
			if (!seen()) return;
			if (all) view.redraw();
			else view.tick();
		};
		check.hears = redraw;
		const failed = reply => {
			const { message, code } = failure(reply);
			const stopped = code === "cancelled";
			/* Nothing was downloaded yet: the service says how large it is, and a second press agrees. */
			const large = code === "large_download" ? message : mine.large;
			const error = stopped || code === "large_download" ? "" : message;
			Object.assign(mine, { pending: false, stopped, large, error, code });
		};
		/* Accept only a finished, unexecuted check of exactly the package that was asked about. */
		const confirmed = (reply, result) =>
			reply.id === item.id &&
			reply.format === "decky" &&
			reply.read_only === true &&
			reply.version === version.name &&
			reply.hash === version.hash &&
			result.not_executed === true &&
			result.verified_sha256 === true;
		return check.done.then(reply => {
			const result = object(reply.assessment);
			if (reply.error) failed(reply);
			else if (confirmed(reply, result)) Object.assign(mine, { pending: false, result });
			else
				failed({
					error: "The inspection result could not be confirmed. Try the check again.",
					code: "unconfirmed_assessment",
				});
			check.told = !mine.result && seen();
			redraw(true);
		});
	};
	const request = (item, version, view) =>
		Object.assign(
			{ id: item.id, identity: item.identity, version_identity: version.identity, confirm: true },
			view.data.sourceArgs(item),
		);
	const inspect = (item, version, view) => {
		if (!onDetails(item, view) || inspectBlocked(version, view)) return;
		if (inspections.size >= 100) {
			const done = [...inspections].find(([, old]) => !old.pending);
			if (done) inspections.delete(done[0]);
		}
		const ask = Object.assign(request(item, version, view), inspection.large && { large: true });
		attend(item, version, view, storeJob.check({ send: view.data.call, request: ask }));
		view.redraw();
	};
	/* An earlier window started a check. The service still does it, or kept its answer: ask for that. */
	const pickUp = (item, view) => {
		const version = versions(item).find(each => each.identity === object(item.check).version);
		if (!version || checkOf(item) || inspections.has(inspectionKey(item, version, view))) return;
		started = version.identity;
		inspection = blank(started);
		attend(
			item,
			version,
			view,
			storeJob.check({ send: view.data.call, request: request(item, version, view), again: true }),
		);
	};

	const about = () =>
		"Experimental compatibility; results vary. " +
		(canImport()
			? LIMIT + " " + INDEPENDENT + " "
			: INDEPENDENT + " This tab only browses and inspects original packages; it cannot install or run them. ") +
		SUPPORT;
	/* known: what is expected of the package. One that should work needs no administrator rights here, whatever it asks. */
	const inspectionReport = (result, known) => {
		const without = known && known.status === "should" && result.root_required === true && known.reasons[0];
		const CHIPS = {
			unknown: "ARM64 compatibility remains unverified.",
			aarch64: "AArch64 native binaries were found. This does not establish Framey compatibility.",
			x86_64: "x86-64 native binaries were found. These binaries cannot run natively on ARM64.",
			mixed: "Mixed native binary architectures were found. Review each binary before an ARM64 port.",
			other: "Other native binary architectures were found. ARM64 support remains unverified.",
		};
		const tell = (value, yes, no) => (value === true ? yes : value === false ? no : "unknown");
		const amount = value => Number.isFinite(value) && value >= 0;
		const lines = values =>
			(Array.isArray(values) ? values : [])
				.slice(0, 40)
				.map(line => text(line, 500))
				.map(line =>
					canImport() && line === NEEDS_PORT
						? "Original frontend targets Decky’s interface and loader APIs; the experimental profile does not verify full Steam functionality."
						: without && line.startsWith("Requests administrator access")
							? without + "."
							: line,
				)
				.filter(Boolean)
				.join("\n");
		const section = (title, body) => body && [{ copy: title, heading: 4 }, body];
		const programs = (Array.isArray(result.native_binaries) ? result.native_binaries : [])
			.slice(0, 60)
			.map(object)
			.map(program =>
				[text(program.path, 300), text(program.format, 40), text(program.architecture, 80)].filter(Boolean).join(" · "),
			)
			.filter(Boolean)
			.join("\n");
		const label = text(result.label);
		return copy("Archive inspection", [
			{ copy: "Archive inspection", heading: 3 },
			about(),
			{
				copy: canImport() ? "Inspection does not verify runtime compatibility" : "Requires a Framey port",
				tone: "warn",
			},
			label &&
				(canImport() && result.state === "port_required"
					? "Original Decky runtime detected; experimental profile support remains unverified."
					: label),
			{
				copy: CHIPS[result.architecture] || CHIPS.unknown,
				tone: ["x86_64", "mixed"].includes(result.architecture) ? "warn" : "soft",
			},
			"No code was executed. This inspection reads only the selected archive. Archive contents alone do not prove ARM64 or Framey compatibility.",
			[
				"Frontend: " +
					tell(
						result.has_frontend,
						canImport()
							? "present; original Decky UI; experimental profile support is unverified"
							: "present; Decky UI requires a Framey port",
						"not detected",
					),
				"Backend: " + tell(result.has_backend, "present; review backend API and dependencies", "not detected"),
				"Root access: " +
					tell(
						result.root_required,
						without ? "asked for by package metadata, not given" : "required by package metadata",
						"not declared by package metadata",
					),
				"Archive SHA-256 verified.",
				amount(result.bytes) && "Archive size: " + Math.floor(result.bytes) + " bytes",
				amount(result.files) && "Files inspected: " + Math.floor(result.files),
			]
				.filter(Boolean)
				.join("\n"),
			...[
				section("Porting assessment", lines(result.reasons)),
				section("Inspection limits and warnings", lines(result.warnings)),
				section("Flags", lines(result.flags)),
				section("Dependencies", lines(result.dependencies)),
				section("Native binaries", programs) || [
					"No recognized native binaries were reported. Unsupported or nested content may still require review.",
				],
			]
				.filter(Boolean)
				.flat(),
		]);
	};
	const versionInfo = version =>
		copy("Version", [
			"Version: " + text(version.name, 200),
			"SHA-256: " + text(version.hash, 128),
			text(version.created, 100) && "Published: " + text(version.created, 100),
			Number.isFinite(version.downloads) && version.downloads >= 0 && "Downloads: " + Math.floor(version.downloads),
			text(version.updates, 3000) && { copy: text(version.updates, 3000), tone: "text" },
		]);
	/* An unknown result is not a failure. */
	const wrong = ({ state, record }) =>
		state.unknown
			? { copy: "Not confirmed.", tone: "ask" }
			: { copy: record.update ? "Update failed." : "Import failed.", tone: "bad" };
	const done = ({ record }) => (record.update ? "Update complete." : "Import complete.");
	const progress = ({ state, record, progress: now }) =>
		copy(
			"Experimental import",
			state.note || [
				state.pending
					? { copy: now.copy, tone: "up", mark: "progress" }
					: state.error
						? { ...wrong({ state, record }), tone: state.unknown ? "warn" : "bad" }
						: { copy: done({ record }), tone: "good" },
				state.error
					? { copy: state.error, tone: state.unknown ? "soft" : "bad" }
					: !state.pending && "Imported experimental profile. " + LIMIT,
				state.pending && "Installation continues when you leave this page.",
			],
		);
	const checking = ({ copy: now, more }) => [
		...copy("Inspection", now, "up", { mark: "progress" }),
		...copy("Inspection", more),
	];
	const details = (item, view) => {
		const intro = canImport()
			? copy("Experimental import", LIMIT)
			: copy(
					"Framey port required",
					"Requires a Framey port. Decky plugins cannot be installed in Framey. Their frontend, backend APIs and runtime need a separate port.",
				);
		const version = selectedVersion(item, view);
		if (!version) return [...intro, ...copy("Versions", "No inspectable versions are available for this entry.")];
		const job = jobFor(item, view),
			newer = changeable(item) && change(item, version).short === "Update" && !certain(item, view),
			/* Framey's own window has room for two buttons side by side. */
			looksAfter = canImport() && item.installed === true && view.manage && !newer,
			tight = view.manage && (inspection.pending || (looksAfter && changeable(item)));
		return [
			...intro,
			{
				label: "Version",
				choice: "Version",
				value: version.identity,
				options: versions(item).map(each => [each.identity, text(each.name, 200)]),
				pick(identity) {
					const next = versions(item).find(each => each.identity === identity);
					if (!next || !onDetails(item, view)) return;
					choose(item, next, view);
					view.redraw();
				},
			},
			!(job && job.state.pending) &&
				!tight && {
					label: "Inspection",
					button: inspection.large ? "Download and check" : "Inspect compatibility",
					short: inspection.large ? "Download and check" : "See what it needs",
					run: view.guard(() => inspect(item, version, view)),
					disabled: inspectBlocked(version, view),
					busyKey: inspection.pending
						? event => {
								if (event.key !== "ArrowUp" && event.key !== "ArrowLeft") return;
								event.preventDefault();
								event.stopPropagation();
								view.moveTo("Version");
							}
						: null,
				},
			inspection.pending &&
				inspection.check.canCancel && {
					label: "Inspection",
					button: "Stop the check",
					run: view.guard(inspection.check.cancel),
				},
			...(canImport() && item.installed === true && view.manage
				? [
						looksAfter && {
							label: "Experimental import",
							button: "Manage " + item.name,
							short: "Manage",
							run: view.guard(() => view.manage(item.id)),
							primary: true,
						},
						changeable(item) &&
							!certain(item, view) && {
								label: "Experimental import",
								button: change(item, version).button,
								short: change(item, version).short,
								run: view.guard(() => reviewImport(item, version, view)),
								primary: newer,
								disabled: importBlocked(item, version, view),
							},
						...cancelPiece("Experimental import", "Cancel update", job, view),
						...(job ? progress(job) : []),
					]
				: canImport()
					? [
							!(certain(item, view) && !(job && job.state.pending)) && {
								label: "Experimental import",
								button: "Review experimental import",
								short: "Import",
								run: view.guard(() => reviewImport(item, version, view)),
								/* What will probably not work is not the thing to press first. */
								primary: !["tried", "later", "held", "never"].includes(object(expected(item, view)).status),
								disabled: importBlocked(item, version, view),
							},
							...cancelPiece("Experimental import", "Cancel import", job, view),
							...(job ? progress(job) : []),
						]
					: []),
			...versionInfo(version),
			...copy(
				"Versions",
				item.versions_truncated === true && "The catalog contains more versions than are shown here.",
			),
			...copy("Inspection", "The check downloads only the chosen package and reads it. No plugin code runs."),
			...copy(
				"Inspection",
				version.inspectable === false && "No supported package link is available for this version.",
				"warn",
			),
			...(inspection.pending ? checking(inspection.check.progress) : []),
			...copy("Inspection", !inspection.result && inspection.large, "ask"),
			...copy("Inspection", inspection.stopped && STOPPED),
			...copy("Inspection", inspection.error && ["Inspection failed.", inspection.error], "bad"),
			...(inspection.result ? inspectionReport(inspection.result, expected(item, view)) : []),
			...copy(
				"Experimental import",
				version.inspectable !== false && !view.data.offline && object(why(item, view)).copy,
			),
			...copy("Experimental import", certain(item, view) && refusal(expected(item, view)), "warn"),
			...copy("Inspection", view.data.offline && "Refresh this catalog before inspecting an archive.", "warn"),
		].filter(Boolean);
	};

	const page = {
		store: STORE,
		jobKey,
		why,
		state(item, view) {
			const { state } = object(storeJob.latest(STORE, item.id, item.installed === true));
			return [
				state && state.pending && { copy: "Importing…", tone: "up" },
				state &&
					state.error &&
					(state.unknown
						? { copy: "Not confirmed", tone: "ask" }
						: { copy: item.installed === true ? "Not updated" : "Not installed", tone: "bad" }),
				changeable(item) && item.update_available === true && { copy: "Update", tone: "ask" },
				item.installed === true && { copy: "Installed", tone: "good" },
			];
		},
		title: "Decky Store",
		noun: "plugins",
		kind: "Decky plugin",
		maker: "Decky plugin",
		source: SOURCES.includes(remembered) ? remembered : SOURCES[0],
		sources: [
			{ id: "decky_stable", label: "Decky Store", about: "Decky's own list" },
			{
				id: "decky_testing",
				label: "Decky Store Testing",
				short: "Testing",
				about: "Unfinished ones too. Needs developer mode.",
			},
		],
		sourceList: "decky_sources",
		remember: source =>
			storage(store => {
				store.fyDeckyCatalogSource = source;
			}),
		accept: () => true,
		/* Left out until the person asks for everything: what the Frame cannot do, and what Framey cannot bring in at all.
		   Whatever waits for Framey is listed with its reason. A test in the headset counts more than what was read. */
		hides: (item, view) =>
			canImport() && item.installed !== true && !tested(item).label && object(expected(item, view)).out === true,
		/* What works stands first, then what may, and last what will not. */
		rank(item, view) {
			const test = tested(item);
			if (test.label) return { Tested: 0, Partly: 1 }[test.short] ?? 7;
			if (!canImport()) return 0;
			if (evidence(item, view).wrongChip) return 6;
			const known = expected(item, view);
			return known ? { should: 2, tried: 3, later: 5, held: 5, never: 7 }[known.status] : 4;
		},
		showsAll: storage(store => store.fyDeckyShows) === "all",
		rememberAll: all =>
			storage(store => {
				store.fyDeckyShows = all ? "all" : "";
			}),
		/* After a change, which version is here is read again. */
		get readsAgain() {
			return changed;
		},
		about,
		compat,
		card,
		details,
		/* Runs before the other parts of the details screen, so they all describe the same version. */
		lead(item, view) {
			pickUp(item, view);
			selectedVersion(item, view);
			return [];
		},
		opened(item) {
			const job = storeJob.latest(STORE, item.id, item.installed === true),
				check = !(job && job.state.pending) && checkOf(item);
			started = check ? check.version : job ? text(job.record.version, 512) : "";
			inspection = blank("");
		},
		notice(item, view) {
			const job = jobFor(item, view);
			if (inspection.pending) return { busy: true, ...inspection.check.progress };
			if (job && job.state.pending) return { busy: true, ...job.progress };
			if (inspection.error) return { copy: "The check did not finish.", tone: "bad" };
			if (inspection.stopped) return { copy: STOPPED, tone: "soft" };
			if (inspection.large && !inspection.result) return { copy: inspection.large, tone: "ask" };
			if (job && job.state.note) return { copy: job.state.note, tone: "soft" };
			if (job) return job.state.error ? wrong(job) : { copy: done(job), tone: "good" };
			return null;
		},
		trouble(item, view) {
			if (view.detailError) return null;
			if (inspection.error) return { message: inspection.error, code: inspection.code };
			const job = jobFor(item, view);
			return job && job.state.error ? { message: job.state.error, code: job.state.code } : null;
		},
		reportAbout(item, view) {
			const version = item && onDetails(item, view) && chosen(item);
			return {
				version: version ? version.name : "",
				source: item ? item._catalogSource : view.data.form.source,
			};
		},
	};

	if (frameyDeckyStoreOwner.active) frameyDeckyStoreOwner.active.dispose();
	const handle = context.storeView.open(page, context);
	const owner = {
		dispose() {
			handle.dispose();
			if (frameyDeckyStoreOwner.active === owner) frameyDeckyStoreOwner.active = null;
		},
	};
	frameyDeckyStoreOwner.active = owner;
	return Object.freeze({ dispose: owner.dispose, leave: owner.dispose });
}
