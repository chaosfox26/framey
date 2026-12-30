/* What a person may expect of a Decky plugin on this headset, as the lines of its card and its details. */
function createFrameyDeckyExpect({ storeView, check, report, canImport }) {
	const { text, object, tested } = storeView;
	const { chosen, evidence, latest, onDetails } = check;
	const OTHER_CHIP = "Includes a program built for Intel/AMD processors; your headset needs an ARM64 build.";
	/* The note stands first, because the window makes room by leaving out the lines that come after it. */
	const noteFor = (item, view) => {
		const version = (onDetails(item, view) && chosen(item)) || latest(item);
		if (!version) return "";
		return [frameyDeckyRight(version.hash) && "Needs administrator rights", frameyDeckyNote(version.hash)]
			.filter(Boolean)
			.join(". ");
	};
	const NOT_YET = "Framey cannot run such plugins yet";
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
		const version = onDetails(item, view) ? chosen(item) || latest(item) : latest(item),
			right = frameyDeckyRight(version ? version.hash : item.hash),
			result = object(evidence(item, view).result),
			some = (list, matters) => Array.isArray(list) && list.some(matters),
			tags = (Array.isArray(item.tags) ? item.tags : []).map(tag => text(tag, 40).toLowerCase()),
			step =
				result.root_required === true || (result.root_required !== false && tags.includes("root"))
					? "4"
					: some(result.flags, flag => !FRAMEY_DECKY_HARMLESS.includes(flag)) || result.has_frontend === false
						? "1"
						: result.steam_door === true
							? "D"
							: "";
		if (step && !FRAMEY_DECKY_BUILT.includes(step) && !(step === "4" && right)) return FRAMEY_DECKY_STEPS[step];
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
				warns: !!note,
				lines: [
					...noted,
					["good", now ? "Version " + now + " is on this headset" : "It is on this headset"],
					...(less ? [["ask", less]] : []),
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
					? noted[0] || ["ask", "Only parts of Decky are supported"]
					: ["bad", "Made for Decky, and Decky plugins are turned off"],
				chip,
				verified ? ["good", "A test in VR has been recorded"] : test.line,
			],
		});
	};
	return Object.freeze({ card, certain, compat, expected, newerDoesNot, refusal });
}
