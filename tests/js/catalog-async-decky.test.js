"use strict";
// Decky Store: late, lost and repeated replies, and reports sent from either store.
const { assert, DEFER, settle, boot, t, details, select, startInstall, deckyEntry, deckyDetails, deckyAssessment, deckyBoot, selectDeckyVersion, selectedDeckyVersion, startInspection, run } = require("./catalog-async-fixture.cjs");

t("late Decky details and versions cannot replace a different selected entry", async () => {
	const c = deckyBoot({ catalog_details: DEFER });
	await c.open();
	await c.click("Details: Decky alpha utility");
	const first = c.last("catalog_details");
	await c.click("Back");
	await c.click("Details: Decky beta utility");
	const second = c.last("catalog_details");
	const beta = deckyEntry("decky-2", {
		version: "3.0.0",
		versions: [{ name: "3.0.0", hash: "e".repeat(64), identity: "f".repeat(64) }],
	});
	await c.answer(second, deckyDetails(beta));
	await c.answer(
		first,
		deckyDetails(
			deckyEntry("decky-1", {
				description: "Obsolete Decky alpha details",
				versions: [{ name: "9.9.9", hash: "a".repeat(64), identity: "a".repeat(64) }],
			}),
		),
	);
	assert.ok(selectedDeckyVersion(c).includes("3.0.0"));
	assert.ok(!c.text().includes("9.9.9"));
	assert.ok(!c.text().includes("Obsolete Decky alpha details"));
	await c.click("Inspect compatibility");
	assert.deepEqual(c.last("catalog_assess").arg, {
		id: "decky-2",
		source: "decky_stable",
		identity: beta.identity,
		version_identity: "f".repeat(64),
		confirm: true,
	});
});

t("late Decky details and versions cannot cross a catalog source change", async () => {
	const c = deckyBoot({ catalog_details: DEFER });
	await c.open();
	await c.click("Details: Decky alpha utility");
	const stable = c.last("catalog_details");
	await c.click("Back");
	await c.click("Filters");
	await select(c, "Source", "decky_testing");
	await c.click("Details: Decky alpha utility");
	const testing = c.last("catalog_details");
	assert.equal(stable.arg.source, "decky_stable");
	assert.equal(testing.arg.source, "decky_testing");
	const current = deckyEntry("decky-1", {
		identity: "e".repeat(64),
		version: "3.0.0",
		versions: [{ name: "3.0.0", hash: "e".repeat(64), identity: "f".repeat(64) }],
	});
	await c.answer(testing, deckyDetails(current, "decky_testing"));
	await c.answer(stable, deckyDetails(deckyEntry("decky-1", { description: "Obsolete stable Decky metadata" })));
	assert.ok(selectedDeckyVersion(c).includes("3.0.0"));
	assert.ok(!c.text().includes("Obsolete stable Decky metadata"));
	await c.click("Inspect compatibility");
	assert.deepEqual(c.last("catalog_assess").arg, {
		id: "decky-1",
		source: "decky_testing",
		identity: "e".repeat(64),
		version_identity: "f".repeat(64),
		confirm: true,
	});
});

t("repeated inspection clicks send one assessment while the archive is pending", async () => {
	const c = deckyBoot();
	await c.open();
	await c.click("Details: Decky alpha utility");
	await selectDeckyVersion(c, "1.0.0");
	const inspect = c.find("Inspect compatibility");
	inspect.click();
	inspect.click();
	await settle();
	inspect.click();
	await settle();
	assert.equal(c.sent("catalog_assess").length, 1);
	assert.equal(c.last("catalog_assess").arg.version_identity, "d".repeat(64));
	assert.ok(c.text().includes("Checking the package"));
	await c.answer(c.last("catalog_assess"), { error: "Example archive unavailable", code: "network" });
	assert.equal(c.find("Inspect compatibility").getAttribute("aria-disabled"), "false");
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
});

t("failed and rejected inspections retry the same selected version and source", async () => {
	const c = deckyBoot();
	await c.open();
	await c.click("Filters");
	await select(c, "Source", "decky_testing");
	await c.click("Details: Decky alpha utility");
	await selectDeckyVersion(c, "1.0.0");
	await c.click("Inspect compatibility");
	const first = c.last("catalog_assess");
	assert.equal(first.arg.source, "decky_testing");
	assert.equal(first.arg.version_identity, "d".repeat(64));
	await c.answer(first, { error: "Example inspection failed", code: "archive" });
	assert.ok(c.text().includes("Example inspection failed"));
	assert.ok(c.text().includes("ARM64: Not checked"));
	assert.ok(!c.text().includes("Archive SHA-256 verified"));
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
	c.rejectNext("catalog_assess", new Error("Example inspection rejection"));
	await c.click("Inspect compatibility");
	assert.ok(c.text().includes("Example inspection rejection"));
	assert.ok(c.text().includes("ARM64: Not checked"));
	assert.ok(!c.text().includes("Archive SHA-256 verified"));
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
	await c.click("Inspect compatibility");
	const retry = c.last("catalog_assess");
	assert.notEqual(retry.id, first.id);
	assert.deepEqual(retry.arg, first.arg);
	await c.answer(retry, deckyAssessment("decky-1", { version: "1.0.0", hash: "b".repeat(64) }));
	assert.ok(c.text().includes("Archive inspection"));
	assert.ok(c.text().includes("Archive SHA-256 verified"));
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
	assert.ok(!c.text().includes("Example inspection rejection"));
	assert.equal(c.sent("catalog_install").length, 0);
});

t("a late archive inspection cannot repaint another entry's details", async () => {
	const c = deckyBoot();
	await c.open();
	await startInspection(c);
	const pending = c.last("catalog_assess");
	await c.click("Back");
	await c.click("Details: Decky beta utility");
	const current = c.text();
	const result = deckyAssessment();
	result.assessment.reasons = ["Obsolete alpha archive assessment"];
	await c.answer(pending, result);
	assert.equal(c.text(), current);
	assert.ok(!c.text().includes("Obsolete alpha archive assessment"));
	assert.equal(c.sent("catalog_install").length, 0);
});

t("pending archive inspections stay bound to their original Decky source", async () => {
	const c = deckyBoot();
	await c.open();
	await startInspection(c);
	const stable = c.last("catalog_assess");
	await c.click("Back");
	await c.click("Filters");
	await select(c, "Source", "decky_testing");
	await c.click("Details: Decky alpha utility");
	await c.click("Inspect compatibility");
	const testing = c.last("catalog_assess");
	assert.notEqual(testing.id, stable.id);
	assert.equal(stable.arg.source, "decky_stable");
	assert.equal(testing.arg.source, "decky_testing");
	const oldResult = deckyAssessment();
	oldResult.assessment.reasons = ["Obsolete stable archive assessment"];
	await c.answer(stable, oldResult);
	assert.ok(c.text().includes("Checking the package"));
	assert.ok(!c.text().includes("Obsolete stable archive assessment"));
	const currentResult = deckyAssessment();
	currentResult.assessment.reasons = ["Current testing archive assessment"];
	await c.answer(testing, currentResult);
	assert.ok(c.text().includes("Current testing archive assessment"));
	assert.ok(!c.text().includes("Obsolete stable archive assessment"));
});

t("leaving read-only archive inspection never reports an install or invented cancellation", async () => {
	const c = deckyBoot();
	await c.open();
	await startInspection(c);
	const pending = c.last("catalog_assess");
	await c.away();
	const destination = c.text();
	await c.answer(pending, deckyAssessment());
	assert.equal(c.text(), destination);
	assert.ok(!/cancelled|canceled|Installation complete/i.test(c.body()));
	assert.equal(c.sent("catalog_install").length, 0);
	assert.ok(!c.calls.some(call => /cancel|^install$|^add$/.test(call.method)));
});

t("generic operation progress cannot be confused with a pending archive inspection", async () => {
	const c = deckyBoot();
	await c.open();
	await startInspection(c);
	await c.progress({
		id: "decky-1",
		job: "unrelated-operation",
		stage: "install",
		label: "Unrelated Decky installation",
		state: "ok",
	});
	await c.progress({ id: "decky-1", stage: "inspect", label: "Uncorrelated archive progress" });
	assert.ok(c.text().includes("Checking the package"));
	assert.ok(!c.text().includes("Unrelated Decky installation"));
	assert.ok(!c.text().includes("Uncorrelated archive progress"));
	assert.equal(c.sent("catalog_install").length, 0);
});

t("full disposal ignores a pending Decky archive assessment", async () => {
	const c = deckyBoot();
	await c.open();
	await startInspection(c);
	const pending = c.last("catalog_assess");
	const oldBox = c.box();
	const before = oldBox.__catalogReal.textContent;
	c.K.dispose();
	const result = deckyAssessment();
	result.assessment.reasons = ["Disposed archive assessment"];
	await c.answer(pending, result);
	assert.equal(oldBox.onkeydown, null);
	assert.equal(oldBox.__catalogReal.textContent, before);
	assert.ok(!c.body().includes("Disposed archive assessment"));
	assert.equal(c.sent("catalog_install").length, 0);
});

t("changing the selected version invalidates the pending archive assessment", async () => {
	const c = deckyBoot();
	await c.open();
	await startInspection(c);
	const currentVersion = c.last("catalog_assess");
	await selectDeckyVersion(c, "1.0.0");
	assert.ok(!c.text().includes("Checking the package"));
	await c.click("Inspect compatibility");
	const olderVersion = c.last("catalog_assess");
	assert.equal(currentVersion.arg.version_identity, "c".repeat(64));
	assert.equal(olderVersion.arg.version_identity, "d".repeat(64));
	const obsolete = deckyAssessment();
	obsolete.assessment.reasons = ["Obsolete version assessment"];
	await c.answer(currentVersion, obsolete);
	assert.ok(c.text().includes("Checking the package"));
	assert.ok(!c.text().includes("Obsolete version assessment"));
	const current = deckyAssessment("decky-1", { version: "1.0.0", hash: "b".repeat(64) });
	current.assessment.reasons = ["Selected older version assessment"];
	await c.answer(olderVersion, current);
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
	assert.ok(c.text().includes("Selected older version assessment"));
	assert.ok(!c.text().includes("Obsolete version assessment"));
});

t("inspection results with the wrong entry, version or hash remain unconfirmed and retryable", async () => {
	for (const changed of [{ id: "decky-2" }, { version: "9.0.0" }, { hash: "f".repeat(64) }]) {
		const c = deckyBoot();
		await c.open();
		await startInspection(c);
		const result = deckyAssessment("decky-1", changed);
		result.assessment.reasons = ["Unconfirmed assessment content"];
		await c.answer(c.last("catalog_assess"), result);
		assert.ok(c.text().includes("Inspection failed"));
		assert.ok(c.text().includes("could not be confirmed"));
		assert.ok(!c.text().includes("Unconfirmed assessment content"));
		assert.ok(!c.text().includes("Archive SHA-256 verified"));
		assert.equal(c.find("Inspect compatibility").getAttribute("aria-disabled"), "false");
		assert.equal(c.sent("catalog_install").length, 0);
	}
});

t("a stale Decky inspection cannot repaint native Store or change either page's source", async () => {
	const c = deckyBoot();
	await c.open();
	await c.click("Filters");
	await select(c, "Source", "decky_testing");
	await startInspection(c);
	const pending = c.last("catalog_assess");
	assert.equal(pending.arg.source, "decky_testing");
	assert.equal(c.sent("catalog_sources").filter(call => call.arg && call.arg.source).length, 0);
	await c.openNative();
	assert.equal(c.last("catalog_list").arg.source, "stable");
	assert.ok(c.has("Details: Alpha utility"));
	const native = c.text();
	const result = deckyAssessment();
	result.assessment.reasons = ["Obsolete Decky archive result"];
	await c.answer(pending, result);
	assert.equal(c.text(), native);
	assert.ok(!c.text().includes("Obsolete Decky archive result"));
	await c.open();
	assert.equal(c.last("catalog_list").arg.source, "decky_testing");
	await c.click("Filters");
	const deckySelect = c.box().querySelector('select[aria-label="Source"]');
	assert.equal(deckySelect.value, "decky_testing");
	assert.deepEqual([...deckySelect.options].map(option => option.value).sort(), ["decky_stable", "decky_testing"]);
	await c.openNative();
	assert.equal(c.last("catalog_list").arg.source, "stable");
	await c.click("Filters");
	const nativeSelect = c.box().querySelector('select[aria-label="Source"]');
	assert.equal(nativeSelect.value, "stable");
	assert.deepEqual([...nativeSelect.options].map(option => option.value).sort(), ["custom", "stable", "testing"]);
	assert.equal(c.sent("catalog_sources").filter(call => call.arg && call.arg.source).length, 0);
});

t("a failed reinspection clears the prior archive finding and explains why ARM64 is not checked", async () => {
	const c = deckyBoot();
	await c.open();
	await startInspection(c);
	const verified = deckyAssessment();
	verified.assessment.architecture = "x86_64";
	verified.assessment.reasons = ["Previous verified native finding"];
	await c.answer(c.last("catalog_assess"), verified);
	assert.ok(c.text().includes("Previous verified native finding"));
	assert.ok(c.text().includes("Needs an ARM64 build"));
	await c.click("Inspect compatibility");
	await c.answer(c.last("catalog_assess"), { error: "Example archive could not be downloaded", code: "network" });
	assert.ok(c.text().includes("Inspection failed"));
	assert.ok(c.text().includes("Example archive could not be downloaded"));
	assert.ok(c.text().includes("ARM64: Not checked"));
	assert.ok(!c.text().includes("Previous verified native finding"));
	assert.ok(!c.text().includes("Needs an ARM64 build"));
	assert.ok(!c.text().includes("Archive SHA-256 verified"));
	assert.equal(c.sent("catalog_install").length, 0);
});

t("Back to browse cannot resurrect an old x86 finding after latest reinspection fails", async () => {
	const c = deckyBoot();
	await c.open();
	await startInspection(c);
	const verified = deckyAssessment();
	verified.assessment.architecture = "x86_64";
	verified.assessment.reasons = ["Old latest-version architecture finding"];
	await c.answer(c.last("catalog_assess"), verified);
	assert.ok(c.text().includes("Needs an ARM64 build"));
	await c.click("Inspect compatibility");
	await c.answer(c.last("catalog_assess"), { error: "Latest archive inspection failed", code: "network" });
	assert.ok(c.text().includes("Latest archive inspection failed"));
	assert.ok(c.text().includes("ARM64: Not checked"));
	await c.click("Back");
	const row = { textContent: c.text() };
	assert.ok(row.textContent.includes("ARM64: Not checked"));
	assert.ok(!row.textContent.includes("Needs an ARM64 build"));
	assert.ok(!row.textContent.includes("Old latest-version architecture finding"));
});

t("returning to a version whose inspection is pending cannot start a duplicate archive download", async () => {
	const c = deckyBoot();
	await c.open();
	await c.click("Details: Decky alpha utility");
	await selectDeckyVersion(c, "1.0.0");
	await c.click("Inspect compatibility");
	const pending = c.last("catalog_assess");
	assert.equal(pending.arg.version_identity, "d".repeat(64));
	await selectDeckyVersion(c, "2.0.0");
	assert.ok(!c.text().includes("Checking the package"));
	await selectDeckyVersion(c, "1.0.0");
	assert.ok(c.text().includes("Checking the package"));
	await c.click("Inspect compatibility");
	await c.click("Inspect compatibility");
	assert.equal(c.sent("catalog_assess").length, 1);
	const result = deckyAssessment("decky-1", { version: "1.0.0", hash: "b".repeat(64) });
	result.assessment.reasons = ["Original pending version inspection completed"];
	await c.answer(pending, result);
	assert.ok(c.text().includes("Original pending version inspection completed"));
	assert.ok(!c.text().includes("Checking the package"));
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
	assert.equal(c.sent("catalog_assess").length, 1);
});

t("focused Inspect stays near the inspection controls while pending and after completion", async () => {
	const c = deckyBoot();
	await c.open();
	await c.click("Details: Decky alpha utility");
	const inspect = c.find("Inspect compatibility");
	inspect.focus();
	assert.strictEqual(c.d.activeElement, inspect);
	const scroller = c.box().parentElement;
	scroller.scrollTop = 280;
	await c.click("Inspect compatibility");
	const pendingFocus = c.d.activeElement;
	assert.ok(c.box().contains(pendingFocus));
	assert.ok(
		["Version", "Inspect compatibility"].includes(pendingFocus.getAttribute("aria-label")) ||
			(/Checking the package/.test(pendingFocus.textContent) && pendingFocus !== c.box()),
	);
	assert.notStrictEqual(pendingFocus, c.find("Back"));
	assert.equal(scroller.scrollTop, 280);
	const result = deckyAssessment();
	result.assessment.reasons = ["Focused inspection report"];
	await c.answer(c.last("catalog_assess"), result);
	const completedFocus = c.d.activeElement;
	assert.ok(c.box().contains(completedFocus));
	assert.ok(
		["Version", "Inspect compatibility"].includes(completedFocus.getAttribute("aria-label")) ||
			(/Archive inspection/.test(completedFocus.textContent) && completedFocus !== c.box()),
	);
	assert.notStrictEqual(completedFocus, c.find("Back"));
	assert.equal(scroller.scrollTop, 280);
	assert.ok(c.text().includes("Focused inspection report"));
});

t("reopening cached latest-version inspection keeps the top verdict consistent with its verified report", async () => {
	const c = deckyBoot();
	await c.open();
	await startInspection(c);
	const verified = deckyAssessment();
	verified.assessment.architecture = "x86_64";
	verified.assessment.reasons = ["Cached selected-package x86 finding"];
	await c.answer(c.last("catalog_assess"), verified);
	await c.click("Back");
	await c.click("Details: Decky alpha utility");
	assert.equal(c.sent("catalog_assess").length, 1);
	assert.ok(selectedDeckyVersion(c).includes("2.0.0"));
	const text = c.text();
	const top = text.slice(0, text.indexOf("Description"));
	const report = text.slice(text.indexOf("Archive inspection"));
	assert.ok(top.includes("Needs an ARM64 build"));
	assert.ok(top.includes("Version 2.0.0 · SHA-256"));
	assert.ok(top.includes("a".repeat(12)));
	assert.ok(!top.includes("ARM64: Not checked"));
	assert.ok(report.includes("x86-64 native binaries were found"));
	assert.ok(report.includes("Archive SHA-256 verified"));
	assert.ok(report.includes("Cached selected-package x86 finding"));
});

t(
	"ArrowUp and ArrowLeft move from focused pending Inspect to Version without scrolling or another request",
	async () => {
		const c = deckyBoot();
		await c.open();
		await c.click("Details: Decky alpha utility");
		c.find("Inspect compatibility").focus();
		await c.click("Inspect compatibility");
		const pending = c.find("Inspect compatibility");
		const choice = c.box().querySelectorAll('select[aria-label="Version"]')[0];
		assert.strictEqual(c.d.activeElement, pending);
		assert.equal(pending.getAttribute("aria-disabled"), "true");
		const focusOptions = [];
		const focus = choice.focus;
		choice.focus = function (options) {
			focusOptions.push(options);
			return focus.call(this, options);
		};
		const scroller = c.box().parentElement;
		scroller.scrollTop = 280;
		for (const key of ["ArrowUp", "ArrowLeft"]) {
			pending.focus();
			const event = new c.w.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true });
			pending.dispatchEvent(event);
			await settle();
			assert.ok(event.defaultPrevented);
			assert.strictEqual(c.d.activeElement, choice);
			assert.equal(focusOptions.at(-1).preventScroll, true);
			assert.equal(scroller.scrollTop, 280);
			assert.equal(c.sent("catalog_assess").length, 1);
			assert.ok(c.text().includes("Checking the package"));
		}
		pending.click();
		await settle();
		assert.equal(c.sent("catalog_assess").length, 1);
		assert.equal(c.sent("catalog_install").length, 0);
		assert.ok(!c.calls.some(call => /cancel/.test(call.method)));
	},
);

const deferredPreview = () => {
	let resolve, reject;
	const promise = new Promise((done, fail) => {
		resolve = done;
		reject = fail;
	});
	return { promise, resolve, reject };
};
const reportShape = context => {
	assert.deepEqual(Object.keys(context).sort(), ["code", "error", "plugin"]);
	assert.deepEqual(Object.keys(context.plugin).sort(), ["name", "source", "version"]);
	assert.equal(typeof context.error, "string");
	assert.equal(typeof context.code, "string");
};

t("report preview starts only on a click and ignores duplicate clicks until manual preview close", async () => {
	const c = deckyBoot();
	const preview = deferredPreview();
	const reports = [];
	c.K.report = context => {
		reports.push(JSON.parse(JSON.stringify(context)));
		return preview.promise;
	};
	await c.open();
	await c.click("Details: Decky alpha utility");
	await selectDeckyVersion(c, "1.0.0");
	assert.equal(reports.length, 0);
	const transportBefore = c.calls.length;
	const report = c.find("Report to Framey");
	report.click();
	report.click();
	await settle();
	report.click();
	await settle();
	assert.equal(reports.length, 1);
	reportShape(reports[0]);
	assert.deepEqual(reports[0].plugin, { name: "Decky alpha utility", version: "1.0.0", source: "decky_stable" });
	assert.equal(c.calls.length, transportBefore);
	assert.equal(c.find("Report to Framey").getAttribute("aria-disabled"), "true");
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
	preview.resolve({ closed: true });
	await settle();
	assert.equal(reports.length, 1);
	assert.equal(c.calls.length, transportBefore);
	assert.equal(c.find("Report to Framey").getAttribute("aria-disabled"), "false");
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
	assert.ok(!/issue (?:created|submitted)|report (?:sent|submitted)/i.test(c.text()));
});

t("rejected or throwing report previews are recoverable only through another explicit click", async () => {
	const c = deckyBoot();
	let attempts = 0;
	c.K.report = () => {
		attempts++;
		if (attempts === 1) return Promise.reject(new Error("Example preview rejection"));
		if (attempts === 2) throw new Error("Example preview exception");
		return Promise.resolve({ closed: true });
	};
	await c.open();
	await c.click("Details: Decky alpha utility");
	await selectDeckyVersion(c, "1.0.0");
	await c.click("Report to Framey");
	assert.equal(attempts, 1);
	assert.match(c.text(), /report.{0,80}(?:unavailable|failed|could not)|(?:unavailable|failed).{0,80}report/i);
	assert.equal(c.find("Report to Framey").getAttribute("aria-disabled"), "false");
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
	assert.ok(c.has("Inspect compatibility"));
	await settle();
	assert.equal(attempts, 1);
	await c.click("Report to Framey");
	assert.equal(attempts, 2);
	assert.equal(c.find("Report to Framey").getAttribute("aria-disabled"), "false");
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
	await c.click("Report to Framey");
	assert.equal(attempts, 3);
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
	assert.equal(c.sent("catalog_assess").length, 0);
	assert.equal(c.sent("catalog_install").length, 0);
	assert.ok(!/issue (?:created|submitted)|report (?:sent|submitted)/i.test(c.text()));
});

t("a report captures the current Decky entry, version, source and error rather than a late prior error", async () => {
	const c = deckyBoot();
	const reports = [];
	c.K.report = context => {
		reports.push(JSON.parse(JSON.stringify(context)));
		return Promise.resolve({ closed: true });
	};
	await c.open();
	await startInspection(c);
	const obsolete = c.last("catalog_assess");
	await c.click("Back");
	await c.click("Filters");
	await select(c, "Source", "decky_testing");
	await c.click("Details: Decky beta utility");
	await selectDeckyVersion(c, "1.0.0");
	await c.click("Inspect compatibility");
	const current = c.last("catalog_assess");
	await c.answer(obsolete, { error: "Obsolete alpha archive error", code: "obsolete_archive" });
	await c.answer(current, { error: "Current beta archive is unavailable", code: "current_archive" });
	assert.equal(reports.length, 0);
	await c.click("Report to Framey");
	assert.equal(reports.length, 1);
	reportShape(reports[0]);
	assert.deepEqual(reports[0], {
		plugin: { name: "Decky beta utility", version: "1.0.0", source: "decky_testing" },
		error: "Current beta archive is unavailable",
		code: "current_archive",
	});
	assert.ok(!JSON.stringify(reports[0]).includes("Obsolete"));
	assert.ok(selectedDeckyVersion(c).includes("1.0.0"));
});

t("a native install error report uses the Framey source enum without adding package metadata", async () => {
	const c = boot({ catalog_install: { error: "Example native package error", code: "install_failed" } });
	const reports = [];
	c.K.report = context => {
		reports.push(JSON.parse(JSON.stringify(context)));
		return Promise.resolve({ closed: true });
	};
	await c.open();
	await startInstall(c);
	assert.equal(reports.length, 0);
	await c.click("Report to Framey");
	assert.equal(reports.length, 1);
	reportShape(reports[0]);
	assert.deepEqual(reports[0], {
		plugin: { name: "Alpha utility", version: "1.0.0", source: "framey" },
		error: "Example native package error",
		code: "install_failed",
	});
	assert.ok(c.has("Install Alpha utility"));
});

t("late report-preview completion or failure cannot resurrect a navigated or disposed view", async () => {
	for (const dispose of [false, true])
		for (const rejected of [false, true]) {
			const c = deckyBoot();
			const preview = deferredPreview();
			let attempts = 0;
			c.K.report = () => {
				attempts++;
				return preview.promise;
			};
			await c.open();
			await c.click("Details: Decky alpha utility");
			await c.click("Report to Framey");
			assert.equal(attempts, 1);
			const oldBox = c.box();
			if (dispose) {
				c.K.dispose();
				c.K.dispose();
				await settle();
			} else await c.openNative();
			const current = c.text();
			const oldText = oldBox.textContent;
			if (rejected) preview.reject(new Error("Late obsolete preview failure"));
			else preview.resolve({ closed: true });
			await settle();
			assert.equal(c.text(), current);
			assert.equal(oldBox.textContent, oldText);
			assert.ok(!c.body().includes("Late obsolete preview failure"));
			assert.equal(attempts, 1);
			assert.equal(c.sent("catalog_install").length, 0);
			if (!dispose) assert.ok(c.has("Details: Alpha utility"));
		}
});

run();
