const FRAMEY_DECKY_EXPECT = {
	should: { tone: "good", label: "Should work on this headset", short: "Should work" },
	tried: { tone: "ask", label: "Opened in our test room", short: "Opened once" },
	later: { tone: "ask", label: "Not ready for Framey yet", short: "Not yet" },
	held: { tone: "ask", label: "Not offered yet", short: "Not yet" },
	never: { tone: "bad", label: "Won't work on this headset", short: "Won't work" },
};
const FRAMEY_DECKY_JUDGED = "Judged by reading it. Nobody has run it here";
/* The same for a package that came as a file or by a link: {tone, label, lines}, or nothing when nobody has read it and it
   shows none of the signs either. lacks: the steps that decky_runtime/importer.py saw signs of. */
function frameyDeckyFile({ hash, name, lacks }) {
	const known = frameyDeckyExpected(hash, name);
	if (known) {
		const { tone, label } = FRAMEY_DECKY_EXPECT[known.status];
		const [fact, ...facts] = frameyDeckyFacts(hash); // First, because a small window drops what stands last.
		const lines = [fact, ...known.reasons, ...facts, known.basis || FRAMEY_DECKY_JUDGED].filter(Boolean);
		return { tone, label, lines };
	}
	const missing = lacks.filter(step => FRAMEY_DECKY_STEPS[step] && !FRAMEY_DECKY_BUILT.includes(step));
	if (!missing.length) return null;
	return { tone: "ask", label: "Some features may not work", lines: missing.map(step => FRAMEY_DECKY_STEPS[step]) };
}
/* What a person may expect of a Decky plugin on this headset, as the lines of its card and its details. */
function createFrameyDeckyExpect({ storeView, check, report, canImport }) {
	const { text, object, tested } = storeView;
	const { chosen, evidence, latest, onDetails } = check;
	const list = value => (Array.isArray(value) ? value : []);
	const OTHER_CHIP = "Includes a program built for Intel/AMD processors; your headset needs an ARM64 build.";
	/* Decky's ordinary list is the one whose plugins were read, and the one that the part for these rights knows. */
	const ordinary = item => item._catalogSource === "decky_stable";
	const RIGHTS_ELSEWHERE =
		"It asks for administrator rights. Framey can give those only to plugins from Decky's ordinary list";
	const RIGHTS =
		"It has a switch for administrator rights, off at first. With it on, the plugin can do everything on this headset";
	const tagged = (item, word) => list(item.tags).some(tag => text(tag, 40).toLowerCase() === word);
	/* Its package says it. Until somebody has looked inside, what was read here counts, and at last the store's tag. */
	const asks = (item, version, view) => {
		const seen = object(evidence(item, view).result).root_required,
			known = frameyDeckyAsks(version.hash);
		return typeof seen === "boolean" ? seen : typeof known === "boolean" ? known : tagged(item, "root");
	};
	/* Said before the install. A plugin that cannot be installed has no switch either. */
	const rightsOf = (item, version, view) =>
		asks(item, version, view) && !object(expected(item, view)).refused
			? ordinary(item)
				? RIGHTS
				: RIGHTS_ELSEWHERE
			: "";
	/* The note stands first, because the window makes room by leaving out the lines that come after it. */
	const notesFor = (item, view) => {
		const version = (onDetails(item, view) && chosen(item)) || latest(item);
		return version ? [frameyDeckyNote(version.hash), rightsOf(item, version, view)].filter(Boolean) : [];
	};
	/* What stays so whatever Framey learns, by package too. */
	const factsFor = (item, view) => {
		const version = (onDetails(item, view) && chosen(item)) || latest(item);
		return version ? frameyDeckyFacts(version.hash) : [];
	};
	const NOT_YET = "Framey cannot run such plugins yet";
	const ASKABLE = [...FRAMEY_DECKY_ASKABLE].map(step => FRAMEY_DECKY_STEPS[step]);
	/* What reading the newest package told, or the chosen one on the details page. */
	const expected = (item, view) => {
		const version = onDetails(item, view) ? chosen(item) || latest(item) : latest(item);
		const known = frameyDeckyExpected(ordinary(item) ? (version ? version.hash : item.hash) : "", item.name),
			rights = !known && refused(item, view);
		return rights
			? { status: "later", reasons: [rights], basis: NOT_YET, refused: true, out: !ASKABLE.includes(rights) }
			: known;
	};
	/* What the importer refuses in a package nobody has read. */
	const refused = (item, view) => {
		const result = object(evidence(item, view).result),
			strange = flag => flag !== "root" && !FRAMEY_DECKY_HARMLESS.includes(flag),
			step =
				list(result.flags).some(strange) || result.has_frontend === false ? "1" : result.steam_door === true ? "D" : "";
		if (step && !frameyDeckyBuilt(step)) return FRAMEY_DECKY_STEPS[step];
		return text(object(result.programs).why, 300);
	};
	/* Whoever has it knows what works, unless the newer version cannot be brought in. */
	const newerDoesNot = (item, view) => {
		const known = item.update_available === true && expected(item, view);
		return known && known.refused && known.reasons[0] ? "The new version: " + known.reasons[0] : "";
	};
	/* An import that would certainly be refused is not offered. */
	const refusal = ({ status, reasons, basis = NOT_YET }) =>
		reasons[0] + { never: ".", held: ". Framey does not offer it yet.", later: ". " + basis + "." }[status];
	const certain = (item, view) => canImport() && object(expected(item, view)).refused === true;
	const compat = (item, view) => {
		const found = evidence(item, view),
			here = onDetails(item, view),
			known = canImport() && expected(item, view),
			version = here && found.result && chosen(item);
		const reason =
			here && check.now().error
				? "The archive inspection failed: " + check.now().error
				: view.data.offline
					? "This catalog may be out of date. Refresh it before inspecting an archive for ARM64 support."
					: found.mixed
						? "This archive contains mixed native architectures. A manual porting review is needed to determine which programs it uses on ARM64."
						: found.arm
							? "ARM64 binaries were found, but running this plugin in Framey has not been verified."
							: "ARM64 compatibility is unverified. The catalog alone cannot confirm support for your headset.";
		return [
			{ copy: canImport() ? "Some features may not work" : "Not compatible", tone: "warn" },
			{
				copy: canImport()
					? "This is the original Decky package. Framey supports parts of Decky, and nobody confirmed all that this plugin does."
					: report.NEEDS_PORT,
				tone: "text",
			},
			...(known
				? [
						{ copy: FRAMEY_DECKY_EXPECT[known.status].label + ".", tone: "text" },
						...[...notesFor(item, view), ...factsFor(item, view)].map(copy => ({ copy, tone: "warn" })),
						...known.reasons,
						(known.basis || FRAMEY_DECKY_JUDGED) + ".",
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
			noted = notesFor(item, view).map(note => ["ask", note]),
			fact = factsFor(item, view)
				.slice(0, 1)
				.map(each => ["ask", each]),
			own = noted.length > 0 && frameyDeckyNote(object((onDetails(item, view) && chosen(item)) || latest(item)).hash),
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
				: found.settled
					? ["ask", found.settled]
					: found.mixed
						? ["ask", "Mixes programs for PC and headset chips"]
						: found.arm
							? ["good", "Its program is made for headset chips"]
							: ["ask", "Doesn't say which chip it is made for"];
		if (item.installed === true) {
			const now = text(item.installed_version, 100),
				less = newerDoesNot(item, view);
			return {
				tone: "good",
				label: "Installed",
				short: "Installed",
				warns: noted.length > 0,
				lines: [
					...noted,
					["good", now ? "Version " + now + " is on this headset" : "It is on this headset"],
					...(less ? [["ask", less]] : []),
					test.line,
				],
			};
		}
		if (test.label) return { ...test, lines: [...noted, ...fact, test.line, ...(found.result ? [chip] : [])] };
		if (known && !verified) {
			/* What limits a plugin that should work is no good news, so it gets no tick. */
			const tone = known.status === "never" ? "bad" : "ask",
				[first, ...others] = known.reasons.map(reason => [tone, reason]),
				/* Its note, the heaviest reason, and its switch: the first two of these are said, and whom it tells what. */
				why = [own && noted[0], first, own ? noted[1] : noted[0], ...others].filter(Boolean).slice(0, 2),
				shown = why.length ? why : [["good", "Nothing missing was found"]];
			if (known.status !== "held") shown.splice(own ? 1 : 0, 0, ...fact);
			return {
				...FRAMEY_DECKY_EXPECT[known.status],
				lines: [...shown, ["ask", known.basis || FRAMEY_DECKY_JUDGED]],
			};
		}
		return Object.assign(said, {
			lines: [
				canImport()
					? noted[0] || ["ask", "Only parts of Decky are supported"]
					: ["bad", "Made for Decky, and Decky plugins are turned off"],
				chip,
				verified ? ["good", "A test in VR has been recorded"] : test.line,
			],
		});
	};
	return Object.freeze({ asks, rightsOf, card, certain, compat, expected, newerDoesNot, refusal });
}
