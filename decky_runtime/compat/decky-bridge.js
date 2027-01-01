/* Carries one plugin's calls, events and downloads to Framey and back. */
const createFrameyDeckyBridge = function ({
	api,
	resultVersion,
	realm,
	active,
	isDisposed,
	safely,
	unsupported,
	errorMessage,
	onBackend,
	ownFile,
}) {
	const subscriptions = new Map(),
		pending = new Set(),
		TELL_AFTER = 1000,
		AT_ONCE = 8;
	// The plugin's Python part starts with the first call and may have to wait for room. Decky
	// pages show nothing meanwhile and often hide a failure, so `onBackend` is told of both.
	let told = "ready",
		answered = false,
		slow = 0;
	const tell = (state, why = "") => {
		if (state === told && state !== "failed") return;
		told = state;
		onBackend(state, why);
	};
	const stopTimer = () => {
		if (slow) realm()?.clearTimeout?.(slow);
		slow = 0;
	};
	const heard = problem => {
		stopTimer();
		if (!problem) {
			answered = true;
			tell("ready");
		} else if (told === "starting" || told === "waiting") tell("failed", problem);
	};
	// Framey refuses a plugin that asks too much at once, and a backend answers eight. The others wait here.
	const queue = [];
	let asking = 0;
	const inTurn = ask =>
		new Promise((resolve, reject) => {
			const go = () =>
				ask()
					.then(resolve, reject)
					.then(() => {
						const next = queue.shift();
						if (next) next();
						else asking--;
					});
			if (asking < AT_ONCE) {
				asking++;
				go();
			} else queue.push(go);
		});
	const reach = async (method, envelope) => {
		if (onBackend && !slow && told !== "starting" && told !== "waiting")
			slow = realm()?.setTimeout?.(() => tell(answered ? "waiting" : "starting"), TELL_AFTER) ?? 0;
		try {
			const value = await api.call(method, envelope);
			if (!isDisposed()) heard(value?.error ? errorMessage(value.error) : "");
			return value;
		} catch (error) {
			if (!isDisposed()) heard(errorMessage(error) || "The plugin did not answer.");
			throw error;
		}
	};
	const bridgeError = envelope => {
		const error = new Error(errorMessage(envelope.error));
		if (typeof envelope.code === "string") error.code = envelope.code;
		return error;
	};
	const rpcResult = value => {
		if (resultVersion === 1) {
			const fields =
				value && typeof value === "object" && !Array.isArray(value) ? Object.getOwnPropertyDescriptors(value) : null;
			if (
				fields &&
				Reflect.ownKeys(fields).length === 2 &&
				Object.prototype.hasOwnProperty.call(fields, "__framey_decky_rpc_result__") &&
				Object.prototype.hasOwnProperty.call(fields, "value") &&
				fields.__framey_decky_rpc_result__ &&
				"value" in fields.__framey_decky_rpc_result__ &&
				fields.__framey_decky_rpc_result__.value === 1 &&
				fields.value &&
				"value" in fields.value
			)
				return fields.value.value;
			if (
				fields &&
				!fields.__framey_decky_rpc_result__ &&
				fields.error &&
				"value" in fields.error &&
				fields.error.value
			)
				throw bridgeError(value);
			throw Object.assign(new Error("Invalid Framey RPC result envelope"), { code: "bad_response" });
		}
		if (value && typeof value === "object" && value.error) throw bridgeError(value);
		return value;
	};
	// A slow backend call answers with a ticket instead of a result (decky_calls.py).
	const pendingTicket = value => {
		if (resultVersion !== 1 || !value || typeof value !== "object") return null;
		const keys = Reflect.ownKeys(value),
			ticket = Object.getOwnPropertyDescriptor(value, "__framey_decky_rpc_pending__")?.value;
		return keys.length === 1 && Number.isSafeInteger(ticket) && ticket > 0 ? ticket : null;
	};
	const collect = async (method, envelope, item) => {
		let value = await inTurn(() => reach(method, envelope));
		for (let ticket; pending.has(item) && (ticket = pendingTicket(value)) !== null;)
			value = await inTurn(async () => api.call(method, { ticket }));
		return value;
	};
	const request = (method, args, legacy) => {
		active();
		if (typeof method !== "string" || !/^[A-Za-z][A-Za-z0-9_]*$/.test(method))
			return Promise.reject(new TypeError("Only public backend methods are callable"));
		return new Promise((resolve, reject) => {
			const item = { reject };
			pending.add(item);
			// Sent at once: a page that is closing has no later moment.
			collect(method, { args, legacy }, item).then(
				value => {
					if (!pending.delete(item)) return;
					try {
						resolve(rpcResult(value));
					} catch (error) {
						reject(error);
					}
				},
				error => {
					if (pending.delete(item)) reject(error);
				},
			);
		});
	};
	const call = async (method, ...args) => request(method, args, false);
	// Framey's own events carry plain names only. Any other Decky name travels inside an
	// envelope; decky_backend.py applies the same rule when it sends.
	const compatEventWire = "decky.compat.event";
	const plainEventName = /^[a-z0-9_.-]{1,40}$/;
	const envelopeArgs = (payload, name) => {
		if (
			!payload ||
			typeof payload !== "object" ||
			Array.isArray(payload) ||
			Object.keys(payload).length !== 3 ||
			!Object.prototype.hasOwnProperty.call(payload, "v") ||
			!Object.prototype.hasOwnProperty.call(payload, "name") ||
			!Object.prototype.hasOwnProperty.call(payload, "args") ||
			payload.v !== 1 ||
			payload.name !== name ||
			!Array.isArray(payload.args)
		)
			return null;
		return payload.args;
	};
	const addEventListener = (name, listener) => {
		active();
		if (typeof name !== "string" || !name || typeof listener !== "function")
			throw new TypeError("Event name and listener required");
		let entries = subscriptions.get(name);
		if (!entries) subscriptions.set(name, (entries = new Map()));
		if (entries.has(listener)) return listener;
		const enveloped = name === compatEventWire || !plainEventName.test(name);
		const off = api.events.on(enveloped ? compatEventWire : name, payload => {
			if (isDisposed() || !entries.has(listener)) return;
			const args = enveloped ? envelopeArgs(payload, name) : Array.isArray(payload) ? payload : [payload];
			if (args) safely(() => listener(...args));
		});
		if (typeof off !== "function") throw new TypeError("Framey event subscription must provide cleanup");
		entries.set(listener, off);
		return listener;
	};
	const removeEventListener = (name, listener) => {
		const entries = subscriptions.get(name),
			off = entries?.get(listener);
		if (!off) return;
		entries.delete(listener);
		if (!entries.size) subscriptions.delete(name);
		safely(off);
	};
	const tooLarge = "This download is larger than Framey can pass to a plugin (512 KB)";
	/* Requests travel to Framey as text. Files, bytes and forms would arrive there empty, so they go as base64. */
	const MESSAGE_MAX = 256 * 1024, // What one message to Framey holds.
		UPLOAD_MAX = 180 * 1024; // As base64 this is 240 KB, with room for the address and headers.
	const refuseUpload = limit => {
		throw Object.assign(
			new Error("This upload is larger than Framey can send for a plugin (" + limit / 1024 + " KB)"),
			{
				code: "too_large",
				upload: true,
			},
		);
	};
	const isHeaders = headers => typeof headers?.entries === "function"; // Also a list of pairs.
	const isText = init => {
		if (typeof init?.body === "string" && JSON.stringify(init.body).length > MESSAGE_MAX) refuseUpload(MESSAGE_MAX);
		return (init?.body == null || typeof init.body === "string") && !isHeaders(init?.headers);
	};
	const asText = async ({ body, headers, ...rest }) => {
		const sent = isHeaders(headers) ? Object.fromEntries(new (realm().Headers)(headers).entries()) : { ...headers };
		if (body == null || typeof body === "string") return { ...rest, body, headers: sent };
		const packed = new (realm().Response)(body), // The browser knows every kind of body, and what it is called.
			bytes = new Uint8Array(await packed.arrayBuffer()),
			kind = packed.headers.get("content-type");
		if (bytes.length > UPLOAD_MAX) refuseUpload(UPLOAD_MAX);
		if (kind && !Object.keys(sent).some(name => name.toLowerCase() === "content-type")) sent["content-type"] = kind;
		let letters = "";
		for (let at = 0; at < bytes.length; at += 8192) letters += String.fromCharCode(...bytes.subarray(at, at + 8192));
		return { ...rest, headers: sent, body_b64: realm().btoa(letters) };
	};
	/* As the browser writes it: many plugins put a game's name with its spaces into the address. */
	const address = url => {
		try {
			return new (realm().URL)(url).href;
		} catch {
			return String(url); // Framey's service says what is wrong with it.
		}
	};
	const fetchNoCors = async (url, init = {}) => {
		active();
		/* The plugin's own files are on this computer, where Framey's service fetches nothing. */
		const own = ownFile?.(String(url), init);
		if (own) return own;
		if (typeof api.stream === "function") {
			/* Decky sets no time limit. This one is for the beginning of the answer only, and Framey's longest. */
			const { status, statusText, headers, body } = await api.stream(address(url), { timeout: 60, ...init });
			active();
			return new (realm().Response)(body, { status, statusText, headers });
		}
		if (typeof api.fetch !== "function") return unsupported("network.fetch");
		const request = isText(init) ? init : await asText(init);
		active();
		const response = await api.fetch(address(url), request);
		active();
		if (response?.error) throw bridgeError(response);
		if (!response || !Number.isInteger(response.status)) throw new TypeError("Framey fetch returned no HTTP status");
		if (response.truncated === true) throw Object.assign(new Error(tooLarge), { code: "too_large" });
		if (response instanceof realm().Response) return response;
		const encoded = response.b64 ?? response.base64;
		const body = encoded ? Uint8Array.from(realm().atob(encoded), char => char.charCodeAt(0)) : (response.text ?? "");
		return new (realm().Response)([101, 204, 205, 304].includes(response.status) ? null : body, {
			status: response.status,
			headers: response.headers,
		});
	};
	// Legacy callers consume a transport envelope; modern callers keep Response.
	const legacyFetchNoCors = async (url, init = {}) => {
		try {
			active();
			if (!init || typeof init !== "object" || Array.isArray(init))
				throw new TypeError("Legacy fetch options must be an object");
			const request = { ...init };
			if (!request.method) request.method = "POST";
			if (Object.prototype.hasOwnProperty.call(request, "json")) {
				if (Object.prototype.hasOwnProperty.call(request, "body"))
					throw new TypeError("Legacy fetch body is ambiguous");
				request.body = JSON.stringify(request.json);
				if (request.body === undefined) throw new TypeError("Legacy fetch JSON is not serializable");
				const headers = new (realm().Headers)(request.headers);
				if (!headers.has("content-type")) headers.set("content-type", "application/json");
				request.headers = Object.fromEntries(headers.entries());
				delete request.json;
			}
			const response = await fetchNoCors(url, request);
			const body = await response.text();
			active();
			return {
				success: true,
				result: { body, status: response.status, headers: Object.fromEntries(response.headers.entries()) },
			};
		} catch (error) {
			// Provider URLs may carry credentials; do not echo transport errors.
			if (error?.code !== "too_large") return { success: false, result: "Legacy fetch failed" };
			return { success: false, result: error.upload ? error.message : tooLarge };
		}
	};
	/* Whoever waits for an answer waits for ever: hearing of it would run the plugin's code. */
	const forget = () => {
		// Whoever still waits is sent now: a page may save many things as it closes, and it has no later moment.
		for (const go of queue.splice(0)) go();
		stopTimer();
		for (const entries of subscriptions.values()) for (const off of entries.values()) safely(off);
		subscriptions.clear();
		pending.clear();
	};
	const dispose = () => {
		const waiting = [...pending];
		forget();
		for (const item of waiting) item.reject(new Error("Framey Decky host disposed"));
	};
	return Object.freeze({
		call,
		request,
		addEventListener,
		removeEventListener,
		fetchNoCors,
		legacyFetchNoCors,
		askDoor: () => inTurn(() => reach("framey_door", { door: true })), // decky_door.py answers.
		askStreams: () => inTurn(() => reach("framey_streams", { streams: true })), // decky_streams.py answers.
		forget,
		dispose,
	});
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyBridge };
