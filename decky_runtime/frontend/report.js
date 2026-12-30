/* What a look inside a package found, written out, and the sentences about Decky plugins in general. It keeps nothing. */
function createFrameyDeckyReport({ storeView, canImport }) {
	const { copy, text, object } = storeView;
	const LIMIT =
		"Framey supports parts of Decky, so some of what a plugin does may not work. Only a plugin that was installed here can be updated here.";
	const INDEPENDENT = "Framey is independent and is not affiliated with or endorsed by Decky Loader.";
	const SUPPORT = "Report Framey issues to Framey, not Decky or plugin authors.";
	const NEEDS_PORT = "Built for Decky’s interface; it needs a Framey version before it can run here.";
	const about = () =>
		"Decky plugins were not made for Framey, so results vary. " +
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
						? "Original frontend targets Decky’s interface and loader APIs; nobody confirmed that all of it works here."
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
					? "Made for Decky's own loader. Nobody confirmed that all of it works here."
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
						canImport() ? "present; made for Decky, not confirmed here" : "present; Decky UI requires a Framey port",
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
	return Object.freeze({ LIMIT, NEEDS_PORT, about, inspectionReport, versionInfo });
}
