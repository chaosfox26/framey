/* Functions of a plugin's Python that its page runs by name, for as long as they take: in Framey's window (fy-work.js)
 * and in a room inside Steam (room-api.js). The service's side is fy_work.py.
 *
 * createFrameyRuns({ ask, world }) -> { run(name, args), jobs() }
 *   ask(what) -> puts a question to the service, and rejects with an error that has a code
 *   run       -> a promise of what the function gives back, with name, now, progress(fn) and stop()
 *   jobs      -> a promise of the same for all that run, also those that an earlier page began */
const createFrameyRuns = function ({ ask, world }) {
	const { Promise, Error, JSON, Object } = world;
	const AT_ONCE = 32, // Questions to begin one. More wait here, and none is lost.
		AGAIN = 1000; // ms, when the service has no place for a question.
	const page = Math.random().toString(36).slice(2),
		known = new Map(), // Those that are not over, by their number.
		line = [];
	let asking = 0,
		watch = 0;
	const failure = (code, words) => Object.assign(new Error(words), { code });
	const tellSafely = (fn, now) => {
		try {
			fn(now);
		} catch (error) {
			console.error(error); // The plugin's own mistake does not stop its function.
		}
	};

	function made(name) {
		const one = { id: null, turn: -1, now: null, ears: new Set(), over: false, wanted: true };
		const result = new Promise((done, fail) => Object.assign(one, { done, fail }));
		one.said = new Promise(first => (one.first = first));
		one.handle = Object.defineProperties(result, {
			name: { value: name },
			now: { get: () => one.now },
			/* It hears at once how far it is, and gives the same promise back. */
			progress: {
				value(fn) {
					one.ears.add(fn);
					if (one.now && !one.over) tellSafely(fn, one.now);
					return result;
				},
			},
			stop: { value: () => stop(one) },
		});
		return one;
	}

	const end = (one, settle) => {
		one.over = true;
		known.delete(one.id);
		one.ears.clear();
		settle();
	};
	function hear(one, said) {
		if (one.over) return;
		one.turn = said.turn;
		one.first();
		if (said.state === "done") return end(one, () => one.done(JSON.parse(said.result)));
		if (said.error) return end(one, () => one.fail(failure(said.code, said.error)));
		one.now = Object.freeze({ state: said.state, part: said.part, text: said.text });
		for (const fn of [...one.ears]) tellSafely(fn, one.now);
	}

	/* One question for all of them. A new one takes the place of the last, whose answer then counts no more. */
	async function follow() {
		const mine = ++watch;
		while (known.size && mine === watch) {
			const turns = {};
			for (const [id, one] of known) turns[id] = one.turn;
			let said;
			try {
				said = await ask({ do: "watch", page, jobs: turns });
			} catch (error) {
				if (mine !== watch) return;
				if (error.code === "busy") {
					await new Promise(again => setTimeout(again, AGAIN));
					continue;
				}
				for (const one of [...known.values()]) end(one, () => (one.first(), one.fail(error)));
				return;
			}
			if (mine !== watch) return;
			const over = [];
			for (const it of said.jobs) {
				const one = known.get(it.job);
				if (one) hear(one, it);
				if (one?.over && it.state !== "gone") over.push(it.job);
			}
			if (over.length) ask({ do: "heard", jobs: over }).catch(() => {}); // Then the service can forget them.
		}
	}

	const next = () => {
		while (asking < AT_ONCE && line.length) line.shift()();
	};
	async function begin(one, name, args) {
		if (asking >= AT_ONCE) await new Promise(turn => line.push(turn));
		asking++;
		try {
			if (!one.wanted) throw failure("stopped", "It was stopped");
			const said = await ask({ do: "run", name, args });
			one.id = said.job;
			hear(one, said);
		} finally {
			asking--;
			next();
		}
		if (one.over) return;
		known.set(one.id, one);
		follow();
	}
	async function stop(one) {
		one.wanted = false;
		await one.begun?.catch(() => {});
		if (!one.over) await ask({ do: "end", job: one.id });
	}

	return Object.freeze({
		run(name, args) {
			const one = made(String(name));
			one.begun = begin(one, String(name), args);
			one.begun.catch(error => end(one, () => one.fail(error)));
			return one.handle;
		},
		async jobs() {
			const { jobs } = await ask({ do: "jobs" });
			const found = jobs.map(({ job, name }) => {
				if (known.has(job)) return known.get(job);
				const one = made(name);
				one.id = job;
				one.handle.catch(() => {}); // Nobody asked for this one here, so nobody has to listen to its end.
				known.set(job, one);
				return one;
			});
			if (found.some(one => !one.now)) {
				follow();
				await Promise.all(found.map(one => one.said));
			}
			return found.map(one => one.handle);
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyRuns };
