/*
 * Installs and imports, from the press until the person knows how it ended: asks the service, follows how far it is,
 * can stop it, and keeps what was started, because the service loads the window again after every plugin it adds.
 * Front door: core.storeJob.start(options) gives a job, of() and latest() find one, arrive() picks up an earlier one.
 * check(options) follows a compatibility check in the same way, and checked(source, id) finds it.
 * It draws no page: the open Store page is told through show(). The service sends each step. It is asked again only
 * while following a request whose own answer went to a window that is gone, and never while nobody can see it.
 */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.storeData || core.storeJob) return;
	const { text, object, failure } = core.storeData;
	const CARRY_ON = "You can close Framey. This will carry on.";
	const EARLIER =
		"The last request has finished, so this plugin was added. Its version can be another one than you chose.";
	/* Nothing went wrong: the person stopped it or removed the plugin meanwhile, or has to read something first. */
	const CALM = ["cancelled", "removed", "programs_first"];
	/* No answer in time. The service may well still be busy with it. */
	const NO_ANSWER = /^Framey core did not reply in \d/;
	/* Only these say that the job cannot be stopped any more. Any other failure to cancel can be tried again. */
	const TOO_LATE = ["too_late", "no_job", "cannot_cancel"];
	const SAVED = "fyStoreJob",
		KEEP = 30 * 60000,
		LIMIT = 128,
		ASK_AGAIN = 5000,
		MISSES = 3,
		/* By then the service has loaded the window again, if it is going to. */
		REBUILT = 3000,
		SHOWN = 8000,
		/* 55 seconds each: longer than the service lets a check run. */
		ANSWERS = 12;

	/* What was started last, kept where the next window finds it. */
	const save = record => {
		try {
			if (record) localStorage.setItem(SAVED, JSON.stringify(record));
			else localStorage.removeItem(SAVED);
		} catch (error) {
			if (core.diagnostic) core.diagnostic("core.storage_failed");
		}
	};
	/* Other plugins can write there too, so only words of a sensible length and plain facts are taken. */
	const readable = found => {
		const age = Date.now() - found.at,
			[key, id, name, store] = [
				text(found.key, 8000),
				text(found.id, 200),
				text(found.name, 200),
				text(found.store, 40),
			];
		if (!key || !id || !name || !store || !(age >= 0 && age < KEEP)) return null;
		const { done } = found;
		return {
			key,
			id,
			name,
			store,
			at: found.at,
			version: text(found.version),
			busy: text(found.busy) || "Working…",
			unsure: text(found.unsure) || "The result could not be confirmed.",
			update: found.update === true,
			earlier: found.earlier === true,
			told: found.told === true,
			place: object(found.place),
			done: done
				? {
						...Object.fromEntries(["error", "code", "message", "note"].map(part => [part, text(object(done)[part])])),
						added: object(done).added === true,
						unknown: object(done).unknown === true,
					}
				: null,
		};
	};
	const saved = () => {
		try {
			return readable(object(JSON.parse(localStorage.getItem(SAVED) || "{}")));
		} catch (error) {
			return null;
		}
	};

	const jobs = new Map();
	let screen = null;
	const visible = () => framey.panelOpen !== false;
	/* Questions that wait until somebody looks at a Store page again. */
	const parked = new Set();
	const unpark = () => {
		if (!screen || !visible()) return;
		const waiting = [...parked];
		parked.clear();
		waiting.forEach(ask => ask());
	};

	/* One listener for all running jobs, and none when nothing runs. Without progress an install still works. */
	const running = new Set();
	let stopListening = null;
	const follow = hear => {
		running.add(hear);
		if (stopListening || !core.listen) return;
		try {
			stopListening = core.listen("catalog_progress", event => [...running].forEach(each => each(event)));
		} catch (error) {
			if (core.diagnostic) core.diagnostic("core.event_failed");
		}
	};
	const unfollow = hear => {
		running.delete(hear);
		if (running.size || !stopListening) return;
		stopListening();
		stopListening = null;
	};

	/* For someone who is not looking at that plugin's page. A long reason stays until it is dismissed. */
	const announce = ({ name, update, done }) => {
		const { error, note, message, added, unknown } = done;
		if (unknown)
			return framey.toast(
				core.say(
					"Framey could not confirm that " +
						name +
						(update ? " was updated" : " was installed") +
						". Its page shows what is there.",
				),
				SHOWN,
			);
		const ending = added
				? update
					? " is updated"
					: " is installed"
				: update
					? " was not updated"
					: " was not installed",
			title = name + ending,
			why = error || note || message;
		if (why && why.length > 90 && framey.notify)
			return framey.notify({ title: core.say(title), body: core.say(why), duration: 0 });
		framey.toast(core.say(why ? title + ": " + why : title), SHOWN);
	};
	/* News that no page has told by now. Asks at most once how an install of an earlier window is doing. */
	const later = () =>
		setTimeout(() => {
			const record = window.Framey === framey && saved();
			if (!record) return;
			if (!record.done) return jobs.has(record.key) ? undefined : pickUp(record);
			if (!record.told && !visible()) return;
			save(null);
			if (!record.told) announce(record);
		}, REBUILT);

	const wants = action => (action ? { action } : {});
	/* What the service says about its running install, or about its running check. */
	const ask = action =>
		core.call("catalog_job", wants(action)).then(reply => {
			const found = object(reply);
			if (found.error || !("job" in found)) throw new Error("no answer");
			return object(found.job);
		});
	/*
	 * How far the service is with one request, from the steps it sends, and stopping it.
	 * action: "check" for a check, nothing for an install. busy: what to say before the first step. open(): it still
	 * runs, and may be stopped. moved(redraw): its words changed, or with redraw also what can be pressed.
	 */
	const following = ({ id, action, busy, ending, open, moved }) => {
		let step = null,
			stopping = false,
			refused = "",
			final = false,
			couldStop = false;
		const canCancel = () => open() && !stopping && !final && (step ? step.can_cancel === true : !!action);
		const number = () => (step ? Promise.resolve(step.job) : ask(action).then(found => found.job));
		return {
			mine: next => next.id === id && (next.action === "check") === (action === "check"),
			take(next) {
				const before = canCancel();
				step = next;
				if (next.state === "cancelling") stopping = true;
				if (next.can_cancel === true) couldStop = true;
				moved(before !== canCancel());
			},
			carryOn() {
				stopping = false;
			},
			get canCancel() {
				return canCancel();
			},
			cancel() {
				if (!canCancel()) return Promise.resolve();
				stopping = true;
				refused = "";
				moved(true);
				const kept = reply => {
					const { message, code } = failure(reply);
					stopping = false;
					refused = message;
					final = TOO_LATE.includes(code);
					if (open()) moved(true);
				};
				return number()
					.then(job => core.call("catalog_cancel", { job, ...wants(action) }))
					.then(reply => object(reply).error && kept(reply), kept);
			},
			/* What to show while it runs: words, how full the bar is (nothing when unknown), and one line below. */
			get progress() {
				if (stopping) return { copy: ending, more: CARRY_ON };
				if (!step) return { copy: busy, more: refused || CARRY_ON };
				const { done, total } = object(step.measured),
					part = total > 0 ? Math.min(1, Math.max(0, done / total)) : 0,
					size =
						total > 0 ? ", " + Math.round(part * 100) + "%" : done > 0 ? ", " + (done / 1e6).toFixed(1) + " MB" : "",
					share = (step.index - 1 + part) / step.total;
				return {
					copy: (text(step.label, 80) || busy) + size,
					share: Number.isFinite(share) ? Math.min(1, Math.max(0, share)) : undefined,
					more: refused || (couldStop && !canCancel() ? "Too late to cancel. " : "") + CARRY_ON,
				};
			},
		};
	};

	/*
	 * record: what is kept about it: key, id, name, store, version, update (it was there before), place.
	 * busy: what to say before the service sends steps. unsure: what to say when the answer is not clear.
	 */
	const create = record => {
		let misses = 0,
			mine = false;
		const { id, key, busy, unsure } = record;
		const job = { pending: true, error: "", code: "", message: "", note: "", unknown: false };
		const moved = redraw => screen && screen.moved(key, redraw);
		const steps = following({ id, busy, ending: "Cancelling…", open: () => job.pending && !record.earlier, moved });
		const settle = (error, code = "", message = "") => {
			/* A window that ends answers its own open requests. The install goes on. */
			if (!job.pending || code === "disposed") return;
			unfollow(hear);
			parked.delete(look);
			const unknown = code.startsWith("unconfirmed"),
				calm = !!error && CALM.includes(code),
				note = calm ? error : !error && record.earlier ? EARLIER : "";
			Object.assign(job, { pending: false, code, note, error: calm ? "" : error, message, unknown });
			/* Whether the plugin is there now can be read from the catalog, unless it only had to be updated. */
			const here = screen && screen.ended(key, !!error && !unknown, unknown);
			const told = (here && visible()) || [...jobs.values()].some(other => other !== self && other.tells(id));
			record.done = { error: job.error, code, message, note, added: !error, unknown };
			record.told = told;
			if (!error) {
				record.place = (screen && screen.place()) || record.place;
				save(record);
				return later();
			}
			if (!told && !visible()) return save(record);
			if (mine) save(null);
			if (!told) announce(record);
		};
		const failed = reply => {
			const { message, code } = failure(reply);
			settle(message, code);
		};
		/* How it ended, when the answer itself went to a window that is gone. */
		const over = last =>
			last.state === "ok"
				? settle("")
				: settle(text(last.error) || unsure, last.state === "cancelled" ? "cancelled" : "earlier_failed");
		const hear = event => {
			const next = object(event);
			if (!job.pending || !steps.mine(next)) return;
			if (!["running", "cancelling"].includes(next.state)) return (record.earlier || record.resumed) && over(next);
			steps.take(next);
		};
		/* The last step can get lost on the way, so ask until it has ended. */
		const watch = () =>
			setTimeout(() => {
				if (!job.pending || window.Framey !== framey) return;
				if (screen && visible()) look();
				else parked.add(look);
			}, ASK_AGAIN);
		const look = () =>
			ask().then(
				found => {
					if (!job.pending) return;
					misses = 0;
					if (found.id !== id) return settle(unsure, "unconfirmed");
					hear(found);
					if (job.pending) watch();
				},
				() => (++misses < MISSES ? watch() : settle(unsure, "unconfirmed")),
			);
		/* "Busy" may mean that an earlier request for this same plugin still ends. Then follow that one. */
		const busyWith = reply =>
			ask().then(
				found => {
					if (found.id !== id) return failed(reply);
					record.earlier = true;
					steps.carryOn();
					if (mine) save(record);
					hear(found);
					if (!job.pending) return;
					moved(true);
					watch();
				},
				() => failed(reply),
			);
		const self = Object.freeze({
			state: job,
			record,
			/* This job's page will tell how the plugin's earlier request ended, so that request need not. */
			tells: other => other === id && job.pending && !!record.earlier && !!screen && screen.shows(key),
			run(send, method, request) {
				const other = saved(),
					first = other && other.key !== key && jobs.get(other.key);
				mine = !(first && first.state.pending);
				record.place = (screen && screen.place()) || null;
				if (mine) save(record);
				follow(hear);
				return send(method, request).then(reply => {
					if (reply.code === "busy") return busyWith(reply);
					if (NO_ANSWER.test(text(reply.error))) return self.resume();
					if (reply.error) failed(reply);
					else if (reply.ok !== id) settle(unsure, "unconfirmed_" + method.replace("catalog_", ""));
					else settle("", "", text(reply.message, 600));
				}, failed);
			},
			resume() {
				record.resumed = true;
				follow(hear);
				return look();
			},
			/* An install of an earlier window: this one keeps the record from now on. */
			adopt() {
				mine = true;
				return self.resume();
			},
			left(place) {
				record.place = place;
				if (mine) save(record);
			},
			get canCancel() {
				return steps.canCancel;
			},
			cancel: steps.cancel,
			get progress() {
				return record.earlier ? { copy: "Finishing the last request", more: CARRY_ON } : steps.progress;
			},
		});
		return self;
	};
	/* The newest one last. Running ones are never dropped; without room for another, there is no job. */
	const add = record => {
		if (jobs.size >= LIMIT && !jobs.has(record.key)) {
			const old = [...jobs].find(([, job]) => !job.state.pending);
			if (!old) return null;
			jobs.delete(old[0]);
		}
		const job = create(record);
		jobs.delete(record.key);
		jobs.set(record.key, job);
		return job;
	};
	const pickUp = record => {
		const job = add(record);
		if (job) job.adopt();
	};

	/* send(name, arg): one request to the service. method and request: what to start. Gives a function that starts it. */
	const start = ({ send, method, request, ...record }) => {
		const job = add({ ...record, at: Date.now() });
		return job && (() => job.run(send, method, request));
	};
	/* The job of one key. "Complete" stops being true once the plugin was there and is gone again. */
	const of = (key, installed) => {
		const job = jobs.get(key);
		if (job && job.state.unknown && installed && !job.record.update) jobs.delete(key);
		else if (!job || job.state.pending || job.state.error || job.state.note) return job;
		if (installed) job.state.seen = true;
		else if (job.state.seen) jobs.delete(key);
		return jobs.get(key);
	};
	const latest = (store, id, installed) => {
		const found = [...jobs.values()].reverse().find(job => job.record.store === store && job.record.id === id);
		return found && of(found.record.key, installed);
	};
	/* A Store page opens. Gives the place to go back to when an earlier window was left during or by an install. */
	const arrive = (store, direct) => {
		const record = saved();
		if (!record || jobs.has(record.key)) return null;
		const place = object(record.place),
			known = !direct && place.store === store ? place : null;
		if (!record.done) {
			pickUp(record);
			return known;
		}
		const job = add(record);
		if (job) {
			const { error, code, message, note, unknown } = record.done;
			Object.assign(job.state, { pending: false, error, code, message, note, unknown });
		}
		save(null);
		if (!(direct ? direct === record.id : known && known.key === record.key)) announce(record);
		return known;
	};
	/*
	 * A compatibility check. The service does one at a time and can take longer than a page waits for an answer; then
	 * it is asked for the same answer again. It changes nothing, so it is not kept for a later window: the service
	 * tells that one in the plugin's details, and again is true for a check that was found there.
	 * done: resolves to the service's reply. The page that shows it sets hears(redraw), and told once it has shown an
	 * ending without a result, which nobody needs to read twice.
	 */
	let checking = null;
	const check = ({ send, request, again = false }) => {
		const before = checking;
		let open = true,
			asked = 0;
		const steps = following({
			id: request.id,
			action: "check",
			busy: "Checking the package…",
			ending: "Stopping the check…",
			open: () => open,
			moved: redraw => self.hears && self.hears(redraw),
		});
		const hear = event => {
			const next = object(event);
			if (steps.mine(next) && ["running", "cancelling"].includes(next.state)) steps.take(next);
		};
		const answer = (call, more) =>
			call("catalog_assess", { ...request, ...more }).then(reply =>
				NO_ANSWER.test(text(reply.error)) && ++asked < ANSWERS ? answer(core.call, { again: true }) : reply,
			);
		const ended = reply => {
			open = false;
			unfollow(hear);
			/* Refused because of another check, which still runs. */
			if (reply.code === "busy" && checking === self && before && before.pending) checking = before;
			return reply;
		};
		const self = {
			source: request.source,
			id: request.id,
			version: request.version_identity,
			hears: null,
			told: false,
			get pending() {
				return open;
			},
			get canCancel() {
				return steps.canCancel;
			},
			cancel: steps.cancel,
			get progress() {
				return steps.progress;
			},
		};
		follow(hear);
		self.done = answer(send, again && { again }).then(ended, reason => {
			const { message: error, code } = failure(reason);
			return ended({ error, code });
		});
		return (checking = self);
	};
	Object.defineProperty(core, "storeJob", {
		value: Object.freeze({
			start,
			of,
			latest,
			arrive,
			check,
			checked: (source, id) =>
				checking && !checking.told && checking.source === source && checking.id === id ? checking : null,
			/* page: { shows(key), moved(key, redraw), ended(key, failed, unknown), place() } of the Store page that is open. */
			show(page) {
				screen = page;
				unpark();
			},
			hide(page) {
				if (screen !== page) return;
				const place = page.place();
				screen = null;
				for (const job of jobs.values()) if (job.state.pending) job.left(place);
			},
		}),
	});
	if (saved()) later();
	if (framey.onPanel)
		framey.onPanel(open => {
			if (!open) return;
			unpark();
			if (saved()) later();
		});
})();
