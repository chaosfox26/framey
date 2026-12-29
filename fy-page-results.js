/* The last update result: kept through a reload, and shown until the person has seen it. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || privateApi.results) return;
	const { T, tx, col, row, put, clip, version, recordDiagnostic, reportContext, GREY, GOOD, BAD, WARN, TITLE } =
		privateApi.kit;
	let recentResult = null;
	const keep = v => {
		recentResult = v && v.fullRows ? v : null;
		try {
			if (v) sessionStorage.fyRes = JSON.stringify(v);
			else sessionStorage.removeItem("fyRes");
		} catch (error) {
			recordDiagnostic("core.storage_failed");
		}
	};
	const read = () => {
		if (recentResult) return recentResult;
		let v = null;
		try {
			v = JSON.parse(sessionStorage.fyRes || "null");
		} catch (error) {
			recordDiagnostic("core.storage_failed");
		}
		if (!v || typeof v !== "object" || !Array.isArray(v.rows)) {
			if (v !== null) keep(null);
			return null;
		}
		const rows = v.rows
			.slice(0, 200)
			.filter(r => Array.isArray(r) && typeof r[0] === "string" && typeof r[1] === "string")
			.map(r => [r[0], clip(r[1], 300)]);
		return { good: v.good === true, text: clip(v.text, 300), rows, savedSummary: true };
	};
	const pack = (good, text, rows) => {
		const v = {
			good: !!good,
			text: clip(text, 300),
			rows: rows.slice(0, 32).map(r => [r[0], clip(r[1], 300)]),
		};
		while (v.rows.length && JSON.stringify(v).length > 8000) v.rows.pop();
		return v;
	};
	const GOODSTATE = ["ok", "current", "skipped"];
	const line = x => {
		const n = x.name || x.id;
		return x.state === "ok"
			? ["ok", x.to ? T("m.r_ok", { name: n, to: version(x.to) }) : T("m.r_changed", { name: n })]
			: x.state === "current"
				? ["current", T("m.r_current", { name: n })]
				: x.state === "skipped"
					? ["skipped", T("m.r_skipped", { name: n, reason: x.reason || "" })]
					: ["failed", T("m.r_failed", { name: n, error: x.error || T("c.noanswer") })];
	};
	const batchPack = r => {
		const base = Array.isArray(r.results)
			? r.results
			: r.id
				? [
						{
							id: r.id,
							name: r.name,
							state: r.error ? "failed" : r.current ? "current" : "ok",
							to: r.version || r.to,
							error: r.error,
						},
					]
				: [];
		const extra = (Array.isArray(r.failures) ? r.failures : [])
			.filter(f => f && typeof f === "object" && !base.some(x => x && x.id === f.id))
			.map(f => ({ id: f.id, name: f.name, state: "failed", error: f.error || f.msg || f.reason }));
		const rows = base.concat(extra).filter(x => x && typeof x === "object");
		const bad = rows.filter(x => !GOODSTATE.includes(x.state));
		const ordered = rows.length > 32 ? bad.concat(rows.filter(x => !bad.includes(x))) : rows;
		const okn = typeof r.ok === "number" ? r.ok : rows.filter(x => x.state === "ok").length;
		const failn = typeof r.failed === "number" ? r.failed : bad.length;
		const result = pack(
			!failn && !r.error,
			r.error && !rows.length ? T("c.failed", { msg: r.error }) : T("m.summary", { ok: okn, failed: failn }),
			ordered.map(line),
		);
		Object.defineProperty(result, "fullRows", { value: rows.map(line) });
		Object.defineProperty(result, "fullText", {
			value: r.error && !rows.length ? T("c.failed", { msg: r.error }) : result.text,
		});
		return result;
	};
	const paint = (k, out, v, done) => {
		if (k.bounded)
			return k.show(
				tx(TITLE, T("m.res_title")),
				col(v.good ? GOOD : WARN, k.rows && v.fullText ? v.fullText : v.text, 21, true),
				k.rows && v.savedSummary && col(GREY, "Saved summary. Details from an earlier session may be shortened.", 17),
				row(k.btn(T("c.back"), done)),
				!v.good && k.reportButton(reportContext(null, v.text, "management_batch_failed")),
				...(k.rows && v.fullRows ? v.fullRows : v.rows).map(x =>
					col(x[0] === "ok" ? GOOD : x[0] === "failed" ? BAD : GREY, x[1], 18),
				),
			);
		const back = k.btn(T("c.back"), done);
		put(
			out,
			col(v.good ? GOOD : WARN, v.text, 21, true),
			row(back, !v.good && k.reportButton(reportContext(null, v.text, "management_batch_failed"))),
		);
		back.focus();
		v.rows.forEach(x => put(out, col(x[0] === "ok" ? GOOD : x[0] === "failed" ? BAD : GREY, x[1], 18)));
	};
	privateApi.results = Object.freeze({ keep, read, pack, fromReply: batchPack, paint });
})();
