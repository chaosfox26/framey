/* An answer from the internet of any size, for a plugin's page, as the browser's own Response: text(), json(), blob(),
 * arrayBuffer(), or `body` piece by piece. The service holds one small piece at a time (fy_pieces.py) and the server
 * waits while nobody reads. In Steam's page room-api.js uses it, in Framey's window fy-download.js.
 *
 * createFrameyPieces({ ask, world }) -> stream(url, { method, headers, body, timeout, signal }) -> Response
 *   ask(what) -> one question to fy_pieces.py. It rejects with an error that has a `code` */
const createFrameyPieces = function ({ ask, world }) {
	const MOST = 128 << 20, // Of one answer. It stands in the memory of Steam's page, and a server may never stop.
		MOST_TEXT = 32 << 20, // Reading 128 MB as JSON took 900 MB and held the page still for a second.
		TEXT = /^text\/|json|xml|javascript/i,
		PACKED = { gzip: "gzip", "x-gzip": "gzip", deflate: "deflate" },
		COMPRESSED = [...Object.keys(PACKED), "br", "zstd", "compress"], // Browsers pay no attention to other words.
		AHEAD = 4 << 20, // Bytes that are fetched before the plugin reads them. Most answers are over by then.
		PIECE = 128 << 10, // Of a body that the plugin sends.
		LETTERS = 180 << 10, // A longer text goes in pieces too: one message holds 256 KB, and signs can double.
		AT_ONCE = 4, // As many as the service lets one plugin have.
		EMPTY = [204, 205, 304];
	let asking = 0;
	const line = [];
	/* The others wait here and not in the service, where each would take one of the places for questions. */
	const turn = async () => {
		if (asking >= AT_ONCE) await new world.Promise(go => line.push(go));
		else asking++;
	};
	const over = () => (line.length ? line.shift()() : asking--);
	const bytes = b64 => {
		const letters = world.atob(b64),
			out = new world.Uint8Array(letters.length);
		for (let i = 0; i < letters.length; i++) out[i] = letters.charCodeAt(i);
		return out;
	};
	const base64 = part => {
		let letters = "";
		for (let at = 0; at < part.length; at += 8192) letters += String.fromCharCode(...part.subarray(at, at + 8192));
		return world.btoa(letters);
	};
	const problem = (code, words) => Object.assign(new world.Error(words), { code });
	const tooLarge = most =>
		problem(
			"too_large",
			(most === MOST_TEXT ? "This text is over 32 MB" : "This answer is over 128 MB") +
				". Framey's api.download can save it as a file",
		);
	const stopped = signal =>
		signal.reason ?? Object.assign(new world.Error("The download was stopped"), { name: "AbortError" });

	/* What the browser would send: { headers, body } as text, or { headers, packed } as bytes. */
	const packed = async ({ headers, body }) => {
		const sent = {};
		if (headers) new world.Headers(headers).forEach((value, name) => (sent[name] = value));
		if (body == null) return { headers: sent };
		if (typeof body === "string" && world.JSON.stringify(body).length <= LETTERS) return { headers: sent, body };
		const whole = new world.Response(body), // The browser knows every kind of body, and what it is called.
			kind = typeof body === "string" ? "" : whole.headers.get("content-type");
		if (kind && !sent["content-type"]) sent["content-type"] = kind;
		return { headers: sent, packed: new world.Uint8Array(await whole.arrayBuffer()) };
	};
	const send = async (what, whole, signal) => {
		const { job } = await ask({ do: "open", ...what, length: whole.length });
		for (let at = 0; at < whole.length && !signal?.aborted; at += PIECE)
			if ((await ask({ do: "give", job, b64: base64(whole.subarray(at, at + PIECE)) })).done) break;
		return signal?.aborted ? { job } : ask({ do: "head", job });
	};
	const open = async (url, job, { method = "GET", timeout, signal, ...more }) => {
		const { packed: whole, ...rest } = await packed(more),
			what = { url: String(url), method: String(method), timeout, ...job, ...rest };
		await turn();
		try {
			if (signal?.aborted) throw stopped(signal);
			if (!whole) return await ask({ do: "open", ...what });
			if (whole.length > PIECE) return await send(what, whole, signal);
			return await ask({ do: "open", ...what, body_b64: base64(whole) });
		} finally {
			over();
		}
	};
	const end = job => ask({ do: "stop", job }).catch(() => {});
	/* A plugin's own time limit counts at once, not only when the server begins. The request has a name from here, so that
	   the service can end it without waiting for the server either. */
	const begin = async (url, options) => {
		const { signal } = options;
		if (!signal) return open(url, {}, options);
		const job = Array.from({ length: 16 }, () => Math.floor(Math.random() * 16).toString(16)).join("");
		const answer = open(url, { job }, options);
		let abort;
		const cut = new world.Promise((_, no) => {
			abort = () => no(stopped(signal));
			signal.addEventListener("abort", abort, { once: true });
			if (signal.aborted) abort();
		});
		try {
			return await world.Promise.race([answer, cut]);
		} catch (error) {
			if (signal.aborted) {
				end(job);
				/* It may have waited for its turn in the service when that came, or an older service gave it another name. */
				answer.then(late => late.done || end(late.job)).catch(() => {});
			}
			throw error;
		} finally {
			signal.removeEventListener("abort", abort);
		}
	};

	/* A Response takes only 200 to 599. A server that says something else, such as 999, still gave an answer. */
	const about = ({ status, reason = "", headers }) =>
		status >= 200 && status <= 599
			? { status, statusText: reason, headers }
			: { status: 599, statusText: (status + " " + reason).trim(), headers };
	/* Framey asks for nothing compressed, but some servers send it anyway. The browser unpacks it, and only what comes out
	   says how large the answer is. */
	const unpacked = (body, kind, most) => {
		let left = most;
		const counted = new world.TransformStream({
			transform(piece, way) {
				if ((left -= piece.byteLength) < 0) throw tooLarge(most);
				way.enqueue(piece);
			},
		});
		return body.pipeThrough(new world.DecompressionStream(kind)).pipeThrough(counted);
	};

	return async function stream(url, init) {
		const options = init ?? {},
			signal = options.signal,
			first = await begin(url, options),
			{ "content-encoding": encoding = "", ...headers } = first.headers,
			most = TEXT.test(headers["content-type"] ?? "") ? MOST_TEXT : MOST;
		let done = first.done,
			left = most,
			unhook = () => {};
		const stop = () => {
			if (!done) end(first.job);
			done = true;
		};
		if (signal?.aborted) {
			stop();
			throw stopped(signal);
		}
		const answer = about(first);
		if (EMPTY.includes(first.status) || String(options.method).toUpperCase() === "HEAD") {
			stop();
			return new world.Response(null, answer);
		}
		if (Number(headers["content-length"]) > most) {
			stop();
			throw tooLarge(most);
		}
		const kinds = encoding
				.toLowerCase()
				.split(",")
				.map(kind => kind.trim())
				.filter(kind => COMPRESSED.includes(kind)),
			plain = !kinds.length,
			packing = kinds.length === 1 && world.DecompressionStream && PACKED[kinds[0]];
		if (!plain && !packing) {
			stop();
			throw problem("compressed", "The server sent this compressed in a way that Framey cannot read");
		}
		const put = (way, { b64, done: last }) => {
			if (b64) {
				const piece = bytes(b64);
				if ((left -= piece.length) < 0) throw tooLarge(most);
				way.enqueue(piece);
			}
			if (!last) return;
			done = true;
			unhook();
			way.close();
		};
		const body = new world.ReadableStream(
			{
				start(way) {
					if (signal) {
						const abort = () => {
							stop();
							way.error(stopped(signal));
						};
						signal.addEventListener("abort", abort, { once: true });
						unhook = () => signal.removeEventListener("abort", abort);
					}
					put(way, first);
				},
				async pull(way) {
					try {
						const more = await ask({ do: "next", job: first.job });
						if (done) return;
						/* The service waits until it has something. Asking again and again would hold up Steam's page. */
						if (!more.b64 && !more.done) throw problem("network", "The download gave nothing more");
						put(way, more);
					} catch (error) {
						unhook();
						stop();
						throw error;
					}
				},
				cancel() {
					unhook();
					stop();
				},
			},
			{ highWaterMark: AHEAD, size: piece => piece.byteLength },
		);
		if (plain) return new world.Response(body, answer);
		delete headers["content-length"]; // It counted the compressed form.
		return new world.Response(unpacked(body, packing, most), { ...answer, headers });
	};
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyPieces };
