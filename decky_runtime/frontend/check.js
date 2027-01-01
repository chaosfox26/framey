/* Which version of a Decky plugin is looked at, and the check of its package. Only this file changes either. */
function createFrameyDeckyCheck({ storeView }) {
	const { text, object, job: storeJob } = storeView;
	const list = value => (Array.isArray(value) ? value : []);
	const inspections = new Map();
	const blank = version => ({ version, pending: false, error: "", code: "", result: null });
	const failure = reply => ({
		message: text(object(reply).error) || text(object(reply).message) || "No response was received.",
		code: text(object(reply).code, 80),
	});
	let inspection = blank(""),
		/* The version whose import was started last for the plugin on screen. */
		started = "";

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
	const inspectionKey = (item, version, view) => [view.data.identity(item), version.identity, version.hash].join("\n");
	const choose = (item, version, view) => {
		const key = inspectionKey(item, version, view),
			check = !inspections.has(key) && checkOf(item);
		inspection = inspections.get(key) || blank(version.identity);
		if (check && check.version === version.identity) attend(item, version, view, check);
	};
	/* Framey's Store page calls somebody's own list "custom". The service has another name for one of Decky's kind. */
	const theirs = arg => (object(arg).source === "custom" ? { ...arg, source: "decky_custom" } : arg);
	/* The check of this plugin that this window started last. It outlives the page, so a page opened again finds it. */
	const checkOf = item => storeJob.checked(theirs({ source: item._catalogSource }).source, item.id);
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
			/* Its programs for PCs are replaced, or stay off, and Framey lets the plugin in. */
			brings = object(result.programs),
			settled = brings.why === "" && list(brings.words).length > 0,
			mixed = result.architecture === "mixed" || (x86 && arm);
		return {
			result,
			arm,
			mixed,
			settled:
				settled &&
				(!list(brings.needs).length
					? "Its parts for PCs stay off here"
					: list(brings.needs).some(need => object(need).games)
						? "Framey fetches its files for PC games"
						: "Framey fetches its program for this headset"),
			wrongChip: !settled && !mixed && !arm && (x86 || result.architecture_status === "incompatible"),
		};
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
			theirs(view.data.sourceArgs(item)),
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
	/* Another plugin came on screen. */
	const begin = version => {
		started = version;
		inspection = blank("");
	};
	return Object.freeze({
		now: () => inspection,
		begin,
		checkOf,
		choose,
		chosen,
		evidence,
		inspect,
		inspectBlocked,
		latest,
		onDetails,
		pickUp,
		selectedVersion,
		theirs,
		versions,
	});
}
