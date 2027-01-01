/* Large downloads in Framey's window: api.download and api.stream for a plugin's page, and the question before a really
   large file. The line that says what loads just now is in fy-work.js.
   Framey brings this file, with that one and inside_steam/pieces.js before it, when one of them is first used.
   Front door: core.downloads. The service's side is fy_download.py. */
(() => {
	const core = __FY && __FY._k && __FY._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.downloads) return;
	const T = core.word;
	const news = said => ({
		state: said.state,
		bytes: said.bytes,
		total: said.total,
		/* From 0 to 1, or null while nobody knows how large the file is. */
		part: said.total === null ? null : said.total ? said.bytes / said.total : 1,
	});
	const follow = async (ask, started, tell) => {
		let said = await started;
		for (;;) {
			tell(news(said));
			if (said.state === "done") return Object.freeze({ root: said.root, path: said.path, bytes: said.bytes });
			said = await ask({ do: "watch", job: said.job, turn: said.turn });
		}
	};
	/* For one plugin: `ask` puts a question of its to the service, and rejects with an error that has a code. */
	const of = ask => {
		const download = (url, { onprogress, to, method, headers, body, sha256 } = {}) => {
			const tell = said => {
				try {
					onprogress?.(said);
				} catch (error) {
					console.error(error); // The plugin's own mistake does not stop its download.
				}
			};
			const started = ask({ do: "download", url: String(url), to, method, headers, body, sha256 });
			return {
				whole: follow(ask, started, tell),
				stop: keep => started.then(({ job }) => ask({ do: "end", job, keep: keep === true })),
			};
		};
		return Object.freeze({ download, stream: createFrameyPieces({ ask, world: globalThis }) });
	};

	const { size } = core.work;

	const open = new Map(); // Questions on the screen, by their ticket.
	const question = ({ ticket, plugin, bytes, free }) => {
		let yes = false;
		const answer = said =>
			core.call("download_answer", { ticket, yes: said }).then(reply => {
				/* It went out of date in the same moment. A yes that nobody heard must not look like one that counts. */
				if (said && reply?.error) core.notes?.notify(null, "_core", { title: T("dl.too_late") });
			});
		if (!core.notes) return void answer(false); // The part for messages is missing, so nobody can be asked.
		const shown = core.notes.notify(null, "_core", {
			title: T("dl.title", { name: String(plugin).slice(0, 40) }),
			body: bytes
				? T("dl.one_large_file", { size: size(bytes), left: size(Math.max(0, free - bytes)) })
				: T("dl.of_unknown_size", { free: size(free) }),
			duration: 0, // It waits for an answer.
			actions: [{ id: "yes", label: T("dl.download") }], // The message has its own button to say no.
			onaction: id => (yes = id === "yes"),
			onclose: () => open.delete(ticket) && answer(yes),
		});
		open.set(ticket, shown);
	};
	/* The plugin stopped it, or nobody answered: a press would do nothing any more. */
	const over = ticket => {
		const shown = open.get(ticket);
		open.delete(ticket);
		shown?.dismiss();
	};
	core.downloads = Object.freeze({ of, question, over });
})();
